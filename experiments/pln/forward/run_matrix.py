import argparse
import csv
from datetime import datetime, timezone
import hashlib
import itertools
import json
from pathlib import Path
import shutil
import statistics
import sys
import tempfile
from uuid import uuid4

from run_forward import DEFAULT, REPO, ROOT, execute, output_root_for, validate


TABLES = ('runs', 'query_results', 'task_trace', 'batches', 'attention')


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':')).encode() + b'\n'


def read_rows(path):
    with path.open(newline='', encoding='utf-8') as handle:
        return list(csv.DictReader(handle))


def cells(spec):
    fields = {'case_ids', 'max_steps', 'order_seeds', 'person_orders', 'conditions',
              'timed_repetitions', 'warmup', 'settings'}
    if fields - set(spec) or set(spec) - fields - {'rent_modes', 'group_shuffle_seeds'}:
        raise ValueError(f'Matrix requires {sorted(fields)} with optional rent_modes and group_shuffle_seeds')
    if type(spec['timed_repetitions']) is not int or spec['timed_repetitions'] < 1 or type(spec['warmup']) is not bool:
        raise ValueError('A matrix requires positive timed_repetitions and boolean warmup')
    axes = ('case_ids', 'max_steps', 'order_seeds', 'person_orders', 'conditions')
    for axis in axes:
        values = spec[axis]
        if not isinstance(values, list) or not values or len({canonical(v) for v in values}) != len(values):
            raise ValueError(f'{axis} must be a nonempty list with unique entries')
    permitted = set(DEFAULT) - {'case_id', 'max_steps', 'order_seed', 'person_order', 'condition', 'trace_mode'}
    if not isinstance(spec['settings'], dict):
        raise ValueError('Matrix settings must be an object')
    rent_modes = spec.get('rent_modes', [None])
    shuffle_seeds = spec.get('group_shuffle_seeds', [None])
    if 'group_shuffle_seeds' in spec:
        permitted.remove('group_shuffle_seed')
        if (not isinstance(shuffle_seeds, list) or not shuffle_seeds or
                any(seed is not None and type(seed) is not int for seed in shuffle_seeds) or
                len(set(shuffle_seeds)) != len(shuffle_seeds) or
                spec['settings'].get('stimulation_unit') != 'friendship_group'):
            raise ValueError('group_shuffle_seeds requires distinct integer or null seeds and friendship_group stimulation')
    if 'rent_modes' in spec:
        permitted.remove('rent_enabled')
        if (not isinstance(rent_modes, list) or not rent_modes or
                any(type(mode) is not bool for mode in rent_modes) or len(set(rent_modes)) != len(rent_modes)):
            raise ValueError('rent_modes must be a nonempty list of distinct booleans')
    if set(spec['settings']) - permitted:
        raise ValueError('Matrix settings cannot override its axes or trace mode')
    result = []
    for case, budget, seed, order, condition, rent in itertools.product(*(spec[a] for a in axes), rent_modes):
        config = {**spec['settings'], 'case_id': case, 'max_steps': budget, 'order_seed': seed,
                  'person_order': order, 'condition': condition, 'trace_mode': 'detailed'}
        if rent is not None:
            config['rent_enabled'] = rent
        seeds = shuffle_seeds[:1] if condition == 'pln_only' else shuffle_seeds
        for shuffle_seed in seeds:
            cell = dict(config)
            if 'group_shuffle_seeds' in spec:
                cell['group_shuffle_seed'] = shuffle_seed
            validate(cell)
            result.append(cell)
    return result


class Collector:
    def __init__(self, output):
        self.output = output
        self.hashes = {name: hashlib.sha256() for name in (*TABLES, 'trials')}
        self.counts = {name: 0 for name in self.hashes}

    def append(self, path, record, detailed):
        for table in TABLES:
            if table not in ('runs', 'query_results') and not detailed:
                continue
            source = path / f'{table}.csv'
            with source.open(newline='', encoding='utf-8') as handle:
                reader = csv.DictReader(handle)
                fields = reader.fieldnames
                data = list(reader)
            destination = self.output / source.name
            exists = destination.exists()
            if exists:
                with destination.open(newline='', encoding='utf-8') as handle:
                    if next(csv.reader(handle)) != fields:
                        raise ValueError(f'{table} columns changed')
            with destination.open('a', newline='', encoding='utf-8') as handle:
                writer = csv.DictWriter(handle, fieldnames=fields)
                if not exists:
                    writer.writeheader()
                writer.writerows(data)
            for row in data:
                self.hashes[table].update(canonical(row))
                self.counts[table] += 1
        with (self.output / 'trials.jsonl').open('a', encoding='utf-8') as handle:
            handle.write(json.dumps(record, separators=(',', ':')) + '\n')
        self.hashes['trials'].update(canonical(record))
        self.counts['trials'] += 1

    def verify(self):
        for name, expected in self.hashes.items():
            actual = hashlib.sha256()
            count = 0
            if name == 'trials':
                with (self.output / 'trials.jsonl').open(encoding='utf-8') as handle:
                    for line in handle:
                        actual.update(canonical(json.loads(line)))
                        count += 1
            else:
                with (self.output / f'{name}.csv').open(newline='', encoding='utf-8') as handle:
                    for row in csv.DictReader(handle):
                        actual.update(canonical(row))
                        count += 1
            if count != self.counts[name] or actual.hexdigest() != expected.hexdigest():
                raise ValueError(f'Compact output verification failed: {name}')
        return {name: {'rows': self.counts[name], 'sha256_canonical_rows': h.hexdigest()}
                for name, h in self.hashes.items()}


def reasoning_signature(path, run):
    fields = ('query_id', 'answer_found', 'answer_strength', 'answer_confidence', 'answer_evidence_ids')
    answers = [{f: row[f] for f in fields} for row in read_rows(path / 'query_results.csv')]
    return {'state': run['final_state_sha256'], 'trace': run['selected_trace_sha256'], 'answers': answers}


def attention_signature(path):
    rows = read_rows(path / 'attention.csv')
    return hashlib.sha256(canonical([{k: v for k, v in row.items() if k != 'run_id'} for row in rows])).hexdigest()


def run_matrix(spec, output, petta):
    configurations = cells(spec)
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    workspace = Path(tempfile.mkdtemp(prefix='pln-forward-matrix-'))
    manifest = {'specification': spec, 'cell_count': len(configurations),
                'trial_count': len(configurations) * (1 + int(spec['warmup']) + spec['timed_repetitions']),
                'temporary_workspace': str(workspace), 'status': 'running',
                'created_utc': datetime.now(timezone.utc).isoformat(),
                'agents': ['AFImportanceDiffusionAgent'],
                'sequence': ['register statements', 'stimulate scheduled members', 'AF diffusion', 'PLN batch'],
                'timing_scope': 'Fresh-process launch through validated result parsing; includes ECAN, instrumentation and imports, excludes CSV writing and input preparation.'}
    if any(config.get('rent_enabled') and config['condition'] != 'pln_only' for config in configurations):
        manifest['agents'].append('AFRentCollectionAgent2')
        manifest['sequence'].insert(1, 'check STI rent when enabled')
    (output / 'matrix.json').write_text(json.dumps(manifest, indent=2) + '\n')
    collector = Collector(output)
    summaries, controls = [], {}
    sources = None
    total = 0
    try:
        for index, config in enumerate(configurations, 1):
            phases = [('observed', 'detailed')]
            if spec['warmup']:
                phases.append(('warmup', 'timing'))
            phases += [(f'timed_{n + 1}', 'timing') for n in range(spec['timed_repetitions'])]
            signature = attention = None
            measured = []
            for phase, mode in phases:
                run_id = f'cell_{index:03d}_{phase}'
                path, run = execute({**config, 'trace_mode': mode}, workspace, petta, run_id)
                if run['status'] != 'completed':
                    raise ValueError(f'{run_id}: {run.get("error", run["status"])}; diagnostics retained in {path}')
                settings = json.loads((path / 'settings.json').read_text())
                provenance = {k: settings[k] for k in ('source_sha256', 'adapted_pln_sha256', 'python', 'platform', 'prolog')}
                if sources is None:
                    sources = provenance
                    manifest['provenance'] = provenance
                    manifest['questions'] = settings['questions']
                elif sources != provenance:
                    raise ValueError('Sources or environment changed during the matrix')
                actual, actual_attention = reasoning_signature(path, run), attention_signature(path)
                record = {'run_id': run_id, 'cell_id': index, 'phase': phase, 'config': settings['config'],
                          'knowledge': settings['knowledge'], 'reasoning_signature': actual,
                          'attention_sha256': actual_attention}
                if phase == 'observed':
                    signature, attention = actual, actual_attention
                    record['final_state'] = json.loads((path / 'final_state.json').read_text())
                    record['statements'] = json.loads((path / 'statements.json').read_text())
                    observed = run
                    observed_answers = read_rows(path / 'query_results.csv')
                    if config['condition'] in ('pln_only', 'ecan_shadow'):
                        control_key = canonical({k: v for k, v in config.items() if k not in ('condition', 'group_shuffle_seed')})
                        if control_key in controls and controls[control_key] != signature:
                            raise ValueError('ECAN shadow changed PLN reasoning')
                        controls[control_key] = signature
                elif actual != signature or actual_attention != attention:
                    raise ValueError(f'{run_id}: repeated/timing run differs from observed run')
                if phase.startswith('timed_'):
                    measured.append(run)
                collector.append(path, record, phase == 'observed')
                total += 1
            timing = {}
            for field in ('total_elapsed_ms', 'pln_elapsed_ms', 'ecan_elapsed_ms'):
                values = [r[field] for r in measured]
                timing[field] = {'median': statistics.median(values), 'min': min(values), 'max': max(values)}
            summaries.append({'cell_id': index, 'config': config, 'observed': observed,
                              'queries': observed_answers, 'timing': timing})
            print(f'{index}/{len(configurations)} cells; {total}/{manifest["trial_count"]} runs', flush=True)
        verification = collector.verify()
        summary = {'cells': summaries, 'verification': verification,
                   'checks': {'all_trials_completed': True, 'repetitions_match_observed': True,
                              'timing_matches_observed': True, 'shadow_matches_pln_where_paired': True,
                              'compact_files_verified_before_cleanup': True}}
        summary_text = json.dumps(summary, indent=2) + '\n'
        (output / 'summary.json').write_text(summary_text)
        if json.loads((output / 'summary.json').read_text()) != summary:
            raise ValueError('Summary readback failed')
        manifest.update(status='completed', completed_trials=total)
        (output / 'matrix.json').write_text(json.dumps(manifest, indent=2) + '\n')
        shutil.rmtree(workspace)
        return summary
    except BaseException as error:
        manifest.update(status='incomplete', completed_trials=total, error=str(error))
        (output / 'matrix.json').write_text(json.dumps(manifest, indent=2) + '\n')
        raise


def main():
    parser = argparse.ArgumentParser(description='Compare scheduled forward attention with matched PLN controls')
    parser.add_argument('--config', type=Path, default=ROOT / 'person/configs/matrix.json')
    parser.add_argument('--petta', type=Path, default=REPO.parent / 'PeTTa')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    try:
        spec = json.loads(args.config.read_text())
        output = args.output or output_root_for(spec['settings']) / ('matrix_' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S') + '_' + uuid4().hex[:8])
        run_matrix(spec, output, args.petta)
    except (ValueError, OSError, KeyError, TypeError) as error:
        parser.exit(1, f'{error}\n')
    print(output)


if __name__ == '__main__':
    main()
