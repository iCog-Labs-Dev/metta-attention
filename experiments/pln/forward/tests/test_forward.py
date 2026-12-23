import contextlib
import csv
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import forward_state
from run_forward import BASELINE, REPO, adapt_library, execute, parse_events, validate
from run_baseline import execute as baseline_execute, normalize
from community.schedule import group_schedule


PETTA = Path(os.environ.get('PETTA_PATH', REPO.parent / 'PeTTa'))


def rows(path):
    with path.open() as handle:
        return list(csv.DictReader(handle))


def events(path):
    return [json.loads(line[4:]) for line in (path / 'stdout.txt').read_text().splitlines() if line.startswith('FWD ')]


class ConfigurationTests(unittest.TestCase):
    def test_groups_follow_only_ground_positive_friendships(self):
        people = ['A', 'B', 'C', 'D']
        terms = [
            (['Inheritance', ['Product', 'B', 'A'], 'friend'], 1),
            (['Inheritance', ['Product', 'B', 'C'], 'friend'], 0),
            (['Inheritance', ['Product', 'B', 'D'], 'colleague'], 1),
            (['Implication', 'x', ['Inheritance', ['Product', 'C', 'D'], 'friend']], 1),
        ]
        facts = [['Sentence', [term, ['stv', strength, 0.9]], [i]] for i, (term, strength) in enumerate(terms)]
        self.assertEqual(group_schedule(facts, people, people, None), [['A', 'B'], ['C'], ['D']])

    def test_group_schedules_preserve_sizes_and_reverse_the_same_groups(self):
        config = {'stimulation_unit': 'friendship_group'}
        real = [['Anna', 'Bob', 'Edward', 'Frank'], ['Gary', 'Helen']]
        people = real[0] + real[1]
        schedules = []
        for seed in (None, 17, 41):
            profile = {**config, 'group_shuffle_seed': seed}
            schedule = validate(profile)['schedule']
            self.assertEqual(sorted(sum(schedule, [])), sorted(people))
            self.assertEqual(list(map(len, schedule)), [4, 2])
            self.assertEqual(validate({**profile, 'person_order': people[::-1]})['schedule'], schedule[::-1])
            self.assertEqual(validate({**profile, 'case_id': 'smokes_noise_96', 'order_seed': 41})['schedule'], schedule)
            schedules.append(schedule)
        self.assertEqual(schedules[0], real)
        self.assertEqual(len({json.dumps(s) for s in schedules}), 3)

    def test_invalid_configuration(self):
        for change in ({'batch_size': 0}, {'exploration_every': 1}, {'stimulus': float('nan')},
                       {'focus_size': True}, {'person_order': ['Anna']}, {'case_id': 'missing'},
                       {'trace_mode': 'missing'}, {'typo': 1}, {'condition': 'missing'},
                       {'rent_enabled': 1}, {'sti_target': True}, {'sti_target': float('nan')},
                       {'sti_target': 0}, {'sti_target': 100_001}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate(change)

    def test_unreviewed_library_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'library.metta'
            path.write_text('(= (PLN.Derive) ())')
            with self.assertRaises(ValueError):
                adapt_library(path)

    def test_identity_preserves_evidence_and_normalizes_variables(self):
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            settings = Path(directory) / 'settings.json'
            settings.write_text(json.dumps({'config': validate({}), 'questions': []}))
            forward_state.configure(settings)
            a = ['Sentence', [['Implication', '$v4', ['Likes', '$v4', 'Anna']], ['stv', 0.5, 0.9]], [1]]
            b = ['Sentence', [['Implication', '$v9', ['Likes', '$v9', 'Anna']], ['stv', 0.5, 0.9]], [1]]
            self.assertEqual(forward_state.identity(a), forward_state.identity(b))
            c = json.loads(json.dumps(a))
            c[2] = [2]
            self.assertNotEqual(forward_state.identity(a), forward_state.identity(c))
            links = dict(forward_state.graph([[a, c], [b]]))
            self.assertEqual(len(links['Anna']), 2)
            self.assertEqual(links['Bob'], [])


@unittest.skipUnless((PETTA / 'run.sh').exists(), 'Set PETTA_PATH to a PeTTa checkout')
class ForwardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='pln forward checks ')
        cls.runs = {}
        for condition in ('pln_only', 'ecan_shadow', 'ecan_guided'):
            cls.runs[condition] = execute({'condition': condition}, cls.tmp.name, PETTA, condition)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_baseline_and_shadow_keep_original_pln_results(self):
        config = {'case_id': 'smokes_seed', 'order_seed': 17, 'max_steps': 100,
                  'task_queue_size': 512, 'belief_queue_size': 1024,
                  'instrumentation': 'scheduler_snapshots', 'timeout_seconds': 60}
        baseline, reference = baseline_execute(PETTA, config, self.tmp.name, 'original')
        self.assertEqual(reference['status'], 'completed', reference)
        reference_trace = rows(baseline / 'task_trace.csv')
        reference_answers = rows(baseline / 'query_results.csv')
        for condition in ('pln_only', 'ecan_shadow'):
            path, run = self.runs[condition]
            self.assertEqual(run['status'], 'completed', run)
            trace = rows(path / 'task_trace.csv')
            fields = ['selected_term', 'selected_strength', 'selected_confidence', 'selected_evidence_ids']
            self.assertEqual([[r[f] for f in fields] for r in trace], [[r[f] for f in fields] for r in reference_trace])
            fields = ['query_id', 'answer_found', 'answer_strength', 'answer_confidence', 'answer_evidence_ids', 'first_answer_step']
            self.assertEqual([[r[f] for f in fields] for r in rows(path / 'query_results.csv')], [[r[f] for f in fields] for r in reference_answers])
            self.assertEqual(run['rule_attempt_count'], reference['rule_attempt_count'])
        self.assertEqual(self.runs['pln_only'][1]['final_state_sha256'], self.runs['ecan_shadow'][1]['final_state_sha256'])

    def test_guided_selection_schedule_and_conservation(self):
        path, run = self.runs['ecan_guided']
        self.assertEqual(run['status'], 'completed', run)
        data = events(path)
        trace = [e for e in data if e['kind'] == 'step']
        self.assertTrue(any(e['reason'] == 'attention' for e in trace))
        self.assertTrue(any(e['reason'] == 'exploration' for e in trace))
        for e in trace:
            if e['reason'] == 'attention':
                self.assertTrue(e['in_focus'])
                self.assertGreater(e['sti'], 0)
            if e['reason'] == 'exploration':
                self.assertFalse(e['in_focus'])
                self.assertEqual(e['step'] % 5, 0)
        starts = [e for e in data if e['kind'] == 'batch_begin']
        self.assertEqual([e['person'] for e in starts[:6]], ['Anna', 'Bob', 'Edward', 'Frank', 'Gary', 'Helen'])
        snapshots = [e for e in data if e['kind'] == 'attention']
        first = snapshots[0]
        self.assertAlmostEqual(first['actual_sti_added'], 20.0)
        self.assertTrue(any(atom.startswith('pln_stmt_') and sti > 0 for atom, sti, _, _ in first['atoms']))
        self.assertTrue(any(atom == 'Anna' and sti > 0 for atom, sti, _, _ in snapshots[1]['atoms']))
        self.assertNotEqual(run['selected_trace_sha256'], self.runs['pln_only'][1]['selected_trace_sha256'])

    def test_group_stimulus_reaches_each_member_then_rotates(self):
        config = {'stimulation_unit': 'friendship_group', 'max_steps': 5, 'batch_size': 2,
                  'diffusion_rounds': 0, 'batches_per_person': 2}
        path, run = execute(config, self.tmp.name, PETTA, 'group_wages')
        self.assertEqual(run['status'], 'completed', run)
        first, second, third = [e for e in events(path) if e['kind'] == 'attention']
        self.assertEqual([e['members'] for e in (first, second, third)],
                         [['Anna', 'Bob', 'Edward', 'Frank']] * 2 + [['Gary', 'Helen']])
        self.assertEqual([e['stimulus_per_member'] for e in (first, second, third)], [0.25, 0.25, 0.5])
        previous = {}
        for e in (first, second, third):
            current = {atom: sti for atom, sti, _, _ in e['atoms']}
            increases = {atom for atom, value in current.items() if value > previous.get(atom, 0)}
            self.assertEqual(increases, set(e['members']))
            self.assertAlmostEqual(sum(current.values()) - sum(previous.values()), e['actual_sti_added'])
            previous = current

    def test_rent_reclaims_sti_before_the_next_person_is_stimulated(self):
        configs = {'normal_bank': {'rent_enabled': True},
                   'rent_off': {'sti_target': 99990},
                   'rent_on': {'sti_target': 99990, 'rent_enabled': True}}
        results = {}
        for name, config in configs.items():
            path, run = execute({**config, 'max_steps': 7}, self.tmp.name, PETTA, name)
            self.assertEqual(run['status'], 'completed', run)
            results[name] = (run, [e for e in events(path) if e['kind'] == 'attention'])
        off_run, off = results['rent_off']
        on_run, on = results['rent_on']
        self.assertEqual(off[0], on[0])
        self.assertEqual(on[1]['person'], 'Bob')
        self.assertAlmostEqual(on[1]['funds_sti_before_rent'], off[0]['funds_sti'])
        self.assertAlmostEqual(on[1]['sti_rent_collected'], 4.01, places=6)
        self.assertGreater(on[1]['actual_sti_added'], off[1]['actual_sti_added'])
        self.assertEqual(on_run['rent_charged_batches'], 1)
        self.assertEqual(off_run['sti_rent_collected'], 0)
        self.assertEqual(results['normal_bank'][0]['sti_rent_collected'], 0)

    def test_repeat_and_timing_preserve_reasoning_and_attention(self):
        reference, ref_run = self.runs['ecan_guided']
        for mode in ('detailed', 'timing'):
            path, run = execute({'trace_mode': mode}, self.tmp.name, PETTA, f'repeat_{mode}')
            self.assertEqual(run['status'], 'completed', run)
            self.assertEqual(run['selected_trace_sha256'], ref_run['selected_trace_sha256'])
            self.assertEqual(run['final_state_sha256'], ref_run['final_state_sha256'])
            self.assertEqual(rows(path / 'attention.csv'), [{**r, 'run_id': run['run_id']} for r in rows(reference / 'attention.csv')])
            if mode == 'timing':
                self.assertTrue(all(not r['first_answer_step'] for r in rows(path / 'query_results.csv')))

    def test_zero_budget_and_partial_batch(self):
        for budget in (0, 1, 7):
            path, run = execute({'max_steps': budget}, self.tmp.name, PETTA, f'budget_{budget}')
            self.assertEqual(run['status'], 'completed', run)
            self.assertEqual(run['selected_task_count'], budget)
            self.assertEqual(run['batch_count'], (budget + 4) // 5)

    def test_distractors_small_buffers_and_schedule_changes(self):
        for case, tasks, beliefs, budget, repeat in [('smokes_noise_6', 10, 100, 20, 2), ('smokes_noise_24', 512, 1024, 30, 1), ('smokes_noise_96', 512, 1024, 10, 1)]:
            config = {'case_id': case, 'max_steps': budget, 'order_seed': 41, 'task_queue_size': tasks,
                      'belief_queue_size': beliefs, 'batches_per_person': repeat,
                      'person_order': ['Helen', 'Gary', 'Frank', 'Edward', 'Bob', 'Anna']}
            path, run = execute(config, self.tmp.name, PETTA, case)
            self.assertEqual(run['status'], 'completed', run)
            starts = [e for e in events(path) if e['kind'] == 'batch_begin']
            self.assertEqual(starts[0]['person'], 'Helen')
            if repeat == 2:
                self.assertEqual(starts[1]['person'], 'Helen')
            ids = json.loads((path / 'statements.json').read_text())
            hobbies = [s for s in ids if s['sentence'][2][0] >= 10000]
            self.assertTrue(hobbies)
            self.assertTrue(all(s['people'] for s in hobbies))

    def test_no_diffusion_falls_back_and_no_overwrite(self):
        path, run = execute({'diffusion_rounds': 0, 'max_steps': 10}, self.tmp.name, PETTA, 'no_diffusion')
        self.assertEqual(run['status'], 'completed', run)
        self.assertFalse(any(r['reason'] == 'attention' for r in rows(path / 'task_trace.csv')))
        before = (path / 'settings.json').read_bytes()
        with self.assertRaises(FileExistsError):
            execute({}, self.tmp.name, PETTA, 'no_diffusion')
        self.assertEqual(before, (path / 'settings.json').read_bytes())

    def test_incomplete_output_is_rejected(self):
        path, _ = self.runs['ecan_guided']
        text = '\n'.join(line for line in (path / 'stdout.txt').read_text().splitlines() if '"kind":"finish"' not in line)
        with self.assertRaises(ValueError):
            parse_events(text, validate({}))

    def test_removing_evaluation_questions_does_not_change_reasoning(self):
        reference, expected = self.runs['ecan_guided']
        settings = json.loads((reference / 'settings.json').read_text())
        settings['questions'] = []
        path = Path(self.tmp.name) / 'without_questions.json'
        path.write_text(json.dumps(settings))
        command = list(settings['command'])
        command[-2] = str(path)
        result = subprocess.run(command, cwd=PETTA, capture_output=True, text=True, timeout=60)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertNotIn('ERROR:', result.stderr)
        data = parse_events(result.stdout, validate({}))
        self.assertEqual(data[-1]['answers'], [])
        self.assertEqual(data[-1]['final_state_sha256'], expected['final_state_sha256'])
        self.assertEqual(data[-1]['selected_trace_sha256'], expected['selected_trace_sha256'])
        self.assertEqual([e for e in data if e['kind'] == 'attention'],
                         [e for e in events(reference) if e['kind'] == 'attention'])

    def test_timeout_retains_diagnostics_without_fabricated_answers(self):
        path, run = execute({'timeout_seconds': 0.0001, 'case_id': 'smokes_noise_96'},
                            self.tmp.name, PETTA, 'timeout')
        self.assertEqual(run['status'], 'timeout', run)
        self.assertTrue((path / 'stdout.txt').exists())
        self.assertTrue((path / 'stderr.txt').exists())
        self.assertTrue((path / 'settings.json').exists())
        self.assertFalse((path / 'query_results.csv').exists())


if __name__ == '__main__':
    unittest.main()
