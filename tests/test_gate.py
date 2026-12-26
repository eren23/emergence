"""Check the gate against a real Git index and the files on disk."""
import subprocess
import sys
import unittest
from contextlib import chdir
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'tools'), *sys.path]):
    import gate


class Coverage(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(TemporaryDirectory())))
        self.enterContext(patch.object(gate, 'GROUPS', ['lab']))
        subprocess.run(['git', 'init', '-q'], check=True)
        Path('lab').mkdir()
        Path('lab/λ.py').write_text('x = 1\n')
        subprocess.run(['git', 'add', 'lab'], check=True)

    def errors(self):
        groups = gate.meter.measure(gate.GROUPS)[0]
        return '\n'.join(gate.unseen(groups, groups))

    def test_non_ascii(self):
        self.assertEqual(self.errors(), '')

    def test_equal_counts_hide_a_swap(self):
        Path('lab/hidden_pb2.py').touch()
        Path('.gitignore').write_text('ignored.py\n')
        Path('lab/ignored.py').touch()
        errors = self.errors()
        self.assertIn('lab/hidden_pb2.py', errors)
        self.assertIn('lab/ignored.py', errors)

    def test_skip_and_unlisted_tool(self):
        Path('lab/build').mkdir()
        Path('lab/build/part.py').touch()
        Path('tools').mkdir()
        Path('tools/extra.py').touch()
        errors = self.errors()
        self.assertIn('lab/build/part.py', errors)
        self.assertIn('tools/extra.py', errors)
