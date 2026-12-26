"""An in-process SDK double that runs a supplied step program."""
import base64
import copy
from collections import defaultdict, deque

from runtime_orchestrator import APIError, OutcomeUnknown
from runtime_orchestrator.authoring import StepInput

from lab_plane import wire

def b64(raw):
    return base64.b64encode(raw).decode()

def obj(raw):
    return wire.decode(raw, 400000)

class Kernel:
    base_url = 'http://double.invalid'
    gateway = {'ID': 'model', 'Revision': 'r1', 'Maximum': {'Tokens': 8192, 'Micros': 50000}}

    def __init__(self, pool, step):
        self.pool, self.step = pool, step
        self.runs, self.calls, self.lose = {}, [], None

    def me(self):
        return {'organization_id': 'tests'}

    def inspect(self, run):
        if run not in self.runs:
            raise APIError(404, 'not_found')
        return copy.deepcopy(self.runs[run]['run'])

    def create(self, run, budget, *, execution_limits):
        if run in self.runs:
            raise AssertionError('second create')
        state = {'id': run, 'revision': 1, 'fenced': False, 'limit': budget,
                 'used': {'tokens': 0, 'micros': 0}, 'reserved': {'tokens': 0, 'micros': 0}}
        self.runs[run] = dict(run=state, limits=execution_limits, actors={}, inbox=defaultdict(deque),
                              decisions=defaultdict(dict), actions=defaultdict(dict), blobs={}, grants=set(),
                              uploads={}, writes={}, attempts={}, phase='open')
        return self.sent('create', state, state)

    def sent(self, kind, body, result):
        self.calls.append((kind, copy.deepcopy(body)))
        if self.lose == kind:
            self.lose = None
            raise OutcomeUnknown()
        return copy.deepcopy(result)

    def mutate(self, run, kind, identity, body, apply):
        state = self.runs[run]
        key = kind, identity
        prior = state['writes'].get(key)
        if prior:
            assert prior[0] == body
            result = prior[1]
        else:
            assert body['expected_revision'] == state['run']['revision']
            result = apply(state)
            state['writes'][key] = copy.deepcopy((body, result))
        return self.sent(kind, body, result)

    def execution_limits(self, run):
        return {'ceiling': self.runs[run]['limits']}

    def execution_pools(self, run):
        return {'pools': [self.pool]}

    def upload_input(self, run, upload):
        data = obj(upload.body)

        def apply(state):
            raw = base64.b64decode(data['content'])
            assert data['sha256'] == wire.digest(raw) and data['size'] == len(raw)
            ref = self.store(state, 'input-' + upload.operation_id, raw)
            status = {'publication': 'ready', 'ref': ref}
            state['uploads'][upload.operation_id] = status
            return status
        return self.mutate(run, 'upload', upload.operation_id, data, apply)

    def input_status(self, run, operation_id):
        return copy.deepcopy(self.runs[run]['uploads'][operation_id])

    @staticmethod
    def store(state, aid, raw):
        state['blobs'][aid] = raw
        return {'version': 1, 'artifact_id': aid, 'sha256': wire.digest(raw), 'size': len(raw), 'media_type': wire.MEDIA}

    def grant_input(self, run, operation_id, idempotency_key, expected_revision, agent, ref, *, allow):
        def apply(state):
            assert allow and agent in state['actors'] and ref['artifact_id'] in state['blobs']
            state['grants'].add((agent, ref['artifact_id']))
            return {'accepted': True}
        data = {'expected_revision': expected_revision, 'agent': agent, 'ref': ref, 'allow': allow}
        return self.mutate(run, 'grant', operation_id, data, apply)

    def register_agent(self, run, body):
        def apply(state):
            owner, program = body['agent_id'], body['program']
            digest = wire.digest(wire.encode(program))
            state['actors'][owner] = dict(agent_id=owner, state=body['initial_state'], program_digest=digest,
                                          status='idle', cursor=0, next_sequence=0, remaining_steps=state['limits']['per_agent_steps'],
                                          manifest=program['input_manifest'], recipients=[],
                                          asks=program.get('message_sender') is True)
            return {'program_digest': digest}
        return self.mutate(run, 'register', body['operation_id'], body, apply)

    def policy(self, run):
        return {'revision': self.inspect(run)['revision']}

    def command(self, run, command):
        body = obj(command.body)

        def apply(state):
            kind, exp = body['kind'], state['run']
            if kind == 'update':
                policy = body['payload']['agent']
                state['actors'][policy['id']]['recipients'] = policy['recipients']
            elif kind == 'cancel':
                exp['fenced'] = True
            elif kind == 'close_for_retention':
                assert exp['fenced']
                state['phase'], state['closing_polls'] = 'closing', 2
            exp['revision'] += 1
            return {'revision': exp['revision']}
        return self.mutate(run, 'command', command.operation_id, body, apply)

    def retention(self, run):
        state = self.runs[run]
        if state['phase'] == 'closing':
            state['closing_polls'] -= 1
            if state['closing_polls'] == 0:
                state['phase'] = 'closed'
        return {'phase': state['phase'], 'cleanup_pending': False}

    def submit_event(self, run, owner, event):
        def apply(state):
            self.enqueue(state, owner, event['event_id'], event['kind'], event['data'])
            return {'accepted': True}
        return self.mutate(run, 'event', (owner, event['event_id']), event, apply)

    @staticmethod
    def enqueue(state, owner, eid, kind, data, sender=None):
        state['inbox'][owner].append((eid, kind, data, sender))
        state['actors'][owner]['next_sequence'] += 1
        state['actors'][owner]['status'] = 'active'

    def agent(self, run, owner):
        state = self.runs[run]
        if state['inbox'][owner] and state['actors'][owner]['status'] == 'active' and not state['run']['fenced']:
            self.tick(state, owner)
        return copy.deepcopy(state['actors'][owner])

    def tick(self, state, owner):
        actor = state['actors'][owner]
        cursor = actor['cursor']
        eid, kind, data, sender = state['inbox'][owner].popleft()
        did = f'd-{owner}-{cursor}'
        info = {'Version': 2, 'AgentID': owner, 'DecisionID': did, 'Cursor': cursor, 'StateVersion': cursor,
                'Scope': {'OrganizationID': 'tests', 'ExperimentID': state['run']['id']},
                'ProgramDigest': actor['program_digest'], 'InputManifest': actor['manifest'],
                'ProgramVersion': 'oci-step/v2', 'PolicyRevision': state['run']['revision'],
                'ActivationID': 'activation-' + owner, 'ActivationGeneration': 1, 'CellID': 'test', 'RoutingGeneration': 1,
                'Event': {'ID': eid, 'Kind': kind, 'Data': None}, 'State': None}
        if kind == wire.PUBLISHED:
            info['PublicationReceipt'] = b64(wire.encode(data))
        if sender and actor['asks']:  # As the kernel: the dispatch names the sender, and only a program that asked gets it.
            info['MessageSender'] = sender
        envelope = wire.encode({'Input': info, 'State': b64(wire.encode(actor['state'])), 'Event': b64(wire.encode(data))})
        request = StepInput.decode(envelope)

        def read_file(path):
            file = next(f for f in request.manifest['files'] if path == '/work/inputs/' + f['path'])
            aid = file['ref']['artifact_id']
            assert (owner, aid) in state['grants']
            return state['blobs'][aid]

        try:
            out = obj(self.step(request, read_file=read_file))
        except ValueError as error:
            actor.update(status='blocked', reason=str(error))
            return
        output = out['Output']
        previous = actor['state']
        actor['state'] = obj(base64.b64decode(out['State']))
        actor['manifest'] = output.get('next_input_manifest', actor['manifest'])
        actor['cursor'] += 1
        actor['remaining_steps'] -= 1
        actor['status'] = 'active' if state['inbox'][owner] else 'idle'
        actions = []
        state['decisions'][owner][did] = {'decision_id': did, 'cursor': cursor,
            'input': {'decision_id': did, 'agent_id': owner, 'program_digest': actor['program_digest'],
                      'state': previous, 'event': {'event_id': eid, 'kind': kind, 'data': data}},
            'output': {'state': actor['state'], 'actions': actions}}
        for index, action in enumerate(output['Actions']):
            aid = f'a-{owner}-{cursor}-{index}'
            actions.append(self.dispatch(state, owner, did, aid, index, action, out['Messages'][index]))

    def dispatch(self, state, owner, did, aid, index, action, message):
        kind, recipient = action['Kind'], action['Recipient']
        proposal = {'action_id': aid, 'kind': kind, 'recipient': recipient}
        row = {'action_id': aid, 'decision_id': did, 'status': 'delivered', 'reason': '', 'proposal': proposal}
        state['actions'][owner][aid] = row
        if kind == 'message':
            proposal['message'] = obj(base64.b64decode(message))
            assert recipient in state['actors'][owner]['recipients']
            self.enqueue(state, recipient, aid, kind, proposal['message'], owner)
        elif kind == 'artifact':
            ref = self.store(state, aid, base64.b64decode(action['Content']))
            proposal.update(media_type=action['MediaType'], artifact={k: ref[k] for k in ('artifact_id', 'sha256', 'size')})
            eid = 'publication-' + wire.digest(aid.encode())
            receipt = dict(version=1, event_id=eid, producer_agent=owner, decision_id=did,
                           action_id=aid, action_index=index, ref=ref)
            row['artifact_publication'] = {'state': 'published', 'receipt': receipt}
            self.enqueue(state, owner, eid, wire.PUBLISHED, receipt)
        elif kind == 'gateway':
            gateway = proposal['gateway'] = action['Gateway']
            reply = obj(base64.b64decode(gateway['arguments']))['input'].upper()
            data = {'disposition': 'completed', 'text': reply}
            state['attempts'][owner, aid] = dict(action_id=aid, attempt_id='gateway-' + aid, state='result',
                result_present=True, result_digest=wire.digest(wire.encode(data)), target_id=gateway['target_id'],
                target_revision=gateway['target_revision'], settled_usage={'tokens': 3, 'micros': 7},
                held_exposure={'tokens': 0, 'micros': 0}, accounting_state='terminal')
            self.enqueue(state, owner, aid, wire.GATEWAY_RESULT, data)
        else:
            assert kind == 'finish'
            state['actors'][owner]['status'] = 'finished'
        return proposal

    def decisions(self, run, owner, *, limit=50, cursor=''):
        values = [d for d in self.runs[run]['decisions'][owner].values() if d['cursor'] >= int(cursor or 0)][:limit]
        return {'decisions': [{'decision_id': d['decision_id'], 'cursor': d['cursor']} for d in values],
                'next_cursor': str(values[-1]['cursor'] + 1) if values else ''}

    def decision(self, run, owner, did):
        return copy.deepcopy(self.runs[run]['decisions'][owner][did])

    def action(self, run, owner, aid):
        return copy.deepcopy(self.runs[run]['actions'][owner][aid])

    def gateway_attempt(self, run, owner, aid):
        return copy.deepcopy(self.runs[run]['attempts'][owner, aid])

    def artifact_bytes(self, run, aid):
        return self.runs[run]['blobs'][aid]
