"""C11 on the kernel double: the real adapter in stub mode gives the rows and answers of the local driver."""
import asyncio
import base64
import contextlib
import json
import sys
import tempfile
import unittest
from collections import Counter
from itertools import product
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from double import Kernel
from test_host import POOL

from lab import arrangements, glue, tasks
from lab.drive import drive as local_drive
from lab.local import echo, majority, sandbox, stub
from lab_plane import adapter, runbox, wire
from lab_plane.quotas import demand
from lab_plane.trial import drive

TASK = SimpleNamespace(id='c11', prompt='Print the number.', files={'tool.py': 'print(42)\n'})
VOLATILE = ('time', 'seq')  # Clock and per-agent counter. Each other field must agree.
STUDY = Path(__file__).resolve().parents[1] / 'studies/g7'

def real_adapter(base_dir):
    """The double hands a decoded StepInput. The adapter reads the raw wire bytes, as in the step pod."""
    def step(request, *, read_file):
        raw = wire.encode({'Input': request.input, 'State': base64.b64encode(request.state_bytes).decode(),
                           'Event': base64.b64encode(request.event_bytes).decode()})
        return adapter.step(raw, read_file=read_file,
                            run=lambda command, files, task_files: runbox.run(command, files, task_files, base_dir=base_dir))
    return step

def per_agent(rows):
    out = {}
    for row in rows:
        out.setdefault(row['agent'], []).append({k: v for k, v in row.items() if k not in VOLATILE})
    return out

class PlaneMatchesLocal(unittest.TestCase):
    def test_C11_stub_trial_on_the_double_matches_the_local_driver(self):
        """Fault. The adapter or the controller drops, adds or changes a row. Witness. The local driver record.
        Verdict. Same answers and same rows per agent, payloads included. A peer message can use both of its paths."""
        for name, plane in (('single', {}), ('independent', {}), ('cooperative', {}), ('cooperative', {'message_sender': False})):
            config = {'model': 'stub', 'calls': 8, 'tokens': 8192, 'messages': 1, 'plane': plane}
            with self.subTest(arrangement=name, plane=plane):
                local_rows = []
                arrangement = getattr(arrangements, name)(calls=8, tokens=8192, messages=1)
                expected = asyncio.run(local_drive(arrangement, TASK, stub(echo), sandbox, local_rows.append))
                plane_rows = []
                with tempfile.TemporaryDirectory() as journal, tempfile.TemporaryDirectory() as work:
                    client = Kernel(POOL, real_adapter(work))
                    answers = asyncio.run(drive(name, config, TASK, echo, plane_rows.append,
                                                client=client, pool=POOL, gateway=None,
                                                journal_dir=journal, run_id='c11-' + name, poll_interval=0))
                run = client.runs['c11-' + name]
                self.assertEqual(len(run['blobs']), demand(name, config, {}).objects)
                self.assertEqual(len(run['grants']), len(answers))
                self.assertEqual(answers, expected)
                self.assertTrue(all(answers.values()), answers)
                self.assertEqual(per_agent(plane_rows), per_agent(local_rows))
                kinds = {row['type'] for row in plane_rows}
                self.assertTrue({'Run', 'RunResult', 'Submit'} <= kinds, kinds)
                self.assertEqual({'Send', 'Message'} <= kinds, name == 'cooperative', kinds)

    def test_G7_population_on_the_double_matches_the_local_driver(self):
        """Fault. The plane cannot run a MODULE:FUNCTION arrangement with its task module: the host or the pod does not resolve the
        name, the pod makes it with the budget of one agent, or the hub has no steps left. Witness. naming:n4h3c0 at calls 12 and
        naming:n20h3c5 at calls 600 (the G7 main rung) with the majority stub, on the double and on the local driver.
        Verdict. The same answers, the same rows of each player, the same hub rows with its Message rows as a multiset (the order
        of arrival can differ), and 10,000 steps for each agent. A player takes three steps in a round, or four with message_sender = false."""
        def hub(rows):
            return [r for r in rows if r['type'] != 'Message'], Counter(json.dumps(r, sort_keys=True) for r in rows if r['type'] == 'Message')

        with patch.object(sys, 'path', [*sys.path, str(STUDY)]), patch.dict(tasks.EXTRA):
            tasks.register('naming')
            task = next(t for t in tasks.load('naming') if t.id == 'naming-4-a')
            trials = ('naming:n4h3c0', 12, 3), ('naming:n20h3c5', 600, 30), ('naming:n20h3c0', 600, 30)
            for (name, calls, rounds), (plane, steps) in product(trials, (({}, 3), ({'message_sender': False}, 4))):
                with self.subTest(arrangement=name, plane=plane):
                    config = {'model': 'stub', 'calls': calls, 'tokens': calls * 2400, 'messages': 0, 'plane': plane}
                    local_rows, plane_rows = [], []
                    made = glue.arrangement(name)(calls=calls, tokens=calls * 2400, messages=0)
                    expected = asyncio.run(local_drive(made, task, stub(majority), sandbox, local_rows.append))
                    client = Kernel(POOL, real_adapter(None))
                    with tempfile.TemporaryDirectory() as journal:
                        answers = asyncio.run(drive(name, config, task, majority, plane_rows.append, client=client, pool=POOL,
                                                    gateway=None, journal_dir=journal, run_id=f'g7-{calls}', poll_interval=0))
                    self.assertEqual(answers, expected)
                    self.assertEqual(len(json.loads(answers['hub'])['rounds']), rounds)
                    local, remote = per_agent(local_rows), per_agent(plane_rows)
                    self.assertEqual(hub(remote.pop('hub')), hub(local.pop('hub')))
                    self.assertEqual(remote, local)
                    run = client.runs[f'g7-{calls}']
                    self.assertEqual(run['limits']['per_agent_steps'], 10000)
                    plan = demand(name, config, {name: made})
                    self.assertEqual((len(run['blobs']), len(run['grants'])), (plan.objects, len(answers)))
                    self.assertEqual({len(run['decisions'][p]) for p in answers if p != 'hub'}, {1 + steps * rounds})
                    self.assertGreaterEqual(sum(map(len, run['blobs'].values())), plan.minimum_bytes)

    def test_a_reply_too_large_for_its_event_uses_files(self):
        """Fault. A reply near the event limit stops the trial or changes the record. Witness. The local driver record with a draft
        reply that fills its event, and with one more byte. Verdict. The same rows. Only a larger reply makes two files and two grants."""
        def play(size):
            def large(agent, prompt):
                text = echo(agent, prompt)
                return text if text.startswith('{') else text + 'x' * (size - len(text))

            local_rows, plane_rows = [], []
            asyncio.run(local_drive(arrangements.single(calls=8, tokens=16384), TASK, stub(large), sandbox, local_rows.append))
            config = {'model': 'stub', 'calls': 8, 'tokens': 16384, 'messages': 0}
            with tempfile.TemporaryDirectory() as journal, tempfile.TemporaryDirectory() as work:
                client = Kernel(POOL, real_adapter(work))
                asyncio.run(drive('single', config, TASK, large, plane_rows.append, client=client, pool=POOL, gateway=None,
                                  journal_dir=journal, run_id='large', poll_interval=0))
            self.assertEqual(per_agent(plane_rows), per_agent(local_rows))
            run = client.runs['large']
            events = [body['data'] for kind, body in client.calls if kind == 'event' and body['kind'] == wire.EVIDENCE_READY]
            files = sum('payload_ref' in data for data in events)
            self.assertEqual(len(run['grants']), 1 + 2 * files)
            self.assertEqual(len(run['blobs']), demand('single', config, {}).objects + 2 * files)
            return files, max(len(wire.encode({'peers': [data]})) for data in events)

        files, used = play(7000)
        self.assertEqual(files, 0)
        size = 7000 + wire.EVENT_LIMIT - used
        self.assertEqual(play(size), (0, wire.EVENT_LIMIT))
        self.assertGreater(play(size + 1)[0], 0)

    def test_C11_size_limit_on_the_double_matches_the_local_driver(self):
        """Fault. A stub reply over the event limit gets no ModelReply row on plane, so End misses the call (review M2).
        Witness. The local driver record with a draft reply of 9,000 bytes. Verdict. The same ModelReply and Limit rows per
        agent with the same use. The cut text and the numbers of the size Limit differ by design (README)."""
        def large(agent, prompt):
            text = echo(agent, prompt)
            return text if text.startswith('{') else 'x' * 9000

        def usage(rows):
            return per_agent([{k: row.get(k) for k in ('agent', 'type', 'kind', 'tokens', 'cost')} for row in rows
                              if row['type'] in ('ModelReply', 'Limit')])

        for name in ('single', 'independent'):
            with self.subTest(arrangement=name):
                local_rows, plane_rows = [], []
                arrangement = getattr(arrangements, name)(calls=8, tokens=8192, messages=1)
                asyncio.run(local_drive(arrangement, TASK, stub(large), sandbox, local_rows.append))
                with tempfile.TemporaryDirectory() as journal, tempfile.TemporaryDirectory() as work:
                    asyncio.run(drive(name, {'model': 'stub', 'calls': 8, 'tokens': 8192, 'messages': 1}, TASK, large,
                                      plane_rows.append, client=Kernel(POOL, real_adapter(work)), pool=POOL, gateway=None,
                                      journal_dir=journal, run_id='size-' + name, poll_interval=0))
                self.assertIn('size', [row.get('kind') for row in plane_rows])
                self.assertEqual(usage(plane_rows), usage(local_rows))

    def test_a_resumed_trial_counts_each_kernel_call_once(self):
        """Fault. A resume attaches to the same kernel run and records each of its rows again. The reports add the archived
        attempt on top, so a call counts twice (review S1). Witness. A stub trial on the double, killed after its first
        ModelReply row and resumed with the same journal. Its run folder has the profile plane, then local.
        Verdict. On plane, load and calls count each kernel call once, with and without End. On local the archived call adds."""
        from lab import results

        class Kill(BaseException):
            """The kill of the run process. The driver cannot cancel."""

        attempts = [[], []]

        def killed(row):
            attempts[0].append(row)
            if row['type'] == 'ModelReply':
                raise Kill()

        config = {'model': 'stub', 'calls': 8, 'tokens': 8192, 'messages': 1}
        with tempfile.TemporaryDirectory() as journal, tempfile.TemporaryDirectory() as work, tempfile.TemporaryDirectory() as out:
            client, out = Kernel(POOL, real_adapter(work)), Path(out)
            for emit in (killed, attempts[1].append):
                with contextlib.suppress(Kill):
                    asyncio.run(drive('single', config, TASK, echo, emit, client=client, pool=POOL, gateway=None,
                                      journal_dir=journal, run_id='resume', poll_interval=0))
            calls = sum(row['type'] == 'ModelReply' for row in attempts[1])  # Each stub reply has 1 token.
            self.assertEqual((attempts[0][-1]['type'], calls > 1), ('ModelReply', True))
            end = {'type': 'End', 'class': 'scored', 'quality': 1, 'tokens': calls, 'cost': None, 'time': 0, 'answer': None,
                   'agent': None, 'selection': {}, 'detail': ''}
            trial = {'id': 't', 'task': TASK.id, 'arrangement': 'single', 'repeat': 1}
            (out / 'trials').mkdir()
            for tail in ([end], []):
                for name, number, rows in (('t.1.jsonl', 1, attempts[0]), ('t.jsonl', 2, attempts[1] + tail)):
                    lines = [{'type': 'Trial', 'attempt': number, 'time': 0}, *rows]
                    (out / 'trials' / name).write_text(''.join(json.dumps(row) + '\n' for row in lines))
                for profile, total in (('plane', calls), ('local', calls + 1)):
                    (out / 'run.json').write_text(json.dumps({'profile': profile, 'trials': [trial]}))
                    with self.subTest(end=bool(tail), profile=profile):
                        self.assertEqual((results.load(out)[0]['tokens'], len(results.calls(out))), (total, total))

if __name__ == '__main__':
    unittest.main()
