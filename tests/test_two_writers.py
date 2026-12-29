"""Test of examples/two_writers: who gets which message, and which function the team gives, with saved replies of studies/g13."""
import asyncio
import importlib
import json
import lzma
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'examples/two_writers')]
drive, tasks, two_writers = (importlib.import_module(name) for name in ('lab.drive', 'lab.tasks', 'two_writers'))
G13 = ROOT / 'studies/g13/data'


def saved(rule):
    """One saved reply of each writer, and what the solver said of these two functions."""
    with lzma.open(G13 / 'replies.jsonl.xz', 'rt') as lines:
        replies = {row['model'].split('@')[1]: row['text'] for row in map(json.loads, lines) if row['id'] == f'{rule}-steps-0' and row['part'] != 'settle'}
    return {'writer_a': replies['gemma4-31b'], 'writer_b': replies['gpt-6-luna']}, json.loads(lzma.open(G13 / 'classes.json.xz').read())[rule]


class TwoWriters(unittest.TestCase):
    def run_team(self, writers, found, price=None):
        rows, prompts = [], {}

        async def model(agent, prompt, max_tokens):
            prompts[agent] = prompt
            return (f'Answer: {price}' if agent == 'judge' else writers[agent]), 1, 0.0

        async def sandbox(agent, command, files):
            return drive.Output(json.dumps(found), 0, False)
        tasks.register('two_writers')
        task = next(task for task in tasks.load('two_writers') if task.id.endswith('rule3x32'))
        answers = asyncio.run(drive.drive(two_writers.team(3, 30000, 0), task, model, sandbox, rows.append))
        self.assertFalse([row for row in rows if row['type'] in ('Fault', 'Limit') or row.get('refused')])
        return json.loads(answers['checker']), prompts, task

    def test_two_writers_the_judge_decides_only_a_difference(self):
        """Fault: the team gives the function that the judge did not choose, or it asks the judge for nothing. Witness: a rule text where Gemma and
        Luna differ. Verdict: the price of the judge picks the writer, no other price picks one, and equal functions need no judge."""
        writers, saved_row = saved('rule3x32')
        (case, prices), = saved_row['cases']
        order = [prices[saved_row['class'][name]['rule3x32-steps-0']] for name in ('gemma4-31b', 'gpt-6-luna')]
        self.assertNotEqual(*order)
        for price, writer in ((order[0], 'writer_a'), (order[1], 'writer_b'), (999, None)):
            answer, prompts, task = self.run_team(writers, {'class': [0, 1], 'why': {}, 'cases': [[case, order]]}, price)
            self.assertEqual(answer['writer'], writer)
            self.assertEqual(answer['code'], writer and two_writers.read.code(writers[writer]))
            self.assertEqual(tasks.select(task, {'checker': json.dumps(answer)}), json.dumps(answer))
            self.assertIn(f"- days_late: {case['days_late']}", prompts['judge'])
            self.assertNotIn('def decide', prompts['judge'])
        answer, prompts, _ = self.run_team(writers, {'class': [0, 0], 'why': {}, 'cases': []})
        self.assertEqual((answer['writer'], 'judge' in prompts), ('writer_a', False))
        answer, prompts, _ = self.run_team({**writers, 'writer_b': 'no code'}, {'class': [0, None], 'why': {'1': 'no function'}, 'cases': []})
        self.assertEqual((answer['code'], 'judge' in prompts), (None, False))
        self.assertEqual(answer['how'], 'The solver cannot read the function of writer_b (no function).')

    def test_two_writers_the_page_tells_the_saved_run(self):
        """Fault: the page tells another run than the saved one. Witness: the six saved trials. Verdict: the prices, the case and the counts of the page are theirs."""
        page = (ROOT / 'site/src/your-own.md').read_text().split('## Different models in one group')[1].split('\n## ')[0]
        trials = {path.name: [*map(json.loads, path.read_text().splitlines())] for path in (ROOT / 'examples/two_writers/trials').glob('*.jsonl')}
        ends = [rows[-1] for rows in trials.values()]
        self.assertEqual((len(ends), sum(end['quality'] for end in ends), {name.split('.')[1] for name in trials}), (6, 6, {'team', 'same_model'}))
        differ = [json.loads(row['output'])['cases'] for rows in trials.values() for row in rows if row['type'] == 'RunResult' and row['agent'] == 'checker']
        self.assertEqual(sum(map(bool, differ)), 3)
        rows = trials['rule3x32.team.1.jsonl']
        (case, prices), = json.loads(next(row['output'] for row in rows if row['type'] == 'RunResult'))['cases']
        price = next(row['text'] for row in rows if row['type'] == 'Send' and row['agent'] == 'judge')
        self.assertEqual({name for name, value in case.items() if value is True}, {'staff', 'reminder', 'request'})
        for text in ('a reader of {age} years works at the library and returns one item {days_late} days late'.format(**case),
                     'The function of Gemma gives **{}** euros, and the function of GPT-6 Luna gives **{}**'.format(*prices), f'The judge answers **{price}**',
                     'The folder has six saved trials on three chosen texts. All six answers are right'):
            self.assertIn(text, page)


if __name__ == '__main__':
    unittest.main()
