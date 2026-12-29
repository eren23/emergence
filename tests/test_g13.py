"""Tests of studies/g13: the solver part on known readings, the rule texts, the choice of the models, the calls, and the three questions on made-up readings."""
import contextlib
import importlib
import io
import json
import random
import re
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unittest
import unittest.mock
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'studies/g13')]
rules, read, read_result, agree = (importlib.import_module(name) for name in ('rules', 'read', 'read_result', 'agree'))
box = read.box
DOCKER = shutil.which('docker') and not subprocess.run(['docker', 'image', 'inspect', box.IMAGE], capture_output=True, check=False).returncode
FIELDS = {'age': [0, 110], 'member': 'yes or no'}
HEAD = 'def decide(age, member):\n'
STUDY = {'models': [], 'style': 'steps', 'levels': [2, 3, 4, 5], 'texts': 40}
RIGHT = HEAD + '    fee = 10\n    if member and age < 26:\n        fee = 6\n    return fee'


class Logic(unittest.TestCase):
    def classes(self, *codes):
        return box.run([{'fields': FIELDS, 'codes': [RIGHT, *codes]}])[0]['class'][1:]

    @unittest.skipUnless(DOCKER, 'needs Docker and the image of studies/g13')
    def test_forms(self):
        """Each of these forms has the same meaning."""
        rows, count = '    rows = [member, age < 26]\n', '    if {} == 2: return 6\n    return 10'
        forms = [HEAD + '    """The fee."""\n    if not member: return 10\n    return max(6, 0) if 25 >= age else 5 * 2',
                 RIGHT.replace('fee = 10', 'fee, low = 10, 6').replace('fee = 6', 'fee = low'), RIGHT.replace('fee = 10', 'fee = low = 10'), RIGHT.replace('    fee = 10', '    fee: int\n    fee = 10'),
                 HEAD + '    if member and age < 26: fee = 6\n    elif not member or age > 25: fee = 10\n    return fee', HEAD + '    if member and age < 26: return 6\n    if not member or age >= 26: return 10',
                 *(HEAD + rows + count.format(words) for words in ('rows.count(True)', 'sum(rows)', 'sum(1 for one in rows if one)'))]
        self.assertEqual(self.classes(*forms), [0] * len(forms))

    @unittest.skipUnless(DOCKER, 'needs Docker and the image of studies/g13')
    def test_unclear(self):
        """Code that is no plain rule is not clear, and it never runs. So is a rule that has no result for some case."""
        codes = [RIGHT.replace('    return', '    while age: pass\n    return'), RIGHT.replace('fee = 6', 'fee = open("/etc/passwd")'), RIGHT + '\ndef more(): pass', RIGHT.replace('(age, member)', '(member, age)'), 'no code',
                 HEAD + '    if member: return 6', HEAD + '    if member and age < 26: fee = 6\n    return fee', HEAD + '    return 10 - ((member and 4) or 0)', HEAD + '    rows = [member, age < 26]\n    if rows: return 6\n    return 10']
        self.assertEqual(self.classes(*codes), [None] * len(codes))

    @unittest.skipUnless(DOCKER, 'needs Docker and the image of studies/g13')
    def test_case(self):
        """A change at one limit is another class, and the case shows it. With `first`, only the first code counts."""
        other = RIGHT.replace('<', '<=')
        row, first = box.run([{'fields': FIELDS, 'codes': [RIGHT, other]}, {'fields': FIELDS, 'codes': [RIGHT, other, RIGHT, other], 'first': True}])
        self.assertEqual((row['class'], row['cases']), ([0, 1], [[{'age': 26, 'member': True}, [10, 6]]]))
        self.assertEqual([one == 0 for one in first['class']], [True, False, True, False])

    @unittest.skipUnless(DOCKER, 'needs Docker and the image of studies/g13')
    def test_formula(self):
        """The formula of a meaning and the real function give the same result, for two texts of each level and the cases of Z3."""
        some = [row for level in rules.LEVELS for row in [one for one in read.RULES.values() if one['level'] == level][:2]]
        jobs = [{'fields': row['fields'], 'codes': [row['meaning'], *random.Random(1).sample(rules.mutants(row['meaning']), 4)]} for row in some]
        for job, found in zip(jobs, box.run(jobs), strict=True):
            for case, results in found['cases']:
                for code, number in zip(job['codes'], found['class'], strict=True):
                    space = {}
                    exec(code, space)  # noqa: S102 - this is our own code, from rules.py.
                    self.assertEqual(space['decide'](**case), results[number])


class Read(unittest.TestCase):
    def test_texts(self):
        """The file is what rules.py makes, with the same number of texts for each level. A prompt never has the meaning, and each fact is in it."""
        levels = [row['level'] for row in read.RULES.values()]
        self.assertEqual([levels.count(level) for level in rules.LEVELS], [rules.EACH] * len(rules.LEVELS))
        rng = random.Random(rules.SEED)
        made = {rules.Maker(rng, setting, 1).text()['text'] for setting in rules.SETTINGS}
        self.assertTrue(made & {row['text'] for row in read.RULES.values() if row['level'] == 1})
        for rule, row in read.RULES.items():
            text = read.prompt(rule, 'direct')
            self.assertTrue(row['text'] in text and 'cat_a' not in text and all(f'- {name}: ' in text for name in row['fields']))

    def test_amendments(self):
        """An amendment changes the text and the meaning in the same way."""
        for seed in range(20):
            maker = rules.Maker(random.Random(seed), 'museum', 3)
            maker.terms(2)
            maker.amounts()
            maker.changes(5, -1)
            items, before = dict(maker.items), maker.code.copy()
            name = maker.delete().split(' is deleted')[0]
            self.assertEqual([place for place, code in enumerate(maker.code) if code != before[place]], [items[name[0].lower() + name[1:]][0]])
            before = maker.code.copy()
            more, less = re.findall(r'"(.*?)"', maker.limit())
            (old, new), = [pair for pair in zip(before, maker.code, strict=True) if pair[0] != pair[1]]
            numbers = [re.findall(r'\d+', text.replace('last 12 months', ''))[0] for text in (less, more)]
            self.assertTrue(numbers[0] in old and numbers[1] in new, (old, new, less, more))

    def test_calls(self):
        """The texts of the first round are not in the study, and a case shows its facts in words."""
        first, study = read.cells(), read.cells(STUDY)
        self.assertEqual((len(first), len(study)), (36 * 2, 160 * 3))
        self.assertEqual({read.RULES[rule]['level'] for rule, _ in study.values()}, {2, 3, 4, 5})
        self.assertFalse({rule for rule, _ in first.values()} & {rule for rule, _ in study.values()})
        rule, row = next((rule, row) for rule, row in read.RULES.items() if 'member' in row['fields'])
        case = {name: 7 if kind != 'yes or no' else False for name, kind in row['fields'].items()}
        text = read.question(rule, case)
        self.assertTrue('- the visitor is not a member\n' in text and ': 7\n' in text and 'True' not in text)

    def test_answer(self):
        self.assertEqual([read.answer(text) for text in ('So.\nAnswer: 12', '**Answer:** 7 euros', 'Answer: 3\nAnswer: **4**', 'It is 9.', 'Answer: NUMBER')], [12, 7, 4, None, None])
        self.assertEqual([read.answer(text) for text in ('Final answer: 6', 'Answer: $\\boxed{6}$', 'Answer: 20 - 4 = 16', 'Answer: 5 (see section 6)', 'Answer: 12\n(This answer follows from section 7.)', '**Answer:**\n12')], [6, 6, 16, 5, 12, 12])

    def test_code(self):
        """The last block with the function counts, and code with no block is found too."""
        self.assertEqual(read.code(f'Draft:\n```python\n{RIGHT}\n```\nBetter:\n```python\n{RIGHT}  # new\n```\n```\nend\n```'), RIGHT + '  # new\n')
        self.assertEqual(read.code('1. The code:\n   ```python\n' + textwrap.indent(RIGHT, '   ') + '\n   ```').strip(), RIGHT)
        self.assertEqual((read.code(RIGHT), read.code('no code')), (RIGHT, ''))

    @unittest.skipUnless(DOCKER, 'needs Docker and the image of studies/g13')
    def test_choose(self):
        """The four best models that fit go on, with fewer texts if the limit is low. The study stops if the texts are too easy or the limit is too low."""
        async def perfect(name, cell):
            reply = await read.stub(name, cell)
            reply['choices'][0]['message']['content'] = f"```python\n{read.RULES[cell[0]]['meaning']}\n```"
            return reply

        async def cut(name, cell):
            reply = await read.stub(name, cell)
            reply['choices'][0]['finish_reason'] = 'length' if name.endswith('haiku-5.5') else 'stop'
            return reply
        for call, limits in ((cut, ((5, True, 40), (0.4, True, None), (0.1, False, None))), (perfect, ((5, False, 40),))):
            with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
                read.calls(Path(folder), 'choose', list(read.ENDPOINTS), read.cells(), 5, call)
                found = read.compare(Path(folder) / 'choose', list(read.ENDPOINTS))
                for stop, fine, texts in limits:
                    with unittest.mock.patch.object(read, 'compare', return_value=found):
                        self.assertEqual(read.choose(Path(folder), stop), fine)
                    study = json.loads((Path(folder) / 'chosen.json').read_text())
                    self.assertEqual((len(study['models']), any('haiku' in name for name in study['models'])), (4, call is not cut))
                    self.assertTrue(study['texts'] == texts or texts is None and study['texts'] < 40, study)

    def test_chosen(self):
        """The first case tells the most readings apart. A class that no reading has needs no case."""
        cases = [['a', [1, 2, 1, 5]], ['b', [1, 1, 2, 5]], ['c', [1, 1, 1, 6]]]
        self.assertEqual([case for case, _ in read.chosen([0, 0, 1, 2, 2, None], cases)], ['b', 'a'])
        self.assertEqual(read.chosen([1, 1, None], cases), [])


class Result(unittest.TestCase):
    def test_ways(self):
        """A vote, a tie, a judge that decides, a judge that fits none, and a reading that is not clear."""
        text = read_result.Text({}, [['case', [6, 4, 6]], ['other', [1, 1, 2]]], {'judge': [6, 9]})
        self.assertEqual([text.vote(team) for team in ([0, 0, 1], [0, 1, 2], [1, 1, 1], [None, None, 0], [None] * 3)], [(1, 0), (1 / 3, 0), (0, 1), (1, 0), (0, 0)])
        self.assertEqual([text.settle(*pair, 'judge') for pair in ((0, 0), (1, 1), (0, 1), (1, 2), (0, 2), (None, 0), (None, None))],
                         [(1, 0), (0, 1), (1, 0), (0, 0), (0.5, 0), (1, 0), (0, 0)])

    def test_agree(self):
        """Equal pairs, wrong ones among them, and the cases of a function against a worked out answer."""
        text = read_result.Text({'a': [0, 0, 1], 'b': [1, None, 0]}, [['case', [6, 4]], ['other', [1, 1]]], {'a': [4, 1], 'b': [6, 2]})
        self.assertEqual(agree.pairs([text], 'a', 'a'), [[0, 1 / 3, 0]])
        self.assertEqual(agree.pairs([text], 'a', 'b'), [[1 / 9, 3 / 9, 1 / 9]])
        self.assertEqual(agree.cases([text], 'b'), [(1 / 3 + 2 / 3, 1, 2)])
        self.assertEqual(agree.ratio([(1, 2), (1, 2)]), (0.5, 0.5, 0.5))

    def answers(self, stuck, judge, count=120):
        """stuck: how often a model makes its own mistake in each reading of a text. judge: how often a settled case is right. Other mistakes are the same for all models."""
        rng, texts = random.Random(4), []
        for _ in range(count):
            hard, readings = rng.choice((0.1, 0.2, 0.4)), {}
            for place in range(4):
                own = rng.random() < stuck
                readings[place] = [3 + place if own and rng.random() < 0.9 else rng.choice((1, 2)) if rng.random() < hard else 0 for _ in range(read.SAMPLES)]
            cases = [[None, [10, 20, 10, 20, 10, 20, 10]], [None, [10, 10, 20, 20, 10, 10, 20]], [None, [10, 20, 20, 20, 20, 20, 20]]]
            texts.append(read_result.Text(readings, cases, {name: [10 if rng.random() < judge else 20 for _ in cases] for name in readings}))
        return [row[4] for row in read_result.tests(texts, rounds=400).values()]

    def test_questions(self):
        """If each model is stuck in its own mistakes, different models are better, and a good judge beats a vote. With neither, the three answers are no."""
        self.assertEqual(self.answers(stuck=0.4, judge=0.97), [True] * 3)
        self.assertEqual(self.answers(stuck=0.0, judge=0.5), [False] * 3)

    @unittest.skipUnless(DOCKER, 'needs Docker and the image of studies/g13')
    def test_stub(self):
        """A stop, a resume and the whole way to the tables. The limit counts all parts."""
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()) as out:
            folder, names = Path(folder), list(read.ENDPOINTS)[:4]
            few = dict(list(read.cells(STUDY).items())[:24])
            (folder / 'chosen.json').write_text(json.dumps(STUDY | {'models': names}))
            self.assertFalse(read.calls(folder, 'main', names, few, 0.0005, read.stub))
            self.assertTrue(read.calls(folder, 'main', names, few, 1, read.stub))
            read.compare(folder / 'main', names)
            self.assertTrue(read.disputes(folder))
            self.assertFalse(read.calls(folder, 'cases', names, read.disputes(folder), read.atlas.spent(folder), read.stub))
            self.assertTrue(read.calls(folder, 'cases', names, read.disputes(folder), 1, read.stub))
            read_result.result(folder)
            self.assertIn('INCOMPLETE', out.getvalue())


if __name__ == '__main__':
    unittest.main()
