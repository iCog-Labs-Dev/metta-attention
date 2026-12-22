import argparse
import csv
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import platform
import re
import signal
import subprocess
import sys
import time
from uuid import uuid4

from community.schedule import group_schedule
from prepare_case import BASELINE, ROOT, prepare_case
from run_baseline import ANSI, OBSERVER_ANCHOR, digest, render, sexpr
from forward_state import fingerprint


REPO = ROOT.parents[2]
STARTING_STI = 100_000
STI_TOLERANCE = 1e-6
SELECTOR = "(BestCandidate PriorityRank () $Tasks)"
OBSERVER = "(let $temp (forwardObserve (Sentence $x $Ev1) $Tasks $Beliefs $derivations)"
DEFAULT = {
    "case_id": "smokes_seed", "order_seed": 17, "condition": "ecan_guided",
    "max_steps": 100, "task_queue_size": 512, "belief_queue_size": 1024,
    "batch_size": 5, "batches_per_person": 1,
    "stimulation_unit": "person", "group_shuffle_seed": None,
    "person_order": ["Anna", "Bob", "Edward", "Frank", "Gary", "Helen"],
    "stimulus": 1.0, "focus_size": 10, "diffusion_rounds": 1,
    "rent_enabled": False, "sti_target": None,
    "exploration_every": 5, "trace_mode": "detailed", "timeout_seconds": 120,
}


def output_root_for(settings):
    folders = {"person": "person", "friendship_group": "community"}
    unit = settings.get("stimulation_unit", DEFAULT["stimulation_unit"])
    if unit not in folders:
        raise ValueError(f"Unknown stimulation_unit: {unit}")
    return REPO / "experiments/output/pln/forward" / folders[unit]


def validate(config):
    unknown = set(config) - set(DEFAULT)
    if unknown:
        raise ValueError(f"Unknown settings: {sorted(unknown)}")
    result = {**DEFAULT, **config}
    for field, minimum in (("max_steps", 0), ("task_queue_size", 2), ("belief_queue_size", 2),
                           ("batch_size", 1), ("batches_per_person", 1), ("focus_size", 1),
                           ("diffusion_rounds", 0), ("exploration_every", 2)):
        if type(result[field]) is not int or result[field] < minimum:
            raise ValueError(f"{field} must be an integer >= {minimum}")
    for field in ("stimulus", "timeout_seconds"):
        value = result[field]
        if type(value) not in (int, float) or not math.isfinite(value) or value <= 0:
            raise ValueError(f"{field} must be positive and finite")
    if type(result["rent_enabled"]) is not bool:
        raise ValueError("rent_enabled must be boolean")
    target = result["sti_target"]
    if target is not None and (type(target) not in (int, float) or not 0 < target <= STARTING_STI):
        raise ValueError(f"sti_target must be null or a number in (0, {STARTING_STI}]")
    if result["condition"] not in ("pln_only", "ecan_shadow", "ecan_guided"):
        raise ValueError("Unknown condition")
    if result["trace_mode"] not in ("detailed", "timing"):
        raise ValueError("Unknown trace_mode")
    people = json.loads((BASELINE / "cases/distractors.json").read_text())["people"]
    order = result["person_order"]
    if not isinstance(order, list) or len(order) != len(people) or any(type(p) is not str for p in order) or set(order) != set(people):
        raise ValueError("person_order must contain each of the six people once")
    from run_baseline import build_case
    text, _ = build_case(result["case_id"], result["order_seed"])
    unit, seed = result["stimulation_unit"], result["group_shuffle_seed"]
    if unit not in ("person", "friendship_group"):
        raise ValueError("Unknown stimulation_unit")
    if seed is not None and (unit != "friendship_group" or type(seed) is not int):
        raise ValueError("group_shuffle_seed requires an integer and friendship_group stimulation")
    if unit == "person":
        result["schedule"] = [[person] for person in order]
    else:
        statements = sexpr(text[text.index("(= (kb)"):])[2]
        result["schedule"] = group_schedule(statements, people, order, seed)
    result["people"] = people
    return result


def adapt_library(library):
    expected = json.loads((BASELINE / "cases/provenance.json").read_text())["pln_library_sha256_at_import"]
    if digest(library) != expected:
        raise ValueError("PLN library differs from the reviewed baseline version")
    text = library.read_text()
    if text.count(SELECTOR) != 1 or text.count(OBSERVER_ANCHOR) != 1:
        raise ValueError("PLN scheduler anchors are not unique")
    return text.replace(SELECTOR, "(forwardSelectTask $Tasks)").replace(OBSERVER_ANCHOR, OBSERVER)


def metta_config(config):
    fields = {"Condition": "condition", "MaxSteps": "max_steps", "TaskLimit": "task_queue_size",
              "BeliefLimit": "belief_queue_size", "BatchSize": "batch_size", "Stimulus": "stimulus",
              "FocusSize": "focus_size", "DiffusionRounds": "diffusion_rounds", "RentEnabled": "rent_enabled"}
    text = ''.join(f'(= (forward{name}) {config[field]})\n' for name, field in fields.items())
    target = config["sti_target"]
    text += f'(= (forwardStiTarget) {"()" if target is None else target})\n'
    return text + f'(= (forwardDetailed) {"True" if config["trace_mode"] == "detailed" else "False"})\n'


def parse_events(text, config):
    events = [json.loads(line[4:]) for line in ANSI.sub("", text).splitlines() if line.startswith("FWD ")]
    if not events or events[0]["kind"] != "begin" or events[-1]["kind"] != "finish":
        raise ValueError("Incomplete forward run")
    if sum(e["kind"] == "begin" for e in events) != 1 or sum(e["kind"] == "finish" for e in events) != 1:
        raise ValueError("Duplicate run boundaries")
    steps = [e for e in events if e["kind"] == "step"]
    starts = [e for e in events if e["kind"] == "batch_begin"]
    batches = [e for e in events if e["kind"] == "batch_end"]
    final = events[-1]
    allowed = {'begin', 'initial', 'batch_begin', 'attention', 'step', 'batch_end', 'finish'}
    if any(e['kind'] not in allowed for e in events) or sum(e['kind'] == 'initial' for e in events) != 1:
        raise ValueError('Unexpected or missing event')
    if [e["step"] for e in steps] != list(range(1, len(steps) + 1)) or len(steps) > config["max_steps"]:
        raise ValueError("Invalid step sequence")
    if len(starts) != len(batches) or final["selected_steps"] != len(steps):
        raise ValueError("Incomplete batches")
    if final["final_state"][0] and len(steps) != config["max_steps"]:
        raise ValueError("Stopped early with pending work")
    if fingerprint(final['final_state']) != final['final_state_sha256'] or fingerprint([e['sentence'] for e in steps]) != final['selected_trace_sha256']:
        raise ValueError('State or selection fingerprint mismatch')
    completed = 0
    for number, (start, end) in enumerate(zip(starts, batches), 1):
        schedule = config["schedule"]
        members = schedule[((number - 1) // config["batches_per_person"]) % len(schedule)]
        chosen = [e for e in steps if e["batch"] == number]
        if any(e["batch"] != number or e["members"] != members for e in (start, end)):
            raise ValueError("Invalid stimulation schedule")
        if start["step_before"] != completed or end["selected_steps"] != len(chosen) or not chosen:
            raise ValueError("Invalid batch count")
        completed += len(chosen)
        if end["step_after"] != completed or len(chosen) > min(config["batch_size"], config["max_steps"] - start["step_before"]):
            raise ValueError("Invalid batch budget")
        if [e['step'] for e in chosen] != list(range(start['step_before'] + 1, completed + 1)):
            raise ValueError('Steps assigned to the wrong batch')
    if completed != len(steps):
        raise ValueError('Steps outside recorded batches')
    attention = [e for e in events if e["kind"] == "attention"]
    if len(attention) != (0 if config["condition"] == "pln_only" else len(batches)):
        raise ValueError("Missing attention records")
    previous_funds = STARTING_STI
    for snapshot, start in zip(attention, starts):
        if (snapshot['batch'], snapshot['members'], snapshot['step']) != (start['batch'], start['members'], start['step_before']):
            raise ValueError('Attention assigned to the wrong batch')
        if not math.isclose(snapshot["stimulus_per_member"] * len(start["members"]), config["stimulus"]):
            raise ValueError("Group stimulus does not match batch budget")
        for _, sti, lti, _ in snapshot["atoms"]:
            if not all(math.isfinite(v) and v >= -1e-8 for v in (sti, lti)):
                raise ValueError("Invalid attention values")
        before_rent = snapshot["funds_sti_before_rent"]
        collected = snapshot["sti_rent_collected"]
        stimulus = snapshot["actual_sti_added"]
        funds = snapshot["funds_sti"]
        if not all(math.isfinite(v) and v >= -STI_TOLERANCE for v in (before_rent, collected, stimulus, funds)):
            raise ValueError("Invalid STI bank transfer")
        if collected > STI_TOLERANCE and (
            not config["rent_enabled"] or
            (config["sti_target"] is not None and before_rent >= config["sti_target"])
        ):
            raise ValueError("Unexpected STI rent collection")
        if not (math.isclose(before_rent, previous_funds, abs_tol=STI_TOLERANCE, rel_tol=0.0)
                and math.isclose(before_rent + collected - stimulus, funds, abs_tol=STI_TOLERANCE, rel_tol=0.0)):
            raise ValueError("STI bank transfers do not reconcile")
        if not math.isclose(funds + sum(v[1] for v in snapshot["atoms"]), STARTING_STI,
                            abs_tol=STI_TOLERANCE, rel_tol=0.0):
            raise ValueError("Attention funds are not conserved")
        previous_funds = funds
    return events


def write_table(path, rows, fields):
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for row in rows:
            writer.writerow({k: json.dumps(row[k]) if isinstance(row.get(k), (dict, list)) else row.get(k) for k in fields})


def save_tables(output, events, run):
    steps = [e for e in events if e["kind"] == "step"]
    batches = [e for e in events if e["kind"] == "batch_end"]
    final = events[-1]
    query_rows = []
    for answer in final["answers"]:
        row = {"run_id": run["run_id"], **answer, "answer_found": bool(answer["answer"])}
        if answer["answer"]:
            row.update(answer_strength=answer["answer"][0][1], answer_confidence=answer["answer"][0][2], answer_evidence_ids=answer["answer"][1])
        query_rows.append(row)
    step_rows = []
    for entry in steps:
        row = {"run_id": run["run_id"], **entry}
        term, tv = entry["sentence"][1]
        row.update(selected_term=render(term), selected_strength=tv[1], selected_confidence=tv[2], selected_evidence_ids=entry["sentence"][2])
        step_rows.append(row)
    attention_rows = []
    for event in events:
        if event["kind"] == "attention":
            for atom, sti, lti, focused in event["atoms"]:
                attention_rows.append({"run_id": run["run_id"], **event, "atom": atom, "sti": sti, "lti": lti, "in_focus": focused})
    write_table(output / "query_results.csv", query_rows, ["run_id", "query_id", "answer_found", "answer_strength", "answer_confidence", "answer_evidence_ids", "first_answer_step", "verified_answer_status", "relevant_facts_available", "relevant_facts_selected", "relevant_facts_in_answer"])
    write_table(output / "task_trace.csv", step_rows, ["run_id", "step", "batch", "person", "statement_id", "selected_term", "selected_strength", "selected_confidence", "selected_evidence_ids", "reason", "sti", "in_focus", "task_count_before", "belief_count_before", "rule_attempt_count", "derived_sentence_count", "new_unique_derived_sentence_count"])
    write_table(output / "batches.csv", [{"run_id": run["run_id"], **e} for e in batches], ["run_id", "batch", "person", "members", "step_before", "step_after", "requested_steps", "selected_steps", "ecan_elapsed_ms", "pln_elapsed_ms"])
    write_table(output / "attention.csv", attention_rows, ["run_id", "batch", "person", "members", "step", "stimulus", "stimulus_per_member", "actual_sti_added", "funds_sti_before_rent", "sti_rent_collected", "funds_sti", "registered_statements", "atom", "sti", "lti", "in_focus"])
    (output / "statements.json").write_text(json.dumps(final["statements"], indent=2) + "\n")
    (output / "final_state.json").write_text(json.dumps(final["final_state"], indent=2) + "\n")


def execute(config, output_root, petta=None, run_id=None):
    config = validate(config)
    petta = Path(petta or REPO.parent / "PeTTa").resolve()
    adapted = adapt_library(petta / "lib/lib_pln.metta")
    run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid4().hex[:8]
    if not re.fullmatch(r"[A-Za-z0-9_-]+", run_id):
        raise ValueError("Invalid run ID")
    output = Path(output_root).resolve() / run_id
    knowledge = prepare_case(config["case_id"], output, config["order_seed"])
    (output / "adapted_pln.metta").write_text(adapted)
    (output / "config.metta").write_text(metta_config(config))
    questions = json.loads((BASELINE / "cases/questions.json").read_text())
    for question in questions:
        question["parsed_term"] = sexpr(question["term"])
    command = ["bash", str(petta / "run.sh"), str(ROOT / "experiment.metta"), str(REPO),
               str(output / "adapted_pln.metta"), str(output / "case.metta"), str(output / "config.metta"),
               str(BASELINE / "state_snapshot.prolog"), str(output / "settings.json"), "-s"]
    sources = list(ROOT.glob('*.py')) + list(ROOT.glob('*.metta')) + [BASELINE / 'state_snapshot.prolog', BASELINE / 'cases/questions.json', petta / 'lib/lib_pln.metta']
    if config["stimulation_unit"] == "friendship_group":
        sources.append(ROOT / "community/schedule.py")
    sources += list((REPO / 'attention').rglob('*.metta')) + list((REPO / 'attention-bank').rglob('*.metta'))
    sources += [REPO / 'attention/ImportanceDiffusionAgent/getelement.py', petta / 'lib/lib_he.metta', petta / 'lib/lib_spaces.metta', petta / 'run.sh']
    sources += list((petta / 'src').rglob('*.pl'))
    sources += [BASELINE / 'run_baseline.py', BASELINE / 'cases/distractors.json', BASELINE / 'cases/smokes_seed.metta']
    prolog_version = subprocess.run(['swipl', '--version'], capture_output=True, text=True, check=True).stdout.strip()
    settings = {"config": config, "questions": questions, "knowledge": knowledge, "command": command,
                "created_utc": datetime.now(timezone.utc).isoformat(), "python": sys.version, "platform": platform.platform(),
                "prolog": prolog_version,
                "source_sha256": {str(p): digest(p) for p in sources}, "adapted_pln_sha256": digest(output / 'adapted_pln.metta')}
    (output / "settings.json").write_text(json.dumps(settings, indent=2) + "\n")
    run = {"run_id": run_id, "condition": config["condition"], "case_id": config["case_id"],
           "rent_enabled": config["rent_enabled"], "sti_target": config["sti_target"],
           "stimulation_unit": config["stimulation_unit"], "group_shuffle_seed": config["group_shuffle_seed"],
           "trace_mode": config["trace_mode"], "max_steps": config["max_steps"], "status": "error"}
    started = time.perf_counter()
    try:
        with (output / "stdout.txt").open('w') as stdout, (output / "stderr.txt").open('w') as stderr:
            process = subprocess.Popen(command, cwd=petta, stdout=stdout, stderr=stderr, start_new_session=True)
            try:
                code = process.wait(timeout=config["timeout_seconds"])
            except subprocess.TimeoutExpired:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                run["status"] = "timeout"
                raise ValueError("PeTTa exceeded timeout_seconds")
            except BaseException:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                raise
        if code != 0 or 'ERROR:' in (output / "stderr.txt").read_text():
            raise ValueError("PeTTa failed; see stderr.txt")
        events = parse_events((output / "stdout.txt").read_text(), config)
        run['total_elapsed_ms'] = (time.perf_counter() - started) * 1000
        final = events[-1]
        batches = [e for e in events if e['kind'] == 'batch_end']
        steps = [e for e in events if e['kind'] == 'step']
        rent = [e['sti_rent_collected'] for e in events if e['kind'] == 'attention']
        run.update(status="completed", selected_task_count=len(steps), batch_count=len(batches),
                   sti_rent_collected=sum(rent), rent_charged_batches=sum(v > STI_TOLERANCE for v in rent),
                   pln_elapsed_ms=sum(e['pln_elapsed_ms'] for e in batches),
                   ecan_elapsed_ms=sum(e['ecan_elapsed_ms'] for e in batches),
                   stop_reason=final['stop_reason'], final_state_sha256=final['final_state_sha256'],
                   selected_trace_sha256=final['selected_trace_sha256'],
                   final_task_count=len(final['final_state'][0]), final_belief_count=len(final['final_state'][1]))
        if config['trace_mode'] == 'detailed':
            run['rule_attempt_count'] = sum(e['rule_attempt_count'] for e in steps)
        save_tables(output, events, run)
    except (ValueError, OSError, TypeError, KeyError, IndexError) as error:
        if run['status'] != 'timeout':
            run['status'] = 'error'
        run['error'] = str(error)
        run['total_elapsed_ms'] = (time.perf_counter() - started) * 1000
    write_table(output / 'runs.csv', [run], ['run_id', 'condition', 'case_id', 'stimulation_unit', 'group_shuffle_seed', 'rent_enabled', 'sti_target', 'trace_mode', 'status', 'error', 'max_steps', 'selected_task_count', 'batch_count', 'final_task_count', 'final_belief_count', 'rule_attempt_count', 'sti_rent_collected', 'rent_charged_batches', 'pln_elapsed_ms', 'ecan_elapsed_ms', 'total_elapsed_ms', 'stop_reason', 'final_state_sha256', 'selected_trace_sha256'])
    return output, run


def main():
    parser = argparse.ArgumentParser(description="Run a continuing PLN forward attention experiment")
    parser.add_argument('--config', type=Path, default=ROOT / 'person/configs/smoke.json')
    parser.add_argument('--petta', type=Path, default=REPO.parent / 'PeTTa')
    parser.add_argument('--output-root', type=Path)
    parser.add_argument('--run-id')
    args = parser.parse_args()
    try:
        config = json.loads(args.config.read_text())
        output, run = execute(config, args.output_root or output_root_for(config), args.petta, args.run_id)
    except (ValueError, OSError) as error:
        parser.exit(2, f'{error}\n')
    print(f'{run["status"]}: {output}')
    if run.get('error'):
        print(run['error'], file=sys.stderr)
    return 0 if run['status'] == 'completed' else 1


if __name__ == '__main__':
    sys.exit(main())
