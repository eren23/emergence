"""Fault, Witness, and Verdict describe each host-side scenario."""
import asyncio
import base64
import copy
import json
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from runtime_orchestrator import APIError, OutcomeUnknown
from runtime_orchestrator.authoring import (
    artifact, encode_output, finish, gateway, input_manifest, message, publication_receipt,
)

from lab_plane import wire

POOL = {'pool_id': 'lab-step-v1', 'pool_revision': 'r1', 'profile_revision': 'p1',
        'image': 'lab@sha256:' + '4' * 64, 'step_version': 2, 'progress_version': 1,
        'deadline_seconds': 15, 'cpu_millis': 1000}
CONFIG = {'model': 'stub', 'calls': 2, 'tokens': 8192, 'messages': 0}
TASK = SimpleNamespace(id='test', prompt='an answer', files={'example.txt': 'example'})

class Model:
    def __init__(self):
        args = wire.arguments('the prompt')
        self.request = {'run': 'trial', 'owner': 'solver', 'job': 'call-1', 'request_digest': wire.digest(args),
                        'action_id': 'a1', 'request_decision': 'd1', 'consuming_decision': 'd2',
                        'target': 'model', 'target_revision': 'r1', 'program_digest': 'b' * 64}
        self.rows = {
            'action': {'action_id': 'a1', 'decision_id': 'd1', 'status': 'delivered', 'reason': '',
                       'proposal': {'action_id': 'a1', 'kind': 'gateway', 'recipient': 'solver',
                                    'gateway': {'arguments': base64.b64encode(args).decode(), 'target_id': 'model',
                                                'target_revision': 'r1', 'maximum_exposure': {'tokens': 36000, 'micros': 50000}}}},
            'attempt': {'action_id': 'a1', 'attempt_id': 'gateway-a1', 'state': 'result', 'result_present': True,
                        'result_digest': 'a' * 64, 'target_id': 'model', 'target_revision': 'r1',
                        'settled_usage': {'tokens': 100, 'micros': 1000}, 'held_exposure': {'tokens': 0, 'micros': 0},
                        'accounting_state': 'terminal'},
            'decision': {'decision_id': 'd2', 'input': {'agent_id': 'solver', 'decision_id': 'd2',
                         'program_digest': 'b' * 64, 'event': {'event_id': 'a1', 'kind': wire.GATEWAY_RESULT,
                         'data': {'disposition': 'completed', 'text': 'the reply'}}}},
        }

    def action(self, *args):
        return self.rows['action']

    def gateway_attempt(self, *args):
        return self.rows['attempt']

    def decision(self, *args):
        return self.rows['decision']

    def publish(self, raw):
        """Publish raw as the artifact of action a1 of decision d1."""
        ref = dict(version=1, artifact_id='a1', size=len(raw), sha256=wire.digest(raw), media_type=wire.MEDIA)
        receipt = dict(version=1, event_id='pub', producer_agent='solver', decision_id='d1',
                       action_id='a1', action_index=0, ref=ref)
        self.rows['action'].update(
            proposal={'kind': 'artifact', 'action_id': 'a1', 'media_type': wire.MEDIA,
                      'artifact': {k: ref[k] for k in ('artifact_id', 'size', 'sha256')}},
            artifact_publication={'state': 'published', 'receipt': receipt})
        self.artifact_bytes = lambda *args: raw

def fake_step(step, *, read_file):
    state = step.state
    k = state['k']
    event, event_id = step.input['Event']['Kind'], step.input['Event']['ID']
    actions, manifest = [], None
    task_file = step.manifest['files'][0]
    if event == wire.START:
        prompt = json.loads(read_file(step.input_paths[wire.TASK]))['prompt']
        k['job'] = {'id': 'call-1', 'kind': 'model', 'request_digest': wire.digest(wire.arguments(prompt))}
        if k['mode'] == 'stub':
            actions = [artifact(wire.call('call-1', prompt), wire.MEDIA)]
        else:
            actions = [gateway(k['target'], k['revision'], wire.arguments(prompt), k['owner'],
                               maximum_tokens=k['tokens'], maximum_micros=k['max_micros'])]
    elif event == wire.GATEWAY_RESULT or (event == wire.PUBLISHED and k['job']):
        if event == wire.PUBLISHED:
            publication_receipt(step)
        k['queue'].append({'event': event_id, 'kind': 'model'})
    elif event == wire.EVIDENCE_READY:
        k['queue'].pop(0)
        k['release'] = step.event
        files = [task_file, {'path': wire.EVIDENCE, 'ref': step.event['evidence_ref']},
                 {'path': wire.RESPONSE, 'ref': step.event['payload_ref']}]
        manifest = input_manifest('lab', '1', '', files)
        actions = [message(k['owner'], wire.encode({'wake': k['job']['id']}))]
    elif event == wire.MESSAGE:
        released = json.loads(read_file(step.input_paths[wire.RESPONSE]))
        evidence = json.loads(read_file(step.input_paths[wire.EVIDENCE]))
        assert evidence['job'] == released['job'] == k['job']['id']
        assert evidence['source'].get('stub' if k['mode'] == 'stub' else 'action')
        k['release'] = k['job'] = None
        actions = [artifact(wire.answer(released['text']), wire.MEDIA), finish()]
    return encode_output(wire.encode(state), actions, next_input_manifest=manifest)

class HostTests(unittest.TestCase):
    def test_unknown_trace_preserves_the_fault_that_follows(self):
        from lab_plane.record import emit_rows
        observed = []
        emit_rows(observed.append, 'one', 0, [{'type': 'Unexpected'}, {'type': 'Fault', 'reason': 'invalid'}])
        self.assertEqual([(row['type'], row['seq']) for row in observed], [('Unexpected', 1), ('Fault', 2)])

    def test_journal_replays_same_bytes_and_creates_once(self):
        """Fault. Replies are lost. Witness. Reopen the journal. Verdict. Replay bytes and reconcile create."""
        from double import Kernel
        from lab_plane.journal import Journal, create_run

        client = Kernel(POOL, fake_step)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'trial.json'
            journal = Journal(path, 'trial')
            client.lose = 'create'
            budget, limits = {'tokens': 4, 'micros': 2}, {'version': 1, 'max_agents': 1}
            with self.assertRaises(OutcomeUnknown):
                create_run(client, journal, budget, limits)
            journal = Journal(path, 'trial')
            self.assertEqual(create_run(client, journal, budget, limits)['id'], 'trial')
            attempts = []

            def send(raw):
                stored = Journal(path, 'trial').data['operations']['op']  # What a resume reads.
                self.assertEqual(base64.b64decode(stored['request']), raw)
                attempts.append(raw)
                if len(attempts) == 1:
                    raise OutcomeUnknown()
                return {'ok': True}

            request = {'b': 1, 'a': 'ó'}
            with self.assertRaises(OutcomeUnknown):
                journal.perform('op', request, send)
            self.assertEqual(Journal(path, 'trial').perform('op', request, send), {'ok': True})
            self.assertEqual(attempts, [wire.encode(request)] * 2)
            self.assertEqual([name for name, _ in client.calls].count('create'), 1)

    def test_journal_compacts_only_on_confirmed_close(self):
        """Keep the log through a timeout. After close, recover all sections from one line and permit another append."""
        from lab_plane.controller import Controller
        from lab_plane.journal import Journal

        client = SimpleNamespace(inspect=lambda _: {'fenced': True, 'reserved': {}},
                                 retention=lambda _: {'phase': 'closing', 'cleanup_pending': False})
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'trial.json'
            journal = Journal(path, 'trial')
            journal.perform('close', b'raw', lambda _: {'accepted': True})
            journal.data['releases'] = {'one': {'body': 'λ'}}
            journal.save('releases', 'one')
            original = path.read_bytes()
            control = Controller(client, journal, 0)
            with patch('lab_plane.controller.time', SimpleNamespace(monotonic=iter([0, 121]).__next__)), self.assertRaises(TimeoutError):
                asyncio.run(control.close())
            self.assertEqual(path.read_bytes(), original)
            client.retention = lambda _: {'phase': 'closed', 'cleanup_pending': False}
            with patch('os.replace', side_effect=OSError):
                asyncio.run(control.close())
            self.assertEqual(path.read_bytes(), original)
            asyncio.run(control.close())
            self.assertEqual(path.read_bytes(), wire.encode(journal.data))
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            resumed = Journal(path, 'trial')
            self.assertEqual(resumed.request('close'), b'raw')
            resumed.perform('another', b'more', lambda _: 'ok')
            self.assertEqual(Journal(path, 'trial').data, resumed.data)

    def test_failed_journal_replace_preserves_the_log(self):
        """If the replace fails, reopen the original bytes. Leave no temporary file."""
        from lab_plane.journal import Journal

        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'trial.json'
            journal = Journal(path, 'trial')
            journal.perform('one', b'raw', lambda _: 'ok')
            original = path.read_bytes()
            with patch('os.replace', side_effect=OSError), self.assertRaises(OSError):
                journal.compact()
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(path.parent.iterdir()), [path])
            self.assertEqual(Journal(path, 'trial').data, journal.data)

    def test_journal_writes_grow_linearly(self):
        """Fault. Each save writes the whole journal again, so a trial with n changes writes about n^2 bytes (FOLLOWUPS 11: one G7
        trial on the kernel double took 185 s with the journal and 3 s without it). Witness. The bytes of each journal write over
        300 operations of 1 KB. Verdict. All writes together are at most 2 times the file, and a reopen gives the same data."""
        import io
        from lab_plane.journal import Journal
        written = []

        class Counted(io.FileIO):
            def write(self, data):
                written.append(len(data))
                return super().write(data)
        with tempfile.TemporaryDirectory() as directory, \
                patch('os.fdopen', lambda fd, mode: io.BufferedWriter(Counted(fd, mode.replace('b', '')))):
            path = Path(directory) / 'trial.json'
            journal = Journal(path, 'trial')
            for n in range(300):
                journal.perform(f'op-{n}', {'n': n, 'text': 'x' * 1000}, lambda raw: {'ok': len(raw)})
            self.assertLessEqual(path.stat().st_size, sum(written))  # Each byte of the file went through the meter.
            self.assertLessEqual(sum(written), 2 * path.stat().st_size, f'{len(written)} writes')
            self.assertEqual(Journal(path, 'trial').data, journal.data)

    def test_journal_drops_a_save_that_a_crash_cut(self):
        """Fault. A crash in the middle of a save leaves a part of it, and the resume cannot read the journal, or it reads a change
        that it did not make. Witness. A journal cut in the save of a response. Verdict. The reopen gives the data of the send,
        the operation goes again with the same bytes, and the next reopen gives the same data."""
        from lab_plane.journal import Journal
        with tempfile.TemporaryDirectory() as directory:
            path, sent = Path(directory) / 'trial.json', []
            journal = Journal(path, 'trial')
            journal.perform('a', {'n': 1}, lambda raw: {'ok': 1})
            journal.perform('b', {'n': 2}, lambda raw: sent.append(copy.deepcopy(journal.data)) or {'ok': 2})
            path.write_bytes(path.read_bytes()[:-5])
            journal = Journal(path, 'trial')
            self.assertEqual(journal.data, sent[0])
            self.assertEqual(journal.perform('b', {'n': 2}, lambda raw: sent.append(raw) or {'ok': 3}), {'ok': 3})
            self.assertEqual(sent[1], wire.encode({'n': 2}))
            self.assertEqual(Journal(path, 'trial').data, journal.data)

    def test_absent_unknown_create_is_never_reissued(self):
        """Fault. Create fails before acceptance. Witness. Inspect stays absent. Verdict. A second POST is refused."""
        from lab_plane.journal import Journal, create_run

        class LostCreate:
            base_url = 'http://test.invalid'
            count = 0

            def me(self):
                return {'organization_id': 'test'}

            def inspect(self, run):
                raise APIError(404, 'not_found')

            def create(self, *args, **kwargs):
                self.count += 1
                raise OutcomeUnknown()

        with tempfile.TemporaryDirectory() as directory:
            path, client = Path(directory) / 'trial.json', LostCreate()
            for _ in range(2):
                with self.assertRaises(OutcomeUnknown):
                    create_run(client, Journal(path, 'trial'), {'tokens': 1, 'micros': 1}, {'version': 1})
            self.assertEqual(client.count, 1)

    def test_model_checks_each_field(self):
        """Fault. Each ledger field is corrupted. Witness. Change one field at a time. Verdict. No payload."""
        from lab_plane.verify import model_response

        fixture = Model()
        source, raw = model_response(fixture, fixture.request)
        self.assertEqual(source['settled_usage'], {'tokens': 100, 'micros': 1000})
        self.assertEqual(json.loads(raw)['text'], 'the reply')
        bads = [
            ('action.status', 'pending'), ('action.action_id', 'old'), ('action.decision_id', 'old'),
            ('action.reason', 'observation_too_large'), ('action.proposal.action_id', 'old'),
            ('action.proposal.recipient', 'peer'), ('action.proposal.kind', 'message'),
            ('action.proposal.gateway.arguments', 'e30='), ('action.proposal.gateway.target_id', 'other'),
            ('action.proposal.gateway.target_revision', 'r2'),
            ('action.proposal.gateway.maximum_exposure', {'tokens': True, 'micros': 1000}),
            ('attempt.result_present', False), ('attempt.target_id', 'other'), ('attempt.target_revision', 'r2'),
            ('attempt.action_id', 'old'), ('attempt.attempt_id', 'old'), ('attempt.state', 'pending'),
            ('attempt.result_digest', 'bad'), ('attempt.settled_usage', None),
            ('attempt.settled_usage', {'tokens': True, 'micros': 1}),
            ('attempt.settled_usage', {'tokens': 36001, 'micros': 1}),
            ('attempt.settled_usage', {'tokens': 0, 'micros': 50001}),
            ('attempt.held_exposure', {'tokens': 100, 'micros': 500}), ('attempt.held_exposure', None),
            ('attempt.accounting_state', 'dispatched'), ('decision.decision_id', 'old'),
            ('decision.input.agent_id', 'peer'), ('decision.input.decision_id', 'old'),
            ('decision.input.program_digest', 'c' * 64), ('decision.input.event.event_id', 'old'),
            ('decision.input.event.kind', 'message'),
            ('decision.input.event.data', {'disposition': 'completed', 'text': True}),
            ('decision.input.event.data', {'disposition': 'completed', 'text': 'ok', 'selfscore': 1}),
            ('decision.input.event.data', {'version': 2, 'status': 'observation_too_large'}),
            ('decision.input.event.data', {'disposition': 'completed', 'text': 'x' * 8192}),
        ]
        for path, value in bads:
            with self.subTest(path=path, value=repr(value)[:90]):
                model = copy.deepcopy(fixture)
                row = model.rows
                *parents, field = path.split('.')
                for parent in parents:
                    row = row[parent]
                row[field] = value
                with self.assertRaises(ValueError):
                    model_response(model, model.request)

    def test_model_size_and_dispositions(self):
        """Fault. The provider sends no usable text. Witness. Both size reasons and failed statuses. Verdict. Safe payload."""
        from lab_plane.verify import model_response

        for data, reason in [
            ({'version': 2, 'status': 'observation_too_large', 'response_digest': 'd' * 64,
              'response_bytes': 9000}, 'observation_too_large'),
            ({'disposition': 'output_too_large'}, ''),
            ({'disposition': 'incomplete', 'text': 'discard'}, ''),
            ({'disposition': 'failed'}, ''),
        ]:
            with self.subTest(data=data):
                model = Model()
                model.rows['action']['reason'] = reason
                model.rows['decision']['input']['event']['data'] = data
                source, raw = model_response(model, model.request)
                payload = json.loads(raw)
                self.assertEqual(payload['text'], '')
                self.assertEqual(payload['tokens'], 100)
                self.assertEqual(source['disposition'], reason or data['disposition'])
                self.assertNotIn('disposition', payload)
                self.assertEqual(payload['limit'], 'size' if source['disposition'].endswith('large') else None)

    def test_peer_requires_declared_producer_and_bound_body(self):
        """Fault. A peer impersonates a sender. Witness. Delivered message and nomination. Verdict. Only the declared route passes."""
        from lab_plane.verify import peer_response

        model = Model()
        request = model.request
        request.update(peer='sender', peers=['sender'], job='peer-a1')
        body = json.loads(wire.peer('trial', 'sender', 'solver', 'hello'))
        model.rows['action']['proposal'] = {'kind': 'message', 'action_id': 'a1', 'recipient': 'solver', 'message': body}
        model.rows['decision']['input']['event'].update(kind=wire.MESSAGE, data=body)
        _, raw = peer_response(model, request)
        self.assertEqual(json.loads(raw)['sender'], 'sender')
        for key, value in [('run', 'elsewhere'), ('producer', 'stranger'), ('text', 'x' * 8192)]:
            changed = copy.deepcopy(model)
            changed.rows['action']['proposal']['message'][key] = value
            with self.assertRaises(ValueError):
                peer_response(changed, request)
        with self.assertRaises(ValueError):
            peer_response(model, dict(request, peers=[]))

    def test_publication_checks_actual_bytes(self):
        """Fault. Artifact bytes have the wrong digest. Witness. A same-length substitution. Verdict. Refuse the answer."""
        from lab_plane.verify import publication

        client = Model()
        client.publish(wire.answer('yes'))
        self.assertEqual(publication(client, 'trial', 'solver', 'a1', 'd1')[1]['answer'], 'yes')
        client.artifact_bytes = lambda *args: wire.answer('bye')
        with self.assertRaises(ValueError):
            publication(client, 'trial', 'solver', 'a1', 'd1')

    def test_a_settled_reply_over_a_limit_keeps_its_call_and_cost(self):
        """Fault. A settled reply meets the size or the token limit. The projection puts its use on the Limit row, and End,
        --json and --calls read only ModelReply rows, so the call and its cost disappear (audit item 8, bad cop M2).
        Witness. step_rows with 97 settled tokens and 1,200 microdollars, with and without a trace of the step. Then a local
        lab run whose driver emits the projected rows of two agents. Verdict. As in lab.drive, a ModelReply row with the use
        comes first and a Limit row without use follows. End, load and calls count each call and its cost."""
        from lab import results
        from lab.contract import CallModel, Start, encode
        from lab_plane.record import emit_rows, step_rows

        client = Model()
        client.publish(wire.trace([{'type': 'RunResult', 'output': 'ok', 'exit': 0, 'timed_out': False},
                                   {'type': 'Limit', 'kind': 'size'}, {'type': 'Submit', 'answer': ''}]))

        def project(limit, allowance, traced=False):
            payload = {'version': 1, 'kind': 'model', 'job': 'call-1', 'text': '' if limit else 'the reply', 'tokens': 97,
                       'micros': 1200, 'limit': limit, 'disposition': 'output_too_large' if limit else 'completed'}
            state = {'release': {'payload_ref': {'artifact_id': 'input-r'}}, 'used_tokens': 0, 'tokens': allowance}
            decision = {'decision_id': 'd1', 'input': {'event': {'kind': wire.MESSAGE}, 'state': {'k': state}},
                        'output': {'actions': [{'kind': 'artifact', 'action_id': 'a1'}] if traced else []}}
            return step_rows(client, 'trial', 'solver', decision, {'input-r': payload}, TASK.prompt)[0]

        cases = {'reply': project(None, 8192), 'size': project('size', 8192), 'tokens': project(None, 50),
                 'traced': project('size', 8192, traced=True)}
        for name, rows in cases.items():
            with self.subTest(case=name):
                usage = [(row['type'], row.get('tokens'), row.get('cost')) for row in rows if row['type'] in ('ModelReply', 'Limit')]
                self.assertEqual(usage, [('ModelReply', 97, .0012)] + [('Limit', None, None)] * (name != 'reply'))
        with self.subTest(case='traced order'):
            self.assertEqual([row['type'] for row in cases['traced']], ['RunResult', 'ModelReply', 'Limit', 'Submit'])

        from typing import get_args
        from lab.contract import AgentRow
        tags = {get_args(row.__annotations__['type'])[0]: row for row in get_args(AgentRow)}
        emitted = []
        for owner, name in (('solver-a', 'size'), ('solver-b', 'tokens')):
            emit_rows(emitted.append, owner, 0, [encode(Start(TASK.prompt)), encode(CallModel('p')), *cases[name]])
        for item in emitted:
            schema = tags[item['type']]
            self.assertLessEqual(schema.__required_keys__, item.keys())
            self.assertLessEqual(item.keys(), schema.__required_keys__ | schema.__optional_keys__)
        with tempfile.TemporaryDirectory() as directory:
            file, out = Path(directory) / 'e.toml', Path(directory) / 'run'
            file.write_text('name = "m2"\nmodel = "stub"\ntask_modules = ["my_tasks"]\ntasks = ["my_tasks-1"]\narrangements = ["independent"]\n'
                            'repeats = 1\ncalls = 8\ntokens = 36000\nmessages = 1\n')
            (file.parent / 'my_tasks.py').write_text((Path(__file__).resolve().parents[1] / 'examples/external/my_tasks.py').read_text())
            argv = ['run', str(file), '--profile', 'local', '--out', str(out)]
            script = (f'import json\nfrom lab import glue\n'
                      f'async def drive(arrangement, task, call, box, emit, *rest):\n'  # rest: the reply limit of glue.
                      f'    for row in json.loads({json.dumps(emitted)!r}):\n        emit(row)\n'
                      f'    return dict.fromkeys(arrangement.agents)\n'
                      f'glue.drive = drive\nfrom lab.__main__ import main\nraise SystemExit(main({argv!r}))\n')
            result = subprocess.run([sys.executable, '-B', '-c', script], cwd=Path(__file__).resolve().parents[1],
                                    capture_output=True, text=True, timeout=300)
            self.assertEqual(result.returncode, 0, result.stderr)
            path = next((out / 'trials').glob('*.jsonl'))
            lines = path.read_text().splitlines()
            done = results.load(out)[0]
            path.write_text('\n'.join(lines[:-1]) + '\n')  # Without End, load reads the ModelReply rows of the attempt.
            flight = results.load(out)[0]
            with self.subTest(output='End, load done, load in flight'):
                totals = [(row['tokens'], row['cost']) for row in (json.loads(lines[-1]), done, flight)]
                self.assertEqual(totals, [(194, .0024)] * 3)
            with self.subTest(output='calls'):
                found = [(row['agent'], row['tokens'], row['cost']) for row in results.calls(out)]
                self.assertEqual(found, [('solver-a', 97, .0012), ('solver-b', 97, .0012)])

    def run_trial(self, program, config=None, model=None):
        from double import Kernel
        from lab_plane.trial import drive

        rows = []
        client = Kernel(POOL, program)
        with tempfile.TemporaryDirectory() as directory:
            answers = asyncio.run(drive('single', config or CONFIG, TASK, model or (lambda agent, prompt: prompt.upper()),
                                        rows.append, client=client, pool=POOL, gateway=getattr(client, 'gateway', None),
                                        journal_dir=directory, run_id='trial', poll_interval=0))
        return answers, rows, client

    def test_the_trial_time_comes_from_the_binding(self):
        """Fault. A G7 trial on the kernel needs about 2 h, and the run and the host end each trial at 600 s. Witness. A stub trial
        without trial_seconds and with trial_seconds 7200 in the binding. Verdict. The run limit duration_seconds and the deadline
        in the journal are 600 s and 7200 s after the start."""
        from double import Kernel
        from lab_plane.journal import Journal
        from lab_plane.trial import drive

        for plane, seconds in (({}, 600), ({'trial_seconds': 7200}, 7200)):
            with self.subTest(seconds=seconds), tempfile.TemporaryDirectory() as directory:
                client, start = Kernel(POOL, fake_step), time.time()
                asyncio.run(drive('single', dict(CONFIG, plane=plane), TASK, lambda agent, prompt: prompt.upper(), [].append,
                                  client=client, pool=POOL, gateway=None, journal_dir=directory, run_id='trial', poll_interval=0))
                deadline = Journal(Path(directory) / 'trial.json', 'trial').data['deadline']
                self.assertEqual(client.runs['trial']['limits']['duration_seconds'], seconds)
                self.assertAlmostEqual(deadline - start, seconds, delta=5)

    def test_stalled_once(self):
        """Fault. The agent stays idle after the stall. Witness. Event journal and rows. Verdict. One stall and no answer."""
        def idle(step, *, read_file):
            return encode_output(step.state_bytes, [])

        answers, rows, client = self.run_trial(idle)
        self.assertEqual(answers, {'solver-a': None})
        self.assertEqual([body['kind'] for name, body in client.calls if name == 'event'], ['start', wire.STALLED])
        self.assertEqual([row['kind'] for row in rows if row['type'] == 'Limit'], ['stalled'])

    def test_blocked_ends_with_cancel_and_close(self):
        """Fault. The step is blocked. Witness. Run commands and fault row. Verdict. Close and return no answer."""
        def blocked(step, *, read_file):
            raise ValueError('invalid step')

        answers, rows, client = self.run_trial(blocked)
        self.assertEqual(answers, {'solver-a': None})
        self.assertEqual(client.runs['trial']['phase'], 'closed')
        self.assertEqual([body['kind'] for name, body in client.calls if name == 'command'][-2:],
                         ['cancel', 'close_for_retention'])
        self.assertTrue(any(row['type'] == 'Fault' and row['platform'] and 'blocked' in row['reason'] for row in rows))

    def test_journal_identifies_the_refused_upload_after_restart(self):
        from lab_plane.journal import Journal

        def refuse(_):
            raise APIError(429, 'exhausted')

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'trial.json'
            journal = Journal(path, 'trial')
            key = 'release-example-evidence'
            with self.assertRaises(APIError):
                journal.perform(key, b'body', refuse)
            saved = Journal(path, 'trial')
            self.assertEqual(saved.data['operations'][key]['failure'],
                             {'class': 'APIError', 'status': 429, 'code': 'exhausted'})
            self.assertNotIn('response', saved.data['operations'][key])
            self.assertEqual(saved.perform(key, b'body', lambda raw: len(raw)), 4)

    def test_quota_failure_survives_slow_cleanup(self):
        from double import Kernel
        from lab_plane.controller import Controller
        with patch.object(Kernel, 'upload_input', side_effect=APIError(429, 'exhausted')), \
                patch.object(Controller, 'close', side_effect=TimeoutError('pending')) as close, \
                self.assertRaises(APIError) as raised:
            self.run_trial(fake_step)
        close.assert_awaited_once()
        self.assertEqual(raised.exception.code, 'exhausted')
        self.assertIsInstance(raised.exception.__cause__, TimeoutError)

    def test_a_slow_close_keeps_the_answers_for_the_final_sweep(self):
        """Fault. The kernel cleans up slowly after a complete trial, and the close times out. Witness. A close that raises TimeoutError.
        Verdict. The answer stays, the run is fenced, and its close stays for cancel_runs in the final sweep of lab run."""
        from lab_plane.controller import Controller
        with patch.object(Controller, 'close', side_effect=TimeoutError('run cleanup or settlement is still pending')):
            answers, rows, client = self.run_trial(fake_step)
        self.assertEqual(answers, {'solver-a': 'AN ANSWER'})
        commands = [body['kind'] for name, body in client.calls if name == 'command']
        self.assertEqual((commands[-1], 'close_for_retention' in commands), ('cancel', False))

    def test_stub_release_and_paid_gateway_record(self):
        """Fault. Release could skip the grant or miscount use. Witness. Both model routes. Verdict. Ordered rows and settled cost."""
        for mode, expected, tokens, cost in [('stub', 'AN ANSWER', 1, None), ('provider/model', 'AN ANSWER', 3, .000007)]:
            with self.subTest(mode=mode):
                answers, rows, client = self.run_trial(fake_step, dict(CONFIG, model=mode))
                self.assertEqual(answers, {'solver-a': expected})
                self.assertEqual([row['type'] for row in rows], ['Start', 'CallModel', 'ModelReply', 'Submit'])
                self.assertEqual([row['seq'] for row in rows], [1, 2, 3, 4])
                self.assertEqual((rows[2]['text'], rows[2]['tokens'], rows[2]['cost']), (expected, tokens, cost))
                self.assertEqual(sum(name == 'grant' for name, _ in client.calls), 3)
                self.assertEqual(sum(name == 'upload' for name, _ in client.calls), 3)

    def test_trace_rows_replace_a_step_projection(self):
        """Fault. A trace repeats a projected action. Witness. Start and Submit share a trace. Verdict. Emit each once."""
        def traced(step, *, read_file):
            trace = [{'type': 'Start', 'task': TASK.prompt}, {'type': 'Run', 'command': 'echo ok', 'files': {}},
                     {'type': 'RunResult', 'output': 'ok', 'exit': 0, 'timed_out': False}, {'type': 'Submit', 'answer': 'ok'}]
            return encode_output(step.state_bytes, [artifact(wire.answer('ok'), wire.MEDIA),
                                                    artifact(wire.trace(trace), wire.MEDIA), finish()])

        answers, rows, _ = self.run_trial(traced)
        self.assertEqual(answers, {'solver-a': 'ok'})
        self.assertEqual([row['type'] for row in rows], ['Start', 'Run', 'RunResult', 'Submit'])

    def test_release_resumes_after_the_wake_was_accepted(self):
        """Fault. The wake response is lost. Witness. Restart with a different stub. Verdict. Only the original reply is used."""
        from double import Kernel
        from lab_plane.trial import drive

        client = Kernel(POOL, fake_step)
        sent = client.sent

        def lose_wake(kind, body, result):
            if kind == 'event' and body['kind'] == wire.EVIDENCE_READY and client.lose is None:
                client.lose = 'event'
                client.sent = sent
            return sent(kind, body, result)

        client.sent = lose_wake
        with tempfile.TemporaryDirectory() as directory:
            def trial(stub):
                return asyncio.run(drive('single', CONFIG, TASK, stub, lambda row: None, client=client, pool=POOL,
                                         gateway=None, journal_dir=directory, run_id='trial', poll_interval=0))

            with self.assertRaises(OutcomeUnknown):
                trial(lambda owner, prompt: 'original')
            self.assertEqual(trial(lambda owner, prompt: 'replacement'), {'solver-a': 'original'})
        wakes = [body for name, body in client.calls if name == 'event' and body['kind'] == wire.EVIDENCE_READY]
        self.assertEqual(len(wakes), 2)
        self.assertEqual(wakes[0], wakes[1])

    def test_profile_exports_pinned_pool_and_local_stub(self):
        """Fault. Deployment entries could diverge. Witness. Build both views. Verdict. Same pinned pool and no gateway."""
        from lab_plane.profile import deployment_entries, gateway_entry, pool_entry

        config = dict(CONFIG, plane={'image': POOL['image'], 'provider_binding': '8' * 64})
        public = pool_entry(config)
        deployment = deployment_entries(config)
        self.assertEqual(public['maximum_exposure'], {'tokens': 0, 'micros': 1})
        self.assertEqual(deployment['pools'][0]['maximum_exposure'], {'Tokens': 0, 'Micros': 1})
        self.assertEqual(deployment['pools'][0]['image'], public['image'])
        self.assertEqual(deployment['gateways'], [])
        binding = dict(id='model', revision='r1', model_revision='r1', provider='vendor', input_micros=1, output_micros=1)
        paid = dict(config, model='openrouter/vendor/model', plane=dict(config['plane'], gateway=binding, organizations=['test']))
        self.assertEqual(gateway_entry(paid)['OpenRouter']['Model'], 'vendor/model')
