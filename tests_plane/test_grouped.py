"""Check the G7 release boundary with synthetic proofs and the real stub adapter."""

import asyncio
import base64
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, Mock, patch

from double import Kernel
from test_adapter import ref
from test_host import POOL, TASK
from test_integration import STUDY, real_adapter, per_agent
from lab import tasks
from lab.local import majority
from lab_plane import adapter, record, wire
from lab_plane.controller import Controller
from lab_plane.trial import drive
from runtime_orchestrator import OutcomeUnknown


class GroupedRelease(unittest.TestCase):
    def test_trace_does_not_repeat_messages(self):
        state = {'release': {'peers': [{'payload_ref': {'artifact_id': key}} for key in ('one', 'two')]}}
        decision = {
            'decision_id': 'd',
            'input': {'state': {'k': state}, 'event': {'kind': wire.MESSAGE}},
            'output': {'actions': [{'kind': 'artifact', 'action_id': 'a'}]},
        }
        payloads = {key: dict(kind='peer', sender=key, text=key) for key in ('one', 'two')}
        trace = [dict(type='Message', sender=key, text=key) for key in payloads] + [dict(type='Fault')]
        client = Mock()
        client.action.return_value = {'status': 'delivered'}
        with patch.object(record, 'publication', return_value=(None, {'kind': wire.TRACE, 'rows': trace})):
            rows, _ = record.step_rows(client, 'run', 'hub', decision, payloads, '')
        self.assertEqual(rows, trace)

    def test_protocol_and_prefix(self):
        peers = [dict(kind='peer', sender=f'p{i:02d}') for i in range(10)]
        state = dict(owner='hub', mode='stub', arrangement='naming:n20h3c0', queue=peers)
        self.assertFalse(wire.peer_prefix(state), 'An older image needs the original release format.')
        state['grouped_peers'] = True
        self.assertEqual(wire.peer_prefix(state), peers[:7])
        for overrides in [
            dict(owner='p00'),
            dict(mode='gateway'),
            dict(arrangement='single'),
            dict(queue=[peers[0], peers[0]]),
            dict(queue=[peers[0], dict(kind='model')]),
        ]:
            self.assertFalse(wire.peer_prefix({**state, **overrides}))

    def test_require_proof_for_each_peer_in_order(self):
        state = dict(
            run='demo',
            owner='hub',
            grouped_peers=True,
            mode='stub',
            arrangement='naming:n20h3c0',
            queue=[],
            peers=['p01', 'p02'],
        )
        pairs, files = [], {}
        for i, sender in enumerate(state['peers']):
            eid = f'event-{i}'
            job = 'peer-' + eid
            digest = wire.digest(sender.encode())
            state['queue'].append(dict(sender=sender, event=eid, request_digest=digest, kind='peer'))
            raw = wire.response('peer', job, text=sender, sender=sender)
            payload = ref(raw, 'input-' + sender)
            proof = wire.evidence('demo', 'hub', job, digest, 'peer', payload, {'action': eid})
            evidence = ref(proof, 'input-proof-' + sender)
            pairs.append(dict(evidence_ref=evidence, payload_ref=payload))
            suffix = str(i) if i else ''
            files['/work/inputs/' + wire.EVIDENCE + suffix] = proof
            files['/work/inputs/' + wire.RESPONSE + suffix] = raw
        state['release'] = dict(peers=pairs)
        refs = adapter._inputs(state, state['release'])
        for invalid in [[], pairs[:1], pairs * 4, [pairs[0], dict(payload_ref=payload)]]:
            with self.assertRaises(ValueError):
                adapter._inputs(state, dict(peers=invalid))
        damaged = {**files, '/work/inputs/' + wire.EVIDENCE + '1': b'changed'}
        with self.assertRaisesRegex(ValueError, 'byte identity'):
            adapter._consume_all({**state, 'queue': state['queue'][:]}, refs, damaged.__getitem__)
        swapped = dict(peers=pairs[::-1])
        wrong = adapter._inputs(state, swapped)
        flipped = {p[:-1] if p.endswith('1') else p + '1': v for p, v in files.items()}
        with self.assertRaisesRegex(ValueError, 'job binding'):
            adapter._consume_all({**state, 'release': swapped}, wrong, flipped.__getitem__)
        # The same rules hold for a group inside its event.
        carried = [dict(evidence={**wire.decode(files['/work/inputs/' + wire.EVIDENCE + s], 8192), 'payload_ref': wire.identity(raw)},
                        payload=wire.decode(raw, 8192)) for s in ('', '1') for raw in [files['/work/inputs/' + wire.RESPONSE + s]]]

        def consume(items):
            return adapter._consume_all({**state, 'queue': state['queue'][:], 'release': dict(peers=items)}, {}, None)
        self.assertEqual([msg.text for msg, _ in consume(carried)], state['peers'])
        for wrong_group, why in [(carried[::-1], 'job binding'), (carried[:1], 'pending G7'), ([carried[0], pairs[1]], ''),
                                 ([carried[0], {**carried[1], 'payload': carried[0]['payload']}], 'payload_ref binding')]:
            with self.assertRaisesRegex((ValueError, KeyError), why):
                consume(wrong_group)
        # A later arrival must not invalidate the first two proofs.
        state['queue'].append(dict(state['queue'][0]))
        deliveries = adapter._consume_all(state, refs, files.__getitem__)
        self.assertEqual([msg.text for msg, _ in deliveries], state['peers'])
        self.assertEqual([r['sender'] for r in state['queue']], ['p01'])


class GroupSize(unittest.IsolatedAsyncioTestCase):
    async def test_a_group_too_large_for_one_event_uses_files(self):
        """Fault: a group above the event limit stops the trial. Witness: two messages of 2,000 and of 4,000 bytes.
        Verdict: the event has the small group, and it has only the references of the large group."""
        for size, key in ((2000, 'payload'), (4000, 'payload_ref')):
            control = Controller(Mock(), Mock(run='run'), 0)
            items = [[name, dict(owner='hub', kind='peer', job=name, request_digest='', source={}, revision=1,
                                 payload=base64.b64encode(wire.response('peer', name, sender=name, text='x' * size)).decode())] for name in ('one', 'two')]
            with (self.subTest(size=size), patch.object(control, 'event') as event, patch.object(control, 'grant') as grant,
                  patch.object(control, 'upload', AsyncMock(side_effect=lambda name, raw, _: ref(raw, 'input-' + name)))):
                pairs = await control.release('group', dict(kind='peers', owner='hub', revision=1, inline=True, items=items))
                self.assertEqual([key in pair for pair in pairs], [True, True])
                self.assertEqual(event.call_args[0][-1], {'peers': pairs})
                self.assertEqual(grant.call_count, 4 * (key == 'payload_ref'))


def old_image(step):
    """An image from before the release in its event. Its adapter does not set the mark `inline`."""
    def run(request, *, read_file):
        out = wire.decode(step(request, read_file=read_file), 400000)
        state = wire.decode(base64.b64decode(out['State']), 400000)
        state['k'].pop('inline', None)
        return wire.encode({**out, 'State': base64.b64encode(wire.encode(state)).decode()})
    return run


class Interrupt(Kernel):
    def __init__(self, fail, old):
        self.fail = fail
        self.lost = False
        self.grants = 0
        super().__init__(POOL, old_image(real_adapter(None)) if old else real_adapter(None))

    def grant_input(self, run, operation_id, idempotency_key, expected_revision, agent, ref, *, allow):
        if agent == 'hub' and operation_id.endswith('-payload-grant'):
            self.grants += 1
            if self.grants == 2 and self.fail == 'grant':
                self.lose = 'grant'
                self.lost = True
        return super().grant_input(run, operation_id, idempotency_key, expected_revision, agent, ref, allow=allow)

    def submit_event(self, run, owner, event):
        if 'peers' in event['data'] and self.fail == 'wake' and not self.lost:
            self.lose = 'event'
            self.lost = True
        return super().submit_event(run, owner, event)


class Recovery(unittest.TestCase):
    def play(self, fail, old):
        client = Interrupt(fail, old)
        config = dict(model='stub', calls=60, tokens=144000, messages=0, plane={'message_sender': False})  # Only this path has groups.
        rows = []
        with tempfile.TemporaryDirectory() as journal:

            def attempt():
                return asyncio.run(
                    drive(
                        'naming:n20h3c5',
                        config,
                        self.task,
                        majority,
                        rows.append,
                        client=client,
                        pool=POOL,
                        gateway=None,
                        journal_dir=journal,
                        run_id='resume',
                        poll_interval=0,
                    )
                )

            if fail:
                with self.assertRaises(OutcomeUnknown):
                    attempt()
                self.assertTrue(client.lost)
                rows.clear()
            answers = attempt()
        result = client.runs['resume']
        self.assertEqual(result['phase'], 'closed')
        self.assertTrue(answers['hub'])
        self.assertLess(len(result['decisions']['hub']), 1 + (3 if old else 2) * 15 * 3)
        return answers, per_agent(rows), len(result['blobs']), len(result['grants'])

    def test_restart_after_committed_write(self):
        with patch.object(sys, 'path', [*sys.path, str(STUDY)]), patch.dict(tasks.EXTRA):
            tasks.register('naming')
            self.task = next(t for t in tasks.load('naming') if t.id == 'naming-4-a')
            new, old = self.play(None, False), self.play(None, True)
            self.assertEqual(new[:2], old[:2], 'The form of a release changed the record.')
            self.assertLess(new[2:], old[2:])
            for failure, image, reference in (('wake', False, new), ('wake', True, old), ('grant', True, old)):
                with self.subTest(failure=failure, old_image=image):
                    self.assertEqual(self.play(failure, image), reference)

    def test_the_form_of_a_release_does_not_change_the_paid_record(self):
        """Fault: the short form loses the cost or the disposition of a paid reply. Witness: one gateway trial of an old and a new image.
        Verdict: the same rows, and each ModelReply row has the settled cost and the disposition."""
        records = []
        for old in (False, True):
            client, rows = Interrupt(None, old), []
            with tempfile.TemporaryDirectory() as journal:
                asyncio.run(drive('single', dict(model='provider/model', calls=2, tokens=8192, messages=0), TASK, None, rows.append,
                                  client=client, pool=POOL, gateway=Kernel.gateway, journal_dir=journal, run_id='paid', poll_interval=0))
            records.append(per_agent(rows))
            replies = [row for row in rows if row['type'] == 'ModelReply']
            self.assertTrue(replies)
            self.assertEqual({(row['cost'], row['disposition']) for row in replies}, {(0.000007, 'completed')})
        self.assertEqual(*records)
