"""Trials with the binding key message_sender: the kernel names the sender, the step uses the message at once, the host checks it after."""
import asyncio
import sys
import tempfile
import unittest
from itertools import groupby
from unittest.mock import patch

from double import Kernel
from test_host import POOL
from test_integration import STUDY, TASK, per_agent, real_adapter

from lab import arrangements, glue, tasks
from lab.contract import Agent, Arrangement, Limit, Message, Send, Start, Submit
from lab.drive import drive as local_drive
from lab.local import echo, majority, sandbox, stub
from lab_plane import wire
from lab_plane.trial import drive


def ordered(rows):
    """The rows of each agent. The order of arrival can differ in a group of messages of the G7 hub, so each such group is sorted."""
    agents = per_agent(rows)
    groups = groupby(agents.pop('hub', []), key=lambda r: r['type'] == 'Message')
    return agents, [r for is_message, group in groups for r in (sorted(group, key=lambda r: r['sender']) if is_message else group)]


def exchange(calls, tokens, messages):
    """c submits at once. b waits for the stall and then sends to a. a answers one message and submits at the next one. No model call."""
    def step(state, event):
        me, count = state['me'], state['count'] + isinstance(event, Message)
        match event:
            case Start(_) if me == 'c':
                actions = [Submit('c answer')]
            case Limit() if me == 'b':
                actions = [Send('a', 'after the stall')]
            case Message(_, _):
                actions = [Submit('a answer')] if (me, count) == ('a', 2) else [Send('ba'['ab'.index(me)], f'{me} {count}')]
            case _:
                actions = []
        return {'me': me, 'count': count}, actions
    peers = {'a': ('b',), 'b': ('a',), 'c': ()}
    return Arrangement('exchange', step, {name: Agent({'me': name, 'count': 0}, 0, 0, to) for name, to in peers.items()})


def binding(ask):
    """A plane binding with the key message_sender, or without it for None."""
    return {} if ask is None else {'message_sender': ask}


class Changed(Kernel):
    """The record of each message of one agent differs from the message that its receiver got."""
    liar = 'p03'

    def action(self, run, owner, aid):
        row = super().action(run, owner, aid)
        if owner == self.liar and row['proposal']['kind'] == 'message':
            row['proposal']['message']['text'] = 'changed'
        return row


class Attested(unittest.TestCase):
    def setUp(self):
        for patcher in (patch.object(sys, 'path', [*sys.path, str(STUDY)]), patch.dict(tasks.EXTRA)):
            patcher.start()
            self.addCleanup(patcher.stop)
        tasks.register('naming')
        self.g7 = next(t for t in tasks.load('naming') if t.id == 'naming-4-a')

    def play(self, client, name, task, model, emit, *, ask=None, journal=None, **budget):
        with tempfile.TemporaryDirectory() as folder:
            return asyncio.run(drive(name, {'model': 'stub', 'plane': binding(ask), **budget}, task, model, emit, client=client,
                                     pool=POOL, gateway=None, journal_dir=journal or folder, run_id='attested', poll_interval=0))

    def test_the_record_is_the_same_with_fewer_steps(self):
        """Fault. The short path loses, adds or changes a row, or it still needs the host. Witness. The local driver record of a trial with
        Run and Send, and of G7 trials with groups (c5) and with c0. Verdict. The same rows and answers. The hub takes one step for
        each message and gets no release. A player takes three steps for each round. With the key `false` the hub needs more steps."""
        rounds, calls = 30, 600
        for name, players in (('cooperative', 0), ('naming:n20h3c5', 15), ('naming:n20h3c0', 20)):
            with self.subTest(arrangement=name), tempfile.TemporaryDirectory() as work:
                budget = dict(calls=calls, tokens=calls * 2400, messages=0) if players else dict(calls=8, tokens=8192, messages=1)
                task, model = (self.g7, majority) if players else (TASK, echo)
                made = glue.arrangement(name)(**budget) if players else getattr(arrangements, name)(**budget)
                expected, rows = [], []
                answers = asyncio.run(local_drive(made, task, stub(model), sandbox, expected.append))
                client = Kernel(POOL, real_adapter(work))
                self.assertEqual(self.play(client, name, task, model, rows.append, **budget), answers)
                self.assertEqual(ordered(rows), ordered(expected))
                run = client.runs['attested']
                peers = [body for kind, body in client.calls if kind == 'event' and '"kind":"peer"' in wire.encode(body).decode()]
                self.assertEqual(peers, [])
                if players:
                    steps = {agent: len(taken) for agent, taken in run['decisions'].items()}
                    self.assertEqual(steps.pop('hub'), 1 + rounds * players)
                    self.assertEqual({steps[f'p{i:02d}'] for i in range(20 - players, 20)}, {1 + 3 * rounds})

    def test_a_paid_record_does_not_change(self):
        """Fault. The short path changes a row or loses a cost. Witness. A trial through the gateway with the key false, true and missing.
        Verdict. The same rows, with replies and messages."""
        records = []
        for ask in (False, True, None):
            rows = []
            with tempfile.TemporaryDirectory() as journal:
                config = dict(model='provider/model', calls=12, tokens=28800, messages=0, plane=binding(ask))
                asyncio.run(drive('naming:n4h3c0', config, self.g7, None, rows.append, client=Kernel(POOL, real_adapter(None)), pool=POOL,
                                  gateway=Kernel.gateway, journal_dir=journal, run_id='paid', poll_interval=0))
            records.append(ordered(rows))
            self.assertTrue({'ModelReply', 'Message'} <= {row['type'] for row in rows}, {row['type'] for row in rows})
        self.assertEqual(records, records[:1] * 3)

    def test_only_the_value_false_keeps_the_path_through_the_controller(self):
        """Fault. A binding without the key uses the slow path, or false does not help an older kernel, which refuses the field.
        Witness. The registrations. Verdict. Each agent asks for the sender, unless the key is false."""
        for ask in (False, True, None):
            client = Kernel(POOL, real_adapter(None))
            self.play(client, 'naming:n4h3c0', self.g7, majority, [].append, ask=ask, calls=12, tokens=28800, messages=0)
            programs = [body['program'] for kind, body in client.calls if kind == 'register']
            self.assertEqual({program.get('message_sender') for program in programs}, {None if ask is False else True})

    def test_the_host_stops_a_trial_whose_message_differs_from_its_action(self):
        """Fault. The kernel gives the hub a message that no agent sent in this form. Witness. The action of the sender has another text.
        Verdict. The trial stops with an error and its run closes, also when the hub used the message before."""
        client, rows = Changed(POOL, real_adapter(None)), []
        with self.assertRaisesRegex(ValueError, 'peer observation mismatch'):
            self.play(client, 'naming:n4h3c0', self.g7, majority, rows.append, calls=12, tokens=28800, messages=0)
        self.assertEqual(client.runs['attested']['phase'], 'closed')
        self.assertNotIn('Submit', [row['type'] for row in rows if row['agent'] == 'hub'])

    def test_a_trial_does_not_end_or_stall_while_agents_use_messages(self):
        """Fault. An agent uses a message between two reads of the host and is idle again, so the host sees no change. Witness. Two agents
        that only exchange messages, after a stall. Verdict. The record of the local driver. The host checks also the last messages."""
        name, budget, expected, rows = 'test_attested:exchange', dict(calls=0, tokens=0, messages=0), [], []
        answers = asyncio.run(local_drive(exchange(**budget), TASK, stub(echo), sandbox, expected.append))
        self.assertEqual(answers, {'a': 'a answer', 'b': None, 'c': 'c answer'})
        self.assertEqual(self.play(Kernel(POOL, real_adapter(None)), name, TASK, echo, rows.append, **budget), answers)
        self.assertEqual(ordered(rows), ordered(expected))
        client = Changed(POOL, real_adapter(None))
        client.liar = 'b'
        with self.assertRaisesRegex(ValueError, 'peer observation mismatch'):
            self.play(client, name, TASK, echo, [].append, **budget)

    def test_a_message_behind_a_release_in_files_keeps_its_place(self):
        """Fault. A step consumes the files of a large reply, and its event is a peer message. The record then has the message before the
        actions of the reply, or a message that the agent did not use. Witness. A large draft and a large answer, with the key false and true.
        Verdict. The rows of the local driver."""
        for large, budget in (('draft', dict(calls=8, tokens=60000, messages=1)), ('answer', dict(calls=7, tokens=60000, messages=2))):
            def model(agent, prompt, large=large):
                text = echo(agent, prompt)
                last = 'Review and improve' in prompt
                return text + 'x' * 7900 if agent == 'solver-b' and not text.startswith('{') and last == (large == 'answer') else text
            expected = []
            asyncio.run(local_drive(arrangements.cooperative(**budget), TASK, stub(model), sandbox, expected.append))
            for ask in (False, True):
                with self.subTest(large=large, key=ask), tempfile.TemporaryDirectory() as work:
                    rows = []
                    client = Kernel(POOL, real_adapter(work))
                    self.play(client, 'cooperative', TASK, model, rows.append, ask=ask, **budget)
                    self.assertEqual(ordered(rows), ordered(expected))
                    self.assertTrue([1 for kind, _ in client.calls if kind == 'upload'], 'No release was in files.')

    def test_a_resumed_trial_checks_and_records_each_message_once(self):
        """Fault. A resume loses the messages, because no release has them. Witness. A trial that stops after its fifth message.
        Verdict. The resumed trial has the record of a trial with no stop."""
        class Kill(BaseException):
            pass

        budget = dict(calls=12, tokens=28800, messages=0)
        whole, seen, rows = [], [], []
        self.play(Kernel(POOL, real_adapter(None)), 'naming:n4h3c0', self.g7, majority, whole.append, **budget)

        def stop(row):
            seen.append(row['type'])
            if seen.count('Message') == 5:
                raise Kill
        client = Kernel(POOL, real_adapter(None))
        with tempfile.TemporaryDirectory() as journal:
            with self.assertRaises(Kill):
                self.play(client, 'naming:n4h3c0', self.g7, majority, stop, journal=journal, **budget)
            self.play(client, 'naming:n4h3c0', self.g7, majority, rows.append, journal=journal, **budget)
        self.assertEqual(ordered(rows), ordered(whole))


if __name__ == '__main__':
    unittest.main()
