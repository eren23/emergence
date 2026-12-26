"""Durably keep the request before sending a mutation."""
import base64
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import IO
from runtime_orchestrator import APIError, OutcomeUnknown

from .wire import decode, encode

SECTIONS = ('operations', 'releases')  # They grow with the trial, so a save writes only the row that it names.


class Journal:
    """Each line of the file is one JSON object. It merges into data: a section gets its rows, each other key its value (an older lab wrote one line).
    A save appends one line, so a trial writes linear bytes. An open cuts a torn last line, so it must not run while a writer appends.
    After the kernel confirms close, write one snapshot in the original single-line format."""

    def __init__(self, path, run):
        self.path = Path(path)
        self.run, self.data = run, {'version': 1, 'run': run, 'operations': {}}
        if self.path.exists():
            lines = (raw := self.path.read_bytes()).split(b'\n')
            if len(lines) > 1:  # Each save starts a line. A crash can cut the last one short, before its send: the next save goes after it.
                try:
                    decode(lines[-1], len(lines[-1]))
                except ValueError:
                    os.truncate(self.path, len(raw) - len(lines.pop()))
            for line in filter(None, lines):
                for key, value in decode(line, len(line)).items():
                    if key in SECTIONS:
                        self.data.setdefault(key, {}).update(value)
                    else:
                        self.data[key] = value
        if self.data['run'] != run or self.data['version'] != 1:
            raise ValueError('journal identity changed')

    def save(self, section: str | None = None, key: str | None = None) -> None:
        """Make the small keys and the row data[section][key] durable. Each save of a new or a changed row names it."""
        change = {k: self.data[k] for k in self.data.keys() - SECTIONS}
        if section:
            change[section] = {key: self.data[section][key]}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
        with os.fdopen(fd, 'ab') as stream:
            self._write(stream, b'\n' + encode(change))
        self._sync_parent()

    def compact(self) -> None:
        """Replace the log only after the snapshot is durable on the same file system."""
        with NamedTemporaryFile(dir=self.path.parent, delete=False) as stream:
            try:
                self._write(stream, encode(self.data))
                stream.close()
                os.replace(stream.name, self.path)
            finally:
                Path(stream.name).unlink(missing_ok=True)
        self._sync_parent()

    @staticmethod
    def _write(stream: IO[bytes], raw: bytes) -> None:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())

    def _sync_parent(self) -> None:
        fd = os.open(self.path.parent, os.O_RDONLY)  # The entry of a new file.
        try:
            os.fsync(fd)
        finally:
            os.close(fd)

    def request(self, identity):
        row = self.data['operations'].get(identity)
        return base64.b64decode(row['request']) if row else None

    def perform(self, identity, payload, send):
        raw = payload if isinstance(payload, bytes) else encode(payload)
        operations = self.data['operations']
        if identity not in operations:
            operations[identity] = {'request': base64.b64encode(raw).decode()}
            self.save('operations', identity)
        elif self.request(identity) != raw:
            raise ValueError(f'journal operation changed: {identity}')
        row = operations[identity]
        if 'response' not in row:
            try:
                row['response'] = send(self.request(identity))
            except APIError as error:
                if error.status == 429 and error.code == 'exhausted':
                    row['failure'] = {'class': type(error).__name__, 'status': error.status, 'code': error.code}
                    self.save('operations', identity)
                raise
            self.save('operations', identity)
        return row['response']

def create_run(client, journal, budget, limits):
    """Send create once after a scoped 404. Reconcile later by reading."""
    run, scope = journal.run, [client.base_url, client.me().get('organization_id')]
    if not all(isinstance(value, str) and value for value in scope):
        raise ValueError('creation requires a service and organization')
    request = json.dumps({'id': run, 'budget': budget, 'execution_limits': limits}, ensure_ascii=False, separators=(',', ':')).encode()

    def check(response):
        zero = {'tokens': 0, 'micros': 0}
        if (response.get('id') != run or type(response.get('revision')) is not int
                or response['revision'] != 1 or response.get('fenced') is not False
                or response.get('limit') != budget or response.get('used') != zero or response.get('reserved') != zero):
            raise OutcomeUnknown()
        return response
    if journal.request('create') is None:
        try:
            client.inspect(run)
        except APIError as error:
            if (error.status, error.code) != (404, 'not_found'):
                raise
        else:
            raise ValueError('run already exists')
        journal.data['scope'] = scope
        def send(raw):
            payload = json.loads(raw)
            return check(client.create(run, payload['budget'], execution_limits=payload['execution_limits']))
    else:
        if journal.data['scope'] != scope:
            raise ValueError('creation scope changed')
        def send(_):
            try:
                observed = check(client.inspect(run))
                if client.execution_limits(run).get('ceiling') == limits:
                    return observed
            except APIError as error:
                raise OutcomeUnknown() from error
            raise OutcomeUnknown()
    return journal.perform('create', request, send)
