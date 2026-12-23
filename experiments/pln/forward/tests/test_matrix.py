import contextlib
import io
import importlib.util
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
SPEC = importlib.util.spec_from_file_location('forward_matrix', ROOT / 'run_matrix.py')
MATRIX = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MATRIX)
import run_forward
Collector, TABLES, cells, run_matrix = MATRIX.Collector, MATRIX.TABLES, MATRIX.cells, MATRIX.run_matrix


PETTA = Path(os.environ.get('PETTA_PATH', ROOT.parents[3] / 'PeTTa'))


class MatrixTests(unittest.TestCase):
    def test_single_and_matrix_commands_route_by_profile(self):
        for profile in ('person', 'community'):
            directory = ROOT / profile / 'configs'
            destination = run_forward.REPO / 'experiments/output/pln/forward' / profile
            args = ['run_forward.py', '--config', str(directory / 'smoke.json')]
            with patch.object(sys, 'argv', args), contextlib.redirect_stdout(io.StringIO()), \
                    patch.object(run_forward, 'execute', return_value=(destination, {'status': 'completed'})) as launch:
                self.assertEqual(run_forward.main(), 0)
                self.assertEqual(launch.call_args.args[1], destination)
            args = ['run_matrix.py', '--config', str(directory / 'matrix.json')]
            with patch.object(sys, 'argv', args), contextlib.redirect_stdout(io.StringIO()), \
                    patch.object(MATRIX, 'run_matrix') as launch:
                MATRIX.main()
                self.assertEqual(launch.call_args.args[1].parent, destination)

    def test_community_matrix_pairs_both_start_orders_with_matched_random_groups(self):
        spec = json.loads((ROOT / 'community/configs/matrix.json').read_text())
        configs = cells(spec)
        self.assertEqual(len(configs), 40)
        for case in spec['case_ids']:
            for order in spec['person_orders']:
                paired = [c for c in configs if c['case_id'] == case and c['person_order'] == order]
                self.assertEqual([(c['condition'], c['group_shuffle_seed']) for c in paired],
                                 [('pln_only', None), ('ecan_guided', None), ('ecan_guided', 17), ('ecan_guided', 41)])

    def test_matrix_rejects_empty_duplicate_and_overridden_axes(self):
        spec = json.loads((ROOT / 'person/configs/matrix.json').read_text())
        self.assertEqual(len(cells(spec)), 90)
        for change in ({'max_steps': []}, {'conditions': ['pln_only', 'pln_only']},
                       {'settings': {'condition': 'ecan_guided'}}, {'warmup': 1},
                       {'rent_modes': [True, True]}, {'rent_modes': [0]}, {'rent_modes': []},
                       {'rent_modes': [False], 'settings': {'rent_enabled': True}}):
            with self.subTest(change=change), self.assertRaises(ValueError):
                cells({**spec, **change})

    def test_rent_matrix_pairs_runs_with_the_same_settings(self):
        configs = cells(json.loads((ROOT / 'person/configs/rent_matrix.json').read_text()))
        self.assertEqual(len(configs), 8)
        for off, on in zip(configs[::2], configs[1::2]):
            self.assertFalse(off['rent_enabled'])
            self.assertEqual(off['sti_target'], 99990)
            self.assertEqual({**off, 'rent_enabled': True}, on)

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
        spec = json.loads((ROOT / 'person/configs/matrix.json').read_text())
        spec.update(case_ids=['smokes_noise_6'], max_steps=[7], person_orders=spec['person_orders'][:1],
                    warmup=False, timed_repetitions=1,
                    settings={**spec['settings'], 'rent_enabled': True, 'sti_target': 99990})
        with tempfile.TemporaryDirectory() as directory, contextlib.redirect_stdout(io.StringIO()):
            output = Path(directory) / 'matrix'
            summary = run_matrix(spec, output, PETTA)
            self.assertTrue(all(summary['checks'].values()))
            self.assertEqual(summary['verification']['trials']['rows'], 6)
            self.assertEqual(summary['verification']['query_results']['rows'], 30)
            self.assertEqual(summary['verification']['task_trace']['rows'], 21)
            charges = {cell['config']['condition']: cell['observed']['rent_charged_batches'] for cell in summary['cells']}
            self.assertEqual(charges, {'pln_only': 0, 'ecan_shadow': 1, 'ecan_guided': 1})
            self.assertEqual(len(list(output.iterdir())), 8)
            manifest = json.loads((output / 'matrix.json').read_text())
            self.assertFalse(Path(manifest['temporary_workspace']).exists())
            self.assertEqual(manifest['status'], 'completed')
            with self.assertRaises(FileExistsError):
                run_matrix(spec, output, PETTA)


if __name__ == '__main__':
    unittest.main()
