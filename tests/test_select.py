"""Check tasks.load and the public selection of tasks.select with a task-module double: public files, rank, tie break and refusals."""
import hashlib
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from lab import tasks

PUBLIC = {'id': 'ranked-1', 'size': 3}


def validate(task, answer):
    """The public check of the double: the rank is the field score. An answer without an integer score is refused."""
    SEEN.append(task)
    if not isinstance(answer, dict) or type(answer.get('score')) is not int:
        raise ValueError('the answer needs an integer score')
    return (answer['score'],)


SEEN = []
MODULE = SimpleNamespace(ROWS=[{'id': 'ranked-1', 'family': 'ranked', 'prompt': 'Rank.', 'task': PUBLIC, 'expected': {'score': 9}}],
                         validate=validate)
TASK = tasks.Task('ranked-1', 'ranked', 'Rank.', {'task.json': json.dumps(PUBLIC)})


def sha(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


class SelectTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(tasks.EXTRA, {'ranked': MODULE}))
        SEEN.clear()

    def test_valid_beats_invalid(self):
        """Fault: accept a bad schema. Witness: a valid answer next to a refused, a missing and an empty answer. Verdict: select the
        valid text in either order."""
        good, bad = '{"score": 1}', '{"score": true}'
        for answers in ({'a': bad, 'b': good}, {'a': good, 'b': bad}, {'a': None, 'b': good}, {'a': good, 'b': ''}):
            with self.subTest(answers=answers):
                self.assertEqual(tasks.select(TASK, answers), good)

    def test_better_public_rank_wins(self):
        """Fault: ignore rank. Witness: two valid answers with the ranks 1 and 2. Verdict: select the higher rank in either order, keep a
        sole candidate with the lower rank, and write the rank and the text hash of each answer to the notes."""
        low, high = '{"score": 1}', '{"score": 2}'
        for answers in ({'a': low, 'b': high}, {'a': high, 'b': low}):
            with self.subTest(answers=answers):
                notes = {}
                self.assertEqual(tasks.select(TASK, answers, notes=notes), high)
                self.assertEqual(notes, {name: {'rank': [json.loads(text)['score']], 'sha256': sha(text)} for name, text in answers.items()})
        self.assertEqual(tasks.select(TASK, {'a': low}), low)

    def test_equal_ranks_use_exact_utf8_sha256(self):
        """Fault: hash normalized JSON or agent names. Witness: one answer in two forms with equal ranks. Verdict: select the text with
        the smallest SHA-256 of its UTF-8 bytes, for each order and each agent name."""
        left = '{"score": 1, "note": "ä"}'
        right = json.dumps(json.loads(left), ensure_ascii=True, sort_keys=True, indent=2) + '\n'
        want = min((left, right), key=sha)
        for answers in ({'z': left, 'a': right}, {'a': right, 'z': left}):
            with self.subTest(answers=answers):
                self.assertEqual(tasks.select(TASK, answers), want)

    def test_no_candidate_returns_none(self):
        """Fault: select empty or refused text. Witness: no answer, missing, empty, refused and non-JSON answers. Verdict: return None."""
        for answers in ({}, {'a': None}, {'a': '', 'b': ' '}, {'a': '{}', 'b': 'not JSON'}):
            with self.subTest(answers=answers):
                self.assertIsNone(tasks.select(TASK, answers))

    def test_schema_and_json_faults_are_refused(self):
        """Fault: bypass the JSON rules. Witness: a duplicate key, NaN, a nonfinite constant and an answer over 16384 bytes, each next to
        no peer. Verdict: return None, and the notes give the reason of each refusal."""
        for text, reason in (('{"score": 1, "score": 2}', 'duplicate key'), ('{"score": 1, "x": NaN}', 'nonfinite JSON'),
                             ('{"score": 1, "x": 1e999}', 'nonfinite number'), ('{"score": 1, "x": "' + 'x' * 16384 + '"}', 'byte bound exceeded')):
            with self.subTest(reason=reason):
                notes = {}
                self.assertIsNone(tasks.select(TASK, {'a': text}, notes=notes))
                self.assertEqual(notes, {'a': {'refused': reason}})

    def test_validate_gets_only_the_public_task(self):
        """Fault: the selection gives the private data of a row to the public check. Witness: a row with the field expected, and the
        task that the double receives. Verdict: validate gets the decoded task.json and no field of the row outside task."""
        tasks.select(TASK, {'a': '{"score": 1}', 'b': '{"score": 2}'})
        self.assertEqual(SEEN, [PUBLIC, PUBLIC])

    def test_load_gives_only_the_public_task_the_tool_and_the_starters(self):
        """Fault: a sandbox gets the private data of a row, or misses the tool or a starter file. Witness: a module with TOOL and a row
        whose task has a starter file, and a module without TOOL. Verdict: the files are task.json (the task as JSON), tool.py and the
        starter, with no expected data. Without TOOL there is no tool.py."""
        task = {'id': 'starter-1', 'starter': {'main.py': 'print(1)\n'}}
        row = {'id': 'starter-1', 'family': 'starter', 'prompt': 'Run.', 'task': task, 'expected': {'secret': 'private-mark'}}
        with patch.dict(tasks.EXTRA, {'starter': SimpleNamespace(ROWS=[row], TOOL='print(2)\n')}):
            files = tasks.load('starter')[0].files
            self.assertEqual(files, {'task.json': json.dumps(task, sort_keys=True, separators=(',', ':')), 'tool.py': 'print(2)\n', 'main.py': 'print(1)\n'})
            self.assertNotIn('private-mark', json.dumps(files))
            tasks.EXTRA['starter'] = SimpleNamespace(ROWS=[row])
            self.assertEqual(set(tasks.load('starter')[0].files), {'task.json', 'main.py'})


if __name__ == '__main__':
    unittest.main()
