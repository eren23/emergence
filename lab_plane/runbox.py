"""Run one command in a fresh directory inside the step pod."""
import os
import selectors
import signal
import subprocess
import tempfile
import time
from pathlib import Path

OUTPUT_LIMIT = 16384


def _collect(process, streams, deadline):
    with selectors.DefaultSelector() as selector:
        for pipe, buffer in zip((process.stdout, process.stderr), streams):
            selector.register(pipe, selectors.EVENT_READ, buffer)
        while selector.get_map():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise subprocess.TimeoutExpired(process.args, 0)
            for key, _ in selector.select(remaining):
                chunk = os.read(key.fd, OUTPUT_LIMIT)
                if chunk:
                    key.data.extend(chunk[:OUTPUT_LIMIT - len(key.data)])
                else:
                    selector.unregister(key.fileobj)
    process.wait(timeout=max(0, deadline - time.monotonic()))


def run(command: str, files: dict[str, str], task_files: dict[str, str], limit: float = 10, *,
        base_dir: str = '/work/output') -> tuple[str, int, bool]:
    """Return stdout then stderr, the shell status, and whether the limit fired."""
    with tempfile.TemporaryDirectory(prefix='run-', dir=base_dir) as folder:
        for name, text in {**task_files, **files}.items():
            path = Path(name)
            if path.is_absolute() or '..' in path.parts or not path.parts:
                raise ValueError('file path escapes the run directory')
            path = Path(folder) / path
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
        streams = (bytearray(), bytearray())
        timed_out = False
        with subprocess.Popen(['sh', '-c', command], cwd=folder, start_new_session=True,
                              env={'PATH': os.environ.get('PATH', os.defpath)}, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
            try:
                _collect(process, streams, time.monotonic() + limit)
            except subprocess.TimeoutExpired:
                timed_out = True
            finally:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            status = process.wait()
    prefix = '[run timed out: processes killed]\n' if timed_out else ''
    output = prefix + ''.join(stream.decode(errors='replace') for stream in streams)
    return output, status if status >= 0 else 128 - status, timed_out
