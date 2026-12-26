"""Exercise the G1 findings without providers or containers."""
import json
import os
from unittest.mock import patch
from contextlib import contextmanager
import unittest

from test_glue import CONFIG, cli, experiment_files, rows, script_run, temporary_root, tool_setup, trial_config

@contextmanager
def trial_record(test, setup, config=CONFIG):
    """Run one isolated script and retain the exit assertion and complete trial rows."""
    with temporary_root() as root:
        result, out = script_run(root, setup, config, profile=getattr(test, 'profile', 'local'))
        test.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        yield rows(next((out / 'trials').glob('*.jsonl')))

class GateTests(unittest.TestCase):
    def test_N16_namespace_passes_one_or_many_config_paths_in_the_environment(self):
        """Fault: kubectl treats a config list as one file. Witness: captured argv and environment for one and two paths. Verdict: both calls keep the filtered list."""
        from types import SimpleNamespace
        from lab.glue import namespace
        for paths in (['/fixture/cluster'], ['/fixture/cluster', '/fixture/user']):
            with self.subTest(paths=paths), temporary_root() as root:
                config_file = root / 'kube-context.json'
                original = os.pathsep.join([paths[0], str(config_file), *paths[1:]])
                response = json.dumps({'contexts': [{'context': {'cluster': 'test-cluster', 'user': 'test-user'}}]})
                reply, uid = (SimpleNamespace(returncode=0, stdout=text, stderr='') for text in (response, 'uid-a\n'))
                with patch.dict(os.environ, {'KUBECONFIG': original}), patch('lab.glue.subprocess.run', side_effect=[reply, uid, reply]) as kubectl:
                    self.assertEqual(namespace(root, 'test'), 'lab-test')
                    self.assertEqual(os.environ['KUBECONFIG'], os.pathsep.join([str(config_file), *paths]))
                self.assertEqual([call.args[0] for call in kubectl.call_args_list], [['kubectl', 'config', 'view', '--minify', '-o', 'json'],
                                 ['kubectl', 'get', 'namespace', 'kube-system', '-o', 'jsonpath={.metadata.uid}'], ['kubectl', 'create', 'namespace', 'lab-test']])
                self.assertEqual([call.kwargs['env']['KUBECONFIG'] for call in kubectl.call_args_list], [os.pathsep.join(paths)] * 3)
                context = json.loads(config_file.read_text())['contexts'][0]['context']
                self.assertEqual(context, {'cluster': 'test-cluster', 'user': 'test-user', 'namespace': 'lab-test'})
                self.assertEqual(json.loads((root / 'kube-target.json').read_text()), {'cluster': 'uid-a'})
                with patch.dict(os.environ, {'KUBECONFIG': original}), patch('lab.glue.subprocess.run', side_effect=[reply, SimpleNamespace(stdout='uid-b')]):
                    self.assertRaisesRegex(ValueError, 'cluster of the run', namespace, root, 'test')  # A resume on another cluster.

    def test_N10_run_sweeps_once_after_interrupt_error_or_setup_failure(self):
        """Fault: failed runs skip cleanup or hide its failure. Witness: mocked setup and evaluation failures, a key stop, a failed sweep.
        Verdict: one sweep runs, the primary error or exit code stays, and a failed sweep is printed and in run.json."""
        import contextlib
        import io
        from lab.__main__ import main
        for source, error in (('evaluate', KeyboardInterrupt()), ('evaluate', RuntimeError('evaluation failed')),
                              ('save', OSError('setup failed')), ('evaluate', 2), ('evaluate', 1)):
            for cleanup_error in (None, RuntimeError('cleanup failed')):
                with self.subTest(source=source, error=type(error).__name__, cleanup=bool(cleanup_error)), temporary_root() as root:
                    file, out = experiment_files(root)
                    target = 'lab.glue.evaluate' if source == 'evaluate' else 'lab.__main__.save'
                    effect = {'return_value': error} if isinstance(error, int) else {'side_effect': error}
                    argv = ['run', str(file), '--profile', 'local', '--out', str(out)]
                    with patch(target, **effect), patch('lab.__main__.sweep', side_effect=cleanup_error) as sweep, \
                            contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as stderr:
                        if isinstance(error, (int, KeyboardInterrupt)):
                            self.assertEqual(main(argv), error if isinstance(error, int) else 130)
                        else:
                            with self.assertRaises(SystemExit) as raised:  # A9: one line and exit 1, also for a RuntimeError. No traceback.
                                main(argv)
                            self.assertEqual(raised.exception.code, 1)
                            self.assertIn(f'lab: {error}\n', stderr.getvalue())
                        sweep.assert_called_once()
                        self.assertEqual(sweep.call_args.args[0]['profile'], 'local')
                        if cleanup_error:  # P01: a failed removal is never hidden behind the primary cause.
                            self.assertIn('cleanup unconfirmed: cleanup failed', stderr.getvalue())
                            if source == 'evaluate':
                                self.assertEqual(json.loads((out / 'run.json').read_text())['cleanup'], 'unconfirmed: cleanup failed')
                        if source == 'evaluate' and error != 2:  # P04, R02: run.json keeps the error of a run that failed.
                            saved = json.loads((out / 'run.json').read_text())['error']
                            self.assertTrue(saved.startswith('the evaluation failed' if error == 1 else type(error).__name__), saved)

    def test_C6_F6_local_timeout_note_survives_record_truncation(self):
        """Fault: cuts hide timeouts. Witness: sleeping tools emit short or noisy output. Verdict: RunResult keeps the note."""
        for size in (10, 12000):
            program = f"import time; print({'x' * size!r},flush=True); time.sleep(60)"
            setup = tool_setup(program) + 'from lab import local\nlocal.RUN_SECONDS = 0.2\n'
            with self.subTest(size=size), trial_record(self, setup, trial_config()) as record:
                output = next(r['output'] for r in record if r['type'] == 'RunResult')
                self.assertTrue(output.startswith('[run timed out: processes killed]\n'), output[:100])
                self.assertLessEqual(len(output.encode()), 8192)
                self.assertEqual('truncated' in output, size > 8192)
                self.assertEqual(record[-1]['type'], 'End')
                self.assertNotEqual(record[-1]['class'], 'platform', record[-1])

    def test_F7_experiment_reports_oversized_catalog_prompt(self):
        """Fault: oversized catalog prompts run silently. Witness: an altered task prompt. Verdict: experiment reports its identifier and limit."""
        from lab.glue import experiment
        from dataclasses import replace
        from lab.tasks import Task
        with temporary_root() as root:
            file, _ = experiment_files(root)
            base = Task('my_tasks-1', 'my_tasks', '', {})
            cases = [(extra, replace(base, prompt='é' * 4083 + extra)) for extra in ('', 'x')]
            for extra, task in cases:
                with self.subTest(extra=extra), patch('lab.glue.tasks.load', return_value=[task]):
                    if extra:
                        with self.assertRaisesRegex(ValueError, task.id + '.*8192'):
                            experiment(file, 'local')
                    else:
                        self.assertEqual(len(experiment(file, 'local')[1]), 3)

    def test_F9_resume_ignores_reused_pid_with_free_lock(self):
        """Fault: reused PIDs block resume. Witness: stale metadata names this live process. Verdict: a free lock permits completion."""
        from lab.glue import experiment
        with temporary_root() as root:
            file, out = experiment_files(root, trial_config())
            config, trials = experiment(file, 'local')
            out.mkdir()
            (out / 'run.json').write_text(json.dumps({'experiment': config, 'profile': 'local', 'trials': trials,
                                                     'pid': os.getpid(), 'run_id': 'reused'}))
            result = cli('run', file, '--profile', 'local', '--out', out, check=False)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(rows(next((out / 'trials').glob('*.jsonl')))[-1]['class'], 'scored')

    def test_L3_experiment_requires_feasible_message_count(self):
        """Fault: impossible message counts pass validation. Witness: missing, invalid, and excessive counts. Verdict: only feasible integers pass."""
        from lab.glue import experiment
        config = CONFIG if 'messages = ' in CONFIG else CONFIG + 'messages = 1\n'
        with temporary_root() as root:
            file = root / 'e.toml'
            for value in ('-1', 'true', '1.5', '"1"', '3'):
                file.write_text(config.replace('messages = 1', 'messages = ' + value))
                with self.subTest(value=value), self.assertRaisesRegex(ValueError, 'messages'):
                    experiment(file, 'local')
            file.write_text(config.replace('messages = 1\n', ''))
            with self.assertRaisesRegex(ValueError, 'missing key: messages'):
                experiment(file, 'local')
            for calls, messages in ((8, 0), (8, 1), (8, 2), (9, 2), (0, 0)):
                file.write_text(config.replace('calls = 8', f'calls = {calls}').replace(
                    'messages = 1', f'messages = {messages}'))
                self.assertEqual(experiment(file, 'local')[0]['messages'], messages)
            file.write_text(config.replace('["single", "independent", "cooperative"]', '["single", "independent"]').replace(
                'messages = 1', 'messages = 100'))
            self.assertEqual(experiment(file, 'local')[0]['messages'], 100)

    def test_F12_trial_header_selected_agent_and_attempt(self):
        """Fault: records lack identity. Witness: initial and resumed records. Verdict: headers explain budgets and End names the selected agent."""
        with temporary_root() as root:
            result, out = script_run(root, '', trial_config())
            self.assertEqual(result.returncode, 0, result.stderr)
            path = next((out / 'trials').glob('*.jsonl'))
            info = json.loads((out / 'run.json').read_text())
            expected = {'type': 'Trial', 'id': 'my_tasks-1.single.1', 'task': 'my_tasks-1',
                        'arrangement': 'single', 'repeat': 1, 'attempt': 1, 'run_id': info['run_id'],
                        'profile': 'local', 'model': 'stub', 'limits': {'calls': 8, 'tokens': 36000, 'messages': 1}}
            record = rows(path)
            self.assertRegex(record[0].pop('code'), '^[0-9a-f]{16}$')
            self.assertEqual({k: v for k, v in record[0].items() if k != 'time'}, expected)
            self.assertEqual(record[-1]['agent'], 'solver-a')
            self.assertEqual(record[-1]['answer'], next(r['answer'] for r in record if r['type'] == 'Submit'))
            self.assertEqual(record[-1]['tokens'], 8)
            path.write_text('\n'.join(json.dumps(r) for r in record[:-1]) + '\n')
            cli('run', root / 'e.toml', '--profile', 'local', '--out', out)
            self.assertEqual(rows(path.with_suffix('.1.jsonl'))[0]['attempt'], 1)
            self.assertEqual(rows(path)[0]['attempt'], 2)
            events = [r for r in rows(path) if 'seq' in r]
            self.assertEqual([r['seq'] for r in events], list(range(1, len(events) + 1)))

    def test_end_row_of_a_failed_trial_names_each_cause(self):
        """Fault: the End row of a failed trial has no cause. Witness: a token allowance under one call. Verdict: the detail names each agent and its limit."""
        with temporary_root() as root:
            config = trial_config('independent', tokens=16)
            self.assertIn('tokens = 16', config)
            result, out = script_run(root, '', config)
            end = rows(next((out / 'trials').glob('*.jsonl')))[-1]
            self.assertEqual((end['class'], end['detail']), ('budget', 'solver-a: tokens limit; solver-b: tokens limit'))

    def test_F12_raised_step_records_bounded_traceback_and_no_selected_agent(self):
        """Fault: raised steps hide their source. Witness: a long multibyte exception. Verdict: Fault holds bounded traceback, and End names no agent and keeps the Fault reason."""
        setup = '''from lab import arrangements
from lab.contract import Agent, Arrangement
def broken(state, event):
    raise RuntimeError("é" * 3000)
arrangements.single = lambda **kw: Arrangement("single", broken, {"solver-a": Agent({}, 1, 9999)})
'''
        with trial_record(self, setup, trial_config()) as record:
            fault = next(r for r in record if r['type'] == 'Fault')
            self.assertIn('Traceback (most recent call last)', fault['traceback'])
            self.assertIn('broken', fault['traceback'])
            self.assertLessEqual(len(fault['traceback'].encode()), 2000)
            self.assertGreater(len(fault['traceback'].encode()), 1900)
            self.assertIsNone(record[-1]['agent'])
            self.assertEqual(record[-1]['class'], 'platform')
            self.assertIn('; solver-a: the step function raised RuntimeError', record[-1]['detail'])  # P04: the Fault stays in End.
            self.assertLessEqual(len(record[-1]['detail'].encode()), 2000)

    def test_N01_a_billed_error_reply_keeps_its_tokens_and_cost(self):
        """Fault: the provider bills a reply that has an error, and the record loses the use. Witness: a mock reply with an error, 13 tokens and a cost of 0.125, without and with `json_replies = true`.
        Verdict: a ModelReply row has the error and the use. A plain error ends the trial with this use. A key refusal keeps the trial in flight, and the report counts the use. Each call has reasoning off and the JSON format only with the setting."""
        for error, kind, line, body in (('the provider failed after the reply', 'platform', '', None), ('credit exhausted', None, 'json_replies = true\n', {'response_format': {'type': 'json_object'}})):
            setup = f'''from inspect_ai.model._providers.mockllm import MockLLM
base = MockLLM.generate
async def generate(self, *args, **kwargs):
    assert (kwargs['config'].reasoning_effort, kwargs['config'].extra_body) == ('none', {body!r}), 'reasoning must be off, and the JSON setting must come from the file'
    output, call = await base(self, *args, **kwargs)
    output.error = {error!r}
    output.usage.total_tokens = 13
    call.response = {{"usage": {{"cost": 0.125}}}}
    return output, call
MockLLM.generate = generate
'''
            with self.subTest(error=error), temporary_root() as root:
                result, out = script_run(root, setup, trial_config() + line)
                record = rows(next((out / 'trials').glob('*.jsonl')))
                replies = [(r['tokens'], r['cost'], r.get('error')) for r in record if r['type'] == 'ModelReply']
                self.assertEqual(replies, [(13, 0.125, error if kind else 'possible key limit: ' + error)], result.stdout + result.stderr)
                if kind:
                    self.assertEqual((record[-1]['class'], record[-1]['tokens'], record[-1]['cost']), (kind, 13, 0.125))
                else:
                    self.assertEqual(result.returncode, 3, result.stdout + result.stderr)
                    self.assertNotIn('End', [r['type'] for r in record])
                    self.assertIn('tokens=13 cost=0.125', cli('report', out).stdout)

    def test_A9_words_of_the_request_in_an_error_do_not_stop_the_run(self):
        """Fault: Inspect puts the request before the error of the provider, so an error after a prompt with "credit" stops the run as a key limit.
        Witness: a 403 that is not a key limit, after a request with the words. Verdict: the run does not stop, and the trial ends as platform."""
        setup = '''from inspect_ai.model._model import ModelGenerateError
from inspect_ai.model._providers.mockllm import MockLLM
async def generate(self, *args, **kwargs):
    raise ModelGenerateError('Request: insufficient credit\\n\\nPermissionDeniedError("Error code: 403 - input flagged")', status_code=403, provider_message='Error code: 403 - input flagged')
MockLLM.generate = generate
'''
        with temporary_root() as root:
            result, out = script_run(root, setup, trial_config())
            end = rows(next((out / 'trials').glob('*.jsonl')))[-1]
            self.assertEqual((result.returncode, end['type'], end.get('class')), (0, 'End', 'platform'), result.stdout + result.stderr)
            self.assertNotIn('stopped', json.loads((out / 'run.json').read_text()))

    def test_N11_the_end_row_gives_each_cause_and_the_selection(self):
        """Fault: a refused final answer or a budget stop before a valid answer leaves no cause in the End row. Witness: a step that submits `{}`, and a step that gets a tokens Limit and then submits the valid answer.
        Verdict: End names the refused answer, or the tokens limit before the scorer detail, and has the rank or refusal of each agent. The Trial row names the code."""
        answer = """from lab import arrangements
from lab.contract import Agent, Arrangement, CallModel, Start, Submit
ANSWER = '{"task_id": "my_tasks-1", "words": 11}'  # The output of the tool of the example task module.
"""
        cases = (('[Submit("{}")]', 9999, 'format', 'a: answer refused: ', 'refused'),
                 ('[CallModel("p")] if isinstance(event, Start) else [Submit(ANSWER)]', 0, 'budget', 'a: tokens limit; quality=1', 'rank'))
        for actions, tokens, kind, cause, note in cases:
            setup = answer + f'''def step(state, event):
    return state, {actions}
arrangements.single = lambda **kw: Arrangement("single", step, {{"a": Agent({{}}, 1, {tokens})}})
'''
            with self.subTest(kind=kind), temporary_root() as root:
                result, out = script_run(root, setup, trial_config())
                record = rows(next((out / 'trials').glob('*.jsonl')))
                end = record[-1]
                self.assertEqual(end['class'], kind, result.stdout + result.stderr + str(end))
                self.assertTrue(end['detail'].startswith(cause), end['detail'])
                self.assertIn(note, end['selection']['a'])
                self.assertRegex(record[0]['code'], '^[0-9a-f]{16}$')

    def test_C5_report_adds_archives_and_an_attempt_in_flight_without_budgets(self):
        """Fault: the report hides spend. Witness: a priced trial with two archives that have a budget row and a torn tail, a trial with no reply,
        and an attempt in flight with two paid replies. Verdict: the report adds each billed reply, counts no archive as a trial and gives a known cost."""
        with temporary_root() as out:
            (out / 'trials').mkdir()
            trials = [{'id': f't.single.{n}', 'task': 't', 'arrangement': 'single', 'repeat': n} for n in (1, 2, 3)]
            (out / 'run.json').write_text(json.dumps({'trials': trials}))
            end = lambda tokens, cost: json.dumps({'type': 'End', 'class': 'scored', 'quality': 1, 'tokens': tokens, 'cost': cost}) + '\n'
            (out / 'trials/t.single.1.jsonl').write_text(end(100, 0.5))
            (out / 'trials/t.single.2.jsonl').write_text(end(0, None))
            (out / 'trials/t.single.3.jsonl').write_text(''.join(json.dumps(
                {'type': 'ModelReply', 'tokens': t, 'cost': c}) + '\n' for t, c in ((700, 3.0), (300, 1.0))))
            for attempt, tokens, cost in ((1, 3, 0.125), (2, 5, 0.25)):
                (out / f'trials/t.single.1.{attempt}.jsonl').write_text(
                    json.dumps({'type': 'Trial', 'tokens': 36000}) + '\n' +
                    json.dumps({'type': 'ModelReply', 'text': 'paid', 'tokens': tokens, 'cost': cost}) + '\n{"type":')
            self.assertIn('trials=3 scored=2 format=0 budget=0 platform=0 quality=0.666667 tokens=1108 cost=4.875', cli('report', out).stdout)

    def test_L5_key_refusal_keeps_in_flight_trials_for_a_resume(self):
        """Fault: a key refusal discards paid work. Witness: two synchronized model calls, one refused.
        Verdict: the trial with a reply keeps its real class and tokens. The refused trial has no End row, so a resume runs it."""
        setup = '''import asyncio
from lab import arrangements
from lab.contract import Agent, Arrangement, CallModel, Start, Submit
from inspect_ai.model._providers.mockllm import MockLLM
base = MockLLM.generate
pending, refused = asyncio.Event(), asyncio.Event()
async def generate(self, input, *args, **kwargs):
    prompt = input[-1].text
    if prompt == 'trial-1':
        pending.set()
        await refused.wait()
    else:
        await pending.wait()
        refused.set()
        raise type('Refusal', (RuntimeError,), {'status_code': 402})('credit exhausted')
    return await base(self, input, *args, **kwargs)
MockLLM.generate = generate
count = 0
def step(state, event):
    return state, [CallModel('trial-' + str(state['trial']))] if isinstance(event, Start) else [Submit('done')]
def make(**kwargs):
    global count
    count += 1
    return Arrangement('single', step, {'solver-a': Agent({'trial': count}, 1, 9999)})
arrangements.single = make
'''
        with temporary_root() as root:
            result, out = script_run(root, setup, trial_config(repeats=3), parallel=2)
            self.assertEqual(result.returncode, 2, result.stdout + result.stderr + '\n'.join(
                str(rows(p)[-1]) for p in (out / 'trials').glob('*.jsonl')))
            records = [rows(p) for p in sorted((out / 'trials').glob('*.jsonl'))]
            self.assertEqual(len(records), 2)
            replied = next(r for r in records if any(row['type'] == 'ModelReply' for row in r))
            refused = next(r for r in records if r is not replied)
            self.assertEqual((replied[-1]['type'], replied[-1]['class'], replied[-1]['tokens']), ('End', 'format', 1))
            self.assertEqual(refused[-1]['type'], 'CallModel')
            self.assertIn('waiting=1 in_flight=1 done=1', cli('status', out).stdout)
            self.assertIn('single: trials=3 ', cli('report', out).stdout)
