"""Estimate retained artifacts on a fresh plane. The kernel checks each write."""
from __future__ import annotations

import tomllib
from pathlib import Path
from typing import TYPE_CHECKING, NamedTuple

from . import wire

if TYPE_CHECKING:
    from lab.contract import Arrangement
    from lab.glue import Experiment
    from lab.tasks import Task


DEFAULTS = {'RunObjects': 1000, 'TenantObjects': 10000, 'Objects': 1000000,
            'RunBytes': 1 << 26, 'TenantBytes': 1 << 30, 'Bytes': 1 << 40, 'Pending': 64}

CPU_KEYS = {'cpu_millis', 'cpu_limit_millis'}  # The table hub_pool can set these.
POOL_KEYS = {*CPU_KEYS, 'start', 'pool_size'}  # The operator sets these in the table pool. The kernel checks the values.


def limits(plane: dict[str, object]) -> dict[str, int]:
    values = plane.get('artifact_limits', DEFAULTS)
    if not isinstance(values, dict) or values.keys() != DEFAULTS.keys():
        raise ValueError('Set all seven artifact_limits fields. Remove other fields from that table.')
    if any(type(n) is not int or n <= 0 for n in values.values()):
        raise ValueError('Use positive integers for artifact_limits.')
    for key in ('Objects', 'Bytes'):
        if not values['Run' + key] <= values['Tenant' + key] <= values[key] <= DEFAULTS[key]:
            raise ValueError(f'Check {key}. Use run <= tenant <= deployment <= {DEFAULTS[key]}.')
    if values['Pending'] > DEFAULTS['Pending']:
        raise ValueError('Set Pending to 64 or less.')
    return values.copy()


def read_limits(path: str | None) -> dict[str, int]:
    if path is None:
        return DEFAULTS.copy()
    with Path(path).open('rb') as stream:
        plane = tomllib.load(stream)
    if 'artifact_limits' not in plane:
        raise ValueError('Add the [artifact_limits] table to the limits file.')
    return limits(plane)


class Demand(NamedTuple):
    objects: int
    minimum_bytes: int


def require_capacity(label: str, need: int, maximum: int) -> None:
    if need > maximum:
        raise ValueError(f'{label} requires {need}. The limit is {maximum}. Reduce the workload.')


def demand(name: str, config: Experiment, custom: dict[str, Arrangement]) -> Demand:
    """Count a full schedule. Each agent reads the same task. A release makes no object, unless it is too large for its event."""
    calls = config['calls']
    traces = agents = 1 if name == 'single' else 2
    if name in custom:
        actors = custom[name].agents
        agents = len(actors)
        if 'hub' in actors:
            require_capacity('Hub actions per step', agents - 1, 32)
            calls = sum(a.calls for a in actors.values())
            traces = sum(a.calls for a in actors.values() if a.state.get('sandbox'))
        else:
            calls = actors['probe'].state['calls']
            traces = 0
    stub = calls if config['model'] == 'stub' else 0
    # Empty fields give a lower bound for the planned wire bodies. Replies and task files vary in size.
    size = stub * len(wire.call('', '')) + agents * len(wire.answer('')) + traces * len(wire.trace([]))
    return Demand(1 + stub + agents + traces, size)


def task_size(task: Task) -> int:
    size = len(wire.encode({'prompt': task.prompt, 'files': task.files}))
    if size > wire.BODY_LIMIT:
        raise ValueError(f'profile plane cannot send the task {task.id}: its body has more than {wire.BODY_LIMIT} bytes')
    return size


def check(config: Experiment, chosen: list[Task], custom: dict[str, Arrangement],
          policy: dict[str, int], *, report: bool = False) -> None:
    sizes = [task_size(task) for task in chosen]
    largest = max(sizes)
    rows = {name: demand(name, config, custom) for name in config['arrangements']}
    count = len(sizes) * config['repeats']
    objects = count * sum(row.objects for row in rows.values())
    minimum = count * sum(row.minimum_bytes for row in rows.values()) + sum(sizes) * len(rows) * config['repeats']
    if report:
        for name, row in rows.items():
            print(f'{name} per run  {row.objects} objects  at least {row.minimum_bytes + largest} bytes for the largest task')
        print(f'{count * len(rows)} runs  {objects} retained objects  at least {minimum} bytes on a fresh plane')
    for name, row in rows.items():
        require_capacity(name + ' RunObjects', row.objects, policy['RunObjects'])
        require_capacity(name + ' RunBytes', row.minimum_bytes + largest, policy['RunBytes'])
    for prefix in ('Tenant', ''):
        require_capacity(prefix + 'Objects', objects, policy[prefix + 'Objects'])
        require_capacity(prefix + 'Bytes', minimum, policy[prefix + 'Bytes'])
