import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT.parent / "baseline"
sys.path.insert(0, str(BASELINE))
from run_baseline import ANSI, build_case, normalize, sexpr


PETTA = Path(os.environ.get("PETTA_PATH", ROOT.parents[3] / "PeTTa")).resolve()


@unittest.skipUnless((PETTA / "run.sh").is_file(), "Set PETTA_PATH to a PeTTa checkout")
class BatchTests(unittest.TestCase):
    def run_reasoning(self, case_id, budgets, limits, batched, seed=None):
        with tempfile.TemporaryDirectory(prefix="pln batches ") as directory:
            work = Path(directory)
            case = work / "case.metta"
            case.write_text(build_case(case_id, seed)[0])
            imports = [PETTA / "lib/lib_pln.metta", BASELINE / "baseline.metta", ROOT / "batches.metta", case]
            script = f'!(callPredicate (Predicate (use_module {json.dumps(str(BASELINE / "state_snapshot.prolog"))})))\n'
            script += '!(import_prolog_function Baseline.Canonical)\n'
            script += ''.join(f'!(import! &self {json.dumps(str(path.with_suffix("")))})\n' for path in imports)
            if batched:
                budget_tuple = '(' + ' '.join(map(str, budgets)) + ')'
                expression = f'(Forward.Batches (Forward.Start (kb)) {budget_tuple} {limits[0]} {limits[1]})'
            else:
                expression = f'(let $kb (kb) (PLN.Derive $kb $kb {sum(budgets)} {limits[0]} {limits[1]}))'
            questions = json.loads((BASELINE / "cases/questions.json").read_text())
            answers = ' '.join(f'({q["id"]} (Baseline.Answer $beliefs {q["term"]}))' for q in questions)
            script += f'!(let ($tasks $beliefs) {expression} (trace! (RESULT (Baseline.Canonical ($tasks $beliefs)) ({answers})) 0))\n'
            driver = work / "check.metta"
            driver.write_text(script)
            result = subprocess.run(["bash", str(PETTA / "run.sh"), str(driver)], cwd=PETTA, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertNotIn("ERROR:", result.stderr)
            lines = ANSI.sub("", result.stdout).splitlines()
            states = [sexpr(line)[1:] for line in lines if line.startswith("(RESULT ")]
            self.assertEqual(len(states), 1, result.stdout)
            selected = [normalize(sexpr(line)[2]) for line in lines if line.startswith("(SELECTED ")]
            return selected, normalize(states[0])

    def test_batches_preserve_trace_buffers_and_answers(self):
        variants = [
            ("smokes_seed", [], (10, 100), None),
            ("smokes_seed", [0, 0], (10, 100), None),
            ("smokes_seed", [1, 4, 5], (10, 100), None),
            ("smokes_seed", [10, 0, 10, 80], (10, 100), None),
            ("smokes_seed", [20, 20, 20], (512, 1024), None),
            ("smokes_noise_24", [3, 7, 10], (10, 100), 17),
            ("smokes_noise_96", [5, 5, 10], (512, 1024), 41),
        ]
        for case_id, budgets, limits, seed in variants:
            with self.subTest(case=case_id, budgets=budgets, limits=limits):
                expected = self.run_reasoning(case_id, budgets, limits, False, seed)
                actual = self.run_reasoning(case_id, budgets, limits, True, seed)
                self.assertEqual(actual, expected)
                if budgets and sum(budgets):
                    self.assertGreater(len(actual[0]), 0)
                    self.assertLessEqual(len(actual[0]), sum(budgets))


if __name__ == "__main__":
    unittest.main()
