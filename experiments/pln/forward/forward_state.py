import hashlib
import json
from pathlib import Path


def key(value):
    return json.dumps(value, separators=(",", ":"), ensure_ascii=True)


def fingerprint(value):
    return hashlib.sha256(key(value).encode()).hexdigest()


def contains(term, person):
    if isinstance(term, (list, tuple)):
        return any(contains(child, person) for child in term)
    return term == person


def normalize(value):
    names = {}

    def visit(item):
        if isinstance(item, (list, tuple)):
            return [visit(child) for child in item]
        if isinstance(item, str) and item.startswith("$v"):
            return names.setdefault(item, f"$v{len(names)}")
        return item

    return visit(value)


def answer(beliefs, term):
    candidates = [entry for entry in beliefs if entry[1][0] == term and entry[1][1][2] > 0]
    if not candidates:
        return []
    best = max(candidates, key=lambda entry: entry[1][1][2])
    return [best[1][1], best[2]]


def emit(kind, **values):
    print("FWD " + json.dumps({"kind": kind, **values}, separators=(",", ":")), flush=True)


def configure(path):
    global config, questions, registry, records, batch, first, selected, current, seen
    settings = json.loads(Path(path).read_text())
    config, questions = settings["config"], settings["questions"]
    registry, records, first, seen = {}, [], {}, set()
    batch, selected, current = 0, None, None
    emit("begin", config=config)
    return 0


def identity(entry):
    entry = normalize(entry)
    canonical = key(entry)
    if canonical not in registry:
        registry[canonical] = {"id": f"pln_stmt_{len(registry) + 1}", "sentence": entry,
                               "people": [p for p in config["people"] if contains(entry[1][0], p)]}
    return registry[canonical]["id"]


def graph(state):
    for entry in state[0] + state[1]:
        identity(entry)
    neighbors = {p: [] for p in config["people"]}
    for value in registry.values():
        neighbors[value["id"]] = list(value["people"])
        for person in value["people"]:
            neighbors[person].append(value["id"])
    return [[atom, adjacent] for atom, adjacent in neighbors.items()]


def initial(state):
    seen.update(key(normalize(entry)) for entry in state[1])
    after(state)
    emit("initial", state=state)
    return 0


def begin_batch():
    global batch, current
    batch += 1
    schedule = config["schedule"]
    members = schedule[((batch - 1) // config["batches_per_person"]) % len(schedule)]
    current = {"batch": batch, "members": members, "person": members[0] if len(members) == 1 else None,
               "step_before": len(records)}
    emit("batch_begin", **current)
    return members


def explore():
    return int((len(records) + 1) % config["exploration_every"] == 0)


def selection(entry, reason, sti, focused):
    global selected
    selected = {"sentence": entry, "statement_id": identity(entry), "reason": str(reason),
                "sti": float(sti), "in_focus": focused is True or str(focused).lower() == "true"}
    return 0


def observe(snapshot):
    if selected is None:
        raise ValueError("A step has no selected statement")
    row = {"step": len(records) + 1, "batch": batch, "person": current["person"], **selected}
    if snapshot:
        tasks, beliefs, derived = snapshot
        evidence = set(selected["sentence"][2])
        pairs = sum(not evidence.intersection(entry[2]) for entry in beliefs)
        unique = {key(normalize(entry)) for entry in derived}
        row.update(task_count_before=len(tasks), belief_count_before=len(beliefs),
                   rule_attempt_count=2 * pairs + 1, derived_sentence_count=len(derived),
                   new_unique_derived_sentence_count=len(unique - seen))
        seen.update(unique)
    records.append(row)
    emit("step", **row)
    return 0


def after(state):
    for question in questions:
        if question["id"] not in first and answer(state[1], question["parsed_term"]):
            first[question["id"]] = len(records)
    return 0


def attention(pairs, before_rent, before_stimulus, after_stimulus, final_funds, share):
    pairs = [[atom, sti, lti, focused is True or str(focused).lower() == "true"] for atom, sti, lti, focused in pairs]
    emit("attention", batch=batch, person=current["person"], members=current["members"],
         stimulus_per_member=float(share), step=len(records),
         funds_sti_before_rent=float(before_rent), sti_rent_collected=float(before_stimulus - before_rent),
         stimulus=config["stimulus"], actual_sti_added=float(before_stimulus - after_stimulus),
         funds_sti=float(final_funds), atoms=pairs, registered_statements=len(registry))
    return 0


def end_batch(budget, ecan_ms, pln_ms):
    emit("batch_end", **current, requested_steps=budget,
         selected_steps=len(records) - current["step_before"], step_after=len(records),
         ecan_elapsed_ms=ecan_ms, pln_elapsed_ms=pln_ms)
    return 0


def finish(state):
    results = []
    for question in questions:
        result = {"query_id": question["id"], "answer": answer(state[1], question["parsed_term"]),
                  "first_answer_step": first.get(question["id"]) if config["trace_mode"] == "detailed" else None,
                  "verified_answer_status": "unknown"}
        relevant = question.get("relevant_evidence_ids")
        if relevant is not None:
            chosen = {e for row in records for e in row["sentence"][2]}
            result.update(relevant_facts_available=len(set(relevant)),
                          relevant_facts_selected=len(set(relevant) & chosen),
                          relevant_facts_in_answer=len(set(relevant) & set(result["answer"][1] if result["answer"] else [])))
        results.append(result)
    emit("finish", selected_steps=len(records), final_state=state,
         final_state_sha256=fingerprint(state),
         selected_trace_sha256=fingerprint([row["sentence"] for row in records]),
         stop_reason="task_queue_empty" if not state[0] else "step_limit",
         answers=results, statements=list(registry.values()))
    return 0
