"""Translate a kernel step to the lab protocol and back."""
import sys
import time
from collections.abc import Callable
from importlib import import_module
from importlib.util import find_spec

from runtime_orchestrator.authoring import (
    INPUT_WIRE_LIMIT, StepInput, artifact, encode_output, finish, gateway,
    input_manifest, message, publication_receipt,
)
from runtime_orchestrator.inputs import validate_ref

from lab import arrangements, contract as c
from . import wire as w


def _read_file(path):
    with open(path, 'rb') as stream:
        return stream.read(w.BODY_LIMIT + 1)


def _run(command: str, files: dict[str, str], task_files: dict[str, str]) -> tuple[str, int, bool]:
    from . import runbox  # It loads subprocess and tempfile. Most steps have no Run.
    return runbox.run(command, files, task_files)


def _checked_read(read_file: Callable[[str], bytes], path: str, ref: dict[str, object]) -> bytes:
    raw = read_file('/work/inputs/' + path)
    w.require(len(raw) == ref['size'] and w.digest(raw) == ref['sha256'], f'input byte identity for {path}')
    return raw


def _manifest(current, refs):
    return input_manifest(current['application'], current['application_version'], current['instructions'],
                          [{'path': path, 'ref': ref} for path, ref in refs.items()])


def _release_ref(value: object) -> object:
    ref = validate_ref(value)
    w.require(ref['artifact_id'].startswith('input-') and ref['size'] <= w.EVENT_LIMIT, 'invalid release input ref')
    return ref


def _job(k):
    w.require(k['queue'], 'release requires a nomination')
    nomination = k['queue'][0]
    if nomination['kind'] == 'peer':
        return {'id': 'peer-' + nomination['event'], 'kind': 'peer', 'request_digest': nomination['request_digest']}
    job = k['job']
    w.require(job and job['kind'] == 'model', 'model release requires a pending call')
    return job


def _pairs(k: dict[str, object], data: dict[str, object]) -> list[dict[str, object]]:
    if 'peers' not in data:
        return [data]
    pairs = data['peers']
    if not isinstance(pairs, list) or set(data) != {'peers'}:
        raise ValueError('Check the peer release format.')
    w.require(2 <= len(pairs) == len(w.peer_prefix(k, len(pairs))), 'Check the pending G7 peer messages.')
    return pairs


def _inputs(k: dict[str, object], data: dict[str, object]) -> dict[str, object]:
    refs = {}
    for i, pair in enumerate(_pairs(k, data)):
        w.require(set(pair) == {'payload_ref', 'evidence_ref'}, 'Check the release references.')
        suffix = str(i) if i else ''
        refs[w.EVIDENCE + suffix] = _release_ref(pair['evidence_ref'])
        refs[w.RESPONSE + suffix] = _release_ref(pair['payload_ref'])
    return refs


def _consume_all(k, refs, read_file):
    result = []
    for i, pair in enumerate(_pairs(k, k['release'])):
        k['release'] = pair
        result.append(_consume(k, refs, read_file, str(i) if i else ''))
    return result


def _read_release(release: dict[str, object], refs: dict[str, dict[str, object]], read_file: Callable[[str], bytes],
                  suffix: str) -> tuple[bytes, bytes, object]:
    """Return the evidence, the payload and the name that the evidence must give the payload."""
    if 'payload' in release:
        w.require(set(release) == {'payload', 'evidence'}, 'Check the release fields.')
        raw = w.encode(release['payload'])
        return w.encode(release['evidence']), raw, w.identity(raw)
    for path, field in ((w.EVIDENCE, 'evidence_ref'), (w.RESPONSE, 'payload_ref')):
        w.require(refs[path + suffix] == _release_ref(release[field]), f'release manifest ref for {path}')
    evidence_raw = _checked_read(read_file, w.EVIDENCE + suffix, refs[w.EVIDENCE + suffix])
    payload_raw = _checked_read(read_file, w.RESPONSE + suffix, refs[w.RESPONSE + suffix])
    return evidence_raw, payload_raw, release['payload_ref']


def _consume(k, refs, read_file, suffix=''):
    job, nomination = _job(k), k['queue'][0]
    evidence_raw, payload_raw, payload_ref = _read_release(k['release'], refs, read_file, suffix)
    evidence = w.decode(evidence_raw, w.EVENT_LIMIT)
    for field, expected in (('run', k['run']), ('owner', k['owner']), ('job', job['id']),
                            ('request_digest', job['request_digest']), ('kind', job['kind']),
                            ('payload_ref', payload_ref)):
        w.require(evidence[field] == expected, f'evidence {field} binding')
    w.require(type(evidence['version']) is int and evidence['version'] == w.VERSION, 'evidence version')
    stub = job['kind'] == 'model' and k['mode'] == 'stub'
    source = evidence['source']
    if stub:
        w.require(source == {'stub': job['artifact_id']}, 'stub evidence source binding')
    else:
        w.require(isinstance(source, dict) and 'stub' not in source and source.get('action') == nomination['event'],
                 'action evidence source binding')
    payload = w.decode(payload_raw, w.EVENT_LIMIT)
    w.require(type(payload['version']) is int and payload['version'] == w.VERSION
             and payload['kind'] == job['kind'] and payload['job'] == job['id'], 'response job binding')
    k['queue'].pop(0)
    k['release'] = None
    if job['kind'] == 'peer':
        sender = payload['sender']
        w.require(sender in k['peers'] and sender == nomination['sender'], 'response peer sender binding')
        w.require(isinstance(payload['text'], str), 'response peer text')
        return c.Message(sender, payload['text']), {}
    k['job'] = None
    tokens, micros, limit = payload['tokens'], payload['micros'], payload['limit']
    w.require(all(type(n) is int and n >= 0 for n in (tokens, micros)), 'invalid response usage')
    w.require(limit in (None, 'size'), 'invalid response limit')
    over = c.settle(k, tokens)
    if limit == 'size':  # The host found the reply too large. This Limit comes first.
        return c.Limit('size'), {}
    if over:
        return over
    w.require(isinstance(payload['text'], str), 'response model text')
    return c.ModelReply(payload['text']), {'tokens': tokens, 'cost': None if stub else micros / 1_000_000}


def _nominate(request, k, kind, event_id):
    queue = k['queue']
    if kind == w.GATEWAY_RESULT:
        if k['mode'] == 'gateway':
            queue.append({'event': event_id, 'kind': 'model'})
    elif kind == w.PUBLISHED:
        receipt = publication_receipt(request)
        job = k['job']
        if receipt and job and k['mode'] == 'stub' and receipt['ref']['media_type'] == w.MEDIA:
            if receipt['ref']['sha256'] == job.get('publication_digest') and 'artifact_id' not in job:
                job['artifact_id'] = receipt['ref']['artifact_id']
                queue.append({'event': event_id, 'kind': 'model'})
    else:
        body = request.event
        if not isinstance(body, dict) or set(body) != {'wake'}:
            sender = body.get('producer') if isinstance(body, dict) else None
            queue.append({'event': event_id, 'kind': 'peer', 'sender': sender,
                          'request_digest': w.digest(request.event_bytes)})


def _attested(request: StepInput, run: str, owner: str, peers: list[str]) -> c.Message | None:
    """Return the message of the event if the kernel names its sender and the body agrees. The controller must check each other message (D3)."""
    sender, body = request.input.get('MessageSender'), request.event
    if sender not in peers or not isinstance(body, dict) or not isinstance(body.get('text'), str):
        return None
    return c.Message(sender, body['text']) if w.encode(body) == w.peer(run, sender, owner, body['text']) else None


def _model_action(k, prompt):
    w.require(k['job'] is None, 'model call already pending')
    arguments = w.arguments(prompt)
    number = k['used_calls'] + 1
    job = {'id': f'call-{number}', 'kind': 'model', 'request_digest': w.digest(arguments)}
    k.update(used_calls=number, job=job)
    if k['mode'] == 'stub':
        body = w.call(job['id'], prompt)
        job['publication_digest'] = w.digest(body)
        return artifact(body, w.MEDIA)
    return gateway(k['target'], k['revision'], arguments, k['owner'],
                   maximum_tokens=k['tokens'] - k['used_tokens'], maximum_micros=k['max_micros'])


def _fault_output(error, state=b'{}', rows=(), agent='', seq=0):
    try:
        reason = str(error)[:1000].encode(errors='replace').decode() or type(error).__name__
    except BaseException:
        reason = 'unprintable step error'
    agent = agent[:128].encode(errors='replace').decode()
    fault = {'agent': agent, 'seq': seq + 1, 'time': time.time(), 'type': 'Fault', 'reason': reason}
    try:
        return encode_output(state, [artifact(w.trace([*rows, fault]), w.MEDIA), finish()])
    except BaseException:
        return encode_output(b'{}', [artifact(w.trace([fault]), w.MEDIA), finish()])


def step(raw: bytes, *, read_file=_read_file, run=_run, arrangement=None) -> bytes:
    """Run one step or return a Fault trace and finish."""
    rows, actions = [], []
    prior, agent, seq = b'{}', '', 0
    try:
        request = StepInput.decode(raw)
        prior = request.state_bytes
        state = request.state
        k = state['k']
        agent = request.input['AgentID']
        w.require(isinstance(agent, str) and agent == k['owner'], 'step owner binding')
        w.require(type(k['v']) is int and k['v'] == w.VERSION and k['mode'] in ('gateway', 'stub'), 'envelope version or mode')
        event = request.input['Event']
        kind, event_id = event['Kind'], event['ID']
        current = request.manifest
        refs = {f['path']: f['ref'] for f in current['files']}
        task_refs = {w.TASK: refs[w.TASK]}
        counter = k.get('seq', 0)
        w.require(type(counter) is int and 0 <= counter < 2**63, 'invalid envelope sequence')
        seq = counter
        if arrangement is None:
            name = k['arrangement']
            if name in ('single', 'independent', 'cooperative'):
                arrangement = getattr(arrangements, name)(calls=k['calls'], tokens=k['tokens']).step
            else:  # MODULE:FUNCTION, a top-level module in /app/modules (wire.MODULES). The digest check comes before the import.
                module, function = name.split(':')
                spec = find_spec(module)
                w.require(spec is not None and spec.origin, f'module {module} is not in the image')
                with open(spec.origin, 'rb') as stream:
                    w.require(w.digest(stream.read()) == k['module'], f'module digest of {module} differs from the host')
                arrangement = getattr(import_module(module), function)(**k['budget']).step
        ran = finished = False
        manifest = None

        def record(item, **extra):
            nonlocal seq
            seq += 1
            rows.append({'agent': agent, 'seq': seq, 'time': time.time(), **item, **extra})

        def task():
            return w.decode(_checked_read(read_file, w.TASK, refs[w.TASK]), w.BODY_LIMIT)

        def execute(command, files):
            nonlocal ran
            ran = True
            text, code, timed_out = run(command, files, task()['files'])
            return c.bounded(c.RunResult, text, '\n[output truncated]'), {'exit': code, 'timed_out': timed_out}

        def deliver(item, **extra):
            nonlocal finished
            if item is None or finished:
                return
            record(c.encode(item), **extra)
            while item is not None:
                if isinstance(item, c.Limit):
                    k['limited'] = True
                previous_fault = state['lab'].get('fault')
                try:
                    lab, proposals = arrangement(state['lab'], item)
                except BaseException as error:
                    raise ValueError(f'the step function raised {error!r}') from None
                reason = c.fault(lab, proposals, sender=agent)
                if reason:
                    for fields in c.rejected(proposals):
                        record(fields)
                    raise ValueError(reason)
                if lab.get('fault') and lab['fault'] != previous_fault:
                    record({'type': 'Fault', 'reason': lab['fault']})
                state['lab'] = lab
                item = None
                for proposal in proposals:
                    refused = isinstance(proposal, c.Send) and proposal.receiver not in k['peers']
                    record(c.encode(proposal), **({'refused': True} if refused else {}))
                    match proposal:
                        case c.Run(command, files):
                            if ran:
                                w.require(k['pending_run'] is None, 'another pending Run already exists')
                                k['pending_run'] = {'command': command, 'files': files}
                                actions.append(message(agent, w.encode({'wake': 'run'})))
                            else:
                                item, result_details = execute(command, files)
                                record(c.encode(item), **result_details)
                        case c.CallModel(prompt):
                            w.require(not k['limited'], 'model call requested after Limit')
                            if refusal := c.admit(k, prompt):
                                item = refusal[0]
                                record(c.encode(item), **refusal[1])
                                break
                            actions.append(_model_action(k, prompt))
                        case c.Send(receiver, text):
                            w.require(not refused, 'Send receiver is not a declared peer')
                            actions.append(message(receiver, w.peer(k['run'], agent, receiver, text)))
                        case c.Submit(answer):
                            actions.append(artifact(w.answer(answer), w.MEDIA))
                            k['phase'] = 'finished'
                            finished = True
                            return
                        case _:
                            raise ValueError('unknown lab action')

        releases = []
        inline = kind == w.EVIDENCE_READY and 'payload' in _pairs(k, request.event)[0]
        if inline:  # The event has the whole release, so this step consumes it.
            w.require(k['release'] is None, 'invalid evidence-ready')
            k['release'] = request.event
        if k['release'] is not None:
            releases = _consume_all(k, refs, read_file)
            manifest = None if inline else _manifest(current, task_refs)
        if k['pending_run'] is not None:
            pending = k['pending_run']
            k['pending_run'] = None
            result, result_details = execute(pending['command'], pending['files'])
            deliver(result, **result_details)
        for released, details in releases:
            w.require(not finished or len(releases) == 1, 'Check the end of the G7 round.')
            deliver(released, **details)
        nominations = (w.GATEWAY_RESULT, w.MESSAGE, w.PUBLISHED)
        if kind not in (*nominations, w.START, w.EVIDENCE_READY, w.STALLED):
            raise ValueError(f'unknown event kind {kind!r}')
        if not finished:
            if kind == w.START:
                k.update(phase='active', inline=True)  # The host sends a release inside its event only to an adapter that can read it.
                if agent == 'hub' and k['mode'] == 'stub':
                    k['grouped_peers'] = True
                start = c.Start(task()['prompt'])
                w.require(isinstance(start.task, str) and c.event_size(start) <= c.EVENT_LIMIT, 'task prompt bound')
                deliver(start)
            elif kind == w.MESSAGE and not releases and not k['queue'] and (attested := _attested(request, k['run'], agent, k['peers'])):
                deliver(attested)  # Behind an earlier event or a release, a message waits for the controller, so the order stays.
            elif kind in nominations:
                _nominate(request, k, kind, event_id)
            elif kind == w.EVIDENCE_READY and not inline:
                data = request.event
                w.require(k['release'] is None, 'invalid evidence-ready')
                manifest = _manifest(current, {**task_refs, **_inputs(k, data)})
                k['release'] = data
                actions.append(message(agent, w.encode({'wake': _job(k)['id']})))
            elif kind == w.STALLED:
                deliver(c.Limit('stalled'))
        k['seq'] = seq
        if any(row['type'] in ('Run', 'RunResult', 'Fault') or
               (row['type'] == 'Limit' and row['kind'] in ('calls', 'tokens')) for row in rows):
            actions.append(artifact(w.trace(rows), w.MEDIA))
        if finished:
            actions.append(finish())
        encoded = w.encode(state)
        w.require(len(encoded) <= w.STATE_LIMIT, f'envelope exceeds {w.STATE_LIMIT} bytes')
        return encode_output(encoded, actions, next_input_manifest=manifest)
    except BaseException as error:
        return _fault_output(error, prior, rows, agent if isinstance(agent, str) else '', seq)


def main():
    """Read one step and write one output."""
    try:
        raw = sys.stdin.buffer.read(INPUT_WIRE_LIMIT + 1)
    except BaseException as error:
        output = _fault_output(error)
    else:
        output = step(raw)
    sys.stdout.buffer.write(output)
    return 0


if __name__ == '__main__':
    main()
