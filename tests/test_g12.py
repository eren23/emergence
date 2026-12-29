"""Tests of studies/g12: the runner, the test files of a reply, the calls, and the three questions on made-up test files."""
import contextlib
import importlib
import io
import json
import random
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'studies/g12')]
catch, catch_result, witness = (importlib.import_module(name) for name in ('catch', 'catch_result', 'witness'))
bench = catch.bench
DOCKER = shutil.which('docker') and not subprocess.run(['docker', 'image', 'inspect', bench.IMAGE], capture_output=True, check=False).returncode
HEAD = 'import pytest\nfrom src.solution import double\n\n'
GOOD = 'def test_one():\n    assert double(1) == 2\n\ndef test_zero():\n    assert double(0) == 0\n'


class Bench(unittest.TestCase):
    @unittest.skipUnless(DOCKER, 'needs Docker and the image of studies/g12')
    def test_run(self):
        """Each test has its own result. A program that hangs, does not load or attacks the runner stops only itself."""
        right, wrong = 'def double(x):\n    return 2 * x\n', 'def double(x):\n    return x + 1\n'
        hang, broken = 'def double(x):\n    while x == 0: pass\n    return 2 * x\n', 'def double(x:\n'
        attack = 'import os, signal\ndef double(x):\n    os.write(1, b"{}\\n" * 99)\n    os.kill(os.getppid(), signal.SIGKILL)\n'
        net = 'import socket\ndef double(x):\n    socket.create_connection(("1.1.1.1", 80), 2)\n    return 2 * x\n'
        found = bench.run([(code, HEAD + GOOD) for code in (right, wrong, hang, broken, attack, net, right)])
        yes, no = {'test_one': True, 'test_zero': True}, {'test_one': False, 'test_zero': False}
        self.assertEqual(found, [yes, {'test_one': True, 'test_zero': False}, {'test_one': True, 'test_zero': False}, {}, no, no, yes])

    @unittest.skipUnless(DOCKER, 'needs Docker and the image of studies/g12')
    def test_bank(self):
        """The reference of a task passes all tests, and the stored grade of each program is right, for three tasks."""
        rows = random.Random(1).sample(list(catch.bank().values()), 3)
        for row in rows:
            grades = bench.run([(code, row['hidden']) for code in (row['reference'], *(one['code'] for one in row['programs']))])
            self.assertEqual([all(grade.values()) for grade in grades], [True, *(one['right'] for one in row['programs'])])


class Catch(unittest.TestCase):
    def test_code(self):
        """The code of a reply is the first block that has the function, or the text from its first line of code."""
        code = catch.atlas.code
        self.assertEqual(code('Here:\n```python\nx = 1\n```\n```python\ndef load(text):\n    return 1\n```', 'load'), 'def load(text):\n    return 1\n')
        self.assertEqual(code('Sure, here it is:\nimport json\ndef save(a):\n    return a\n```', 'save'), 'import json\ndef save(a):\n    return a\n')
        self.assertEqual(code('I cannot do this.', 'save'), '')

    def test_bank_rows(self):
        found = [one for row in catch.bank().values() for one in row['programs'] if one['model'] in catch.TESTERS and not one['right']]
        self.assertEqual((len(catch.bank()), len(found)), (136, 676))

    def test_reply(self):
        self.assertEqual(catch.tests(f'Here:\n```python\n{HEAD}{GOOD}```'), HEAD + GOOD)
        cut = f'```python\n{HEAD}{GOOD}\n@pytest.mark.parametrize("x", [1])\ndef test_cut(x):\n    assert double('
        self.assertEqual(catch.tests(cut).strip(), (HEAD + GOOD).strip())
        self.assertEqual(catch.tests(f'```python\n{HEAD}{GOOD}', cut=True).strip(), (HEAD + GOOD[:GOOD.index('def test_zero')]).strip())
        self.assertEqual([catch.tests(text) for text in ('No tests.', '```python\ndef double(x): pass\n```', '')], [''] * 3)

    def test_calls(self):
        """The prompt has the task and the visible tests, and nothing from the hidden tests or the programs."""
        self.assertEqual(len(catch.cells()), 136 * 4)
        self.assertEqual(list(catch.cells(5)), list(catch.cells())[:20])
        row = next(iter(catch.bank().values()))
        text = catch.prompt(row['task'], 'hunt')
        self.assertTrue(row['text'] in text and row['public'].strip() in text)
        only = [line for line in row['hidden'].splitlines() if line.startswith('def test') and line not in row['public']]
        self.assertTrue(only and not any(line in text for line in only))
        body = catch.request(list(catch.ENDPOINTS)[1], (row['task'], 'hunt'))
        self.assertEqual((body['model'], body['extra_body']['reasoning'], body['extra_body']['provider']['order']), ('openai/gpt-oss-120b', {'effort': 'low'}, ['deepinfra/bf16']))

    def grades(self, blind=0.0, hard=0.0, strong=0.0, hunt=0.0):
        """Made-up results: each file has 4 right tests and 1 wrong test. blind is how much less an author catches its own bugs, and how much more its wrong tests agree with them.
        hard: a tester is weaker on all bugs of a task that it got wrong. strong: the testers differ in strength. hunt: a hunt is better than an audit."""
        rng, found = random.Random(3), {name: {} for name in catch.TESTERS}
        for task in catch.bank():
            level = rng.uniform(0.2, 0.7)
            wrong = {one['model'] for one in catch.chosen(task) if not one['right']}
            for place, name in enumerate(found):
                for style in catch.STYLES:
                    for number in range(catch.SAMPLES):
                        rows = {'reference': dict.fromkeys('abcd', True) | {'e': False}}
                        for one in catch.chosen(task):
                            own = blind * (one['model'] == name)
                            miss = one['right'] or rng.random() > level - own - hard * (name in wrong) + strong * (place - 1.5) + hunt * (style == 'hunt')
                            rows[one['sha']] = {'a': miss, **dict.fromkeys('bcd', True), 'e': not one['right'] and rng.random() < 0.3 + own}
                        found[name][f'{task}-{style}-{number}'] = rows
        return found

    def answers(self, **world):
        values = catch_result.cells_of(catch_result.outcomes(self.grades(**world)))
        return [row[4] for row in catch_result.tests(values, list(catch.bank()), rounds=400).values()]

    def test_questions(self):
        """The three answers are yes with a blind spot. They are no without one, also if a task is hard for its author, the testers differ in strength, or a hunt is better."""
        self.assertEqual(self.answers(blind=0.2), [True] * 3)
        for world in ({}, {'strong': 0.12}, {'hunt': 0.1}):
            self.assertEqual(self.answers(**world), [False] * 3, world)
        self.assertEqual(self.answers(hard=0.15)[::2], [False] * 2)

    def test_pairs(self):
        """Two models that find different bugs beat two files of one model, and the names of the best pair come back."""
        found = {}
        for task in map(str, range(40)):
            programs, files = [('x', False, 'p'), ('x', False, 'q'), ('x', True, 'r')], {}
            for name in catch.TESTERS:
                for style in catch.STYLES:
                    for number in range(2):
                        caught = {'gemma4-31b': {'p'}, 'qwen36-35b': {'q'}}.get(name, set())
                        files[name, style, number] = {'caught': caught, 'rejected': caught | ({'r'} if style == 'audit' else set())}
            found[task] = (programs, files)
        (alone, mixed), names = catch_result.pairs(found, splits=5)
        self.assertEqual((alone, mixed, names[1]), (0.5, 1.0, (('gemma4-31b', 'hunt'), ('qwen36-35b', 'hunt'))))

    def test_stub(self):
        """A stop, a resume, the rules for the replies, and with Docker the whole way to the tables."""
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as out:
            folder, few = Path(folder), catch.cells(2)
            self.assertFalse(catch.atlas.ask(folder, catch.ENDPOINTS, few, 0.0005, catch.stub, catch.line))
            self.assertTrue(catch.atlas.ask(folder, catch.ENDPOINTS, few, 1, catch.stub, catch.line))
            self.assertTrue(catch.check(folder))
            if DOCKER:
                catch.grade(folder)
                self.assertEqual({len(files) for files in json.loads((folder / 'grades.json').read_text()).values()}, {8})
                catch_result.result(folder)
                self.assertIn('INCOMPLETE', out.getvalue())


class Witness(unittest.TestCase):
    def test_rejected(self):
        """A failed test counts only if most witnesses pass it. A test that the reference does not have does not count."""
        rows = {'reference': {'a': True, 'b': False}, 'p': {'a': False, 'b': True}, 'q': {'a': True, 'b': False}, 'x': {'a': True, 'c': False}, 'y': {'a': False}}
        self.assertEqual([witness.rejected(rows, 'p', jury) for jury in ([], ['q', 'x', 'y'], ['q', 'y', 'y'])], [True, True, False])
        self.assertEqual([witness.rejected(rows, 'q', jury) for jury in ([], ['x', 'y', 'x'], ['p', 'p', 'x'])], [True, False, True])

    def test_shares(self):
        """If a model repeats its own bug and other models do not, their programs are the better witnesses. A wrong test then rejects nothing."""
        grades = {}
        for task, runs in witness.cases().items():
            right = {one['sha']: one['right'] for one in catch.bank()[task]['programs']}
            grades[task] = {'file': {'reference': {'own': True, 'wrong': False}, **{sha: {'own': right[sha], 'wrong': False} for own in runs.values() for sha in own}}}
        rows = witness.shares(grades)
        self.assertTrue(rows and all(row[3] >= 1 for row in rows))
        self.assertEqual((witness.rates(rows, 'none'), [witness.rates(rows, kind)[1] for kind in ('own', 'others')]), ((1, 1), [0, 0]))
        self.assertGreater(witness.rates(rows, 'others')[0], 0.3)
        self.assertTrue(witness.tests(rows, rounds=200)['none'][4])


if __name__ == '__main__':
    unittest.main()
