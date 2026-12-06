import contextlib
import io
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SPEC = importlib.util.spec_from_file_location('forward_matrix', ROOT / 'run_matrix.py')
MATRIX = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MATRIX)
Collector, TABLES, cells, run_matrix = MATRIX.Collector, MATRIX.TABLES, MATRIX.cells, MATRIX.run_matrix


PETTA = Path(os.environ.get('PETTA_PATH', ROOT.parents[3] / 'PeTTa'))


class MatrixTests(unittest.TestCase):
    def test_matrix_rejects_empty_duplicate_and_overridden_axes(self):
        spec = json.loads((ROOT / 'configs/matrix.json').read_text())
        self.assertEqual(len(cells(spec)), 90)
        for change in ({'max_steps': []}, {'conditions': ['pln_only', 'pln_only']},
                       {'settings': {'condition': 'ecan_guided'}}, {'warmup': 1}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                cells({**spec, **change})

    def test_compaction_detects_lost_or_changed_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source, output = root / 'source', root / 'output'
            source.mkdir()
            output.mkdir()
            for table in TABLES:
                (source / f'{table}.csv').write_text('run_id,value\nx,1\n')
            collector = Collector(output)
            collector.append(source, {'run_id': 'x'}, True)
            self.assertEqual(collector.verify()['runs']['rows'], 1)
            (output / 'runs.csv').write_text('run_id,value\nx,2\n')
            with self.assertRaises(ValueError):
                collector.verify()

    @unittest.skipUnless((PETTA / 'run.sh').exists(), 'Set PETTA_PATH to a PeTTa checkout')
    def test_small_matrix_pairs_controls_and_verifies_compact_output(self):
        spec = json.loads((ROOT / 'configs/matrix.json').read_text())
        spec.update(case_ids=['smokes_noise_6'], max_steps=[7], person_orders=spec['person_orders'][:1],
                    warmup=False, timed_repetitions=1)
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            output = Path(directory) / 'matrix'
            summary = run_matrix(spec, output, PETTA)
            self.assertTrue(all(summary['checks'].values()))
            self.assertEqual(summary['verification']['trials']['rows'], 6)
            self.assertEqual(summary['verification']['query_results']['rows'], 30)
            self.assertEqual(summary['verification']['task_trace']['rows'], 21)
            self.assertEqual(len(list(output.iterdir())), 8)
            manifest = json.loads((output / 'matrix.json').read_text())
            self.assertFalse(Path(manifest['temporary_workspace']).exists())
            self.assertEqual(manifest['status'], 'completed')
            with self.assertRaises(FileExistsError):
                run_matrix(spec, output, PETTA)


if __name__ == '__main__':
    unittest.main()
