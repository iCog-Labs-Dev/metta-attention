import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from prepare_case import contains_atom, prepare_case
from run_baseline import build_case


class CaseTests(unittest.TestCase):
    def test_cases_preserve_smokes_and_balance_distractors(self):
        variants = [("smokes_seed", 0, 0), ("smokes_rules_only", 0, 2),
                    ("smokes_noise_6", 6, 2), ("smokes_noise_24", 24, 2),
                    ("smokes_noise_96", 96, 2)]
        original = {"Anna": [3, 4, 5, 9], "Bob": [3], "Edward": [4, 6, 10],
                    "Frank": [5, 6, 8], "Gary": [7, 8], "Helen": [7]}
        with tempfile.TemporaryDirectory() as directory:
            for case_id, facts, rules in variants:
                for seed in (None, 17, 41):
                    with self.subTest(case=case_id, seed=seed):
                        output = Path(directory) / f"{case_id}_{seed}"
                        metadata = prepare_case(case_id, output, seed)
                        self.assertEqual(metadata, json.loads((output / "knowledge.json").read_text()))
                        self.assertEqual(metadata["initial_sentence_count"], 10 + facts + rules)
                        self.assertEqual(metadata["case_sha256"], hashlib.sha256((output / "case.metta").read_bytes()).hexdigest())
                        for index, (person, ids) in enumerate(original.items()):
                            expected = set(ids) | set(range(10000 + index, 10000 + facts, 6))
                            self.assertEqual(set(metadata["person_input_evidence_ids"][person]), expected)
                        self.assertEqual(set(metadata["input_evidence_ids_without_named_person"]), {1, 2} | ({1001, 1002} if rules else set()))
                        text = (output / "case.metta").read_text()
                        self.assertEqual(text, build_case(case_id, seed)[0])

    def test_existing_directory_is_preserved(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "case"
            prepare_case("smokes_seed", output)
            before = {p.name: p.read_bytes() for p in output.iterdir()}
            with self.assertRaises(FileExistsError):
                prepare_case("smokes_noise_96", output)
            self.assertEqual(before, {p.name: p.read_bytes() for p in output.iterdir()})

    def test_invalid_case_does_not_create_output(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "invalid"
            for case_id, seed in (("unknown", None), ("smokes_seed", True)):
                with self.assertRaises(ValueError):
                    prepare_case(case_id, output, seed)
                self.assertFalse(output.exists())

    def test_person_matching_is_exact_and_recursive(self):
        self.assertTrue(contains_atom(["Inheritance", ["Product", "Anna", "Bob"], "friend"], "Anna"))
        self.assertFalse(contains_atom(["Annabelle", "$person"], "Anna"))


if __name__ == "__main__":
    unittest.main()
