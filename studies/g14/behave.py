"""What does a program do? Run many programs for one task on the same inputs, in a container with no network, and keep a mark for each result. Nobody needs the right results.

    run([{'first': program, 'tests': [test file, ...], 'programs': [program, ...], 'seed': text, 'fill': number}, ...]) -> [{'inputs': [text], 'marks': [[mark for each input] for each program]}, ...]

The inputs come from test files: each call of a test to a function of the first program is an input. If these are fewer than `fill`, changed copies of them are more inputs.
A wrong expected result in a test file does not matter, because only the call counts.
Two programs with the same mark gave the same result, or the same kind of error. The mark of a call that took too much computing time is "late".
"""
import importlib
import json
import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'g12'))
bench = importlib.import_module('bench')
CALL, WHOLE = 0.5, 8  # The seconds of computing of one call, and of one program. An input must take the first program less than a tenth of a call.

# The program in the container. It loads pytest one time. For each task, one fork runs the visible tests and keeps the calls, and a fork of that one runs each program.
RUNNER = r"""
import os, sys
if os.environ.get('PYTHONHASHSEED') != '0':
    os.environ['PYTHONHASHSEED'] = '0'; os.execv(sys.executable, [word for word in sys.orig_argv if word != '-I'])
import copy, hashlib, importlib, json, math, random, select, shutil, signal, tempfile, time, types
import pytest, _pytest.assertion.rewrite, _pytest.python, _pytest.doctest
CALL, WHOLE = float(sys.argv[1]), float(sys.argv[2])
MARKS = ' \n\t,.;:"\'\\/|-_+*#@()[]{}<>=&%0159aZ\u00e9\u0663'
class Late(BaseException): pass
def late(*_): raise Late
def plain(value, deep=0):
    if deep > 40: return '...'
    if isinstance(value, bool) or value is None: return repr(int(value)) if value is not None else 'None'
    if isinstance(value, (int, float)): return repr(int(value)) if isinstance(value, int) or value.is_integer() and abs(value) < 1e15 else format(value, '.9g')
    if isinstance(value, (str, bytes, bytearray)): return repr(value)
    if isinstance(value, dict): return '{' + ','.join(sorted(plain(key, deep + 1) + ':' + plain(one, deep + 1) for key, one in list(value.items())[:5000])) + '}'
    if isinstance(value, (set, frozenset)): return 'set' + ','.join(sorted(plain(one, deep + 1) for one in value))
    if isinstance(value, (list, tuple)): return ('[' if isinstance(value, list) else '(') + ','.join(plain(one, deep + 1) for one in value[:5000]) + ']'
    if isinstance(value, types.GeneratorType) or hasattr(value, '__next__'): return 'next' + plain([one for _, one in zip(range(1000), value)], deep + 1)
    if hasattr(value, '__dict__') and not callable(value): return type(value).__name__ + plain(vars(value), deep + 1)
    return type(value).__name__
def kind(error):
    names = [one.__name__ for one in type(error).__mro__]
    return 'error ' + (names[-4] if len(names) > 3 else names[0])
def change(value, rng, deep=0):
    if isinstance(value, bool): return not value
    if isinstance(value, int): return rng.choice([value + 1, value - 1, 0, 1, -value, value * 2, value // 2, value + rng.randint(-9, 9), rng.randint(0, max(3, 2 * abs(value)))])
    if isinstance(value, float) and not math.isfinite(value): return rng.choice([0.0, 1.0, -value])
    if isinstance(value, float): return rng.choice([value + 1, value - 1, 0.0, -value, value / 2, value * 1.5, round(value), value + rng.random()])
    if isinstance(value, (str, bytes)):
        text = value if isinstance(value, str) else value.decode('latin-1'); at, to = sorted((rng.randint(0, len(text)), rng.randint(0, len(text)))); mark = rng.choice(MARKS + text)
        new = rng.choice([text[:at] + text[at + 1:], text[:at] + mark + text[at:], text[:at] + mark + text[at + 1:], text[:at] + text[to:], text[:to] + text[at:], text[:at], text[at:], text + text, text.swapcase(), ' ' + text, text + ' ', ''])
        return new if isinstance(value, str) else new.encode('latin-1', 'replace')
    if isinstance(value, (list, tuple)) and type(value) in (list, tuple):
        new, way = list(value), rng.randrange(7)
        if way == 0 or not new: new = [] if value else new
        elif way == 1: new.pop(rng.randrange(len(new)))
        elif way == 2: new.insert(rng.randrange(len(new) + 1), copy.deepcopy(rng.choice(new)))
        elif way == 3: rng.shuffle(new)
        else: at = rng.randrange(len(new)); new[at] = change(new[at], rng, deep + 1)
        return type(value)(new)
    if type(value) is dict and value:
        new, key = dict(value), rng.choice(list(value))
        if rng.random() < .3: del new[key]
        else: new[key] = change(new[key], rng, deep + 1)
        return new
    if type(value) in (set, frozenset) and value: return type(value)(change(list(value), rng, deep + 1))
    return value
def safe(value):
    try: return copy.deepcopy(value)
    except Exception: return value
def record(program, files, home):
    calls, inside, most = [], [0], [0]
    os.mkdir('src'); os.mkdir('tests'); open('src/solution.py', 'w').write(program)
    sys.path.insert(0, home); module = importlib.import_module('src.solution')
    def wrap(name, function):
        def call(*args, **named):
            if not inside[0] and len(calls) < most[0]: calls.append((name, safe(args), safe(named)))
            inside[0] += 1
            try: return function(*args, **named)
            finally: inside[0] -= 1
        return call
    for name, one in list(vars(module).items()):
        if isinstance(one, types.FunctionType) and not name.startswith('_') and one.__module__ == module.__name__: setattr(module, name, wrap(name, one))
    signal.signal(signal.SIGALRM, late)
    for number, text in enumerate(files):
        name, most[0], inside[0] = f'tests/test_{number}.py', len(calls) + 400, 0; open(name, 'w').write(text); signal.alarm(10)
        try: pytest.main(['-q', '--disable-warnings', '-p', 'no:cacheprovider', '--rootdir', home, '--basetemp', home + '/t', name])
        except BaseException: pass
        finally: signal.alarm(0)
    return calls
def inputs(calls, seed, fill):
    rng, found, seen = random.Random(seed), [], set()
    def add(one):
        try: key = one[0] + plain(one[1]) + plain(one[2])
        except Exception: return
        if len(key) < 20000 and key not in seen: seen.add(key); found.append(one)
    for one in calls: add(one)
    first = list(found)
    for _ in range(fill * 5):
        if len(found) >= fill or not first: break
        name, args, named = rng.choice(first); args, named = list(safe(args)), dict(safe(named))
        for _ in range(rng.choice([1, 1, 1, 2, 3])):
            at = rng.randrange(max(1, len(args) + len(named)))
            if at < len(args): args[at] = change(args[at], rng)
            elif named: key = list(named)[at - len(args)]; named[key] = change(named[key], rng)
        add((name, tuple(args), named))
    return found
def marks(program, todo, out, limit=CALL, timer=signal.ITIMER_PROF):
    space, end = {'__name__': 'solution'}, time.process_time() + WHOLE
    for number in (signal.SIGPROF, signal.SIGALRM): signal.signal(number, late)
    signal.setitimer(timer, WHOLE)
    try: exec(compile(program, 'solution.py', 'exec'), space)
    except BaseException: return
    for name, args, named in todo:
        left = end - time.process_time()
        try:
            if left <= 0: raise Late
            random.seed(0); signal.setitimer(timer, min(limit, left))
            result = plain(space[name](*safe(args), **safe(named)))
        except Late: result = 'late'
        except BaseException as error: result = kind(error)
        finally: signal.setitimer(timer, 0)
        os.write(out, (result if result == 'late' or result.startswith('error ') else hashlib.sha256(result.encode('utf-8', 'surrogatepass')).hexdigest()[:10]).encode() + b'\n')
def fork(work, seconds):
    read, write = os.pipe(); pid = os.fork()
    if not pid:
        try:
            os.close(read); os.setsid(); null = os.open(os.devnull, os.O_RDWR)
            for number in (0, 1, 2): os.dup2(null, number)
            work(write)
        finally: os._exit(0)
    os.close(write); data, end = b'', time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0 and select.select([read], [], [], left)[0] and (piece := os.read(read, 1 << 16)): data += piece
    os.close(read)
    for stop in (os.killpg, os.kill):
        try: stop(pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError): pass
    os.waitpid(pid, 0); return data
def task(job, home, out):
    os.chdir(home); os.environ.update(HOME=home, TMPDIR=home); sys.setrecursionlimit(3000)
    todo = inputs(record(job['first'], job['tests'], home), job['seed'], job['fill'])
    quick = fork(lambda write: marks(job['first'], todo, write, CALL / 10, signal.ITIMER_REAL), 3 * WHOLE).decode().split('\n')[:-1]
    todo = [one for one, mark in zip(todo, quick) if mark != 'late']  # Also no input that makes a program wait.
    os.write(out, (json.dumps([(name + plain(args) + (plain(named) if named else ''))[:300] for name, args, named in todo]) + '\n').encode())
    for program in job['programs']:
        found = fork(lambda write: marks(program, todo, write), WHOLE + 2).decode().split('\n')[:-1]
        os.write(out, (json.dumps(found + ['late'] * (len(todo) - len(found)) if found else []) + '\n').encode())
for line in sys.stdin:
    job = json.loads(line); home = tempfile.mkdtemp(dir='/tmp')
    rows = [json.loads(row) for row in fork(lambda write: task(job, home, write), 60 + (WHOLE + 2) * len(job['programs'])).split(b'\n')[:-1]]
    shutil.rmtree(home, ignore_errors=True)
    print(json.dumps({'inputs': rows[0] if rows else [], 'marks': rows[1:]}), flush=True)
"""


def _container(jobs):
    argv = ['docker', 'run', '--rm', '-i', '--network', 'none', '--read-only', '--cap-drop', 'ALL', '--security-opt', 'no-new-privileges', '--user', '65534:65534',
            '--memory', '1g', '--memory-swap', '1g', '--cpus', '1', '--pids-limit', '256', '--tmpfs', '/tmp:rw,nosuid,nodev,size=128m,mode=1777', '--pull', 'never',
            '--log-driver', 'none', bench.IMAGE, 'python', '-I', '-B', '-u', '-c', RUNNER, str(CALL), str(WHOLE)]
    done = subprocess.run(argv, input=''.join(json.dumps(job) + '\n' for job in jobs), capture_output=True, text=True, timeout=3000, check=True, env={key: os.environ[key] for key in ('PATH', 'HOME')})
    found = [json.loads(line) for line in done.stdout.splitlines()]
    if [len(row['marks']) for row in found] != [len(job['programs']) for job in jobs]:
        raise RuntimeError('the container did not run each program: ' + done.stderr[-300:])
    return found


def run(jobs, part=4):
    """The marks of the programs of each job. A program that does not load has no marks."""
    with ThreadPoolExecutor(bench.WORKERS) as pool:
        return [row for rows in pool.map(_container, [jobs[at:at + part] for at in range(0, len(jobs), part)]) for row in rows]
