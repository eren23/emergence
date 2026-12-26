"""Drive one lab trial using the public kernel SDK."""
import asyncio
import base64
import time
from collections.abc import Collection
from pathlib import Path

from runtime_orchestrator import APIError, Client, OutcomeUnknown

from lab.contract import Start, event_size
from lab.glue import arrangement
from . import wire
from .controller import Controller, operation
from .journal import Journal
from .record import attested, decisions, emit_rows, observed, step_rows
from .verify import consuming_event, model_response, peer_response, publication, stub_response
from .wire import require


def hub_pool(pool: dict[str, object], change: dict[str, object] | None) -> dict[str, object]:
    """Return the pool of the agent hub. The plane table hub_pool gives it its own pool, because the hub runs its steps one at a time."""
    return pool if change is None else {**pool, **change, 'pool_id': 'lab-hub-v1'}


def peer_message(client: Client, run: str, owner: str, peers: Collection[str], program: str, eid: str,
                 did: str) -> tuple[dict[str, object], dict[str, object], bytes]:
    """Check the message that a decision consumed against the action of its sender. Return the body, the source and the payload."""
    expected = {'run': run, 'owner': owner, 'program_digest': program, 'action_id': eid, 'consuming_decision': did}
    body = consuming_event(client, expected, wire.MESSAGE)
    if not isinstance(body, dict):
        raise ValueError('invalid peer observation')
    return body, *peer_response(client, {**expected, 'peer': body.get('producer'), 'peers': peers, 'job': 'peer-' + eid})


async def nomination(client, run, owner, agent, state, head, decision, program, mode, gateway, stub):
    did, eid = decision['decision_id'], head['event']
    expected = {'run': run, 'owner': owner, 'program_digest': program,
                'action_id': eid, 'consuming_decision': did}
    if head['kind'] == 'peer':
        body, source, raw = peer_message(client, run, owner, agent.peers, program, eid, did)
        job = 'peer-' + eid
        pending = state.get('job') or {}
        digest = head.get('request_digest') or (pending.get('request_digest') if pending.get('id') == job else None)
        return job, digest or wire.digest(wire.encode(body)), source, raw

    require(head['kind'] == 'model' and (state.get('job') or {}).get('kind') == 'model', 'unknown nomination')
    job = state['job']
    digest = job['request_digest']
    expected.update(job=job['id'], request_digest=digest)
    if mode == 'stub':
        data = consuming_event(client, expected, wire.PUBLISHED)
        require(isinstance(data, dict), 'invalid stub nomination')
        aid, request_decision = data['action_id'], data['decision_id']
        receipt, body = publication(client, run, owner, aid, request_decision)
        require(receipt == data and body['kind'] == wire.CALL and body['job'] == job['id']
                and wire.digest(wire.arguments(body['input'])) == digest, 'stub call binding mismatch')
        source, raw = {'stub': aid}, await stub_response(owner, body, stub)
    else:
        action = client.action(run, owner, eid)
        expected.update(request_decision=job.get('request_decision', action['decision_id']),
                        target=gateway['ID'], target_revision=gateway['Revision'])
        source, raw = model_response(client, expected)
    return job['id'], digest, source, raw


async def drive(arrangement_name, config, task, stub, emit, *, client, pool, gateway,
                journal_dir, run_id=None, poll_interval=1):
    """Watch a run through retention and return each agent's answer."""
    require(0 <= poll_interval, 'poll interval must be nonnegative')
    require(event_size(Start(task.prompt)) <= wire.EVENT_LIMIT, 'task prompt exceeds the event limit')
    mode: wire.Mode = 'stub' if config['model'] == 'stub' else 'gateway'
    require(gateway is not None if mode == 'gateway' else callable(stub), 'model binding required')
    budget = {k: config[k] for k in ('calls', 'tokens', 'messages')}
    agents = arrangement(arrangement_name)(**budget).agents
    plane = config.get('plane', {})
    seconds, ask = plane.get('trial_seconds', 600), plane.get('message_sender', True)  # lab_plane.profile.binding checks them.
    pools = {owner: hub_pool(pool, plane.get('hub_pool')) if owner == 'hub' else pool for owner in agents}
    identity = wire.digest(wire.encode([arrangement_name, config['model'], task.id, task.prompt, task.files]))
    run = run_id or 'lab-' + identity[:32]
    require(bool(run) and all(c.isascii() and (c.isalnum() or c in '-_.') for c in run)
            and run not in ('.', '..') and len(run) <= 128, 'invalid run id')
    journal = Journal(Path(journal_dir) / (run + '.json'), run)
    intent = wire.digest(wire.encode([identity, {a: vars(v) for a, v in agents.items()}, pools, gateway, config['messages']]))
    if journal.data.setdefault('intent', intent) != intent:
        raise ValueError('trial intent changed')
    control = Controller(client, journal, poll_interval)
    answers = dict.fromkeys(agents)
    counts, cursors, fetched = (dict.fromkeys(agents, 0) for _ in range(3))
    pending, events = ({owner: {} for owner in agents} for _ in range(2))
    drafts = journal.data.setdefault('releases', {})
    payloads = {}
    deadline = journal.data.setdefault('deadline', time.time() + seconds)
    ending = journal.data.get('ending')

    async def release(key, draft):
        pairs = await control.release(key, draft)
        items = draft['items'] if draft['kind'] == 'peers' else [(key, draft)]
        for (_, item), pair in zip(items, pairs, strict=True):
            if 'payload_ref' in pair:  # step_rows reads each other payload from the event.
                payload = wire.decode(base64.b64decode(item['payload']), wire.EVENT_LIMIT)
                payloads[pair['payload_ref']['artifact_id']] = observed(payload, item['source'])

    async def prepare(owner, state, head):
        eid = head['event']
        job, digest, source, raw = await nomination(client, run, owner, agents[owner], state, head,
                                                    events[owner][eid], programs[owner], mode, gateway, stub)
        return operation('release', owner, eid), {
            'owner': owner, 'kind': head['kind'], 'job': job, 'request_digest': digest,
            'source': source, 'payload': base64.b64encode(raw).decode(), 'revision': revision}

    def idle(owner, actor):  # With no new cursor, because an agent can use a message between two reads and be idle again (D3).
        return (actor['status'] == 'idle' and actor['next_sequence'] == actor['cursor'] == cursors[owner]
                and not any(actor['state']['k'].get(k) for k in ('queue', 'release', 'job', 'pending_run')))

    def fault(owner, reason):
        counts[owner] = emit_rows(emit, owner, counts[owner], [{'type': 'Fault', 'reason': reason, 'platform': True}])

    try:
        programs, revision = await control.start(arrangement_name, agents, task, pools, gateway, mode, budget, seconds, ask)
        for key, draft in drafts.items():
            await release(key, draft)
        stalled = {owner for owner in agents if journal.request(operation('stall', owner))}
        for owner in sorted(stalled):
            control.stalled(owner, revision)
        if journal.request('cancel') or ending is not None:
            control.cancel()
        while True:
            actors = {owner: client.agent(run, owner) for owner in sorted(agents)}
            for owner, actor in actors.items():
                require(actor['program_digest'] == programs[owner], 'registered program changed')
            blocked = next((owner for owner, a in actors.items() if a['status'] in ('blocked', 'exhausted')
                            or (a['status'] != 'finished' and a['remaining_steps'] == 0)), None)
            if ending is None and blocked and not journal.data.get('completed'):
                reason = actors[blocked].get('reason') or 'no steps remain'
                ending = {'owner': blocked, 'reason': f'kernel agent blocked: {reason}'}
                journal.data['ending'] = ending
                journal.save()
                control.cancel()
            for owner, actor in actors.items():
                for decision in decisions(client, run, owner, fetched[owner], actor['cursor']):
                    index = decision['cursor']
                    pending[owner][index] = decision
                    events[owner][decision['input']['event']['event_id']] = decision
                    fetched[owner] = index + 1
                while cursors[owner] in pending[owner]:
                    decision = pending[owner][cursors[owner]]
                    try:
                        taken, after = decision['input'], decision['output']['state'].get('k', {})
                        # The check comes after the use, but before the answers count (D3).
                        if ask and attested(taken['event'], taken['state']['k'], after.get('queue', [])):
                            eid = taken['event']['event_id']
                            raw = peer_message(client, run, owner, agents[owner].peers, programs[owner], eid, decision['decision_id'])[2]
                            payloads[eid] = wire.decode(raw, wire.EVENT_LIMIT)
                        result = step_rows(client, run, owner, decision, payloads, task.prompt)
                    except (APIError, ValueError):
                        if ending is None:
                            raise
                        break
                    if result is None:
                        break
                    rows, answer = result
                    counts[owner] = emit_rows(emit, owner, counts[owner], rows)
                    if answer is not None:
                        answers[owner] = answer
                    del pending[owner][cursors[owner]]
                    cursors[owner] += 1
            if ending is not None:
                fault(ending['owner'], ending['reason'])
                answers = dict.fromkeys(agents)
                break
            live = {owner: a for owner, a in actors.items() if a['status'] != 'finished'}
            caught_up = all(cursors[owner] == actor['cursor'] for owner, actor in actors.items())
            if caught_up and (not live or journal.data.get('completed')):
                break
            for owner, actor in live.items():
                state = actor['state']['k']
                if not state['queue'] or state.get('release'):
                    continue
                head = state['queue'][0]
                eid = head['event']
                key = operation('release', owner, eid)
                if key in drafts:
                    continue
                selected = wire.peer_prefix(state) or [head]
                if not all(item['event'] in events[owner] for item in selected):
                    continue
                items = [await prepare(owner, state, item) for item in selected]
                draft = items[0][1] if len(items) == 1 else {
                    'owner': owner, 'kind': 'peers', 'revision': revision, 'items': items}
                drafts[key] = {**draft, 'inline': state.get('inline') is True}
                journal.save('releases', key)
                await release(key, drafts[key])
            if (caught_up and all(idle(owner, actor) for owner, actor in live.items()) and
                    all(idle(owner, client.agent(run, owner)) for owner in live)):
                waiting = set(live) - stalled
                if not waiting:
                    break
                for owner in sorted(waiting):
                    control.stalled(owner, revision)
                stalled.update(waiting)
            if time.time() >= deadline:
                owner = next(iter(live or actors))
                ending = {'owner': owner, 'reason': 'kernel trial exceeded its deadline'}
                journal.data['ending'] = ending
                journal.save()
                fault(owner, ending['reason'])
                answers = dict.fromkeys(agents)
                break
            await asyncio.sleep(poll_interval)
    except OutcomeUnknown:
        raise
    except Exception as failure:
        creation = journal.data['operations'].get('create', {})
        if 'response' in creation:
            try:
                control.cancel()
                await control.close()
            except (TimeoutError, APIError) as cleanup:
                raise failure from cleanup
        raise
    journal.data['completed'] = True
    journal.save()
    control.cancel()
    try:
        await control.close()
    except TimeoutError:  # The fenced run takes no step, so the answers are final. cancel_runs of the final sweep closes it or reports it.
        pass
    return answers
