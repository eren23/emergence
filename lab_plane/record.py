"""Project step decisions into the lab's per-agent record rows."""
import time

from lab.contract import CallModel, Limit, Message, ModelReply, Send, Start, Submit, encode, settle
from . import wire
from .verify import arguments, publication
from .wire import require


def decisions(client, run, owner, start, stop):
    while start < stop:
        page = client.decisions(run, owner, cursor=str(start))
        for row in page['decisions']:
            if row['cursor'] >= stop:
                return
            yield client.decision(run, owner, row['decision_id'])
        next_cursor = page['next_cursor']
        if not next_cursor or int(next_cursor) <= start:
            return
        start = int(next_cursor)


def emit_rows(emit, owner, count, rows):
    for row in rows:
        count += 1
        emit({**row, 'agent': owner, 'seq': count, 'time': time.time()})
    return count


def observed(payload: dict[str, object], source: dict[str, object]) -> dict[str, object]:
    """Add to the payload what the provider said about the reply."""
    return {**payload, **{k: source[k] for k in ('disposition', 'response_bytes') if k in source}}


def release_rows(payload, state):
    """Return the rows of one release. As in lab.drive, a settled reply always gets a ModelReply row with its use.
    A Limit row that the reply causes comes next. The readers of End, --json and --calls count only ModelReply rows."""
    if payload['kind'] == 'peer':
        return [encode(Message(payload['sender'], payload['text']))]
    over = settle({**state}, payload['tokens'])  # On a copy: step_rows can read one decision again while an action still publishes.
    reply = {**encode(ModelReply(payload['text'])), 'tokens': payload['tokens'], 'cost': None}
    if disposition := payload.get('disposition'):
        reply.update(disposition=disposition, cost=payload['micros'] / 1_000_000)
    if payload['limit'] == 'size':
        limit = {**encode(Limit('size')), 'limit': wire.EVENT_LIMIT}
        if 'response_bytes' in payload:
            limit['used'] = payload['response_bytes']
        return [reply, limit]
    if over:
        return [reply, {**encode(over[0]), **over[1]}]
    return [reply]


def attested(event: dict[str, object], before: dict[str, object], queue: list[dict[str, object]]) -> bool:
    """Did the step use the message of its event at once (D3)? A message that waits for the controller is in the queue after the step.
    A step that consumes a release in files never uses its message at once. That release can end the agent, and then no one uses the message."""
    data = event['data']
    wake = isinstance(data, dict) and data.keys() == {'wake'}
    return event['kind'] == wire.MESSAGE and not wake and not before.get('release') and all(n['event'] != event['event_id'] for n in queue)


def step_rows(client, run, owner, decision, payloads, prompt):
    """Return None while an action may still publish. `payloads` has each release in files by its artifact, and each attested message by its event."""
    info = decision['input']
    event, state = info['event'], info['state']['k']
    kind = event['kind']
    rows, trace, answer, released = [], None, None, []
    ready = kind == wire.EVIDENCE_READY
    release = event['data'] if ready else state.get('release') or {'peers': []}
    for pair in release.get('peers', [release]):
        if 'payload' in pair:
            released += release_rows(observed(pair['payload'], pair['evidence']['source']), state)
        elif not ready:  # The files of a release come one step after its event.
            released += release_rows(payloads[pair['payload_ref']['artifact_id']], state)
    rows += released
    if event.get('event_id') in payloads:
        rows += release_rows(payloads[event['event_id']], state)
    if kind == wire.START:
        rows.append(encode(Start(prompt)))
    elif kind == wire.STALLED:
        rows.append(encode(Limit('stalled')))
    for proposal in decision['output']['actions']:
        kind, aid = proposal['kind'], proposal['action_id']
        if kind == 'gateway':
            rows.append(encode(CallModel(arguments(proposal['gateway'])[1])))
        elif kind == 'message' and proposal['recipient'] != owner:
            rows.append(encode(Send(proposal['recipient'], proposal['message']['text'])))
        elif kind == 'artifact':
            metadata = client.action(run, owner, aid)
            if metadata['status'] == 'pending':
                return None
            _, artifact = publication(client, run, owner, aid, decision['decision_id'])
            if artifact['kind'] == wire.ANSWER:
                answer = artifact['answer']
                rows.append(encode(Submit(answer)))
            elif artifact['kind'] == wire.CALL:
                rows.append(encode(CallModel(artifact['input'])))
            else:
                require(trace is None, 'multiple traces in one step')
                trace = artifact['rows']
    if trace is not None:
        # The trace has the delivered row of the release. For a Limit, the ModelReply row of the reply goes before it.
        *before, release = released if released and released[0]['type'] == 'ModelReply' else [{}]
        rows = []
        for row in trace:
            require(isinstance(row, dict) and isinstance(row.get('type'), str), 'invalid trace row')
            if row['type'] == release.get('type') and row.get('kind') == release.get('kind'):
                row.update({k: release[k] for k in ('tokens', 'cost', 'disposition') if k in release})
                rows += before
                release = {}
            rows.append(row)
    return rows, answer
