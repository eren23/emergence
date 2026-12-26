"""Drive the pod adapter with real step/v2 envelopes."""
import base64
import io
import json
import runpy
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from runtime_orchestrator.authoring import input_manifest

from lab import arrangements, contract as c
from lab_plane import wire as w

OWNER, PEER, RUN = 'solver-a', 'solver-b', 'trial'
TASK_FILES = {'public.txt': 'task data'}
TASK = w.encode({'prompt': 'TASK', 'files': TASK_FILES})

def b64(raw):
    return base64.b64encode(raw).decode('ascii')

def unb64(value):
    return json.loads(base64.b64decode(value))

def ref(raw, identity):
    return {'version': 1, 'artifact_id': identity, 'sha256': w.digest(raw), 'size': len(raw), 'media_type': w.MEDIA}

TASK_REF = ref(TASK, 'input-task')

def initial(name='single', **overrides):
    seed = getattr(arrangements, name)().agents[OWNER]
    return {'lab': seed.state, 'k': {'v': 1, 'owner': OWNER, 'run': RUN, 'arrangement': name,
            'peers': list(seed.peers), 'mode': 'stub', 'target': 'model', 'revision': 'v1', 'max_micros': 100,
            'calls': seed.calls, 'tokens': seed.tokens, 'used_calls': 0, 'used_tokens': 0, 'limited': False,
            'phase': 'start', 'queue': [], 'job': None, 'release': None, 'pending_run': None, **overrides}}

def step_input(state, kind, data, files, event_id='event', receipt=None, sender=None):
    manifest = input_manifest('lab', '1', 'lab inputs', [{'path': name, 'ref': item} for name, item in files.items()])
    info = {'Version': 2, 'AgentID': OWNER, 'State': None, 'InputManifest': b64(manifest),
            'Event': {'ID': event_id, 'Kind': kind, 'Data': None}}
    if receipt is not None:
        info['PublicationReceipt'] = b64(w.encode(receipt))
    if sender is not None:
        info['MessageSender'] = sender
    return w.encode({'Input': info, 'State': b64(w.encode(state)), 'Event': b64(w.encode(data))})

class AdapterTests(unittest.TestCase):
    def setUp(self):
        from lab_plane import adapter
        self.adapter = adapter

    def invoke(self, state, kind=w.START, data=None, *, event_id='event', receipt=None, sender=None,
               files=None, blobs=None, arrangement=None, **kwargs):
        files = {w.TASK: TASK_REF, **(files or {})}
        blobs = {w.TASK: TASK, **(blobs or {})}
        raw = step_input(state, kind, data, files, event_id, receipt, sender)
        options = {} if arrangement is None else {'arrangement': arrangement}
        return json.loads(self.adapter.step(raw, read_file=lambda path: blobs[path.removeprefix('/work/inputs/')],
                                            **options, **kwargs))

    def bodies(self, output):
        return [unb64(a['Content']) for a in output['Output']['Actions'] if a['Kind'] == 'artifact']

    def types(self, output):
        return [a['Kind'] for a in output['Output']['Actions']]

    def trace(self, output):
        rows, = [body['rows'] for body in self.bodies(output) if body['kind'] == w.TRACE]
        self.assertEqual(len({row['seq'] for row in rows}), len(rows))
        return rows

    def fault(self, output, pattern):
        self.assertEqual(self.types(output), ['artifact', 'finish'])
        last = self.trace(output)[-1]
        self.assertEqual(last['type'], 'Fault')
        self.assertRegex(last['reason'], pattern)

    def manifest(self, output):
        return {row['path']: row['ref'] for row in unb64(output['Output']['next_input_manifest'])['files']}

    def get_call(self, mode='gateway', **state_fields):
        out = self.invoke(initial('cooperative', mode=mode, **state_fields))
        return out, unb64(out['State'])

    def publication(self, state, body, action_id='artifact-1'):
        receipt = {'version': 1, 'event_id': 'publication', 'producer_agent': OWNER,
                   'decision_id': 'decision-1', 'action_id': action_id, 'action_index': 0, 'ref': ref(body, action_id)}
        out = self.invoke(state, w.PUBLISHED, receipt, event_id='publication', receipt=receipt)
        self.assertEqual(self.types(out), [])
        return unb64(out['State'])

    def model_nomination(self, mode='gateway'):
        call, state = self.get_call(mode)
        if mode == 'stub':
            return self.publication(state, w.encode(self.bodies(call)[0])), {'stub': 'artifact-1'}
        nominated = self.invoke(state, w.GATEWAY_RESULT, {'text': 'unverified'}, event_id='gateway-1')
        return unb64(nominated['State']), {'action': 'gateway-1'}

    def release(self, state, payload, source, *, job=None, evidence_fields=None):
        job = state['k']['job'] if job is None else job
        payload_ref = ref(payload, 'input-response')
        evidence = json.loads(w.evidence(RUN, OWNER, job['id'], job['request_digest'], job['kind'], payload_ref, source))
        evidence.update(evidence_fields or {})
        evidence = w.encode(evidence)
        refs = {'evidence_ref': ref(evidence, 'input-evidence'), 'payload_ref': payload_ref}
        return refs, {w.EVIDENCE: evidence, w.RESPONSE: payload}

    def carry(self, state, payload, source, *, evidence_fields=None):
        """The release as one event, with the payload in it."""
        refs, blobs = self.release(state, payload, source, evidence_fields={'payload_ref': w.identity(payload), **(evidence_fields or {})})
        return {'evidence': json.loads(blobs[w.EVIDENCE]), 'payload': json.loads(payload)}

    def ready(self, state, refs):
        out = self.invoke(state, w.EVIDENCE_READY, refs)
        self.assertEqual(self.types(out), ['message'])
        self.assertEqual(out['Output']['Actions'][0]['Recipient'], OWNER)
        self.assertEqual(self.manifest(out), {w.TASK: TASK_REF, w.EVIDENCE: refs['evidence_ref'], w.RESPONSE: refs['payload_ref']})
        self.assertEqual(unb64(out['State'])['k']['release'], refs)
        return unb64(out['State']), unb64(out['Messages'][0])

    def wake(self, state, wake, refs, blobs, **kwargs):
        return self.invoke(state, w.MESSAGE, wake, files={w.EVIDENCE: refs['evidence_ref'], w.RESPONSE: refs['payload_ref']},
                           blobs=blobs, **kwargs)

    def model_payload(self, **fields):
        return w.response('model', 'call-1', **{'text': 'not JSON', 'tokens': 1, 'micros': 0, 'limit': None, **fields})

    def test_start_and_arrangement_selection(self):
        """Fault: the wrong step runs or sees unchecked task data. Witness: all three envelope names.
        Verdict: each registered arrangement gets Start with the verified prompt."""
        for name in ('single', 'independent', 'cooperative'):
            with self.subTest(name=name):
                factory = getattr(arrangements, name)
                seed = initial(name)
                with patch.object(arrangements, name, wraps=factory) as selected:
                    out = self.invoke(seed)
                selected.assert_called_once_with(calls=seed['k']['calls'], tokens=seed['k']['tokens'])
                state = unb64(out['State'])
                self.assertEqual(state['k']['arrangement'], name)
                self.assertEqual(state['lab']['task'], 'TASK')
        self.fault(self.invoke(initial(), blobs={w.TASK: TASK.replace(b'TASK', b'FAKE')}), 'task')

    def test_a_module_arrangement_gets_the_experiment_budget_and_its_digest(self):
        """Fault: the pod makes a MODULE:FUNCTION arrangement with the budget of one agent, or runs a module that differs from the
        module of the host, or a module that is not in the image. Witness: a module that records its budget, once with the digest of its
        file and once with another digest, and a name with no module. Verdict: the step makes it with the budget of the experiment,
        and Start reaches its step. The other digest and the missing module give a Fault, and the module is not imported."""
        import sys
        import tempfile
        source = ("from lab import arrangements\nSEEN = []\n\ndef make(**budget):\n    SEEN.append(budget)\n"
                  "    return arrangements.single(calls=budget['calls'], tokens=budget['tokens'])\n")
        budget = {'calls': 9, 'tokens': 999, 'messages': 2}
        with tempfile.TemporaryDirectory() as folder, patch.object(sys, 'path', [*sys.path, folder]), patch.dict(sys.modules):
            for name in ('plane_good', 'plane_bad'):
                Path(folder, name + '.py').write_text(source)
            out = self.invoke(initial(arrangement='plane_good:make', budget=budget, module=w.digest(source.encode())))
            self.assertEqual(sys.modules['plane_good'].SEEN, [budget])
            self.assertEqual(unb64(out['State'])['lab']['task'], 'TASK')
            self.fault(self.invoke(initial(arrangement='plane_bad:make', budget=budget, module='0' * 64)), 'module digest')
            self.assertNotIn('plane_bad', sys.modules)
            self.fault(self.invoke(initial(arrangement='plane_missing:make', budget=budget, module='0' * 64)), 'module plane_missing is not in the image')

    def test_stub_call(self):
        """Fault: stub mode invokes a gateway. Witness: an initial CallModel.
        Verdict: a call artifact binds the exact prompt to call-1 and charges one call."""
        out, state = self.get_call('stub')
        self.assertEqual(self.types(out), ['artifact'])
        prompt = 'TASK' + arrangements.FIRST
        self.assertEqual(self.bodies(out), [json.loads(w.call('call-1', prompt))])
        self.assertEqual(state['k']['job']['request_digest'], w.digest(w.arguments(prompt)))
        self.assertEqual(state['k']['used_calls'], 1)

    def test_gateway_call(self):
        """Fault: gateway gets extra arguments or the wrong target. Witness: a gateway start.
        Verdict: only input is sent, with the registered recipient, target, revision and remaining exposure."""
        out, state = self.get_call(used_tokens=100)
        self.assertEqual(self.types(out), ['gateway'])
        action, = out['Output']['Actions']
        self.assertEqual(action['Recipient'], OWNER)
        self.assertEqual(action['Gateway'], {'arguments': b64(w.arguments('TASK' + arrangements.FIRST)),
                         'target_id': 'model', 'target_revision': 'v1',
                         'maximum_exposure': {'tokens': state['k']['tokens'] - 100, 'micros': 100}})

    def test_gateway_and_peer_events_nominate(self):
        """Fault: raw kernel data reaches the lab. Witness: unverified gateway and message data.
        Verdict: they add nominations and neither invokes the lab step."""
        for kind, expected, body in ((w.GATEWAY_RESULT, 'model', {'text': 'unverified'}),
                                    (w.MESSAGE, 'peer', json.loads(w.peer(RUN, PEER, OWNER, 'raw')))):
            with self.subTest(kind=kind):
                state = initial('cooperative', mode='gateway')
                spy = Mock(side_effect=AssertionError('unexpected lab event'))
                out = self.invoke(state, kind, body, arrangement=spy)
                self.assertEqual(self.types(out), [])
                spy.assert_not_called()
                nomination, = unb64(out['State'])['k']['queue']
                self.assertEqual((nomination['event'], nomination['kind']), ('event', expected))
                if kind == w.MESSAGE:
                    self.assertEqual(nomination['sender'], PEER)
                    self.assertNotIn('raw', repr(nomination))

    def test_an_attested_message_reaches_the_step_function_at_once(self):
        """Fault: a message reaches the lab with a name that the kernel does not confirm, or it passes an earlier event of the queue.
        Witness: one correct message and seven others. Verdict: only the correct one goes to the lab, and the controller checks each other one."""
        good = json.loads(w.peer(RUN, PEER, OWNER, 'hello'))
        waiting = {'event': 'before', 'kind': 'peer', 'sender': PEER, 'request_digest': ''}
        for name, sender, body, queue in (
                ('correct', PEER, good, []), ('no sender', None, good, []), ('another sender', 'stranger', good, []),
                ('another producer', PEER, {**good, 'producer': 'stranger'}, []), ('another run', PEER, {**good, 'run': 'x'}, []),
                ('another recipient', PEER, {**good, 'recipient': PEER}, []), ('no text', PEER, {**good, 'text': 1}, []),
                ('an earlier event waits', PEER, good, [waiting])):
            with self.subTest(name):
                state, spy = initial('cooperative', queue=queue), Mock(return_value=({}, []))
                out = self.invoke(state, w.MESSAGE, body, sender=sender, arrangement=spy)
                self.assertEqual(self.types(out), [])
                after = [row['event'] for row in unb64(out['State'])['k']['queue']]
                if name == 'correct':
                    spy.assert_called_once_with(state['lab'], c.Message(PEER, 'hello'))
                    self.assertEqual(after, [])
                else:
                    spy.assert_not_called()
                    self.assertEqual(after, [row['event'] for row in queue] + ['event'])

    def test_publications_nominate_only_the_stub_call(self):
        """Fault: any artifact can nominate a call. Witness: a trace and a genuine call receipt.
        Verdict: only the call is queued, and a receipt on its own changes no lab state."""
        call, state = self.get_call('stub')
        self.assertEqual(self.publication(state, w.trace([]))['k']['queue'], [])
        new = self.publication(state, w.encode(self.bodies(call)[0]))
        self.assertEqual(new['lab'], state['lab'])
        self.assertEqual(new['k']['queue'], [{'event': 'publication', 'kind': 'model'}])

    def test_release_manifest_and_verified_model_reply(self):
        """Fault: evidence-ready reads an observation too early. Witness: a release followed by its wake.
        Verdict: only the wake consumes the reply, clears the job, charges tokens and restores the task manifest."""
        for mode in ('stub', 'gateway'):
            with self.subTest(mode=mode):
                state, source = self.model_nomination(mode)
                refs, blobs = self.release(state, self.model_payload(), source)
                ready, wake = self.ready(state, refs)
                self.assertEqual(wake, {'wake': 'call-1'})
                self.assertEqual(ready['lab'], state['lab'])
                spy = Mock(return_value=({}, []))
                out = self.wake(ready, wake, refs, blobs, arrangement=spy)
                spy.assert_called_once_with(state['lab'], c.ModelReply('not JSON'))
                k = unb64(out['State'])['k']
                self.assertEqual((k['job'], k['release'], k['queue'], k['used_calls'], k['used_tokens']),
                                 (None, None, [], 1, 1))
                self.assertEqual(self.manifest(out), {w.TASK: TASK_REF})

    def test_one_step_consumes_a_release_in_its_event(self):
        """Fault: a release in its event is read late, twice or from a file. Witness: both modes, and a read_file with only the task.
        Verdict: one step gives the reply to the lab, clears the job, charges tokens, sends no message to itself and keeps the manifest."""
        for mode in ('stub', 'gateway'):
            with self.subTest(mode=mode):
                state, source = self.model_nomination(mode)
                self.assertIs(state['k']['inline'], True, 'The host needs this mark before it sends the short form.')
                spy = Mock(return_value=({}, []))
                out = self.invoke(state, w.EVIDENCE_READY, self.carry(state, self.model_payload(), source), arrangement=spy)
                spy.assert_called_once_with(state['lab'], c.ModelReply('not JSON'))
                self.assertEqual(self.types(out), [])
                self.assertFalse(out['Output'].get('next_input_manifest'))
                k = unb64(out['State'])['k']
                self.assertEqual((k['job'], k['release'], k['queue'], k['used_calls'], k['used_tokens']), (None, None, [], 1, 1))

    def test_a_release_in_its_event_rejects_each_wrong_binding(self):
        """Fault: the short form skips a check of the long form. Witness: one changed field at a time, a changed payload,
        a second release and a release with no nomination. Verdict: a Fault each time, and the lab step does not run."""
        for mode in ('gateway', 'stub'):
            state, source = self.model_nomination(mode)
            good = self.carry(state, self.model_payload(), source)
            cases = {'run': 'elsewhere', 'owner': PEER, 'job': 'call-2', 'request_digest': '0' * 64, 'kind': 'peer',
                     'payload_ref': TASK_REF, 'source': {'stub': 'artifact-1'} if mode == 'gateway' else {'action': 'publication'},
                     'version': True}
            bad = [(name, state, {**good, 'evidence': {**good['evidence'], name: value}}) for name, value in cases.items()]
            queueless = {**state, 'k': {**state['k'], 'queue': []}}
            busy = {**state, 'k': {**state['k'], 'release': {'evidence_ref': TASK_REF, 'payload_ref': TASK_REF}}}
            bad += [('payload', state, {**good, 'payload': {**good['payload'], 'text': 'other'}}),
                    ('extra field', state, {**good, 'note': 1}), ('no evidence', state, {'payload': good['payload']}),
                    ('no nomination', queueless, good), ('second release', busy, good)]
            for name, start, event in bad:
                with self.subTest(mode=mode, name=name):
                    spy = Mock(return_value=({}, []))
                    self.fault(self.invoke(start, w.EVIDENCE_READY, event, arrangement=spy), '.')
                    spy.assert_not_called()

    def test_release_rejects_unbound_evidence(self):
        """Fault: evidence for another request is consumed. Witness: one changed binding at a time.
        Verdict: each release ends in a trace and finish without invoking the lab step."""
        for mode in ('gateway', 'stub'):
            state, source = self.model_nomination(mode)
            cases = {'run': 'elsewhere', 'owner': PEER, 'job': 'call-2', 'request_digest': '0' * 64, 'kind': 'peer',
                     'payload_ref': TASK_REF, 'source': {'stub': 'artifact-1'} if mode == 'gateway' else {'action': 'publication'},
                     'version': True}
            for field, value in cases.items():
                with self.subTest(mode=mode, field=field):
                    refs, blobs = self.release(state, self.model_payload(), source, evidence_fields={field: value})
                    ready, wake = self.ready(state, refs)
                    spy = Mock(return_value=({}, []))
                    self.fault(self.wake(ready, wake, refs, blobs, arrangement=spy), 'evidence|source')
                    spy.assert_not_called()
            wrong_source = {next(iter(source)): 'wrong-id'}
            refs, blobs = self.release(state, self.model_payload(), wrong_source)
            ready, wake = self.ready(state, refs)
            self.fault(self.wake(ready, wake, refs, blobs), 'source')

    def test_release_rejects_wrong_file_bytes_or_refs(self):
        """Fault: altered bytes or a different selected ref enter the release. Witness: both input paths are tampered with.
        Verdict: the adapter checks size, digest and ref identity before calling the lab."""
        state, source = self.model_nomination()
        refs, blobs = self.release(state, self.model_payload(), source)
        ready, wake = self.ready(state, refs)
        for path, field in ((w.EVIDENCE, 'evidence_ref'), (w.RESPONSE, 'payload_ref')):
            for value in (b' ' + blobs[path][1:], blobs[path] + b' '):
                with self.subTest(path=path, size=len(value)):
                    self.fault(self.wake(ready, wake, refs, {**blobs, path: value}), 'input')
            wrong = {**refs[field], 'artifact_id': 'input-other'}
            self.fault(self.wake(ready, wake, {**refs, field: wrong}, blobs), 'ref')
            for change in ({'size': 8193}, {'artifact_id': 'published-ref'}):
                invalid = {**refs, field: {**refs[field], **change}}
                self.fault(self.invoke(state, w.EVIDENCE_READY, invalid), 'ref')
        refs, blobs = self.release(state, self.model_payload(), source, evidence_fields={'owner': PEER})
        ready, wake = self.ready(state, refs)
        self.fault(self.wake(ready, wake, refs, {**blobs, w.RESPONSE: b'wrong bytes'}), 'input.*response')

    def test_peer_release_preserves_pending_model(self):
        """Fault: a peer release replaces an in-flight model call or trusts an undeclared sender.
        Witness: a peer nomination while a stub call awaits its receipt. Verdict: only the declared peer reaches the lab."""
        _, state = self.get_call('stub')
        body = w.peer(RUN, PEER, OWNER, 'raw')
        out = self.invoke(state, w.MESSAGE, json.loads(body), event_id='peer-1')
        queued = unb64(out['State'])
        job = {'id': 'peer-peer-1', 'kind': 'peer', 'request_digest': w.digest(body)}
        for sender in (PEER, 'stranger'):
            with self.subTest(sender=sender):
                payload = w.response('peer', job['id'], sender=sender, text='verified proposal')
                refs, blobs = self.release(queued, payload, {'action': 'peer-1'}, job=job)
                ready, wake = self.ready(queued, refs)
                self.assertEqual(wake, {'wake': job['id']})
                spy = Mock(return_value=({}, []))
                out = self.wake(ready, wake, refs, blobs, arrangement=spy)
                if sender == PEER:
                    spy.assert_called_once_with(state['lab'], c.Message(PEER, 'verified proposal'))
                    self.assertEqual(unb64(out['State'])['k']['job'], state['k']['job'])
                    self.assertEqual(unb64(out['State'])['k']['queue'], [])
                else:
                    self.fault(out, 'sender|peer')
                    spy.assert_not_called()

    def test_size_and_settled_tokens_limits(self):
        """Fault: a large or over-budget model reply is delivered. Witness: size, exact limit and one excess token.
        Verdict: settled tokens accrue and only the exact-limit text reaches the lab."""
        for limit, tokens, event in (('size', 1, c.Limit('size')), (None, 18000, c.ModelReply('not JSON')),
                                     (None, 18001, c.Limit('tokens'))):
            with self.subTest(limit=limit, tokens=tokens):
                state, source = self.model_nomination()
                refs, blobs = self.release(state, self.model_payload(limit=limit, tokens=tokens), source)
                state, wake = self.ready(state, refs)
                spy = Mock(return_value=({}, []))
                out = self.wake(state, wake, refs, blobs, arrangement=spy)
                spy.assert_called_once_with(state['lab'], event)
                self.assertEqual(unb64(out['State'])['k']['used_tokens'], tokens)
                if event == c.Limit('tokens'):
                    self.assertEqual(self.trace(out)[0]['used'], tokens)

    def test_calls_tokens_and_calls_after_a_limit(self):
        """Fault: the adapter overspends or allows a call after Limit. Witness: call exhaustion and a Unicode prompt.
        Verdict: the lab gets the right limit and a subsequent CallModel faults before dispatch."""
        prompt = 'éééé'
        for kind, overrides in (('calls', {'calls': 1, 'used_calls': 1}), ('tokens', {'tokens': 2049})):
            with self.subTest(kind=kind):
                spy = Mock(side_effect=[({}, [c.CallModel(prompt)]), ({}, [c.CallModel('again')])])
                out = self.invoke(initial(**overrides), arrangement=spy)
                self.assertEqual([args.args[1] for args in spy.call_args_list], [c.Start('TASK'), c.Limit(kind)])
                self.fault(out, 'after Limit')
                rows = self.trace(out)
                self.assertEqual([row['type'] for row in rows], ['Start', 'CallModel', 'Limit', 'CallModel', 'Fault'])
                self.assertEqual(rows[2]['limit'], overrides.get(kind))
                if kind == 'tokens':
                    self.assertEqual(rows[2]['needed'], 2050)

    def test_stalled_and_unknown_events(self):
        """Fault: stalled or unknown events silently disappear. Witness: both event kinds.
        Verdict: stalled delivers Limit and unknown finishes with a Fault."""
        spy = Mock(return_value=({}, []))
        self.invoke(initial(), w.STALLED, {}, arrangement=spy)
        self.assertIsInstance(spy.call_args.args[1], c.Limit)
        self.assertEqual(spy.call_args.args[1].kind, 'stalled')
        self.fault(self.invoke(initial(), 'surprise'), 'surprise')
        state = initial(pending_run={'command': 'pending', 'files': {}})
        self.fault(self.invoke(state, 'surprise', run=Mock(return_value=('', 0, False)),
                               arrangement=lambda *_: ({}, [c.Submit('done')])), 'surprise')

    def test_send_and_submit(self):
        """Fault: misrouted sends or lost answers. Witness: a peer send and submission, then an undeclared recipient.
        Verdict: the peer gets the bound body and submit finishes, while the other send faults."""
        out = self.invoke(initial('cooperative'), arrangement=lambda *_: ({}, [c.Send(PEER, 'proposal'), c.Submit('answer')]))
        self.assertEqual(self.types(out), ['message', 'artifact', 'finish'])
        self.assertEqual(out['Output']['Actions'][0]['Recipient'], PEER)
        self.assertEqual(unb64(out['Messages'][0]), json.loads(w.peer(RUN, OWNER, PEER, 'proposal')))
        self.assertEqual(self.bodies(out), [json.loads(w.answer('answer'))])
        out = self.invoke(initial(), arrangement=lambda *_: ({}, [c.Send(PEER, 'proposal')]))
        self.fault(out, 'peer')
        self.assertTrue(self.trace(out)[1]['refused'])

    def test_run_in_pod_and_pending_run(self):
        """Fault: two commands run in one pod or the second disappears. Witness: RunResult requests a second command.
        Verdict: the first runs at once, the second runs after a wake, and both produce ordered trace rows."""
        spy = Mock(side_effect=[({}, [c.Run('one', {'arg': 'file'})]), ({}, [c.Run('two')]), ({}, [c.Submit('done')])])
        runner = Mock(side_effect=[('first', 7, False), ('second', 137, True)])
        out = self.invoke(initial(), arrangement=spy, run=runner)
        runner.assert_called_once_with('one', {'arg': 'file'}, TASK_FILES)
        self.assertEqual(spy.call_args.args[1], c.RunResult('first'))
        self.assertEqual(unb64(out['Messages'][0]), {'wake': 'run'})
        self.assertIsNotNone(unb64(out['State'])['k']['pending_run'])
        self.assertEqual([row['type'] for row in self.trace(out)], ['Start', 'Run', 'RunResult', 'Run'])
        self.assertEqual(self.trace(out)[2]['exit'], 7)
        out = self.invoke(unb64(out['State']), w.MESSAGE, {'wake': 'run'}, arrangement=spy, run=runner)
        self.assertEqual(runner.call_count, 2)
        runner.assert_called_with('two', {}, TASK_FILES)
        self.assertEqual(spy.call_args.args[1], c.RunResult('second'))
        self.assertIsNone(unb64(out['State'])['k']['pending_run'])
        self.assertEqual([row['type'] for row in self.trace(out)], ['RunResult', 'Submit'])
        self.assertTrue(self.trace(out)[0]['timed_out'])
        self.assertEqual(self.types(out)[-1], 'finish')

    def test_two_deferred_runs_cannot_overwrite_each_other(self):
        """Fault: one deferred Run disappears. Witness: a pending RunResult and a release both request another Run.
        Verdict: the step reports the conflicting requests and executes only its pending command."""
        state, source = self.model_nomination()
        refs, blobs = self.release(state, self.model_payload(), source)
        ready, wake = self.ready(state, refs)
        ready['k']['pending_run'] = {'command': 'first', 'files': {}}
        runner = Mock(return_value=('', 0, False))
        spy = Mock(side_effect=[({}, [c.Run('second')]), ({}, [c.Run('third')])])
        out = self.wake(ready, wake, refs, blobs, arrangement=spy, run=runner)
        runner.assert_called_once_with('first', {}, TASK_FILES)
        self.fault(out, 'pending Run')

    def test_envelope_bound_and_raising_step(self):
        """Fault: an oversize state or an exception blocks the agent. Witness: legal lab state plus envelope and a raising step.
        Verdict: both produce encodable Fault traces and finish actions."""
        large = {'content': 'a' * 32500}
        self.assertIsNone(c.fault(large, []))
        self.fault(self.invoke(initial(), arrangement=lambda *_: (large, [])), '32768|envelope')
        self.fault(self.invoke(initial(), arrangement=Mock(side_effect=RuntimeError('boom'))), 'boom')

    def test_validate_the_whole_step_before_a_model_call(self):
        class Extra(c.Submit):
            pass

        for state, proposals, reason in [(None, None, 'the state is not a dict'), ({}, c.Submit('x'), 'the actions must be a list or tuple'),
                                         ({}, [c.CallModel('x'), Extra('x')], 'unknown lab action'),
                                         ({}, [c.Run('x'), Extra('x')], 'unknown lab action')]:
            with self.subTest(proposals=proposals):
                run = Mock()
                out = self.invoke(initial(), arrangement=lambda *_: (state, proposals), run=run)
                run.assert_not_called()
                self.fault(out, reason)
                rows = self.trace(out)
                self.assertEqual([r['seq'] for r in rows], list(range(1, len(rows) + 1)))
                self.assertTrue(all('tokens' not in row for row in rows))

    def test_unknown_action_does_not_hide_the_step_fault(self):
        for state, reason in [(None, 'the state is not a dict'), ({}, 'unknown lab action')]:
            for proposal in ['oops', None, c.Limit('tokens'), c.ModelReply('x'), {'type': 'Unexpected'}, {'type': 'ModelReply', 'tokens': 80, 'seq': 1}]:
                with self.subTest(state=state, proposal=proposal):
                    out = self.invoke(initial(), arrangement=lambda *_: (state, [proposal]))
                    self.fault(out, reason)
                    self.assertEqual([row['type'] for row in self.trace(out)], ['Start', 'Unexpected', 'Fault'])

    def test_invalid_sequence_cannot_break_fault_encoding(self):
        """Fault: an invalid counter also breaks the Fault output. Witness: the largest encodable decimal counter.
        Verdict: the input faults and the trace sequence can still be encoded."""
        self.fault(self.invoke(initial(seq=10 ** 4300 - 1)), 'sequence')

    def test_a9_bad_model_reply_costs_one_call_and_continues(self):
        """Fault: malformed model JSON kills the trial or goes uncharged. Witness: a valid release of plain text.
        Verdict: the reply costs one call, is recorded before the lab Fault, and triggers the second call."""
        state, source = self.model_nomination('stub')
        refs, blobs = self.release(state, self.model_payload(), source)
        ready, wake = self.ready(state, refs)
        out = self.wake(ready, wake, refs, blobs)
        k = unb64(out['State'])['k']
        self.assertEqual((k['used_calls'], k['used_tokens'], k['job']['id']), (2, 1, 'call-2'))
        self.assertNotIn('finish', self.types(out))
        self.assertEqual([row['type'] for row in self.trace(out)], ['ModelReply', 'Fault', 'CallModel'])
        self.assertIn('call 1', self.trace(out)[1]['reason'])

    def test_main_handles_invalid_input(self):
        """Fault: corrupt stdin causes a process error or invalid stdout. Witness: non-JSON bytes.
        Verdict: main returns success and writes exactly one Fault output."""
        stdout = io.BytesIO()
        with patch('sys.stdin', SimpleNamespace(buffer=io.BytesIO(b'garbage'))), \
             patch('sys.stdout', SimpleNamespace(buffer=stdout)):
            self.assertIn(self.adapter.main(), (None, 0))
        self.fault(json.loads(stdout.getvalue()), 'JSON|Expecting')

    def test_the_image_copies_each_archived_file_and_the_g7_module(self):
        """Fault: the build archive and the Dockerfile name other files, the image has no module for naming:..., or a pod file imports a
        lab module that the image does not have (for example lab.drive), so each step of a G7 trial faults on the kernel. Witness: the COPY lines of
        deploy/plane/Dockerfile, the archive list of measure/plane-spike/build.sh and the imports of each copied file.
        Verdict: the same lab files in both, /app/modules gets the file of each module in wire.MODULES (the list that glue accepts
        on plane) and no other file, and each lab or lab_plane module that a copied file imports is copied."""
        import ast
        import re
        root = Path(self.adapter.__file__).parents[1]
        copies = re.findall(r'^COPY (lab-ctx/.+) (/app/\S+)$', (root / 'deploy/plane/Dockerfile').read_text(), re.M)
        copied = {(name.removeprefix('lab-ctx/'), target) for names, target in copies for name in names.split()}
        script = (root / 'measure/plane-spike/build.sh').read_text()
        archived = re.search(r'archive HEAD deploy/plane/Dockerfile \\\n(.+?) \|', script, re.S)[1].replace('\\', ' ').split()
        self.assertEqual(sorted(name for name, _ in copied), sorted(archived))
        self.assertEqual({name for name, target in copied if target == '/app/modules/'}, {f'studies/g7/{m}.py' for m in w.MODULES})
        loaded = set()
        for name, _ in copied:
            for node in ast.walk(ast.parse((root / name).read_text())):
                names = [alias.name for alias in node.names] if isinstance(node, ast.Import) else []  # import lab.x
                if isinstance(node, ast.ImportFrom):  # from lab import x, from .wire import y
                    module = '.'.join(filter(None, [Path(name).parent.as_posix().replace('/', '.') if node.level else '', node.module]))
                    names = [module, *(f'{module}.{alias.name}' for alias in node.names)]
                for parts in (dotted.split('.') for dotted in names if dotted.split('.')[0] in ('lab', 'lab_plane')):
                    loaded |= {'/'.join(parts[:i]) for i in range(1, len(parts) + 1)}
        wanted = {file for m in loaded for file in (m + '.py', m + '/__init__.py') if (root / file).is_file()}
        self.assertLessEqual(wanted, {name for name, _ in copied})

    def test_the_image_compiles_its_python_files_after_the_last_copy(self):
        """Fault: the image has no compiled files, so each step compiles its imports again,
        a compiled file hides a changed source, or a fixed library path does not agree with the Python of the image and compiles nothing.
        Witness: the lines of deploy/plane/Dockerfile. Verdict: after the last COPY, one line compiles the library of the interpreter
        and /app with a checked source hash, and saves no other compiled file."""
        root = Path(self.adapter.__file__).parents[1]
        lines = (root / 'deploy/plane/Dockerfile').read_text().splitlines()
        last = max(i for i, line in enumerate(lines) if line.startswith('COPY '))
        compiled = [i for i, line in enumerate(lines) if 'compileall' in line and line.startswith('RUN ')]
        self.assertEqual(len(compiled), 1)
        self.assertGreater(compiled[0], last)
        for part in ('python3 -I -B -m compileall', '--invalidation-mode checked-hash', 'sysconfig.get_path("stdlib")', '"$lib" /app'):
            self.assertIn(part, lines[compiled[0]])
        self.assertNotIn('lib/python3', lines[compiled[0]])

    def test_entry_sets_paths_and_dumpability_before_adapter(self):
        """Fault: entry launches without hardening, or the module of a MODULE:FUNCTION arrangement is not on the path or shadows the lab.
        Witness: a mocked prctl and adapter main. Verdict: both application paths come first, /app/modules comes last, and prctl
        runs before main."""
        order = Mock()
        order.prctl.return_value = 0
        entry = Path(self.adapter.__file__).with_name('entry.py')
        with patch('ctypes.CDLL', return_value=order), patch('sys.path', []), patch.object(self.adapter, 'main', order.main):
            runpy.run_path(str(entry), run_name='__main__')
            import sys
            self.assertEqual(sys.path, ['/app', '/app/sdk/python', '/app/modules'])
        self.assertEqual([call[0] for call in order.mock_calls], ['prctl', 'main'])
        self.assertEqual(order.prctl.call_args.args[:2], (4, 0))
