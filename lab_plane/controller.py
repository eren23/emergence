"""Journal the host mutations for one trial."""
import asyncio
import base64
import json
import time
from contextlib import suppress
from importlib import import_module
from pathlib import Path

from runtime_orchestrator import APIError, Command, PolicyPatch
from runtime_orchestrator.authoring import input_manifest
from runtime_orchestrator.inputs import InputUpload, validate_ref

from . import wire
from .journal import create_run
from .wire import require


def operation(kind: str, *parts: object) -> str:
    return kind + '-' + wire.digest(wire.encode(parts))


class Controller:
    def __init__(self, client, journal, poll_interval):
        self.client, self.journal, self.run = client, journal, journal.run
        self.poll_interval = poll_interval

    def command(self, identity, kind, revision, payload=None):
        old = self.journal.request(identity)
        if old:
            revision = json.loads(old)['expected_revision']
        request = Command(identity, identity, revision, kind, payload)
        return self.journal.perform(identity, request.body, lambda _: self.client.command(self.run, request))

    async def upload(self, identity: str, raw: bytes, revision: int) -> dict[str, object]:
        request = InputUpload(identity, identity, revision, raw, wire.MEDIA)
        status = self.journal.perform(identity, request.body, lambda _: self.client.upload_input(self.run, request))
        expires = time.monotonic() + 120
        while status['publication'] != 'ready':
            if status['publication'] == 'quarantined':
                raise ValueError('input upload quarantined')
            if time.monotonic() >= expires:
                raise TimeoutError('input publication did not become ready')
            await asyncio.sleep(self.poll_interval)
            status = self.client.input_status(self.run, identity)
        ref = validate_ref(status['ref'])
        require(ref['artifact_id'].startswith('input-') and ref['media_type'] == wire.MEDIA and
                (ref['sha256'], ref['size']) == (wire.digest(raw), len(raw)), 'input reference mismatch')
        checked: dict[str, object] = ref
        return checked

    def grant(self, identity: str, owner: str, ref: object, revision: int) -> None:
        ref = json.loads(wire.encode(validate_ref(ref)))
        body = {'version': 1, 'operation_id': identity, 'idempotency_key': identity, 'expected_revision': revision,
                'agent_id': owner, 'ref': ref, 'allow': True}
        raw = json.dumps(body, ensure_ascii=False, separators=(',', ':')).encode()
        self.journal.perform(identity, raw, lambda _: self.client.grant_input(
            self.run, identity, identity, revision, owner, ref, allow=True))

    def event(self, identity, owner, kind, revision, data):
        body = {'version': 1, 'event_id': identity, 'expected_revision': revision, 'kind': kind, 'data': data}
        return self.journal.perform(identity, body, lambda raw: self.client.submit_event(self.run, owner, json.loads(raw)))

    async def start(self, arrangement, agents, task, pools, gateway, mode, budget, seconds, message_sender):
        steps = min(10000, max(128, 8 * (max(a.calls for a in agents.values()) + budget['messages'] + 1)))
        extra = {}
        if ':' in arrangement:  # MODULE:FUNCTION gets the kernel maximum. A G7 hub needs at most 1 + 3 x R x u steps: 1 to 3 for each message of u players in R rounds.
            steps = 10000
            module = import_module(arrangement.split(':')[0]).__file__  # ponytail: one file. The image copies it to /app/modules.
            extra = {'budget': budget, 'module': wire.digest(Path(module).read_bytes())}
        limits = {'version': 1, 'max_agents': len(agents), 'per_agent_steps': steps,
                  'per_agent_pending_events': 64, 'per_agent_artifact_bytes': min(16 << 20, steps * wire.BODY_LIMIT),
                  'max_actions_per_step': 32, 'max_program_bytes': 32768, 'max_event_bytes': wire.EVENT_LIMIT,
                  'max_state_bytes': wire.STATE_LIMIT, 'max_action_bytes': wire.BODY_LIMIT, 'duration_seconds': seconds}
        target, target_revision, micros, tokens = '', '', 0, 0
        if mode == 'gateway':
            target, target_revision = gateway['ID'], gateway['Revision']
            micros, tokens = gateway['Maximum']['Micros'], gateway['Maximum']['Tokens']
        calls = sum(a.calls for a in agents.values())
        step_micros = sum(pool.get('maximum_exposure', {}).get('micros', 1) for pool in pools.values())
        money = {'tokens': tokens * max(1, calls), 'micros': steps * step_micros + calls * micros}
        revision = create_run(self.client, self.journal, money, limits)['revision']
        catalog = [wire.encode(pool) for pool in self.client.execution_pools(self.run)['pools']]
        require(all(wire.encode(pool) in catalog for pool in pools.values()), 'execution pool mismatch')
        task_raw = wire.encode({'prompt': task.prompt, 'files': task.files})
        task_ref = await self.upload('task-upload', task_raw, revision)
        files = [{'path': wire.TASK, 'ref': json.loads(wire.encode(task_ref))}]
        manifest = base64.b64encode(input_manifest('lab', '1', '', files)).decode()
        programs = {}
        ask = {'message_sender': True} if message_sender else {}  # An older kernel refuses the field.
        for owner, agent in sorted(agents.items()):
            identity = operation('register', owner)
            state = {'lab': agent.state, 'k': {
                'v': 1, 'owner': owner, 'run': self.run, 'peers': list(agent.peers), 'mode': mode,
                'target': target, 'revision': target_revision, 'max_micros': micros, 'calls': agent.calls,
                'tokens': agent.tokens, 'used_calls': 0, 'used_tokens': 0, 'limited': False, 'phase': 'start',
                'queue': [], 'job': None, 'release': None, 'pending_run': None, 'seq': 0, 'arrangement': arrangement, **extra,
            }}
            selector = {k: pools[owner][k] for k in ('pool_id', 'pool_revision', 'profile_revision', 'image')}
            body = {'version': 1, 'operation_id': identity, 'idempotency_key': identity,
                    'expected_revision': revision, 'progress_version': 1, 'agent_id': owner, 'initial_state': state,
                    'program': {'version': 'oci-step/v2', 'input_manifest': manifest, 'oci': selector, **ask}}
            result = self.journal.perform(identity, body, lambda raw: self.client.register_agent(self.run, json.loads(raw)))
            programs[owner] = result['program_digest']
            self.grant(operation('task-grant', owner), owner, task_ref, revision)
        for owner, agent in sorted(agents.items()):
            policy = PolicyPatch(agent={'id': owner, 'role': 'worker', 'recipients': [owner, *agent.peers],
                                        'gateway_targets': [target] if target else [], 'gateway_uses': agent.calls if target else 0})
            revision = self.command(operation('policy', owner), 'update', revision, policy)['revision']
        for owner in sorted(agents):
            self.event(operation('start', owner), owner, wire.START, revision, {})
        return programs, revision

    async def release(self, identity, draft):
        """Send the payload and the evidence in one event. Use two files for an old image or a large release.
        The draft in the journal decides this, so a resume sends the same bytes. Return the pair of each payload."""
        grouped = draft['kind'] == 'peers'
        items = draft['items'] if grouped else [(identity, draft)]
        pairs = [await self._publish(k, d, inline=True) for k, d in items]
        if not draft.get('inline') or len(wire.encode({'peers': pairs})) > wire.EVENT_LIMIT:
            pairs = [await self._publish(k, d, inline=False) for k, d in items]
        data = {'peers': pairs} if grouped else pairs[0]
        require(len(wire.encode(data)) <= wire.EVENT_LIMIT, 'Check the release event size.')
        self.event(identity + '-wake', draft['owner'], wire.EVIDENCE_READY, draft['revision'], data)
        return pairs

    async def _publish(self, identity: str, draft, *, inline: bool) -> dict[str, object]:
        """Return the payload and the evidence. Without `inline`, upload both and return their references."""
        owner, job, kind, revision = (draft[k] for k in ('owner', 'job', 'kind', 'revision'))
        raw = base64.b64decode(draft['payload'])
        payload = wire.identity(raw) if inline else await self.upload(identity + '-payload', raw, revision)
        proof = wire.evidence(self.run, owner, job, draft['request_digest'], kind, payload, draft['source'])
        if inline:
            return {'evidence': wire.decode(proof, wire.EVENT_LIMIT), 'payload': wire.decode(raw, wire.EVENT_LIMIT)}
        evidence = await self.upload(identity + '-evidence', proof, revision)
        self.grant(identity + '-payload-grant', owner, payload, revision)
        self.grant(identity + '-evidence-grant', owner, evidence, revision)
        return {'evidence_ref': evidence, 'payload_ref': payload}

    def stalled(self, owner, revision):
        return self.event(operation('stall', owner), owner, wire.STALLED, revision, {})

    def cancel(self):
        return self.command('cancel', 'cancel', self.client.policy(self.run)['revision'])

    async def close(self):
        expires = time.monotonic() + 120
        while True:
            state, retention = self.client.inspect(self.run), self.client.retention(self.run)
            ready = state['fenced'] is True and not retention['cleanup_pending'] and not any(state['reserved'].values())
            if ready and 'response' not in self.journal.data['operations'].get('close', {}):
                try:
                    self.command('close', 'close_for_retention', self.client.policy(self.run)['revision'], {'version': 1})
                except APIError as error:
                    if (error.status, error.code) != (403, 'denied'):
                        raise
            if retention['phase'] == 'closed':
                # A failed snapshot leaves a valid log. Continue cleanup of the other runs.
                with suppress(OSError):
                    self.journal.compact()
                return
            if time.monotonic() >= expires:
                raise TimeoutError('run cleanup or settlement is still pending')
            await asyncio.sleep(self.poll_interval)
