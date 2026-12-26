"""The shared wire of the kernel driver. The adapter in the step pod and the controller on the lab host import it.

Each body is canonical JSON: sorted keys, compact separators, UTF-8, no NaN. A digest is the SHA-256 of those bytes.
"""
import hashlib
import json
from typing import Literal, Never

VERSION = 1
STATE_LIMIT = 32768   # Bytes of the whole envelope, compact. The kernel has the same limit.
EVENT_LIMIT = 8192    # Bytes of one kernel event and one message body.
BODY_LIMIT = 65536    # Bytes of one artifact.
ARGUMENT_LIMIT = 16384  # Bytes of the arguments of one gateway action.
MODULES = ('naming',)  # The top-level modules in /app/modules of the image (deploy/plane/Dockerfile). Glue refuses others on plane.

# Input files of a step, under /work/inputs/.
TASK = 'lab/task.json'          # {"prompt": str, "files": {name: text}}. Registered with the agent.
EVIDENCE = 'lab/evidence.json'  # The controller's evidence of one release.
RESPONSE = 'lab/response.json'  # The payload of one release.

# Kernel event kinds.
START, GATEWAY_RESULT, MESSAGE, PUBLISHED = 'start', 'gateway_result', 'message', 'artifact.published'
EVIDENCE_READY, STALLED = 'evidence-ready', 'lab.stalled'  # Events of the controller.

# Kinds of artifact bodies, all `application/json`.
CALL, ANSWER, TRACE = 'call', 'answer', 'trace'
MEDIA = 'application/json'

Mode = Literal['stub', 'gateway']  # Who answers a CallModel: the stub reply of the lab, or the kernel gateway.
Kind = Literal['model', 'peer']    # The kind of a release: a model reply or a peer message.


def encode(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode()


def require(condition: object, reason: str) -> None:
    """Refuse an input with ValueError(reason) unless the condition holds. The pod and the host check each input with it."""
    if not condition:
        raise ValueError(reason)


def _within(name: str, raw: bytes, limit: int = EVENT_LIMIT) -> bytes:
    require(len(raw) <= limit, f'{name} exceeds {limit} bytes')
    return raw


def _refuse(name: str) -> Never:
    raise ValueError(f'{name} is no JSON value')


def decode(raw: bytes, limit: int):
    return json.loads(_within('body', raw, limit), parse_constant=_refuse)


def digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def identity(raw: bytes) -> dict[str, object]:
    """Name a payload inside an event. A payload in a file has the reference of the file instead."""
    return {'sha256': digest(raw), 'size': len(raw)}


def arguments(prompt: str) -> bytes:
    """The gateway arguments of one CallModel. The kernel adapter accepts exactly {"input": text}."""
    raw = encode({'input': prompt})
    require(len(raw) <= ARGUMENT_LIMIT, f'gateway arguments exceed {ARGUMENT_LIMIT} bytes')
    return raw


def call(job: str, prompt: str) -> bytes:
    """The artifact of one CallModel in stub mode. The controller reads it and releases the stub reply."""
    return encode({'version': VERSION, 'kind': CALL, 'job': job, 'input': prompt})


def answer(text: str) -> bytes:
    return encode({'version': VERSION, 'kind': ANSWER, 'answer': text})


def trace(rows: list) -> bytes:
    """The rows of one step that only the pod sees, with each other row of that step, in order."""
    return encode({'version': VERSION, 'kind': TRACE, 'rows': rows})


def peer(run: str, producer: str, recipient: str, text: str) -> bytes:
    """The body of one Send."""
    return _within('message body', encode({'version': VERSION, 'run': run, 'producer': producer, 'recipient': recipient, 'text': text}))


def response(kind: Kind, job: str, **fields: object) -> bytes:
    """The payload of one release.

    kind "model": text, tokens, micros, and limit (None or "size").
    kind "peer": sender and text.
    """
    return _within('response', encode({'version': VERSION, 'kind': kind, 'job': job, **fields}))


def evidence(run: str, owner: str, job: str, request_digest: str, kind: Kind, payload_ref: dict, source: dict) -> bytes:
    """The controller's evidence of one release. `source` names the verified kernel action, or {"stub": artifact_id}."""
    return _within('evidence', encode({'version': VERSION, 'run': run, 'owner': owner, 'job': job, 'request_digest': request_digest,
                                       'kind': kind, 'payload_ref': payload_ref, 'source': source}))


def peer_prefix(k: dict[str, object], count: int = 7) -> list[dict[str, str]]:
    """Use one task file and two files per peer. The kernel allows 16 files."""
    if k.get('grouped_peers') is not True or k['owner'] != 'hub' or k['mode'] != 'stub':
        return []
    if k['arrangement'] not in ('naming:n20h3c0', 'naming:n20h3c5'):
        return []
    queue = k['queue']
    if not isinstance(queue, list):
        raise ValueError('Check the peer queue.')
    items = queue[:min(count, 7)]
    if any(n['kind'] != 'peer' for n in items) or len({n['sender'] for n in items}) != len(items):
        return []
    return items
