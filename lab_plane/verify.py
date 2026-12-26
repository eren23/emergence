"""Check the public kernel evidence before releasing any text."""
import base64
import inspect
import re
from runtime_orchestrator.inputs import validate_ref

from lab.contract import REPLY_TOKENS
from . import wire
from .wire import require

def fields(value: object, keys: str) -> None:
    require(isinstance(value, dict) and value.keys() == set(keys.split()), f'expected {keys}')

def sha(value: object) -> bool:
    return isinstance(value, str) and re.fullmatch('[0-9a-f]{64}', value) is not None

def arguments(gateway) -> tuple[bytes, str]:
    raw = base64.b64decode(gateway['arguments'], validate=True)
    body = wire.decode(raw, wire.ARGUMENT_LIMIT)
    fields(body, 'input')
    require(isinstance(body['input'], str), 'gateway prompt must be text')
    return raw, body['input']

def consuming_event(client, expected, kind):
    identity = expected['consuming_decision']
    owner = expected['owner']
    decision = client.decision(expected['run'], owner, identity)
    info = decision['input']
    require(decision['decision_id'] == info['decision_id'] == identity and info['agent_id'] == owner
            and info['program_digest'] == expected['program_digest'], 'consuming program mismatch')
    event = info['event']
    require(event['event_id'] == expected['action_id'] and event['kind'] == kind, 'consuming event mismatch')
    return event['data']

def budget(value):
    fields(value, 'tokens micros')
    require(all(type(v) is int and 0 <= v <= 2**63 - 1 for v in value.values()), 'invalid usage')
    return value

def model_response(client, expected) -> tuple[dict[str, object], bytes]:
    run, owner, aid = (expected[k] for k in ('run', 'owner', 'action_id'))
    action = client.action(run, owner, aid)
    proposal = action['proposal']
    reason = action.get('reason', '')
    require(action['action_id'] == proposal['action_id'] == aid and
            action['decision_id'] == expected['request_decision'], 'gateway action mismatch')
    require(action['status'] == 'delivered' and reason in ('', 'observation_too_large')
            and proposal['kind'] == 'gateway' and proposal['recipient'] == owner, 'gateway delivery mismatch')
    gateway = proposal['gateway']
    raw, _ = arguments(gateway)
    require(wire.digest(raw) == expected['request_digest'], 'gateway request digest mismatch')
    target = (expected['target'], expected['target_revision'])
    attempt = client.gateway_attempt(run, owner, aid)
    for row in (gateway, attempt):
        require((row['target_id'], row['target_revision']) == target, 'gateway target mismatch')
    require(attempt['action_id'] == aid and attempt['attempt_id'] == 'gateway-' + aid and
            attempt['state'] == 'result' and attempt['result_present'] is True and
            sha(attempt['result_digest']), 'retained gateway result mismatch')
    usage, held, maximum = (budget(row) for row in (
        attempt.get('settled_usage'), attempt.get('held_exposure'), gateway['maximum_exposure']))
    require(not any(held.values()) and attempt.get('accounting_state') == 'terminal', 'gateway usage still held')
    require(all(usage[k] <= maximum[k] for k in usage), 'usage exceeds exposure')
    data = consuming_event(client, expected, wire.GATEWAY_RESULT)
    require(len(wire.encode(data)) <= wire.EVENT_LIMIT, 'observation too large')
    limit, text = None, ''
    if reason:
        fields(data, 'version status response_digest response_bytes')
        require(type(data['version']) is int and data['version'] == 2 and data['status'] == reason
                and sha(data['response_digest']) and type(data['response_bytes']) is int and
                data['response_bytes'] > wire.EVENT_LIMIT, 'invalid size observation')
        disposition, limit = reason, 'size'
    else:
        require(isinstance(data, dict) and 'disposition' in data and data.keys() <= {'disposition', 'text'}
                and isinstance(data.get('text', ''), str), 'invalid model observation')
        disposition = data['disposition']
        require(disposition in ('completed', 'incomplete', 'failed', 'output_too_large'), 'unknown model disposition')
        if disposition == 'completed':
            fields(data, 'disposition text')
            text = data['text']
        elif disposition == 'output_too_large':
            limit = 'size'
    source = {'action': aid, 'request_decision': action['decision_id'],
              'consuming_decision': expected['consuming_decision'], 'attempt_id': attempt['attempt_id'],
              'retained_result_digest': attempt['result_digest'], 'settled_usage': usage, 'disposition': disposition}
    if reason:
        source['response_bytes'] = data['response_bytes']
    return source, model_payload(expected['job'], text, limit, **usage)

def peer_response(client, expected) -> tuple[dict[str, object], bytes]:
    run, owner, peer, aid = (expected[k] for k in ('run', 'owner', 'peer', 'action_id'))
    require(peer != owner and peer in expected['peers'] and expected['job'] == 'peer-' + aid, 'undeclared peer')
    action = client.action(run, peer, aid)
    proposal = action['proposal']
    require(action['action_id'] == proposal['action_id'] == aid and action['status'] == 'delivered' and
            not action.get('reason') and proposal['kind'] == 'message' and proposal['recipient'] == owner,
            'peer delivery mismatch')
    body = proposal['message']
    fields(body, 'version run producer recipient text')
    require(type(body['version']) is int and body['version'] == wire.VERSION and
            (body['run'], body['producer'], body['recipient']) == (run, peer, owner) and
            isinstance(body['text'], str), 'invalid peer body')
    raw = wire.peer(run, peer, owner, body['text'])
    require(wire.encode(consuming_event(client, expected, wire.MESSAGE)) == raw, 'peer observation mismatch')
    source = {'action': aid, 'producer': peer, 'request_decision': action['decision_id'],
              'consuming_decision': expected['consuming_decision']}
    return source, wire.response('peer', expected['job'], sender=peer, text=body['text'])

def publication(client, run, owner, aid, decision_id):
    action = client.action(run, owner, aid)
    p, meta = action['proposal'], action.get('artifact_publication') or {}
    require(action['action_id'] == p['action_id'] == aid and action['decision_id'] == decision_id and
            action['status'] == 'delivered' and p['kind'] == 'artifact' and meta.get('state') == 'published',
            'artifact not published by the expected action')
    receipt = meta['receipt']
    fields(receipt, 'version event_id producer_agent decision_id action_id action_index ref')
    require(type(receipt['version']) is int and receipt['version'] == wire.VERSION and
            type(receipt['action_index']) is int and 0 <= receipt['action_index'] < 32 and
            (receipt['producer_agent'], receipt['decision_id'], receipt['action_id']) == (owner, decision_id, aid),
            'publication receipt mismatch')
    ref = validate_ref(receipt['ref'])
    require(ref['artifact_id'] == aid and ref['media_type'] == p['media_type'] == wire.MEDIA and
            p['artifact'] == {k: ref[k] for k in ('artifact_id', 'sha256', 'size')}, 'publication ref mismatch')
    raw = client.artifact_bytes(run, aid)
    require(len(raw) == ref['size'] and wire.digest(raw) == ref['sha256'], 'published bytes mismatch')
    body = wire.decode(raw, wire.BODY_LIMIT)
    kind = body.get('kind') if isinstance(body, dict) else None
    shape = {wire.CALL: ('job input', 'input', str), wire.ANSWER: ('answer', 'answer', str),
             wire.TRACE: ('rows', 'rows', list)}
    require(isinstance(kind, str) and kind in shape and type(body.get('version')) is int and body['version'] == wire.VERSION, 'artifact kind')
    keys, key, cls = shape[kind]
    fields(body, 'version kind ' + keys)
    require(isinstance(body[key], cls) and (kind != wire.CALL or isinstance(body['job'], str)), 'artifact body')
    return receipt, body
def model_payload(job: str, text: str, limit: str | None, **usage: int) -> bytes:
    try:
        return wire.response('model', job, text=text, limit=limit, **usage)
    except ValueError:
        return wire.response('model', job, text='', limit='size', **usage)


async def stub_response(owner, body, stub) -> bytes:
    if inspect.iscoroutinefunction(stub):
        text, _, _ = await stub(owner, body['input'], max_tokens=REPLY_TOKENS)
    else:
        text = stub(owner, body['input'])
    require(isinstance(text, str), 'stub reply must be text')
    return model_payload(body['job'], text, None, tokens=1, micros=0)
