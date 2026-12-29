"""Run Python programs against test files, each pair in its own process inside a container with no network, no key and no files of this computer.

    run([(program, tests), ...]) -> [{test name: True or False}, ...]    a program or a test file that does not load gives {}
"""
import json
import os
import subprocess
from concurrent.futures import ThreadPoolExecutor

IMAGE = 'emergence-g12:1'
WORKERS, EACH, WHOLE = 2, 5, 40  # The containers at one time. The seconds of one test, and of one pair.

# The program in the container. Each line of its input is [program, tests], and each line of its output is {test name: passed}.
# pytest is loaded one time, and each pair runs in a fork of that process, so a pair takes a part of a second.
RUNNER = r"""
import json, os, select, shutil, signal, sys, tempfile, time
import pytest, _pytest.assertion.rewrite, _pytest.python, _pytest.doctest
EACH, WHOLE = int(sys.argv[1]), int(sys.argv[2])
class Watch:
    def __init__(self, out): self.out = out
    def late(self, *_): raise TimeoutError('the test took too long')
    @pytest.hookimpl(wrapper=True)
    def pytest_runtest_protocol(self, item):
        signal.signal(signal.SIGALRM, self.late); signal.alarm(EACH)
        try: return (yield)
        finally: signal.alarm(0)
    def pytest_runtest_logreport(self, report):
        if report.when == 'call' or report.failed: os.write(self.out, (json.dumps([report.nodeid.split('::', 1)[-1], report.passed]) + '\n').encode())
def child(program, tests, home, out):
    os.setsid(); os.chdir(home); os.environ.update(HOME=home, TMPDIR=home, PYTHONHASHSEED='0', PYTHONDONTWRITEBYTECODE='1')
    os.mkdir('src'); os.mkdir('tests'); open('src/solution.py', 'w').write(program); open('tests/test_solution.py', 'w').write(tests)
    null = os.open(os.devnull, os.O_RDWR)
    for number in (0, 1, 2): os.dup2(null, number)
    sys.path.insert(0, home)
    pytest.main(['-q', '--disable-warnings', '-p', 'no:cacheprovider', '--rootdir', home, '--basetemp', home + '/t', 'tests'], plugins=[Watch(out)])
for line in sys.stdin:
    program, tests = json.loads(line); home = tempfile.mkdtemp(dir='/tmp'); read, write = os.pipe(); pid = os.fork()
    if not pid:
        try: os.close(read); child(program, tests, home, write)
        finally: os._exit(0)
    os.close(write); data, end = b'', time.monotonic() + WHOLE
    while (left := end - time.monotonic()) > 0 and select.select([read], [], [], left)[0] and (piece := os.read(read, 1 << 16)): data += piece
    os.close(read)
    try: os.killpg(pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError): pass
    try: os.kill(pid, signal.SIGKILL)
    except ProcessLookupError: pass
    os.waitpid(pid, 0); shutil.rmtree(home, ignore_errors=True); found = {}
    for row in data.split(b'\n'):
        try: name, passed = json.loads(row); found[name] = found.get(name, True) and passed
        except (ValueError, TypeError): pass
    print(json.dumps(found), flush=True)
"""


def _container(jobs):
    argv = ['docker', 'run', '--rm', '-i', '--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--user', '65534:65534',
            '--memory', '768m', '--memory-swap', '768m', '--cpus', '1', '--pids-limit', '256', '--tmpfs', '/tmp:rw,nosuid,nodev,size=128m,mode=1777', '--pull', 'never',
            '--log-driver', 'none', IMAGE, 'python', '-I', '-B', '-u', '-c', RUNNER, str(EACH), str(WHOLE)]
    lines = ''.join(json.dumps(job) + '\n' for job in jobs)
    done = subprocess.run(argv, input=lines, capture_output=True, text=True, timeout=120 + 45 * len(jobs), check=True, env={key: os.environ[key] for key in ('PATH', 'HOME')})
    found = [json.loads(line) for line in done.stdout.splitlines()]
    if len(found) != len(jobs):
        raise RuntimeError(f'the container ran {len(found)} of {len(jobs)} pairs')
    return found


def run(jobs, part=100):
    """The result of each test of each pair. The same pair runs one time."""
    distinct = list(dict.fromkeys(map(tuple, jobs)))
    with ThreadPoolExecutor(WORKERS) as pool:
        parts = pool.map(_container, [distinct[at:at + part] for at in range(0, len(distinct), part)])
        found = dict(zip(distinct, (row for rows in parts for row in rows), strict=True))
    return [found[tuple(job)] for job in jobs]
