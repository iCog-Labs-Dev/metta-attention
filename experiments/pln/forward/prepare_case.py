import argparse
import hashlib
import json
from pathlib import Path
import sys


ROOT = Path(__file__).resolve().parent
BASELINE = ROOT.parent / "baseline"
sys.path.insert(0, str(BASELINE))
from run_baseline import build_case, digest, sexpr


def contains_atom(term, atom):
    if isinstance(term, list):
        return any(contains_atom(child, atom) for child in term)
    return term == atom


def prepare_case(case_id, destination, order_seed=None):
    text, counts = build_case(case_id, order_seed)
    statements = sexpr(text[text.index("(= (kb)"):])[2]
    people = json.loads((BASELINE / "cases/distractors.json").read_text())["people"]
    person_evidence = {
        person: [entry[2][0] for entry in statements if contains_atom(entry[1][0], person)]
        for person in people
    }
    unassigned = [entry[2][0] for entry in statements if not any(contains_atom(entry[1][0], person) for person in people)]
    metadata = {
        "case_id": case_id,
        **counts,
        "case_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
        "source_sha256": {name: digest(BASELINE / name) for name in (
            "run_baseline.py", "cases/smokes_seed.metta", "cases/distractors.json",
        )},
        "preparer_sha256": digest(Path(__file__)),
        "people": people,
        "person_input_evidence_ids": person_evidence,
        "input_evidence_ids_without_named_person": unassigned,
        "mapping_policy": "Exact person-symbol occurrence in the logical term of each input sentence; no evaluation labels. General rules without named people remain unassigned.",
    }
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=False)
    (destination / "case.metta").write_text(text, encoding="utf-8")
    (destination / "knowledge.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
    return metadata


def main():
    parser = argparse.ArgumentParser(description="Prepare the existing Smokes knowledge and a person-to-input-statement index.")
    parser.add_argument("--case-id", default="smokes_seed")
    parser.add_argument("--order-seed", type=int)
    parser.add_argument("--output", type=Path, required=True, help="New directory; existing directories are refused")
    args = parser.parse_args()
    try:
        prepare_case(args.case_id, args.output, args.order_seed)
    except (ValueError, OSError) as error:
        parser.exit(2, f"{error}\n")
    print(args.output)


if __name__ == "__main__":
    main()
