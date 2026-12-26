"""Read run folders: the manifest, the End row of each trial, and records for other programs (schema 1, see README.md)."""
import json
from pathlib import Path

SCHEMA = 1


def end_row(path):
    """Read the last End row and tolerate a partial final line."""
    if not path.exists():
        return None
    with path.open('rb') as stream:
        stream.seek(0, 2)
        position, tail = stream.tell(), b''
        while position:
            size = min(position, 8192)
            position -= size
            stream.seek(position)
            tail = stream.read(size) + tail
            lines = tail.split(b'\n')
            for line in reversed(lines[1:] if position else lines):
                try:
                    row = json.loads(line)
                except (ValueError, UnicodeDecodeError):
                    continue
                if row.get('type') == 'End':
                    return row
            tail = lines[0]
    return None


def manifest(folder):
    return json.loads((folder / 'run.json').read_text())


def records(folder):
    return [(trial, end_row(folder / 'trials' / (trial['id'] + '.jsonl'))) for trial in manifest(folder)['trials']]


def rows(path):
    """Each row of a record. A torn line is skipped."""
    found = []
    for line in path.read_text(errors='ignore').splitlines():
        try:
            found.append(json.loads(line))
        except ValueError:
            continue
    return found


def archived(folder, trial):
    """The records of the earlier attempts of a trial, in attempt order."""
    return sorted((folder / 'trials').glob(trial['id'] + '.*.jsonl'), key=lambda path: int(path.stem.rsplit('.', 1)[1]))


def once(plane):
    """Return a check for the ModelReply rows of one trial in attempt order. It is true for a call that no earlier row recorded.
    On plane a resume attaches to the kernel run of the trial. It records each row of that run again, with the same agent and seq.
    On each other profile a resume starts again, so each attempt has its own calls."""
    seen = set()

    def new(row):
        key = row.get('agent'), row.get('seq')
        fresh = not plane or key not in seen
        seen.add(key)
        return fresh
    return new


def load(folder):
    """Return one record for each trial, in the order of run.json. Tokens and cost include each earlier attempt and an attempt without End.
    On plane each call of the kernel run counts once."""
    folder, found = Path(folder), []
    plane = manifest(folder).get('profile') == 'plane'
    for trial, end in records(folder):
        current, paths = folder / 'trials' / (trial['id'] + '.jsonl'), archived(folder, trial)
        new = once(plane)
        # On plane the End of the last attempt also counts the calls that it records again. The rows give the totals.
        paid = paths + ([current] if (end is None or plane) and current.exists() else [])
        usage = ([end] if end and not plane else []) + [row for path in paid for row in rows(path)
                                                        if row.get('type') == 'ModelReply' and new(row)]
        priced = all(row.get('cost') is not None or not row.get('tokens') for row in usage)  # A row with no tokens has no price.
        fields = {key: (end or {}).get(key) for key in ('class', 'quality', 'answer', 'agent', 'detail')}
        if end and end['class'] != 'scored':
            fields['quality'] = 0  # Only the hidden scorer gives quality.
        found.append({'schema': SCHEMA, **trial, 'state': 'done' if end else 'in_flight' if current.exists() else 'waiting',
                      'attempts': len(paths) + current.exists(), **fields,
                      'tokens': sum(row.get('tokens', 0) for row in usage), 'cost': sum(row.get('cost') or 0 for row in usage) if priced else None})
    return found


def calls(folder):
    """Return one record for each model call of each attempt. `think` is the gap from the previous row of the agent, its CallModel row.
    On plane a call that an earlier attempt recorded is not listed again."""
    folder, found = Path(folder), []
    info = manifest(folder)
    for trial in info['trials']:
        new = once(info.get('profile') == 'plane')
        current = folder / 'trials' / (trial['id'] + '.jsonl')
        for path in archived(folder, trial) + ([current] if current.exists() else []):
            attempt, last = None, {}
            for row in rows(path):
                if row.get('type') == 'Trial':
                    attempt = row.get('attempt')
                if row.get('agent') is None:
                    continue
                if row.get('type') == 'ModelReply' and row['agent'] in last and new(row):
                    found.append({'schema': SCHEMA, 'trial': trial['id'], 'attempt': attempt, 'arrangement': trial['arrangement'],
                                  'agent': row['agent'], 'start': last[row['agent']], 'end': row['time'], 'think': row['time'] - last[row['agent']],
                                  'tokens': row.get('tokens'), 'cost': row.get('cost')})
                last[row['agent']] = row['time']
    return found
