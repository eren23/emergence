"""Run experiments and read their records."""
import argparse
from collections import Counter
from collections.abc import Callable
import contextlib
import fcntl
import json
import os
from pathlib import Path
import random
import signal
import subprocess
import sys
import time
import uuid

from .contract import CLASSES
from .results import calls, end_row, load, manifest, records


def started(pid):
    """Return the start time of a process, or None. With the identifier it names one process, also after reuse."""
    import psutil
    try:
        if sys.platform == 'linux':  # Clock ticks after boot. A step of the wall clock moves the create_time of psutil, not this value.
            return int(Path(f'/proc/{pid}/stat').read_text().rsplit(')', 1)[1].split()[19])
        return psutil.Process(pid).create_time()
    except (psutil.Error, OSError, ValueError, IndexError):
        return None


def alive(pid, start):
    """Test that a saved process identifier still names the process that started at the saved time."""
    return isinstance(pid, int) and pid > 0 and start is not None and started(pid) == start


def interrupt(pid, start):
    """Send SIGINT to the driver of the run. Return False if the saved PID names no process or another process."""
    if not alive(pid, start):
        return False
    try:
        if not hasattr(os, 'pidfd_open'):
            # ponytail: macOS has no pidfd. The PID gets a new owner between the check and the kill only after a full wrap of the PID space.
            os.kill(pid, signal.SIGINT)
            return True
        descriptor = os.pidfd_open(pid)  # Linux: the descriptor names one process, so the check after the open covers the process that gets the signal.
        try:
            if not alive(pid, start):
                return False
            signal.pidfd_send_signal(descriptor, signal.SIGINT)
            return True
        finally:
            os.close(descriptor)
    except ProcessLookupError:
        return False


def save(folder, info):
    path = folder / 'run.tmp'
    path.write_text(json.dumps(info, indent=2) + '\n')
    path.replace(folder / 'run.json')


def run(args):
    from .glue import code_digest, evaluate, experiment

    config, trials = experiment(args.file, args.profile)
    code = code_digest(config)
    folder = Path(args.out or Path('results') / (config['name'] + '-' + time.strftime('%Y%m%d-%H%M%S'))).resolve()
    folder.mkdir(parents=True, exist_ok=True)
    with (folder / '.lock').open('a') as lock, contextlib.ExitStack() as handlers:
        # Background jobs can inherit an ignored SIGINT. Handle all three signals through the sweep.
        for signum in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
            previous = signal.signal(signum, signal.default_int_handler)
            handlers.callback(signal.signal, signum, previous)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise ValueError('the run process is alive') from None
        old = manifest(folder) if (folder / 'run.json').exists() else None
        if old:
            if old['experiment'] != config or old['profile'] != args.profile or old['trials'] != trials:
                raise ValueError('the experiment or profile does not match run.json')
            # One run has one version of the lab code, the task data and the modules of the experiment. Each Trial row names it.
            for path in (folder / 'trials').glob('*.jsonl'):
                with path.open() as stream:
                    line = stream.readline()
                if line.endswith('\n') and json.loads(line).get('code', code) != code:  # A torn first line has no code yet.
                    raise ValueError(f'the code digest changed since the run started ({path.name} has another one than {code}): start a new run')
        elif any((folder / 'trials').glob('*.jsonl')):  # save() writes run.json before the first record, so it was removed.
            raise ValueError('the folder has trial records but no run.json: start a new run in a new folder')
        info = {'experiment': config, 'profile': args.profile, 'pid': os.getpid(), 'started': started(os.getpid()), 'trials': trials,
                'start': time.time(), 'run_id': old['run_id'] if old else uuid.uuid4().hex}
        code = None
        try:
            (folder / 'trials').mkdir(exist_ok=True)
            pending = []
            for trial in trials:
                path = folder / 'trials' / (trial['id'] + '.jsonl')
                if end_row(path) is not None:
                    continue
                if path.exists():
                    attempt = 1
                    while path.with_suffix(f'.{attempt}.jsonl').exists():
                        attempt += 1
                    path.rename(path.with_suffix(f'.{attempt}.jsonl'))
                pending.append(trial)
            save(folder, info)
            print(folder, flush=True)
            if old:
                sweep(info, folder, kernel=False)  # A killed run leaves its sandboxes. Its kernel runs resume.
            code = evaluate(config, args.profile, folder, pending, info['run_id'], args.parallel) if pending else 0
        finally:
            failure = sys.exc_info()[1]
            if failure is not None:
                info['error'] = f'{type(failure).__name__}: {failure}'
            try:
                sweep(info, folder)
            except Exception as error:  # The primary cause stays, and a failed removal is never hidden behind it.
                print(f'cleanup unconfirmed: {error}', file=sys.stderr, flush=True)
                info['cleanup'] = f'unconfirmed: {error}'
                if failure is None and not code:
                    save(folder, info)
                    raise
            if failure is not None or 'cleanup' in info:
                with contextlib.suppress(OSError):
                    save(folder, info)
        if code == 1:
            info['error'] = 'the evaluation failed: the End rows of class platform have the cause'
        if code in (2, 3):
            info['stopped'] = 'key limit' if code == 2 else 'possible key limit'
        info['finished'] = time.time()
        save(folder, info)
        return code


def status(folder):
    folders = [folder] if (folder / 'run.json').exists() else sorted(p.parent for p in folder.glob('*/run.json'))
    for root in folders:
        counts = Counter()
        for trial, end in records(root):
            counts['done' if end else 'in_flight' if (root / 'trials' / (trial['id'] + '.jsonl')).exists() else 'waiting'] += 1
            if end:
                counts[end['class']] += 1
        stopped = (' stopped=' + manifest(root)['stopped'].replace(' ', '-') if 'stopped' in manifest(root) else '') + \
            (' cleanup=unconfirmed' if 'cleanup' in manifest(root) else '') + (' error' if 'error' in manifest(root) else '')
        print(str(root) + ' ' + ' '.join(f'{key}={counts[key]}' for key in ('waiting', 'in_flight', 'done', *CLASSES)) + stopped)


def bootstrap(differences, seed=0, resamples=10_000, tests=1):
    """Give the 90% bootstrap interval of the mean paired difference and the verdict. Each resample draws the pairs with replacement.
    With more than one primary test, each tail is 5% divided by the count of tests (Bonferroni, study G5).
    experiments/g5_contrasts.py imports it, and studies/g7/analysis.py imports that file."""
    draw = random.Random(seed).choices
    means = sorted(sum(draw(differences, k=len(differences))) / len(differences) for _ in range(resamples))
    cut = resamples // (20 * tests)
    low, high = means[cut], means[-1 - cut]  # At most 5% / tests of the means are below low or above high.
    return f'interval=[{low:g}, {high:g}] ' + ('positive' if low > 0 else 'negative' if high < 0 else 'inconclusive')


def report(folder, form=None):
    if form:  # One JSON object for each trial or for each model call (schema 1, README.md).
        for record in (load if form == 'json' else calls)(folder):
            print(json.dumps(record))
        return
    data = load(folder)
    for name in dict.fromkeys(r['arrangement'] for r in data):
        group = [r for r in data if r['arrangement'] == name]
        counts, costs = Counter(r['class'] for r in group), [r['cost'] for r in group]
        print(f'{name}: trials={len(group)} ' + ' '.join(f'{key}={counts[key]}' for key in CLASSES)
              + f' quality={sum(r["quality"] or 0 for r in group) / len(group):g}'
              + f' tokens={sum(r["tokens"] for r in group)} cost={"unknown" if None in costs else sum(costs)}')


def clear(listing: Callable[[], list[str]], remove: Callable[[str], bool], removed: str, kind: str, tries: int = 1) -> None:
    """List the sandboxes of the run, remove each one, and list again until none stays or the tries end (0.5 s apart)."""
    for name in filter(remove, listing()):  # A sandbox can go away between the list and the removal.
        print(f'{removed} {name}', flush=True)
    for attempt in range(tries):
        time.sleep(0.5 if attempt else 0)
        if not (left := listing()):
            return
    raise RuntimeError(f'{kind} of the run stay: ' + ' '.join(left))


def sweep(info, folder, kernel=True):
    """Remove each sandbox that has the label of the run."""
    from .glue import PROFILES, Docker, K8s, MicroVM, Plane, cluster
    target, context = folder / 'kube-target.json', folder / 'kube-context.json'
    match PROFILES.get(info['profile']):
        case Docker():
            clear(lambda: subprocess.run(['docker', 'ps', '-aq', '--filter', 'label=lab.run=' + info['run_id']],
                                         capture_output=True, text=True, check=True).stdout.split(),
                  lambda name: subprocess.run(['docker', 'rm', '-f', name], capture_output=True).returncode == 0, 'removed container', 'containers')
        case MicroVM():  # E2B lists a sandbox for a short time after it accepts the kill.
            from e2b import Sandbox
            from .microvm import boxes
            clear(lambda: boxes(info['run_id']), Sandbox.kill, 'deleted sandbox', 'sandboxes', tries=20)
        case Plane() if kernel:  # A kernel run of the folder that did not close gets the kernel cancel.
            from lab_plane.profile import cancel_runs
            try:
                cancel_runs(info['experiment'], folder)
            finally:  # A close that times out does not keep the namespace of the scorer sandboxes.
                sweep(info, folder, kernel=False)
        case K8s() | Plane() if context.exists():  # No context file: the run made no namespace.
            # The namespace of the run has each pod, each policy and each Helm release of it. It is in the cluster of the run,
            # not in the current context of the caller. A changed or unknown cluster stops the cleanup with an error.
            name = 'lab-' + info['run_id']
            if not target.exists():  # A run of an older lab version kept no cluster identity.
                raise RuntimeError(f'the run kept no cluster identity: delete the namespace {name} in the cluster of the run, then delete {context}')
            base = os.environ.get('KUBECONFIG') or str(Path.home() / '.kube/config')
            kube = ['kubectl', '--context', name]
            environment = {**os.environ, 'KUBECONFIG': os.pathsep.join([str(context), base])}
            cluster(folder, kube, environment)
            result = subprocess.run(kube + ['delete', 'namespace', name, '--ignore-not-found', '--wait'],
                                    env=environment, check=True, capture_output=True, text=True, timeout=600)
            print(result.stdout.strip(), flush=True)
        case _:  # Local, a run that made no namespace, or a profile of an older lab version: no cleanup here.
            pass


def cancel(folder):
    with (folder / '.lock').open('a') as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            active = False
        except BlockingIOError:
            active = True
        info = manifest(folder)
        if active:
            pid = info['pid']
            if info.get('finished') or not interrupt(pid, info.get('started')):
                raise ValueError('the run is starting or stopping; run lab cancel again')
            deadline = time.monotonic() + 60
            while (remaining := deadline - time.monotonic()) > 0:
                try:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    time.sleep(min(0.1, remaining))
            else:
                raise ValueError(f'run driver {pid} did not stop within 60 s')
            print(f'sent SIGINT to {pid}')
        sweep(info, folder)


def main(argv=None):
    parser = argparse.ArgumentParser(prog='lab')
    commands = parser.add_subparsers(dest='command', required=True)
    plan = commands.add_parser('preflight', help='Check plane artifact capacity offline.')
    plan.add_argument('file', type=Path)
    plan.add_argument('--limits', default=os.environ.get('LAB_PLANE_LIMITS'))
    start = commands.add_parser('run')
    start.add_argument('file', type=Path)
    start.add_argument('--profile', choices=('local', 'docker', 'k8s-gvisor', 'k8s-kata', 'microvm', 'plane'), required=True)
    start.add_argument('--out', type=Path)
    start.add_argument('--parallel', type=int, default=4, help='trials that run at one time')
    for name in ('status', 'cancel', 'report', 'view'):
        command = commands.add_parser(name)
        command.add_argument('dir', type=Path, nargs='?' if name == 'status' else None,
                             default=Path('results'))
        if name == 'report':
            form = command.add_mutually_exclusive_group()
            form.add_argument('--json', dest='form', action='store_const', const='json', help='one JSON object for each trial')
            form.add_argument('--calls', dest='form', action='store_const', const='calls', help='one JSON object for each model call')
    args = parser.parse_args(argv)
    try:
        if args.command == 'preflight':
            from lab_plane.quotas import check, read_limits
            from .glue import read_plan
            check(*read_plan(args.file, 'plane'), read_limits(args.limits), report=True)
            return 0
        if args.command == 'run':
            return run(args)
        if args.command == 'view':
            return subprocess.call(['inspect', 'view', '--log-dir', str(args.dir / 'inspect')])
        globals()[args.command](args.dir, *([args.form] if args.command == 'report' else []))
        return 0
    except (ValueError, OSError, KeyError, RuntimeError, subprocess.CalledProcessError) as error:
        parser.exit(1, f'lab: {error}\n')
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    sys.exit(main())
