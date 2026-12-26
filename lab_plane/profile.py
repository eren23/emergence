"""Build plane bindings and expose the lazy Inspect solver hook."""
import asyncio
import os
import random
import re
import subprocess
import time
import tomllib

import runtime_orchestrator
from runtime_orchestrator import APIError

from lab.contract import AgentRow, REPLY_TOKENS
from . import quotas, wire
from .trial import drive, hub_pool


class Client(runtime_orchestrator.Client):
    """The client of the lab. The admission gate of the plane refuses a request with 429 before it handles it, so a retry is safe.
    A quota refusal is also 429, with the code exhausted. It does not clear, so it is not sent again."""

    def _request(self, method, path, body=None):
        # ponytail: _request is the one path of each call of the pinned SDK. A new SDK version needs a check of this hook.
        deadline = time.monotonic() + 120
        while True:
            try:
                return super()._request(method, path, body)
            except APIError as error:
                if error.status != 429 or error.code == 'exhausted' or time.monotonic() > deadline:
                    raise
            time.sleep(1 + random.random())  # The plane sends Retry-After: 1. The jitter spreads the parallel trials.


def binding():
    """Read the kernel binding (image, api, token_command, provider_binding, gateway, trial_seconds, message_sender) from the TOML file that LAB_PLANE names."""
    path = os.environ.get('LAB_PLANE')
    if not path:
        raise ValueError('profile plane needs LAB_PLANE, the path of the plane binding file')
    with open(path, 'rb') as stream:
        plane = tomllib.load(stream)
    seconds = plane.get('trial_seconds', 600)  # The kernel limit of a run is 86,400 s. A G7 trial at N = 20 takes about 2 h.
    if type(seconds) is not int or not 1 <= seconds <= 86400:
        raise ValueError('plane trial_seconds must be an integer from 1 to 86400')
    if type(plane.get('message_sender', True)) is not bool:
        raise ValueError('plane message_sender must be true or false')
    return plane


def pool_entry(config):
    """Return the same pool fields as the SDK's public catalog."""
    plane = config['plane']
    image = plane['image']
    if not re.fullmatch(r'[^\s@]+@sha256:[0-9a-f]{64}', image):
        raise ValueError('plane image must be pinned by digest')
    table, hub = plane.get('pool', {}), plane.get('hub_pool', {'cpu_millis': 1})
    # The kernel drops a limit of 0 from its catalog, and each trial would then stop with a pool mismatch.
    if table.keys() - quotas.POOL_KEYS or not {'cpu_millis'} <= hub.keys() <= quotas.CPU_KEYS or 0 in (table.get('cpu_limit_millis'), hub.get('cpu_limit_millis')):
        raise ValueError('Use only cpu_millis, cpu_limit_millis, start and pool_size in the plane table pool. Set cpu_millis in hub_pool. '
                         'Add only cpu_limit_millis to it. A limit of 0 is not valid.')
    pool = {'pool_id': 'lab-step-v1', 'pool_revision': 'r1', 'profile_revision': 'lab-amd64-gvisor-v1',
            'image': image, 'step_version': 2, 'progress_version': 1, 'provisioning_seconds': 60,
            'deadline_seconds': 15, 'cpu_millis': 1000, **table, 'memory_bytes': 512 << 20, 'output_bytes': 353628,
            'maximum_exposure': {'tokens': 0, 'micros': 1}, 'admission': 'disposable-smoke',
            'settlement_mode': 'reserved_maximum_estimate', 'qualification': 'contract-tested-unqualified',
            'financial_mode': 'estimated'}
    binding = plane.get('provider_binding')
    if binding is not None:
        if not re.fullmatch('[0-9a-f]{64}', binding):
            raise ValueError('invalid provider binding')
        pool['provider_binding'] = binding
    return pool


def gateway_entry(config):
    if config['model'] == 'stub':
        return None
    binding = config['plane']['gateway']
    rates = {'Input': binding['input_micros'], 'Output': binding['output_micros']}
    if any(type(price) is not int or not 1 <= price <= 1_000_000_000 for price in rates.values()):
        raise ValueError('gateway prices must be integer microdollars per million tokens')
    prompt_bound = wire.ARGUMENT_LIMIT + 256
    maximum = max(config['tokens'], prompt_bound + REPLY_TOKENS)
    micros = (prompt_bound * rates['Input'] + REPLY_TOKENS * rates['Output'] + 999999) // 1000000 + 1
    calls = max(1, config['calls'])
    provider = {'Model': config['model'].removeprefix('openrouter/'), 'Revision': binding['model_revision'], 'Provider': binding['provider'],
                'Reasoning': binding.get('reasoning', 'none'), 'Prices': rates,
                'Limits': {'Calls': calls, 'Input': calls * prompt_bound,
                           'Output': calls * REPLY_TOKENS, 'Micros': calls * micros},
                'MaxOutputTokens': REPLY_TOKENS, 'UsefulSeconds': 60}
    return {'ID': binding['id'], 'Revision': binding['revision'], 'Organizations': config['plane']['organizations'],
            'ProgressVersion': 1, 'Reconcile': True, 'Maximum': {'Tokens': maximum, 'Micros': micros},
            'OpenRouter': provider}


def deployment_entries(config):
    """Produce the lab entries for the kernel deployment input."""
    pool = pool_entry(config)
    pool.pop('provider_binding', None)
    pool['maximum_exposure'] = {'Tokens': 0, 'Micros': 1}
    pool['argv'] = ['/usr/local/bin/python3', '-I', '-B', '/app/lab_plane/entry.py']
    hub = hub_pool(pool, config['plane'].get('hub_pool'))
    gateway = gateway_entry(config)
    entries: dict[str, object] = {'pools': [pool] if hub is pool else [pool, hub], 'gateways': [gateway] if gateway else []}
    if 'artifact_limits' in config['plane']:
        entries['artifact_limits'] = quotas.limits(config['plane'])
    return entries


def make_client(config):
    plane = config['plane']
    command = plane['token_command']
    if not isinstance(command, list) or not command or any(not isinstance(part, str) or not part for part in command):
        raise ValueError('plane token_command must contain command arguments')
    try:
        result = subprocess.run(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, timeout=30, check=True)
    except (OSError, subprocess.SubprocessError):
        raise RuntimeError('plane client token command failed') from None
    return Client(plane['api'], token=result.stdout.strip(), timeout=30)


async def drive_trial(config, trial, task, emit, *, folder, run_id):
    """Run plane agents while Inspect keeps the scorer sandbox."""
    import anyio
    from lab.local import reply

    pool = pool_entry(config)
    if 'provider_binding' not in pool:
        raise ValueError('plane provider_binding is required to run an experiment')
    gateway = gateway_entry(config)
    identity = 'lab-' + wire.digest(wire.encode([run_id, trial['id']]))[:40]
    detail = []

    def forward(row: AgentRow) -> None:
        if row['type'] == 'Fault' and row.get('platform'):
            detail.append(row['reason'])
        anyio.from_thread.run_sync(emit, row)

    def run():
        client = make_client(config)
        try:
            return asyncio.run(drive(trial['arrangement'], config, task, reply, forward, client=client, pool=pool,
                                     gateway=gateway, journal_dir=folder / 'plane', run_id=identity))
        finally:
            client.logout()

    answers = await anyio.to_thread.run_sync(run)
    if detail:
        raise RuntimeError(detail[0])
    return answers


def cancel_runs(config, folder, *, client=None, poll_interval=1):
    """Fence and close each kernel run of the folder that has a create response and no close response."""
    from .controller import Controller
    from .journal import Journal

    paths = sorted((folder / 'plane').glob('*.json'))
    owned = client is None and bool(paths)
    client = make_client(config) if owned else client
    slow = []  # A close that times out does not stop the close of the other runs. The first timeout comes at the end.
    try:
        for path in paths:
            journal = Journal(path, path.stem)
            operations = journal.data['operations']
            # ponytail: a create with an unknown outcome is left to the resume, which reconciles it first.
            if 'response' in operations.get('create', {}) and 'response' not in operations.get('close', {}):
                control = Controller(client, journal, poll_interval)
                control.cancel()
                try:
                    asyncio.run(control.close())
                except TimeoutError as error:
                    slow.append(error)
    finally:
        if owned:
            client.logout()
    if slow:
        raise slow[0]
