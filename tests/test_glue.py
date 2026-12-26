"""Check commands, trial records, budgets, and resume on the local profile."""
import contextlib, fcntl, io, json, os, re, shutil, signal, subprocess, sys, tempfile, time, unittest
from pathlib import Path
from unittest.mock import patch

from lab import __main__ as lab_cli

ROOT = Path(__file__).resolve().parents[1]
CONFIG = 'name = "test"\nmodel = "stub"\ntask_modules = ["my_tasks"]\ntasks = ["my_tasks"]\narrangements = ["single", "independent", "cooperative"]\nrepeats = 1\ncalls = 8\ntokens = 36000\nmessages = 1\n'

@contextlib.contextmanager
def temporary_root():
    """Keep each temporary workspace isolated and return its Path directly."""
    with tempfile.TemporaryDirectory() as directory:
        yield Path(directory)
def experiment_files(root, config=CONFIG, *, output='run'):
    """Write the existing experiment file next to a copy of the task module of examples/external, and return its input and output paths."""
    file, out = root / 'e.toml', root / output
    file.write_text(config)
    shutil.copyfile(ROOT / 'examples/external/my_tasks.py', root / 'my_tasks.py')
    sys.modules.pop('my_tasks', None)  # A run in this process imports the copy of this root, not the copy of an earlier root.
    return file, out

def trial_config(arrangement='single', *, task='my_tasks-1', base=CONFIG, **changes):
    """Build the existing one-task experiment without repeating its substitutions."""
    values = dict(tasks=[task], **changes)
    if arrangement is not None:
        values['arrangements'] = [arrangement]
    for key, value in values.items():
        base = re.sub(rf'(?m)^{key} = .+$', f'{key} = {json.dumps(value)}', base)
    return base

def tool_setup(program):
    """Give the first task of the task module my_tasks the tool `program`. The run imports the task module after this setup, so the patch loads the task late."""
    return f'''from dataclasses import replace
from lab import tasks
load = tasks.load
def one(family=None):
    task = load('my_tasks')[0]
    return [replace(task, files={{**task.files, "tool.py": {program!r}}})]
tasks.load = one
'''

def script_command(setup, file, out, profile, parallel=1):
    argv = ['run', str(file), '--profile', profile, '--out', str(out), '--parallel', str(parallel)]
    script = f'{setup}\nfrom lab.__main__ import main\nraise SystemExit(main({argv!r}))\n'
    return [sys.executable, '-B', '-c', script]
def script_run(root, setup, config=CONFIG, parallel=1, profile='local', env=None):
    file, out = experiment_files(root, config)
    result = subprocess.run(script_command(setup, file, out, profile, parallel), cwd=ROOT,
                            capture_output=True, text=True, env=env, timeout={'local': 300, 'plane': 1800}.get(profile, 600))  # A hang guard: a loaded Mac took 30.5 s.
    return result, out

def tool_trial(root, program, profile, setup='', env=None):
    """Run one trial with a substituted tool and require a record without platform errors."""
    result, out = script_run(root, tool_setup(program) + setup, trial_config(task='my_tasks'), profile=profile, env=env)
    if result.returncode:
        raise AssertionError(result.stdout + result.stderr)
    record = rows(next((out / 'trials').glob('*.jsonl')))
    if record[-1]['class'] == 'platform':
        raise AssertionError(record[-1]['detail'])
    return out, record

@contextlib.contextmanager
def waiting_run(test, root, profile='local', *, config=CONFIG, ignore_int=False, inherit_ignore=False, cleanup=False, extra=''):
    """Wait for a ready marker, normally set on the first model call after sandbox startup."""
    root.mkdir(exist_ok=True)
    file, out = experiment_files(root, config)
    setup = f'''import anyio, signal
from pathlib import Path
from inspect_ai.model._providers.mockllm import MockLLM
from lab import __main__ as lab_cli
sweep = lab_cli.sweep
def witnessed_sweep(info, *args, **kwargs):
    sweep(info, *args, **kwargs)
    Path({str(out / 'swept')!r}).touch()
lab_cli.sweep = witnessed_sweep
async def slow(*a, **kw):
    if {ignore_int!r}:
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    Path({str(out / 'ready')!r}).touch()
    await anyio.sleep_forever()
MockLLM.generate = slow
''' + extra
    inherit = (lambda: signal.signal(signal.SIGINT, signal.SIG_IGN)) if inherit_ignore else None
    with tempfile.TemporaryFile() as log, subprocess.Popen(script_command(setup, file, out, profile), cwd=ROOT,
                                                           stdout=log, stderr=subprocess.STDOUT, preexec_fn=inherit) as child:
        try:
            deadline = time.monotonic() + (20 if profile == 'local' else 300)
            while not (out / 'ready').exists():
                if child.poll() is not None or time.monotonic() >= deadline:
                    log.seek(0)
                    test.fail('run did not reach its waiting model: ' + log.read().decode(errors='replace'))
                time.sleep(0.05)
            yield child, out
        finally:
            if child.poll() is None:
                child.kill()
            child.wait()
            if cleanup and (out / 'run.json').exists():
                cli('cancel', out, timeout=650)

def cli(*args, check=True, timeout=60):
    result = subprocess.run([sys.executable, '-B', '-m', 'lab', *map(str, args)], cwd=ROOT,
                            capture_output=True, text=True, timeout=timeout)
    if check and result.returncode:
        details = ''
        if '--out' in args:
            details = '\n'.join(p.read_text() for p in Path(args[args.index('--out') + 1]).glob('trials/*.jsonl'))
        raise AssertionError(result.stdout + result.stderr + details)
    return result
def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines()]

class TrialLimit(unittest.TestCase):
    def test_limit_counts_tasks_in_a_family_and_arrangements(self):
        from lab.glue import experiment
        with temporary_root() as root:
            file, _ = experiment_files(root, trial_config(task='my_tasks', repeats=50000))
            _, trials = experiment(file, 'local')
            self.assertEqual(len(trials), 100000)
            self.assertEqual(trials[-1]['id'], 'my_tasks-2.single.50000')
            for repeats in (16667, 2**63 - 1):
                file.write_text(trial_config(None, task='my_tasks', repeats=repeats))
                with patch('lab.glue.range', side_effect=AssertionError('allocated trials'), create=True):
                    with self.assertRaisesRegex(ValueError, '100000'):
                        experiment(file, 'local')


class GlueTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = cls.enterClassContext(temporary_root())
        cls.file, cls.out = experiment_files(cls.root, output='first')
        cls.again = cls.root / 'second'
        for out in (cls.out, cls.again):
            cli('run', cls.file, '--profile', 'local', '--out', out)
        cls.info = json.loads((cls.out / 'run.json').read_text())

    def test_C1_complete_output_returns_in_record(self):
        """Fault: output loss. Witness: tool JSON and final rows. Verdict: all trials keep complete observations and quality 1."""
        for trial in self.info['trials']:
            record = rows(self.out / 'trials' / (trial['id'] + '.jsonl'))
            end = record[-1]
            self.assertEqual((end['type'], end['class'], end['quality'], end['cost']), ('End', 'scored', 1, None))
            for row in record:
                if row['type'] == 'RunResult':
                    json.loads(row['output'])
                    self.assertIn(row['output'].strip(), [r['answer'] for r in record if r['type'] == 'Submit'])
                if row['type'] in ('ModelReply', 'End'):
                    self.assertIn('cost', row)
            self.assertGreater(end['tokens'], 0)

    def test_C11_same_full_payload_except_time_and_run_identifier(self):
        """Fault: repeated runs change payloads. Witness: two local command runs. Verdict: every field matches except time and run identifier."""
        for trial in self.info['trials']:
            def payload(folder):
                return [{key: value for key, value in row.items() if key not in ('time', 'run_id')}
                        for row in rows(folder / 'trials' / (trial['id'] + '.jsonl'))]
            self.assertEqual(payload(self.out), payload(self.again))
    def test_real_model_is_refused(self):
        """Fault: local provider access. Witness: a real model name without a key. Verdict: the command refuses it before provider setup."""
        file = self.root / 'real.toml'
        file.write_text(CONFIG.replace('"stub"', '"openrouter/example/model"'))
        result = cli('run', file, '--profile', 'local', '--out', self.root / 'real', check=False)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('local requires model stub', result.stderr)
    def test_schema_and_resume_changes_are_refused(self):
        """Fault: ambiguous experiments. Witness: unknown, missing, bad, and changed keys. Verdict: each refusal identifies the input."""
        file, out = self.root / 'bad.toml', self.root / 'bad'
        for text, message in ((CONFIG + 'typo = 1\n', 'unknown key: typo'),
                              (CONFIG.replace('calls = 8\n', ''), 'missing key: calls'),
                              (CONFIG.replace('repeats = 1', 'repeats = 0'), 'repeats'), (CONFIG + 'json_replies = 1\n', 'json_replies must be'),
                              (CONFIG.replace('tasks = ["my_tasks"]', 'tasks = ["absent"]'), 'absent')):
            file.write_text(text)
            result = cli('run', file, '--profile', 'local', '--out', out, check=False)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(message, result.stderr)
        file.write_text(CONFIG.replace('calls = 8', 'calls = 9'))
        self.assertIn('does not match', cli('run', file, '--profile', 'local', '--out', self.out, check=False).stderr)

    def test_report_and_status_read_only_without_inspect(self):
        """Fault: slow imports or record writes. Witness: an import guard and saved records. Verdict: readers work without Inspect and preserve bytes."""
        script = ('import sys; from lab.__main__ import main; '
                  f'main(["report", {str(self.out)!r}]); '
                  'assert not any(n.startswith("inspect_ai") for n in sys.modules)')
        report = subprocess.run([sys.executable, '-B', '-c', script], capture_output=True, text=True, check=True)
        for expected in ('single: trials=', 'cooperative: trials=', 'quality=1', 'cost=unknown'):
            self.assertIn(expected, report.stdout)
        self.assertIn('done=', cli('status', self.out).stdout)
    def test_L7_thousand_records_status_under_one_second(self):
        """Fault: status loads Inspect or logs. Witness: 1000 synthetic records. Verdict: a new process reports all states in less than one second."""
        with temporary_root() as root:
            (root / 'trials').mkdir()
            trials = [{'id': f't.single.{i}', 'task': 't', 'arrangement': 'single', 'repeat': i} for i in range(1000)]
            (root / 'run.json').write_text(json.dumps({'trials': trials, 'pid': 0, 'profile': 'local'}))
            for trial in trials:
                (root / 'trials' / (trial['id'] + '.jsonl')).write_text('{"type":"End","class":"scored","quality":1,"tokens":1,"cost":null}\n')
            start = time.perf_counter()
            result = cli('status', root)
            self.assertLess(time.perf_counter() - start, 1)
            self.assertIn('done=1000', result.stdout)
            self.assertIn('waiting=0', result.stdout)
            self.assertIn('in_flight=0', result.stdout)

    def test_provider_cost_uses_raw_usage_and_errors_keep_usage(self):
        """Fault: estimated cost or lost usage. Witness: a mock raw provider response and injected errors. Verdict: rows retain reported cost and platform failures."""
        config = trial_config()
        for failure in ('', 'model', 'sandbox', 'driver', 'setup'):
            with self.subTest(failure=failure), temporary_root() as root:
                script = ('from lab import local, glue\n'
                          'from inspect_ai.model._providers.mockllm import MockLLM\n'
                          'base = MockLLM.generate\nn = 0\n'
                          'async def generate(self, *a, **kw):\n global n\n n += 1\n'
                          f' if {failure!r} == "model" and n == 2: raise RuntimeError("provider failure")\n'
                          ' output, call = await base(self, *a, **kw)\n'
                          ' call.response = {"usage": {"cost": 0.125}}\n return output, call\n'
                          'MockLLM.generate = generate\n'
                          'import inspect_ai.model as models\n'
                          'def no_model(*a, **kw): raise RuntimeError("initialization failure")\n'
                          f'if {failure!r} == "setup": models.get_model = no_model\n'
                          'async def broken(*a, **kw): raise RuntimeError("execution failure")\n'
                          f'if {failure!r} == "sandbox": local.sandbox = broken\n'
                          f'if {failure!r} == "driver": glue.drive = broken\n')
                result, out = script_run(root, script, config, parallel=4)
                self.assertEqual(result.returncode, 1 if failure == 'setup' else 0, result.stdout + result.stderr)
                if failure == 'setup':  # No sample started, so the trial stays waiting for a resume.
                    self.assertEqual((list((out / 'trials').iterdir()), 'initialization failure' in result.stderr), ([], True))
                    continue
                record = rows(next((out / 'trials').glob('*.jsonl')))
                self.assertEqual(record[-1]['class'], 'platform' if failure else 'scored')
                usage = [r for r in record if r['type'] == 'ModelReply']
                self.assertTrue(all(r['cost'] == 0.125 for r in usage))
                self.assertEqual(record[-1]['tokens'], len(usage))
                self.assertEqual(record[-1]['cost'], len(usage) * 0.125 if usage else None)

    def test_select_and_score_bridge_sync_runs_from_worker(self):
        """Fault: async scoring callback or wrong thread. Witness: a selection and a private synchronous run. Verdict: both run in the worker, and the run returns full text."""
        with temporary_root() as root:
            config = trial_config(None)
            script = ('import threading\nfrom lab import tasks\n'
                      'def select(task, answers, notes=None):\n'
                      ' assert threading.current_thread() is not threading.main_thread()\n'
                      ' return next(a for a in answers.values() if a)\n'
                      'def score(task, answer, run=None):\n'
                      ' assert threading.current_thread() is not threading.main_thread()\n'
                      ' assert run("cat private", {"private": "hidden check"}) == "hidden check"\n'
                      ' return tasks.Score(1, None, "bridge passed")\n'
                      'tasks.select, tasks.score = select, score\n')
            result, out = script_run(root, script, config, parallel=4)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            for path in (out / 'trials').glob('*.jsonl'):
                end = rows(path)[-1]
                self.assertEqual((end['class'], end['detail']), ('scored', 'bridge passed'))

    def test_report_classes_pairing_and_multiple_status_folders(self):
        """Fault: non-scored quality enters a mean, or status misses a run folder. Witness: synthetic mixed classes, and two run folders. Verdict: means count failures as zero, the bootstrap gives the 90% interval and its verdict, and status gives one line for each folder."""
        with temporary_root() as root:
            out = root / 'run'
            (out / 'trials').mkdir(parents=True)
            trials = []
            for a, r, kind, quality, cost in [('single', 1, 'scored', 1, 0.2), ('independent', 1, 'format', 1, 0.3),
                                             ('cooperative', 1, 'budget', 1, None), ('single', 2, 'platform', 1, 0.5),
                                             ('cooperative', 2, 'scored', 1, 0.6)]:
                trial = {'id': f't.{a}.{r}', 'task': f'my_tasks-{r}', 'arrangement': a, 'repeat': r}
                trials.append(trial)
                (out / 'trials' / (trial['id'] + '.jsonl')).write_text(json.dumps(
                    {'type': 'End', 'class': kind, 'quality': quality, 'tokens': 2, 'cost': cost}) + '\n')
            (out / 'run.json').write_text(json.dumps({'trials': trials}))
            result = cli('report', out).stdout
            self.assertIn('single: trials=2 scored=1 format=0 budget=0 platform=1 quality=0.5 tokens=4 cost=0.7', result)
            self.assertIn('independent: trials=1 scored=0 format=1 budget=0 platform=0 quality=0 ', result)
            from lab.__main__ import bootstrap
            self.assertEqual(bootstrap([1, 0, 1]), 'interval=[0.333333, 1] positive')
            other = root / 'other'
            (other / 'trials').mkdir(parents=True)
            (other / 'run.json').write_text(json.dumps({'trials': trials}))
            self.assertEqual(len(cli('status', root).stdout.splitlines()), 2)

    def test_partial_end_tail_and_view_command(self):
        """Fault: a torn tail hides completion or view uses the wrong folder. Witness: a large record and captured process call. Verdict: End survives and view targets inspect logs."""
        from lab.__main__ import end_row, main
        with temporary_root() as root:
            path = root / 'r.jsonl'
            end = {'type': 'End', 'class': 'scored', 'detail': 'x' * 20000}
            path.write_text(json.dumps({'type': 'Start'}) + '\n' + json.dumps(end) + '\n{"partial":')
            self.assertEqual(end_row(path), end)
            with patch('subprocess.call', return_value=0) as call:
                self.assertEqual(main(['view', str(root)]), 0)
                call.assert_called_once_with(['inspect', 'view', '--log-dir', str(root / 'inspect')])

    def test_cancel_waiting_run_exits_promptly(self):
        """Fault: cancel waits on a zombie or leaves the driver alive. Witness: a waiting stub process that inherits an ignored SIGINT, as a job of a script that ends with `&`. Verdict: SIGINT stops the process and cancel returns promptly."""
        with temporary_root() as root, waiting_run(self, root, inherit_ignore=True) as (child, out):
            self.assertTrue(list((out / 'trials').glob('*.jsonl')))
            result = cli('cancel', out, timeout=8)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn('sent SIGINT', result.stdout)
            child.wait(timeout=3)

    def test_cancel_keeps_trials_pending_and_each_resume_keeps_each_attempt(self):
        """Fault: SIGINT (lab cancel, Ctrl-C) ends the cut trial and the waiting trial as platform with exit 0, so a resume reruns nothing,
        or a second resume writes its archive over the first. Witness: two cancels of a waiting run with two trials, then a resume.
        Verdict: each cancel exits 130 with the interrupt in run.json, no End row and no record of the waiting trial,
        and the resume scores both trials and keeps both cut records."""
        from lab.results import load
        with temporary_root() as root:
            cut = []
            for _ in range(2):
                with waiting_run(self, root, config=trial_config(repeats=2)) as (child, out):
                    self.assertEqual(cli('cancel', out).returncode, 0)
                    self.assertEqual(child.wait(timeout=30), 130)
                (out / 'ready').unlink()
                paths = list((out / 'trials').glob('*.jsonl'))
                self.assertEqual([lab_cli.end_row(path) for path in paths], [None] * len(paths))
                self.assertIn('KeyboardInterrupt', lab_cli.manifest(out)['error'])
                cut.append({path.name: path.read_bytes() for path in paths if path.stem.count('.') == 2})
            self.assertEqual([list(c) for c in cut], [['my_tasks-1.single.1.jsonl']] * 2)
            cli('run', root / 'e.toml', '--profile', 'local', '--out', out)
            self.assertEqual({p.name: p.read_bytes() for p in (out / 'trials').glob('*.jsonl') if p.stem.count('.') == 3},
                             {'my_tasks-1.single.1.1.jsonl': cut[0]['my_tasks-1.single.1.jsonl'],
                              'my_tasks-1.single.1.2.jsonl': cut[1]['my_tasks-1.single.1.jsonl']})
            self.assertEqual([(r['class'], r['attempts']) for r in load(out)], [('scored', 3), ('scored', 1)])

    def test_setup_error_keeps_the_trials_pending(self):
        """Fault: an error before a sample starts (Docker not reachable, a pod or a microVM that does not start) ends the trial as platform for good.
        Witness: an Inspect eval that raises, and a sandbox type whose start of each sample raises, each then a resume.
        Verdict: the run exits 1 with the cause on stderr and in run.json and writes no record, and the resume scores each trial."""
        from lab.results import load
        sample = ('import inspect_ai\nfrom inspect_ai.util import SandboxEnvironment, sandboxenv\n@sandboxenv(name="boom")\nclass Boom(SandboxEnvironment):\n'
                  ' @classmethod\n async def sample_init(cls, *a): raise RuntimeError("no engine")\n'
                  ' @classmethod\n async def sample_cleanup(cls, *a): pass\n'
                  ' exec = write_file = read_file = None  # Never called: the start of the sample raises.\n'
                  'real = inspect_ai.Task\ninspect_ai.Task = lambda *a, sandbox=None, **k: real(*a, sandbox="boom", **k)\n')
        for case, setup in (('run', 'import inspect_ai\ndef boom(*a, **k): raise RuntimeError("no engine")\ninspect_ai.eval = boom\n'), ('sample', sample)):
            with self.subTest(case=case), temporary_root() as root:
                result, out = script_run(root, setup, trial_config(repeats=2))
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertIn('lab: 2 trials did not start, and a resume runs them: ', result.stderr)
                self.assertIn('no engine', result.stderr)
                self.assertIn('no engine', lab_cli.manifest(out)['error'])
                self.assertEqual(list((out / 'trials').iterdir()), [])
                result, out = script_run(root, '', trial_config(repeats=2))
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertEqual([r['class'] for r in load(out)], ['scored', 'scored'])

    def test_reply_without_usage_charges_an_estimate_and_has_no_cost(self):
        """Fault: a provider reply with no usage counts as 0 tokens, so the token budget does not bind and the report shows a known cost.
        Witness: stub replies with no usage. Verdict: each reply row has an estimate above 0 tokens, and End and the report give no cost."""
        from lab.results import load
        script = ('from inspect_ai.model._providers.mockllm import MockLLM\nbase = MockLLM.generate\n'
                  'async def generate(self, *a, **kw):\n output, call = await base(self, *a, **kw)\n output.usage = None\n return output, call\n'
                  'MockLLM.generate = generate\n')
        with temporary_root() as root:
            result, out = script_run(root, script, trial_config())
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            record = rows(next((out / 'trials').glob('*.jsonl')))
            usage = [r['tokens'] for r in record if r['type'] == 'ModelReply']
            self.assertTrue(usage and all(tokens > 0 for tokens in usage), usage)
            self.assertEqual((record[-1]['class'], record[-1]['tokens'], record[-1]['cost']), ('scored', sum(usage), None))
            self.assertIsNone(load(out)[0]['cost'])
        with temporary_root() as root:  # An error output without usage is a refusal before billing: no tokens and no paid row.
            result, out = script_run(root, script.replace(' output.usage = None\n', ' output.usage, output.error = None, "prompt is too long"\n'), trial_config())
            record = rows(next((out / 'trials').glob('*.jsonl')))
            self.assertEqual(([r for r in record if r['type'] == 'ModelReply'], record[-1]['class'], record[-1]['tokens']), ([], 'platform', 0))

    def test_cancel_rejects_resume_before_it_publishes_its_pid(self):
        """Fault: cancel sweeps or signals while a resume starts and run.json names a finished run, a dead pid or a pid that another process now has. Witness: a real resume paused before it saves its pid, and the pid of this test process. Verdict: cancel exits 1, sends no signal and does not sweep."""
        with temporary_root() as root:
            result, out = script_run(root, 'from lab import glue\nglue.evaluate = lambda *args: 2')
            self.assertEqual(result.returncode, 2, result.stderr)
            pause_save = f"def pause(*args):\n Path({str(out / 'ready')!r}).touch()\n signal.pause()\nlab_cli.save = pause\n"
            for case in ('finished', 'dead', 'reused'):
                with self.subTest(case=case), waiting_run(self, root, extra=pause_save) as (child, _):
                    saved = lab_cli.manifest(out)
                    self.assertEqual('finished' in saved, case == 'finished')
                    self.assertFalse(lab_cli.alive(saved['pid'], saved['started']))  # Reused: a live pid, another start time.
                    self.assert_cancel_refused(out, 'run lab cancel again')
                    self.assertIsNone(child.poll())
                (out / 'ready').unlink(missing_ok=True)
                saved.pop('finished', None)
                lab_cli.save(out, {**saved, 'pid': os.getpid()} if case == 'dead' else saved)
    def test_cancel_fails_at_deadline_if_another_owner_takes_the_lock(self):
        """Fault: another process takes the run lock after the driver stops, and cancel sweeps anyway. Witness: a peer lock taken after SIGINT. Verdict: cancel fails at its deadline."""
        with temporary_root() as root, waiting_run(self, root) as (child, out), (out / '.lock').open('a') as peer:
            def kill(pid, signum):
                os.kill(pid, signum)
                if signum == signal.SIGINT:
                    child.wait(timeout=8)
                    fcntl.flock(peer, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with patch.object(lab_cli, 'os', wraps=os) as system, patch.object(lab_cli.time, 'monotonic', side_effect=[0, 0, 60]):
                system.kill.side_effect = kill
                self.assert_cancel_refused(out, 'did not stop within 60 s')
    def test_cancel_fails_if_driver_still_holds_lock_at_deadline(self):
        """Fault: cancel times out and reports success. Witness: a live driver ignores SIGINT and holds the lock while the cancel clock reaches 60 s. Verdict: cancel exits 1 and does not sweep."""
        with temporary_root() as root, waiting_run(self, root, ignore_int=True) as (child, out), \
                patch('lab.__main__.time.monotonic', side_effect=[0, 0, 60]):
            self.assert_cancel_refused(out, 'did not stop within 60 s')
            self.assertIsNone(child.poll())
    def test_k8s_cleanup_checks_the_cluster_of_the_run(self):
        """Fault: after a crash the caller points kubectl at another cluster, also at the same address, or the run of an older lab
        version kept no cluster identity. The cleanup then deletes nothing and reports success. Witness: a kubectl stub that records
        each call. Verdict: an unknown or changed cluster stops the cleanup with an error. Only the context of the run gets the delete."""
        with temporary_root() as root:
            (kubectl := root / 'bin' / 'kubectl').parent.mkdir()
            kubectl.write_text('#!/bin/sh\necho "$KUBECONFIG $*" >> "$(dirname "$0")/calls"\n[ "$3" = get ] && printf "$CLUSTER"\nexit 0\n')
            kubectl.chmod(0o755)
            info = {'profile': 'k8s-gvisor', 'run_id': 'r1'}
            with patch.dict(os.environ, PATH=f"{kubectl.parent}{os.pathsep}{os.environ['PATH']}"):
                lab_cli.sweep(info, root)  # No context file: the run made no namespace.
                (root / 'kube-context.json').write_text('{}')
                self.assertRaisesRegex(RuntimeError, 'no cluster identity', lab_cli.sweep, info, root)
                (root / 'kube-target.json').write_text('{"cluster": "uid-a"}')
                for uid in ('uid-b', 'uid-a'):
                    with self.subTest(uid=uid), patch.dict(os.environ, CLUSTER=uid):
                        if uid == 'uid-b':
                            self.assertRaisesRegex(ValueError, 'not the cluster', lab_cli.sweep, info, root)
                        else:
                            lab_cli.sweep(info, root)
            calls = (kubectl.parent / 'calls').read_text().splitlines()
            get = '--context lab-r1 get namespace kube-system -o jsonpath={.metadata.uid}'
            self.assertEqual([c.split(' ', 1)[1] for c in calls], [get, get, '--context lab-r1 delete namespace lab-r1 --ignore-not-found --wait'])
            self.assertTrue(all(c.startswith(str(root / 'kube-context.json') + os.pathsep) for c in calls))
    def test_namespace_error_stops_the_run_and_keeps_the_trials_pending(self):
        """Fault: a resume on another cluster. Witness: the trial folder and stderr. Verdict: the run exits 1 with the error and writes no End row."""
        file, out = experiment_files(self.root, trial_config(), output='other-cluster')
        with patch('lab.glue.namespace', side_effect=ValueError('the cluster of the run (uid-a) is not the cluster that kubectl reaches (uid-b)')), contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(stderr := io.StringIO()), self.assertRaises(SystemExit) as exit:
            lab_cli.main(['run', str(file), '--profile', 'k8s-gvisor', '--out', str(out)])
        self.assertEqual((exit.exception.code, stderr.getvalue(), list((out / 'trials').iterdir())), (1, 'lab: the cluster of the run (uid-a) is not the cluster that kubectl reaches (uid-b)\n', []))
    def assert_cancel_refused(self, out, message):
        stdout, stderr = io.StringIO(), io.StringIO()
        with patch.object(lab_cli, 'sweep') as sweep, contextlib.redirect_stdout(stdout), \
                contextlib.redirect_stderr(stderr), self.assertRaises(SystemExit) as exit:
            lab_cli.main(['cancel', str(out)])
        self.assertEqual(exit.exception.code, 1)
        self.assertIn(message, stderr.getvalue())
        self.assertEqual(stdout.getvalue(), '')
        sweep.assert_not_called()

    def test_term_and_hup_waiting_run_exits_after_cleanup(self):
        """Fault: termination bypasses the final sweep. Witness: a waiting stub and a marker written after sweep. Verdict: SIGTERM and SIGHUP each reach cleanup and exit through the interrupt path."""
        for signum in (signal.SIGTERM, signal.SIGHUP):
            with self.subTest(signal=signum.name), temporary_root() as root, waiting_run(self, root) as (child, out):
                child.send_signal(signum)
                code = child.wait(timeout=8)
                self.assertTrue((out / 'swept').is_file(), f'{signum.name} exited {code} before sweep')
                self.assertEqual(code, 130)

    def docker_run_with(self, stdout, files=None, returncode=0, run='docker_run'):
        """Call a sandbox adapter with a sandbox API that counts each call and refuses each call other than exec."""
        import anyio
        from types import SimpleNamespace
        from lab import glue
        calls = []
        class Box:
            async def exec(self, command, **kwargs):
                calls.append((command, kwargs))
                return SimpleNamespace(success=not returncode, returncode=returncode, stdout=stdout, stderr='')
            def __getattr__(self, name):
                raise AssertionError('unexpected provider operation: ' + name)
        with patch('inspect_ai.util.sandbox', return_value=Box()):
            return anyio.run(getattr(glue, run), 'a', 'python3 tool.py', files or {}), calls

    @staticmethod
    def end(out, err, code, timed):
        """The output of a complete run script: each stream in base64 on one line, then the end line."""
        import base64
        return f'{base64.b64encode(out.encode()).decode()}\n{base64.b64encode(err.encode()).decode()}\n[lab-run-end {code} {timed}]\n'

    def test_one_run_is_one_exec_of_the_provider(self):
        """Fault: one run costs one provider operation for each file and each cleanup step, and the exec rate of a node falls. Witness: a sandbox API that counts each call. Verdict: one run is exactly one exec with each file in its archive. The script runs as root, gives the command the user 1001, and has the time limit, the process kill and the check of the cleanup."""
        import tarfile
        files = {'task.json': '{}', 'arguments.json': '[1]'}
        output, calls = self.docker_run_with(self.end('out\n', 'err\n', 0, 0), files)
        self.assertEqual(output, ('out\nerr\n', 0, False))
        self.assertEqual(len(calls), 1)
        command, options = calls[0]
        self.assertEqual((command[:2], command[-1], options['user'], options['timeout']), (['sh', '-c'], 'python3 tool.py', '0:0', 30))
        with tarfile.open(fileobj=io.BytesIO(options['input'])) as archive:
            self.assertEqual({m.name: archive.extractfile(m).read().decode() for m in archive}, files)
        script = command[2]
        for part in ('timeout --verbose -s KILL', 'setpriv --reuid 1001 --regid 1001 --clear-groups', 'kill -9 -1', 'chmod -R u+rwX'):
            self.assertIn(part, script)
        # The kill comes before the read of the output files, and the end line is the last line.
        self.assertLess(script.rindex('sweep'), script.index('head -c'))
        self.assertTrue(script.rstrip().splitlines()[-1].startswith('echo "[lab-run-end'))
    def test_N02_only_a_complete_result_of_the_supervisor_completes_a_run(self):
        """Fault: a lost output, a failed supervisor or a failed cleanup looks like a complete result. Witness: outputs of the run script that are cut, changed or not successful. Verdict: only two base64 lines, an end line with the exit status, and exit 0 of the supervisor complete a run. A time limit puts its note first."""
        self.assertEqual(self.docker_run_with(self.end('', '', 7, 0))[0], ('', 7, False))
        self.assertEqual(self.docker_run_with(self.end('part\n', '', 137, 1))[0], ('[run timed out: processes killed]\npart\n', 137, True))
        good = self.end('x', 'y', 0, 0)
        for stdout, returncode in ((good, 137), (good, 1), ('x\n', 0), (good + 'more\n', 0), ('[lab-run-end 0 0]\n', 0),
                                   ('!!\n\n[lab-run-end 0 0]\n', 0), ('\n\n[lab-run-end 0 2]\n', 0), ('\n\n[lab-run-unclean]\n', 0)):
            with self.subTest(stdout=stdout, returncode=returncode), self.assertRaisesRegex(RuntimeError, 'did not complete'):
                self.docker_run_with(stdout, returncode=returncode)
        with self.assertRaisesRegex(ValueError, 'escapes'):
            self.docker_run_with('', {'../x': ''})
    def test_docker_k8s_and_microvm_give_the_run_script_of_v014(self):
        """Fault: a change of the run script for one profile changes the run script of another profile, or an old one.
        Witness: the argv that each adapter gives to a fake sandbox, and the SHA-256 of the run script of the lab v0.1.4 with the limit 45 s.
        Verdict: docker, k8s and microvm give that script byte for byte."""
        import anyio
        import hashlib
        from types import SimpleNamespace
        from lab import glue
        made = []

        class Box:
            async def exec(self, command, **options):
                made.append(command)
                return SimpleNamespace(returncode=0, stdout='\n\n[lab-run-end 0 0]\n', stderr='')
        with patch('inspect_ai.util.sandbox', return_value=Box()):
            for adapter in (glue.docker_run, glue.k8s_run, glue.microvm_run):
                anyio.run(lambda: adapter('a', 'true', {}, seconds=45))
        self.assertEqual([hashlib.sha256(command[-3].encode()).hexdigest() for command in made],
                         ['ee1a4b06dcb4eeccd063b64b2fa9c5cc441c92036be70efc0389ecf808c696e7'] * 3)
    def sweep_cases(self, run):
        """Run alive() of the run script on a fake /proc for each case. run(folder, script) gives the exit code and stderr."""
        from lab import glue
        alive = next(line for line in (glue.RUN_SCRIPT % {'limit': 10}).splitlines() if line.startswith('alive()'))
        # Each case: the uid, the name, the state of each thread (the first is the leader), and whether alive() must see it.
        for case, uid, name, states, expected in (('spoof', 1001, b'\nState:\tZ', 'R', True), ('bad byte', 1001, b') Z\xff', 'S', True),
                                                  ('thread', 1001, b'sh', 'ZS', True), ('zombie', 1001, b'sh', 'Z', False),
                                                  ('root', 0, b'sh', 'R', False), ('false uid', 0, b'\nUid:\t1001\t1001\t1001\t1001', 'R', True),
                                                  ('uid spoof', 1001, b'\nUid:\t0\t0\t0\t0', 'R', True)):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as proc:
                Path(proc, '41/task/41').mkdir(parents=True)
                os.symlink('/nonexistent', Path(proc, '41/task/41/status'))  # A thread that exited: GNU grep then exits 2, also with a match.
                for tid, state in enumerate(states, 42):
                    for folder in ([Path(proc, '42')] if tid == 42 else []) + [Path(proc, '42/task', str(tid))]:
                        folder.mkdir(parents=True)
                        (folder / 'status').write_bytes(b'Name:\t%s\nState:\t%s (x)\nUid:\t%d\t%d\t%d\t%d\n' % (name, state.encode(), uid, uid, uid, uid))
                        (folder / 'stat').write_bytes(b'%d (%s) %s 1 42 42 0 -1\n' % (tid, name, state.encode()))
                code, stderr = run(proc, alive + '\nalive')
                self.assertEqual((code, stderr), (0 if expected else 1, ''))  # 0 is alive, 1 is none, each other code an error.
    def test_sweep_sees_each_live_process_of_the_user(self):
        """Fault: gVisor writes the name of a process into /proc/<pid>/status without an escape, so the name "\\nState:\\tZ" looks
        like a zombie. A leader thread that exits shows Z while another thread lives. The sweep then ends while a process lives.
        Witness: alive() of the run script on a fake /proc, run by sh of the host. Verdict: only the live processes of the user 1001 are alive."""
        self.sweep_cases(lambda proc, script: (lambda r: (r.returncode, r.stderr))(subprocess.run(
            ['sh', '-c', script.replace('/proc/', proc + '/')], capture_output=True, text=True, env={**os.environ, 'LANG': 'C.UTF-8'})))
    def test_sweep_fails_without_a_tool_that_it_reads_with(self):
        """Fault: an image without grep or find makes the sweep find no process and no file, so it passes while they stay.
        Witness: the functions of the run script, with a PATH that has each tool of the sweep but one. Verdict: the sweep fails."""
        from lab import glue
        functions, tools = (glue.RUN_SCRIPT % {'limit': 10}).split('chmod 1777 /work')[0], {'grep', 'sed', 'tr', 'cut', 'find'}
        for missing in sorted(tools):
            with self.subTest(missing=missing), tempfile.TemporaryDirectory() as folder:
                for tool in tools - {missing}:
                    os.symlink(shutil.which(tool), Path(folder, tool))
                result = subprocess.run(['/bin/sh', '-c', functions + 'sweep'], capture_output=True, text=True, env={'PATH': folder})
                self.assertEqual(result.returncode, 1, result.stderr)
    def test_sweep_fails_when_its_check_fails(self):
        """Fault: the sweep reads a failure of alive() as "nothing alive". A grep that cannot start prints no path, and dash ends the
        subshell with 2 when a fork fails. The sweep then passes while a thread of the user 1001 lives. Witness: a fake /proc with one
        live thread of the user 1001, and the functions of the run script with a grep that exits 126, or with an alive() that exits 2.
        The kill does nothing, and each sleep prints one line. Verdict: the sweep fails after all of its rounds."""
        from lab import glue
        functions = (glue.RUN_SCRIPT % {'limit': 10}).split('chmod 1777 /work')[0]
        with tempfile.TemporaryDirectory() as proc, tempfile.TemporaryDirectory() as tools:
            Path(proc, '42/task/42').mkdir(parents=True)
            Path(proc, '42/task/42/status').write_bytes(b'Name:\tsh\nUid:\t1001\t1001\t1001\t1001\n')
            Path(proc, '42/task/42/stat').write_bytes(b'42 (sh) R 1 42\n')
            Path(tools, 'grep').write_text('#!/bin/sh\nexit 126\n')
            Path(tools, 'grep').chmod(0o755)
            stubs = functions.replace('/proc/', proc + '/') + 'as_user() { :; }\nsleep() { echo round; }\n'
            for case, path, script in (('grep 126', tools + os.pathsep + os.environ['PATH'], stubs + 'sweep'),
                                       ('alive 2', os.environ['PATH'], stubs + 'alive() { return 2; }\nsweep')):
                with self.subTest(case=case):
                    result = subprocess.run(['sh', '-c', script], capture_output=True, text=True, env={**os.environ, 'PATH': path})
                    self.assertEqual((result.returncode, result.stdout.split().count('round')), (1, 99), result.stderr)
    def test_sweep_starts_few_processes(self):
        """Fault: alive() starts one process for each thread. A start costs some ms on gVisor, and an AX task has about 15 root
        threads, so one sweep took 267 ms there. Witness: a fake /proc with 40 root threads and one zombie of the user 1001, and tools
        on PATH that log each start. Verdict: alive() starts grep one time, and at most 3 more processes for the thread of the user 1001.
        With 1000 threads, alive() gives alive, so a list of paths that is too long for exec fails closed."""
        from lab import glue
        alive = next(line for line in (glue.RUN_SCRIPT % {'limit': 10}).splitlines() if line.startswith('alive()'))
        with tempfile.TemporaryDirectory() as proc, tempfile.TemporaryDirectory() as tools:
            for tid, uid, state in [(tid, 0, b'S') for tid in range(100, 140)] + [(42, 1001, b'Z')]:
                folder = Path(proc, str(tid), 'task', str(tid))
                folder.mkdir(parents=True)
                (folder / 'status').write_bytes(b'Name:\tsh\nUid:\t%d\t%d\t%d\t%d\n' % ((uid,) * 4))
                (folder / 'stat').write_bytes(b'%d (sh) %s 1 %d\n' % (tid, state, tid))
            log = Path(tools, 'log')
            for tool in ('grep', 'tr', 'sed', 'cut'):
                Path(tools, tool).write_text(f'#!/bin/sh\necho {tool} >> {log}\nexec {shutil.which(tool)} "$@"\n')
                Path(tools, tool).chmod(0o755)
            run = lambda: subprocess.run(['sh', '-c', alive.replace('/proc/', proc + '/') + '\nalive'], capture_output=True, text=True,
                                         env={**os.environ, 'PATH': tools + os.pathsep + os.environ['PATH']})
            result = run()
            starts = log.read_text().split()
            self.assertEqual((result.returncode, result.stderr), (1, ''))
            self.assertEqual(starts.count('grep'), 1, starts)
            self.assertLessEqual(len(starts), 4, starts)
            for tid in range(1000, 1959):
                Path(proc, str(tid), 'task', str(tid)).mkdir(parents=True)
                Path(proc, str(tid), 'task', str(tid), 'status').write_bytes(b'Uid:\t0\t0\t0\t0\n')
            self.assertEqual(run().returncode, 0)
    @unittest.skipUnless(os.environ.get('LAB_DOCKER') == '1', 'set LAB_DOCKER=1 on a host with Docker')
    def test_sweep_sees_each_live_process_of_the_user_with_the_tools_of_the_image(self):
        """Fault: in the locale C.UTF-8 of the image, the '.' of GNU sed does not match a byte that is not UTF-8, so the name ") Z\\377"
        hides the state. Witness: the same cases, run by sh of the default image. Verdict: the same as with sh of the host."""
        self.sweep_cases(lambda proc, script: (lambda r: (r.returncode, r.stderr))(subprocess.run(
            ['docker', 'run', '--quiet', '--rm', '-e', 'LANG=C.UTF-8', '-v', proc + ':/fake:ro', 'python:3.12-slim-bookworm',
             'sh', '-c', script.replace('/proc/', '/fake/')], capture_output=True, text=True)))
    def test_k8s_run_gives_the_provider_no_user(self):
        """Fault: the provider of Kubernetes refuses a user, or the command keeps the user 0 of the pod. Witness: the exec that the adapter sends. Verdict: the provider gets no user, and the script itself changes the user of the command."""
        output, calls = self.docker_run_with(self.end('ok', '', 0, 0), run='k8s_run')
        self.assertEqual(output, ('ok', 0, False))
        command, options = calls[0]
        self.assertIn('setpriv --reuid 1001', command[2])
        self.assertEqual((options['user'], options['timeout']), (None, 30))

    def test_parallel_trials_are_in_flight_at_one_time(self):
        """Fault: the run starts one trial at a time, and a study with many trials is slow. Witness: the times of the first row and of the end row of each record. Verdict: with --parallel 3 at least two trials overlap, and with --parallel 1 none do."""
        peaks = {}
        for parallel in (3, 1):
            with temporary_root() as root:
                file, out = experiment_files(root, trial_config(task='my_tasks'))
                cli('run', file, '--profile', 'local', '--out', out, '--parallel', parallel)
                spans = [(r[0]['time'], r[-1]['time']) for r in map(rows, sorted((out / 'trials').glob('*.jsonl')))]
                self.assertEqual(len(spans), 2)
                peaks[parallel] = max(sum(start <= moment <= end for start, end in spans) for moment, _ in spans)
        self.assertGreaterEqual(peaks[3], 2)
        self.assertEqual(peaks[1], 1)
    def test_cancel_does_not_signal_a_stale_pid_and_scopes_container_removal(self):
        """Fault: stale metadata stops another process or removes another run, or one container that went away stops the removal of the next one. Witness: a free lock and captured calls. Verdict: no SIGINT occurs, only labeled containers are removed, each one gets its removal, and a container that stays is an error."""
        from lab.__main__ import cancel
        from types import SimpleNamespace
        listing = ['docker', 'ps', '-aq', '--filter', 'label=lab.run=own-run']
        for left, error in (('', None), ('own-b\n', RuntimeError)):
            calls, lists = [], ['own-a\nown-b\n', left]
            def docker(command, **options):
                calls.append(command)
                if command == listing:
                    return SimpleNamespace(stdout=lists.pop(0), returncode=0)
                return SimpleNamespace(stdout='', returncode=1 if command[-1] == 'own-a' else 0)  # own-a went away first.
            with temporary_root() as root:
                (root / 'run.json').write_text(json.dumps({'pid': os.getpid(), 'profile': 'docker', 'run_id': 'own-run'}))
                with contextlib.redirect_stdout(io.StringIO()) as out, patch.object(lab_cli, 'interrupt') as kill, patch('subprocess.run', docker):
                    if error:
                        with self.assertRaisesRegex(error, 'own-b'):
                            cancel(root)
                    else:
                        cancel(root)
                kill.assert_not_called()
                self.assertEqual(calls, [listing, ['docker', 'rm', '-f', 'own-a'], ['docker', 'rm', '-f', 'own-b'], listing])
                self.assertNotIn('removed container own-a', out.getvalue())
    @unittest.skipUnless(__import__('importlib').util.find_spec('e2b'), 'needs the extra microvm')
    def test_microvm_cleanup_reads_each_page_and_waits_for_the_kill(self):
        """Fault: the cleanup reads only the first page of sandboxes, ends while E2B still lists a killed sandbox, or reports success
        while one stays. Witness: a fake E2B list with two pages and a sandbox that stays listed. Verdict: each listed sandbox gets one
        kill, the cleanup lists again every 0.5 s until the list is empty, and a sandbox that stays for 20 lists is an error."""
        from e2b import Sandbox

        class Pages:
            def __init__(self, pages):
                self.pages = [list(page) for page in pages]
            has_next = property(lambda self: bool(self.pages))
            def next_items(self):
                return [type('Box', (), {'sandbox_id': name}) for name in self.pages.pop(0)]
        for stays, error in ((2, None), (25, RuntimeError)):
            lists = iter([[['a', 'b'], ['c']], *[[[], ['c']]] * stays, [[]]])
            with self.subTest(stays=stays), contextlib.redirect_stdout(io.StringIO()) as out, \
                    patch.object(Sandbox, 'list', side_effect=lambda query: Pages(next(lists))), \
                    patch.object(Sandbox, 'kill', side_effect=lambda name: name != 'b') as kill, patch('lab.__main__.time.sleep') as sleep:
                if error:
                    self.assertRaisesRegex(error, 'sandboxes of the run stay: c$', lab_cli.sweep, {'profile': 'microvm', 'run_id': 'r'}, Path('.'))
                else:
                    lab_cli.sweep({'profile': 'microvm', 'run_id': 'r'}, Path('.'))
                self.assertEqual([call.args[0] for call in kill.call_args_list], ['a', 'b', 'c'])
                self.assertEqual(out.getvalue(), 'deleted sandbox a\ndeleted sandbox c\n')
                self.assertEqual([call.args[0] for call in sleep.call_args_list if call.args[0]], [0.5] * min(stays, 19))
