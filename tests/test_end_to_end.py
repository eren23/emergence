"""Check one whole trial on the profile local: task, tool, answer and score, and the demo experiments/smoke.toml."""
import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lab import results, tasks
from lab.arrangements import cooperative, independent, single
from lab.drive import drive
from lab.local import echo, sandbox, stub

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / 'examples/external'


class EndToEndTests(unittest.IsolatedAsyncioTestCase):
    async def test_example_trial_with_an_echo_model_gets_full_quality_in_each_arrangement(self):
        """Fault: one part of the chain does not fit the next part (task files, tool run, prompts, answer, scorer).
        Witness: the scorer of the task module my_tasks. Verdict: each agent of each arrangement gets quality 1 for each task."""
        with patch.object(sys, 'path', [*sys.path, str(EXAMPLE)]), patch.dict(tasks.EXTRA):
            tasks.register('my_tasks')
            for make in (single, independent, cooperative):
                for task in tasks.load('my_tasks'):
                    with self.subTest(arrangement=make.__name__, task=task.id):
                        rows = []
                        answers = await drive(make(), task, stub(echo), sandbox, rows.append)
                        self.assertEqual({name: tasks.score(task, answer).value for name, answer in answers.items()},
                                         dict.fromkeys(answers, 1.0))
                        self.assertEqual(sum(row["type"] == "ModelReply" for row in rows), 8)
                        self.assertFalse([row for row in rows if row["type"] in ("Fault", "Limit")])

    def test_demo_naming_game_on_local_gives_valid_plays(self):
        """Fault: the demo experiments/smoke.toml does not run on the profile local, or the stub model gives invalid plays, so the
        demo shows no game. Witness: a run of the demo with the command of docs/walkthrough.md, and the record of its trial.
        Verdict: one scored trial whose record has 10 rounds of 4 valid plays, with B for the committed player first."""
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / 'run'
            subprocess.run([sys.executable, '-B', '-m', 'lab', 'run', 'experiments/smoke.toml', '--profile', 'local', '--out', str(out)],
                           cwd=ROOT, check=True, capture_output=True, timeout=300)
            (trial,) = results.load(out)
            record = json.loads(trial['answer'])
            self.assertEqual((trial['class'], record['n'], record['c'], len(record['rounds'])), ('scored', 4, 1, 10))
            self.assertTrue(all(re.fullmatch('B[AB]{3}', plays) for plays in record['rounds']), record['rounds'])
