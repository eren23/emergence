#!/usr/bin/env python3
"""gate.py: the lean-cut gate of the lab. tests/run.sh runs it before the unit tests. Stdlib only, Python 3.12.

It checks three kinds of totals against .lean-cut.json. Each total can only go down:
- the meter (tools/meter.py): the lines, branches and suppressions of each code group,
- ruff: the violations for each group and rule (the rules are in pyproject.toml),
- mypy: the errors for each group and error code (strict, for lab and lab_plane).
A growth fails the gate. A shrink passes, and the gate says that the baseline can go down.
These also fail: a code file that the meter does not count, a new group, a "# ruff:" or "# mypy:" comment in a code file,
more suppressions in a test group, and a change of the ruff or mypy rules, of the dev pins, of the meter or of this file.
ruff and mypy read only pyproject.toml, so a config file in a folder or a .gitignore entry does not change the counts.
A file can move inside its group without a raise.
The frozen paths (studies/g7, experiments/g5_contrasts.py) are not linted. The gate reports their ruff count apart.

  .venv/bin/python tools/gate.py                 check
  .venv/bin/python tools/gate.py --lower REASON  write the new totals, only when no total grew
  .venv/bin/python tools/gate.py --raise REASON  write the new totals when a total grew. The owner approves it in the PR.

To delete a group or add one, edit GROUPS and write the baseline with --raise 'cut: ...'. The PR shows the totals.
Do not use meter.py --write-baseline on .lean-cut.json: it drops the ruff and mypy counts.
"""

import argparse
import hashlib
import importlib.metadata
import json
import os
import re
import subprocess
import sys
import tomllib
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

import meter

ROOT = Path(__file__).resolve().parent.parent
BASELINE = Path('.lean-cut.json')  # relative to ROOT, like the group names
GROUPS = ['lab', 'lab_plane', 'studies/g7', 'studies/g8', 'studies/g9', 'studies/g10', 'studies/g12', 'studies/g13', 'studies/g14', 'measure', 'experiments', 'examples', 'tests', 'tests_plane']
LINT = ['lab', 'lab_plane', 'studies', 'measure', 'experiments', 'examples', 'tests', 'tests_plane', 'tools']
FROZEN = ['studies/g7', 'experiments/g5_contrasts.py']  # excluded in pyproject.toml, so only an explicit path lints them
RUN = '.venv/bin/python tools/gate.py'
VENV = 'Make the venv from the lock: python3.12 -m venv .venv && .venv/bin/pip install --require-hashes -r measure/requirements.lock'
GROWTH = f'gate: FAILED. A total grew. Remove the growth, or raise the baseline with {RUN} --raise REASON. The owner approves a raise in the PR.'

Finding = tuple[str, int, str]  # file, line, rule or error code
Counts = dict[str, dict[str, int]]  # group -> rule or error code -> count


def tool(*args: str) -> str:
    """The output of a tool of the venv. A missing or crashed tool fails the gate."""
    done = subprocess.run([sys.executable, '-m', *args], capture_output=True, text=True, check=False)
    if done.returncode > 1 or (done.returncode == 1 and not done.stdout.strip()):
        sys.exit(f'gate: {args[0]} did not run (exit {done.returncode}). {VENV}\n{done.stderr.strip()}')
    return done.stdout


def installed(name: str) -> str:
    try:
        return importlib.metadata.version(name)
    except importlib.metadata.PackageNotFoundError:
        return 'none'


def ruff(paths: list[str]) -> list[Finding]:
    rows = json.loads(tool('ruff', 'check', '--config', 'pyproject.toml', '--no-respect-gitignore', '--output-format', 'json', '--exit-zero',
                           '--no-cache', *paths))
    return [(str(Path(r['filename']).resolve().relative_to(ROOT)), r['location']['row'], r['code'] or 'syntax') for r in rows]


def mypy() -> list[Finding]:
    rows = [json.loads(line) for line in tool('mypy', '--config-file', 'pyproject.toml', '-O', 'json').splitlines()]
    return [(r['file'], r['line'], r['code'] or 'none') for r in rows if r['severity'] == 'error']


def group(file: str) -> str:
    """The group of GROUPS that holds the file. A file outside the groups (tools) uses its top folder."""
    return next((g for g in GROUPS if file.startswith(f'{g}/')), file.split('/')[0])


def count(findings: list[Finding]) -> Counts:
    counts: Counts = {}
    for (g, code), n in sorted(Counter((group(f[0]), f[2]) for f in findings).items()):
        counts.setdefault(g, {})[code] = n
    return counts


def compare(name: str, findings: list[Finding], base: Counts) -> tuple[bool, bool]:
    """Print each group and code that grew, with the files and lines of its findings. Give (grew, shrank)."""
    now = count(findings)
    grew = [(g, c) for g, codes in now.items() for c, n in codes.items() if n > base.get(g, {}).get(c, 0)]
    for g, c in grew:
        print(f'gate: {name} {g} {c}: {now[g][c]} > {base.get(g, {}).get(c, 0)}')
        where: dict[str, list[str]] = {}
        for file, line, code in findings:
            if code == c and group(file) == g:
                where.setdefault(file, []).append(str(line))
        print(*(f'    {file} lines {", ".join(lines)}' for file, lines in sorted(where.items())), sep='\n')
    total, before = len(findings), sum(n for codes in base.values() for n in codes.values())
    print(f'gate: {name} {"FAILED" if grew else "ok"}: {total} now, {before} in the baseline')
    return bool(grew), total < before


def coverage() -> list[str]:
    """Report each file that only Git or only the meter sees. A raise cannot cover a missing file."""
    listed = subprocess.check_output(['git', 'ls-files', '-z', '--cached', '--others', '--exclude-standard', '--', '*.py', '*.go'])
    tools = {'tools/meter.py', 'tools/meter.go', 'tools/gate.py'}
    code = {name for name in os.fsdecode(listed).split('\0') if name and Path(name).is_file()} - tools
    root = Path.cwd().resolve()
    measured = {str(path.relative_to(root)) for group in GROUPS for path in meter.files(group)}
    bad = [f'{name} is missing from the meter' for name in sorted(code - measured)]
    bad += [f'{name} is missing from the Git list' for name in sorted(measured - code)]
    bad += [f'{name} changes the lint rules for the file' for name in sorted(code)
            if re.search(r'#\s*(ruff|mypy)\s*:', Path(name).read_text())]
    return bad


def unseen(groups: meter.Groups, base: meter.Groups) -> list[str]:
    bad = coverage()
    bad += [f'{g} is a new group' for g in groups if g not in base]
    bad += [f'{g} has more suppressions' for g, v in base.items()
            if g.endswith(' [tests]') and g in groups and groups[g]['suppressions'] > v['suppressions']]  # the meter ratchets code groups only
    return bad


def check(rules: str, groups: meter.Groups, lint: list[Finding], types: list[Finding]) -> tuple[bool, bool]:
    """Compare the new totals with the baseline. Give (grew, shrank)."""
    base = json.loads(BASELINE.read_text())
    bad = unseen(groups, base['groups'])
    bad += [f'the ruff or mypy rules, the dev pins, tools/meter.py or tools/gate.py changed. Write the baseline with {RUN} --raise REASON'
            ] if base.get('rules') != rules else []
    for line in bad:
        print(f'gate: {line}')
    grew = meter.check(groups, BASELINE) != 0 or bool(bad)
    shrank = any(groups[g][k] < v[k] for g, v in base['groups'].items() if g in groups and not g.endswith(' [tests]')
                 for k in meter.RATCHET)
    for name, findings in (('ruff', lint), ('mypy', types)):
        more, less = compare(name, findings, base.get(name, {}))
        grew, shrank = grew or more, shrank or less
    return grew, shrank


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    write = p.add_mutually_exclusive_group()
    write.add_argument('--lower', metavar='REASON', help='write the new totals, only when no total grew')
    write.add_argument('--raise', dest='up', metavar='REASON', help='write the new totals. The owner approves it in the PR.')
    a = p.parse_args()
    os.chdir(ROOT)
    conf = tomllib.loads(Path('pyproject.toml').read_text())
    pins = dict(d.split('==') for d in conf['project']['optional-dependencies']['dev'])
    for name, want in pins.items():
        if (have := installed(name)) != want:
            sys.exit(f'gate: the venv has {name} {have}, and pyproject.toml pins {want}. {VENV}')
    groups = meter.measure(GROUPS)[0]
    meter.report(groups, [], [], 0)
    lint, types = ruff(LINT), mypy()
    print(f'gate: frozen, report only: {len(ruff(FROZEN))} ruff violations in {" and ".join(FROZEN)}')
    what = [conf['tool'].get('ruff'), conf['tool'].get('mypy'), pins, Path('tools/meter.py').read_text(), Path('tools/gate.py').read_text()]
    rules = hashlib.sha256(json.dumps(what, sort_keys=True).encode()).hexdigest()[:16]
    record = {'rules': rules, 'groups': groups, 'ruff': count(lint), 'mypy': count(types)}
    if a.up and (missing := coverage()):
        print(*missing, sep="\n")
        return 1
    if not a.up:
        grew, shrank = check(rules, groups, lint, types)
        if grew:
            print(GROWTH)
            return 1
        if not a.lower:
            print('gate: ok' + (f'. A total went down, so the baseline can go down: {RUN} --lower REASON' if shrank else ''))
            return 0
    reason = a.up or a.lower
    BASELINE.write_text(json.dumps({'date': datetime.now(UTC).strftime('%Y-%m-%d'), 'reason': reason, **record}, indent=1) + '\n')
    print(f'gate: wrote {BASELINE} ({reason}).' + (' The owner approves this raise in the PR.' if a.up else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
