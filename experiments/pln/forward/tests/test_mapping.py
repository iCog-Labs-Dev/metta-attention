import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import prepare_case
from run_baseline import ANSI, sexpr


REPO = prepare_case.ROOT.parents[2]
PETTA = Path(os.environ.get('PETTA_PATH', REPO.parent / 'PeTTa'))


@unittest.skipUnless((PETTA / 'run.sh').exists(), 'Set PETTA_PATH to a PeTTa checkout')
class MappingTests(unittest.TestCase):
    def test_direct_adjacency_transfers_attention_to_statement_in_one_round(self):
        with tempfile.TemporaryDirectory() as directory:
            for intermediate in (False, True):
                script = '!(import! &self (library lib_import))\n'
                script += f'!(assertaPredicate (Predicate (library_path {json.dumps(str(REPO))})))\n'
                script += f'!(import! &self {json.dumps(str(ROOT / "ecan"))})\n'
                script += '!(updateAttentionParam MAX_AF_SIZE 5)\n!(updateAttentionParam HEBBIAN_MAX_ALLOCATION_PERCENTAGE 0.0)\n'
                if intermediate:
                    edges = ['(Anna ((Mentions Statement9 Anna)))', '(Statement9 ((Mentions Statement9 Anna)))',
                             '((Mentions Statement9 Anna) (Anna Statement9))']
                else:
                    edges = ['(Anna (Statement9))', '(Statement9 (Anna))']
                script += ''.join(f'!(add-atom &forwardIncident {edge})\n' for edge in edges)
                script += '!(stimulate Anna 1)\n!(Forward.Diffuse 1)\n'
                script += '!(trace! (MAPPING (getSti Anna) (getSti Statement9)) 0)\n'
                path = Path(directory) / f'{intermediate}.metta'
                path.write_text(script)
                result = subprocess.run(['bash', str(PETTA / 'run.sh'), str(path)], cwd=PETTA,
                                        capture_output=True, text=True, timeout=30)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertNotIn('ERROR:', result.stderr)
                values = [sexpr(line) for line in ANSI.sub('', result.stdout).splitlines() if line.startswith('(MAPPING ')]
                self.assertEqual(values, [['MAPPING', 12.0, 0.0 if intermediate else 8.0]])


if __name__ == '__main__':
    unittest.main()
