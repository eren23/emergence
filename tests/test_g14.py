"""Tests of studies/g14: programs on the same inputs in the container, the group that a team accepts, and the three questions on made-up tasks."""
import importlib
import random
import shutil
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'studies/g14')]
behave, team = (importlib.import_module(name) for name in ('behave', 'team'))
DOCKER = shutil.which('docker') and not subprocess.run(['docker', 'image', 'inspect', behave.bench.IMAGE], capture_output=True, check=False).returncode
CUT = 'def cut(text, n=1):\n    if n < 1:\n        raise ValueError(n)\n    return [text[at:at + n] for at in range(0, len(text), n)]\n'
TESTS = 'import pytest\nfrom src.solution import cut\n\ndef test_cut():\n    assert cut("abcd", 2) == ["ab", "cd"]\n\ndef test_low():\n    with pytest.raises(ValueError):\n        cut("a", n=0)\n'


class Behave(unittest.TestCase):
    @unittest.skipUnless(DOCKER, 'needs Docker and the image of studies/g12')
    def test_marks(self):
        """The same work gives the same marks. A mistake at one limit, a loop with no end and a file that does not load do not."""
        programs = [CUT, CUT.replace('n < 1', 'n <= 0').replace('ValueError', 'UnicodeError'), CUT.replace('at + n]', 'at + n].strip()'), 'def cut(text, n=1):\n    while True: pass\n', 'cut =']
        row, again = behave.run([{'first': CUT, 'tests': [TESTS], 'programs': programs, 'seed': 'one', 'fill': 300}] * 2, part=1)
        self.assertEqual(row, again)
        first, same, other, late, broken = row['marks']
        self.assertEqual((len(row['inputs']), len(first), same, set(late), broken), (300, 300, first, {'late'}, []))
        self.assertEqual(row['inputs'][:2], ["cut('abcd',2]", "cut('a']{'n':0}"])
        self.assertTrue(first[0] == other[0] and first != other and 'error ValueError' in first)

    @unittest.skipUnless(DOCKER, 'needs Docker and the image of studies/g12')
    def test_files(self):
        """More test files give more inputs. A wrong expected result, a file that does not load, an empty file and a loop with no end do not matter."""
        wrong = 'from src.solution import cut\n\ndef test_wrong():\n    assert cut("xyz", 3) == 7\n\ndef test_again():\n    cut("abcd", 2)\n'
        files = [TESTS, 'import nothing\n', '', 'from src.solution import cut\n\ndef test_loop():\n    while True: pass\n', wrong]
        row, = behave.run([{'first': CUT, 'tests': files, 'programs': [CUT], 'seed': 'one', 'fill': 0}])
        self.assertEqual((row['inputs'], len(row['marks'][0])), (["cut('abcd',2]", "cut('a']{'n':0}", "cut('xyz',3]"], 3))


def task(runs, marks, strong=1.0):
    return team.Task({'runs': {**{name: [[sha, True, right] for sha, right in rows] for name, rows in runs.items()}, team.STRONG: [['s', True, strong]]}, 'marks': marks})


class Team(unittest.TestCase):
    def test_winner(self):
        """The largest group wins, and the first program of it counts. A program that fails a visible test has no vote."""
        one = task({}, {'a': ['1', '2'], 'b': ['1', '2'], 'c': ['1', '3'], 'd': []})
        good = {name: [name, True, name == 'c'] for name in 'abcd'}
        self.assertEqual(one.winner([good['c'], good['a'], good['b']], 1.0)[0], 'a')
        self.assertEqual(one.winner([good['c'], good['a']], 0.5)[0], 'c')
        self.assertIsNone(one.winner([good['c'], good['a']], 1.0))
        self.assertIsNone(one.winner([good['a'], ['b', False, False]], 1.0))
        self.assertIsNone(one.winner([good['d'], good['a']], 0.5))

    def test_play(self):
        """Two runs of one model are never the same run. The expensive model works if the two differ."""
        one = task({'x': [('a', True), ('b', False)], 'y': [('a', True)]}, {'a': ['1'], 'b': ['2']}, strong=0.5)
        self.assertEqual([one.simple(some) for some in (('x',), ('x', 'y'))], [(0.5, 0.0), (0.5, 0.0)])
        one.runs['y'] = [['a', False, False]]
        self.assertEqual(one.simple(('x', 'y')), (0.5, 1.0))
        one.runs['y'] = [['a', True, True]]
        self.assertEqual([one.play(some, 1.0) for some in (('x',), ('x', 'x'), ('x', 'y'))], [(0.5, 0.0), (0.5, 1.0), (0.75, 0.5)])

    def made(self, shared, count=150, seed=3):
        """Tasks with 5 runs of each model. shared: how often a wrong program has the mistake that all models make, and not the mistake of its model."""
        rng, rows = random.Random(seed), []
        for _ in range(count):
            level, runs, marks = rng.choice((0.1, 0.4, 0.7)), {}, {'right': ['0'], 'all': ['1']} | {name: [name] for name in team.CHEAP}
            for name in team.CHEAP:
                runs[name] = [('right', True) if rng.random() > level else ('all', False) if rng.random() < shared else (name, False) for _ in range(5)]
            rows.append(task(runs, marks, strong=0.95))
        return rows

    def test_questions(self):
        """If each model has its own mistake, another model is the better check. If all models have the same mistake, it is not."""
        for shared, better in ((0.1, True), (1.0, False)):
            found = team.answers(self.made(shared), rounds=300)
            low, high = np.quantile(found['more than its own second program'][1:], (0.025, 0.975))
            self.assertEqual((low > 0, low < 0 < high), (better, not better))

    def test_second(self):
        """The second round uses only the tasks of both files. Inputs that show each mistake are better than inputs that show none."""
        good = dict(enumerate(self.made(0.1)))
        blind = {name: task({}, {}) for name in good}
        for name, one in blind.items():
            one.runs, one.strong, one.marks = good[name].runs, one.strong, dict.fromkeys(good[name].marks, ['0'])
        found = team.second({**blind, 'only here': None}, good, rounds=300)
        self.assertGreater(np.quantile(found['better than the first inputs'][1:], 0.025), 0)
        self.assertTrue(np.allclose(team.second(good, good, rounds=5)['better than the first inputs'], 0))

    def test_chance(self):
        """A team that accepts at random has no points above chance."""
        rng, rows = random.Random(5), []
        for _ in range(400):
            rows.append(task({name: [(rng.choice('ab'), rng.random() < 0.6) for _ in range(5)] for name in team.CHEAP}, {'a': ['1'], 'b': ['2']}, strong=0.9))
        self.assertLess(abs(team.answers(rows, rounds=1)['above chance'][0]), 0.01)


if __name__ == '__main__':
    unittest.main()
