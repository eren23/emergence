"""Check the plug points for use from another project: package files, task modules, arrangements, sandbox keys and the result reader."""
import hashlib, json, os, re, shutil, subprocess, sys, tomllib, unittest
from pathlib import Path

from test_glue import CONFIG, ROOT, experiment_files, temporary_root


def shipped():
    """Each file of the package lab in a wheel of pyproject.toml: each module and each package data file that the globs select."""
    data = tomllib.loads((ROOT / 'pyproject.toml').read_text())['tool']['setuptools']['package-data']
    files = set((ROOT / 'lab').rglob('*.py'))
    for package, patterns in data.items():
        base = ROOT.joinpath(*package.split('.'))
        files.update(path for pattern in patterns for path in base.glob(pattern) if path.is_file())
    return sorted(path for path in files if '__pycache__' not in path.parts)


# The SHA-256 of the request body of each kind of experiment file as the lab v0.1.5 sent it: the model and the JSON setting.
BODIES = {('openrouter/deepseek/deepseek-v4-pro', False): 'a80e9fbeb2768db8340818c5d85234e7bb82d9ccaa5b3af08203911a659d4f15',
          ('openrouter/deepseek/deepseek-v4-pro', True): 'b9c4e4f0044be3ed3d6af0a229880f6685d3f8a251b333f8b71eda9e9d125fc0',
          ('openrouter/fake/gate', False): '439a968045892f3f8850d554d9c7d4f16e6a8903b4185543ee5eafb8a300e282',
          ('openrouter/qwen/qwen3.5-9b', False): '5f3d883fe2f8a4052f255ee81444437fbd21d535493ab587049083246632d08d',
          ('openrouter/qwen/qwen3.5-9b', True): 'fea67deae130382ab11fea27d8da6bb4f769d3e9297ecd9ebdd03c11c80b10d7',
          ('openrouter/qwen/qwen3.8-27b', False): 'f6f13f764b83eae4117fb038498e19695abe40117ae9a4b15c5b700248b2d74f',
          ('openrouter/qwen/qwen3.8-27b', True): '35dd2345a6d317953d7246c746a515730e820c2d0181f0206ebe0a502661f269'}


def wire(config):
    """The bytes of one request of the experiment, as the OpenRouter client of Inspect sends them with the settings of the lab.
    No request leaves the process: the transport is patched, and the address is unreachable."""
    import asyncio
    from unittest.mock import patch
    import httpx2
    from inspect_ai.model import get_model
    from lab.glue import generate_config
    sent, reply = [], {'id': 'x', 'object': 'chat.completion', 'created': 0, 'model': 'm', 'usage': {'prompt_tokens': 1, 'completion_tokens': 1, 'total_tokens': 2},
                       'choices': [{'index': 0, 'finish_reason': 'stop', 'message': {'role': 'assistant', 'content': 'dax'}}]}

    async def send(client, request, **options):
        sent.append(request.content)
        return httpx2.Response(200, json=reply, request=request)
    with patch.object(httpx2.AsyncClient, 'send', send):
        model = get_model(config['model'], base_url='http://127.0.0.1:9/api/v1', api_key='unused')
        asyncio.run(model.generate('Pick one word.', config=generate_config(config, config.get('pin', {}).get('reply_tokens', 2048))))
    return sent[0]


def outside(root, script, *args):
    """Run a script with only a copy of the shipped package on the path, in a folder outside the source tree."""
    for path in shipped():
        target = root / 'site' / path.relative_to(ROOT)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    environment = {**os.environ, 'PYTHONPATH': str(root / 'site')}
    return subprocess.run([sys.executable, '-B', '-c', script, *map(str, args)], cwd=root, env=environment,
                          capture_output=True, text=True, timeout=120)


SPECS = '''import inspect_ai, json, sys
from pathlib import Path
from unittest.mock import patch
from lab import glue
assert Path(glue.__file__).is_relative_to(sys.argv[1]), glue.__file__
specs = {}
for profile in ('docker', 'k8s-gvisor', 'k8s-kata'):
    folder = Path(sys.argv[3]) / profile
    (folder / 'trials').mkdir(parents=True)
    config, trials = glue.experiment(sys.argv[2], profile)
    done = [type('Log', (), {'status': 'success', 'samples': []})()]  # An empty result is an interrupt.
    with patch('lab.glue.namespace', return_value='lab-x'), patch.object(inspect_ai, 'eval', return_value=done) as evaluate:
        try:
            glue.evaluate(config, profile, folder, trials[:1], 'resource-test', 1)
        except glue.NotStarted:  # The fake eval starts no sample. The test needs only the sandbox spec.
            pass
    assert evaluate.called, (folder / 'trials' / (trials[0]['id'] + '.jsonl')).read_text()
    spec = evaluate.call_args.args[0].sandbox
    specs[profile] = str(spec.config) if spec.type == 'docker' else [spec.config.chart, spec.config.values and str(spec.config.values)]
print(json.dumps(specs))
'''


class PackageTests(unittest.TestCase):
    def test_installed_package_has_the_sandbox_files(self):
        """Fault: an install from the wheel lacks the Docker compose file or the Helm chart, or the lab reads them from the source tree.
        Witness: a copy of the files that pyproject.toml ships, in a folder outside the source tree, and the sandbox spec of each profile.
        Verdict: each profile gets its files from the copy of the package, and each file exists."""
        with temporary_root() as root:
            root = root.resolve()
            (root / 'e.toml').write_text((ROOT / 'examples/external/agents.toml').read_text())
            shutil.copyfile(ROOT / 'examples/external/my_tasks.py', root / 'my_tasks.py')
            result = outside(root, SPECS, root / 'site', root / 'e.toml', root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            specs = json.loads(result.stdout.splitlines()[-1])
            chart = root / 'site/lab/deploy/k8s'
            self.assertEqual(specs, {'docker': str(root / 'docker/compose.yaml'), 'k8s-gvisor': [str(chart), None],
                                     'k8s-kata': [str(chart), str(chart / 'kata.yaml')]})
            compose = (root / 'docker/compose.yaml').read_text()
            for line in ('lab.run: resource-test', 'network_mode: none', 'image: python:3.12-slim-bookworm'):
                self.assertIn(line, compose)
            for name in ('Chart.yaml', 'values.yaml', 'kata.yaml', 'templates/sandbox.yaml'):
                self.assertTrue((chart / name).is_file(), name)

    def test_existing_experiment_files_expand_to_the_same_trials(self):
        """Fault: a new optional key or default changes the configuration or the trials of an existing study, so a resume refuses
        its run folder or a rerun runs other trials. Witness: digests of the configuration and the trial list of each experiment
        file of study G7, taken on 2026-12-09, before the lab dropped its built-in task families. Verdict: each digest stays the same."""
        from lab.glue import experiment
        pinned = {'g7-m2.toml': '19d31c5964c61a38', 'g7-main-mid.toml': '39c3e85db9b6819d', 'g7-n100-anchor-mid.toml': '6a057c3bd8f9aa19',
                  'g7-n100-mid.toml': '5f3bdbadffe64eff', 'g7-n200-anchor-mid.toml': '283671b8882f45e9', 'g7-n200-mid.toml': '9b4f855c982f9476',
                  'g7-n200-precheck-mid.toml': '96c10da694ad6df7', 'g7-n50-anchor-mid.toml': '4af65688b2660730', 'g7-n50-mid.toml': 'ea371d2abd475520',
                  'g7-pilot-mid.toml': '5fc5e0e2e03ea8ed', 'g7-pilot-small.toml': '04a220119c683acc', 'g7-precheck-m2.toml': '236250a19716c6e4',
                  'g7-probe-m2.toml': 'bb3eb32b66b22c0f', 'g7-probe-main-mid.toml': 'f3b0005c640b43d9', 'g7-probe-mid.toml': 'd423268a2e59c4e7',
                  'g7-probe-small.toml': '9d590406681966a7', 'g7-sandbox-main-mid-c234.toml': '7a0167e0b8949255', 'g7-sandbox-main-mid-rest.toml': '71b470f8aa8deeb5',
                  'g7-sandbox-main-mid.toml': 'e3addc9f7c131f25', 'g7-yoke-anchor-mid.toml': 'ec35d7ab334381b7', 'g7-yoke-mid.toml': '6306f53814fec62e'}
        found = {}
        for path in sorted((ROOT / 'studies/g7').glob('*.toml')):
            config, trials = experiment(path, 'docker')
            found[path.name] = hashlib.sha256(json.dumps([config, trials], sort_keys=True).encode()).hexdigest()[:16]
        self.assertEqual(found, pinned)


SUMS = '''"""A task family outside the lab: give the sum of the public numbers."""
ROWS = [{'id': 'sums-1', 'family': 'sums', 'prompt': 'Give the sum of the numbers in task.json as the JSON object {"total": N}.',
         'task': {'id': 'sums-1', 'numbers': [2, 3, 5]}, 'expected': {'total': 10}}]
TOOL = """import json
task = json.load(open('task.json'))
print(json.dumps({'total': sum(task['numbers']), 'keys': sorted(task)}))
"""


def validate(task, answer):
    if set(answer) != {'total', 'keys'}:
        raise ValueError('the answer needs the fields total and keys')
    return (1,)


def evaluate(task, answer, run=None):
    expected = next(row['expected'] for row in ROWS if row['task']['id'] == task['id'])
    return {'passed': answer['total'] == expected['total'], 'run': run('echo scorer', {}).strip()}
'''
EXTERNAL = 'name = "sums"\nmodel = "stub"\ntask_modules = ["sums"]\ntasks = ["sums"]\narrangements = ["single"]\nrepeats = 1\ncalls = 8\ntokens = 36000\nmessages = 1\n'


def external_run(root, name, config=EXTERNAL, module=SUMS, check=True, **files):
    """Write an experiment file and its task module into their own folder, then run it from the source tree."""
    from test_glue import cli
    folder = root / name
    folder.mkdir()
    (folder / 'e.toml').write_text(config)
    (folder / 'sums.py').write_text(module)
    for file, text in files.items():
        (folder / (file + '.py')).write_text(text)
    return cli('run', folder / 'e.toml', '--profile', 'local', '--out', folder / 'run', check=check), folder / 'run'


class TaskModuleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from test_glue import rows
        cls.root = cls.enterClassContext(temporary_root())
        cls.records = {}
        for name, expected in (('right', 10), ('wrong', 11), ('again', 10)):
            _, out = external_run(cls.root, name, module=SUMS.replace("{'total': 10}", f"{{'total': {expected}}}"))
            cls.records[name] = rows(out / 'trials/sums-1.single.1.jsonl')

    def test_task_module_next_to_the_experiment_file_runs_with_its_tool_and_scorer(self):
        """Fault: a family outside the lab source cannot run, or it runs without its own tool, or with private data in the sandbox.
        Witness: a task module next to an experiment file outside the source tree, with its own tool, a right and a wrong hidden answer.
        Verdict: its tool output reaches the answer without the field expected, its scorer gives quality 1 and 0, and its scorer gets the run callback."""
        for name, quality in (('right', 1), ('wrong', 0)):
            record = self.records[name]
            output = next(row['output'] for row in record if row['type'] == 'RunResult')
            self.assertEqual(json.loads(output), {'total': 10, 'keys': ['id', 'numbers']})
            end = record[-1]
            self.assertEqual((end['class'], end['quality']), ('scored', quality), end['detail'])
            self.assertIn('"run":"scorer"', end['detail'])

    def test_code_digest_covers_the_task_module(self):
        """Fault: two trials of different task code have one code digest, so a record does not name the code that ran.
        Witness: the Trial rows of runs with two versions of one task module. Verdict: the digests differ, and the same module gives the same digest."""
        code = {name: record[0]['code'] for name, record in self.records.items()}
        self.assertNotEqual(code['right'], code['wrong'])
        self.assertEqual(code['right'], code['again'])

    def test_code_digest_covers_each_file_of_a_package_module_and_the_lab(self):
        """Fault: the digest skips a data file of a package module, lab_plane or the deploy files, so a record does not name the code that ran.
        Witness: digests of a package task module before and after a change of its data file only, and the file names that the digest reads.
        Verdict: the digests differ, and the names include lab_plane and the deploy files."""
        from importlib import import_module
        from unittest.mock import patch
        from lab.glue import code_digest
        package = self.root / 'packaged/pkgsums'
        package.mkdir(parents=True)
        (package / '__init__.py').write_text(SUMS.replace("'sums", "'pkgsums"))
        (package / 'sub.py').write_text('# An arrangement module in the package.\n')
        config, found, names = {'task_modules': ['pkgsums'], 'arrangements': ['single']}, [], []
        dotted = {'arrangements': ['pkgsums.sub:trio']}  # A dotted module covers the folder of its top package.
        with patch.object(sys, 'path', [str(package.parent), *sys.path]), patch.dict(sys.modules):
            import_module('pkgsums.sub')
            for value in (1, 2):
                (package / 'data.json').write_text(json.dumps({'value': value}))
                found.append((code_digest(config), code_digest(dotted)))
            class Recorder:
                update = lambda self, data: names.append(data.split(b'\0', 1)[0].decode())
                hexdigest = lambda self: '0' * 64
            with patch('lab.glue.hashlib.sha256', Recorder):
                code_digest(config)
        self.assertEqual([first != second for first, second in zip(*found)], [True, True])
        self.assertLessEqual({'pkgsums/data.json', 'lab/glue.py', 'lab_plane/wire.py', 'lab/deploy/docker/compose.yaml',
                              'lab/deploy/k8s/templates/sandbox.yaml'}, set(names))

    def test_resume_with_changed_code_is_refused(self):
        """Fault: a resume runs the pending trials with changed code or task data, so one run mixes two versions.
        Witness: a run of a task module, then a resume after a change of the module.
        Verdict: the resume exits 1 with one line that names the code digest, and the records stay the same."""
        from test_glue import cli
        _, out = external_run(self.root, 'changed')
        before = {path.name: path.read_bytes() for path in (out / 'trials').iterdir()}
        (out.parent / 'sums.py').write_text(SUMS + '# A changed module.\n')
        result = cli('run', out.parent / 'e.toml', '--profile', 'local', '--out', out, check=False)
        message = 'lab: the code digest changed since the run started'
        self.assertEqual((result.returncode, (result.stderr.splitlines() or [''])[-1][:len(message)]), (1, message), result.stderr)
        self.assertEqual({path.name: path.read_bytes() for path in (out / 'trials').iterdir()}, before)

    def test_run_into_a_folder_with_records_and_no_run_json_is_refused(self):
        """Fault: without run.json a run takes a new run id and continues the trial records of another run, so one folder mixes
        two runs. On plane, calls of two kernel runs then share their (agent, seq) keys and the reports undercount them.
        Witness: a finished run, its run.json removed, then the same command again.
        Verdict: the run exits 1 with one line that names run.json, and the records stay the same."""
        from test_glue import cli
        _, out = external_run(self.root, 'orphan')
        before = {path.name: path.read_bytes() for path in (out / 'trials').iterdir()}
        (out / 'run.json').unlink()
        result = cli('run', out.parent / 'e.toml', '--profile', 'local', '--out', out, check=False)
        message = 'lab: the folder has trial records but no run.json'
        self.assertEqual((result.returncode, (result.stderr.splitlines() or [''])[-1][:len(message)]), (1, message), result.stderr)
        self.assertEqual({path.name: path.read_bytes() for path in (out / 'trials').iterdir()}, before)

    def test_scorer_fault_is_platform(self):
        """Fault: a crash of evaluate() in a task module, or a passed that is not a boolean, gives class scored with quality 0 or 2,
        so a scorer fault looks like an answer. Witness: task modules whose evaluate divides by zero, returns passed 2, or raises ValueError.
        Verdict: the first two trials have class platform with the cause in the detail. The ValueError marks a malformed answer: scored, quality 0."""
        from test_glue import rows
        rule = "'passed': answer['total'] == expected['total']"
        for name, passed, kind, cause in (('crash', '1 / 0', 'platform', 'ZeroDivisionError'), ('two', '2', 'platform', 'passed must be true or false'),
                                          ('malformed', "int('x')", 'scored', 'invalid literal')):
            with self.subTest(name=name):
                _, out = external_run(self.root, 'fault-' + name, module=SUMS.replace(rule, "'passed': " + passed))
                end = rows(out / 'trials/sums-1.single.1.jsonl')[-1]
                self.assertEqual((end['class'], end['quality']), (kind, 0), end['detail'])
                self.assertIn(cause, end['detail'])

    def test_unknown_task_and_bad_task_module_fail_with_a_clear_message(self):
        """Fault: a wrong task name or a broken task module gives a traceback, or a run with no trial.
        Witness: experiment files with an unknown task, a missing module, a module without ROWS,
        a row of another family, a task id with a path and a task without task_modules. Verdict: the run exits 1 with one line that names the input and makes no run folder."""
        for name, config, module, message in (
                ('unknown', EXTERNAL.replace('tasks = ["sums"]', 'tasks = ["absent"]'), None, 'lab: unknown task: absent'),
                ('missing', EXTERNAL.replace('task_modules = ["sums"]', 'task_modules = ["nosuch"]'), None, 'lab: task module nosuch: ModuleNotFoundError'),
                ('empty', EXTERNAL, '"""No rows."""\n', 'lab: task module sums needs ROWS'),
                ('family', EXTERNAL, SUMS.replace("'family': 'sums'", "'family': 'other'"), 'lab: task module sums needs ROWS'),
                ('path', EXTERNAL, SUMS.replace("'id': 'sums-1', 'family'", "'id': '../sums-1', 'family'"), 'lab: task module sums needs ROWS'),
                ('without', EXTERNAL.replace('task_modules = ["sums"]\n', ''), None, 'lab: unknown task: sums')):
            with self.subTest(name=name):
                self.assertRefused(name, message, config, module or SUMS)

    def assertRefused(self, name, message, config=EXTERNAL, module=SUMS, **files):
        """The run exits 1 with one last line that starts with the message, and makes no run folder."""
        result, out = external_run(self.root, name, config, module, check=False, **files)
        self.assertEqual((result.returncode, (result.stderr.splitlines() or [''])[-1][:len(message)]), (1, message), result.stderr)
        self.assertFalse(out.exists())

    def test_task_id_with_a_dot_is_refused(self):
        """Fault: a task id with a dot makes a trial whose record files match the glob ID.*.jsonl of another trial, so the report and the
        Trial row count the attempts and the calls of the wrong trial. Witness: a task module with the rows sums-1 and sums-1.single.1.
        Verdict: the run exits 1 with one line that names the characters of an id, and makes no run folder."""
        self.assertRefused('dot', 'lab: task module sums needs ROWS (rows with an id of letters, digits, _ and -,',
                           module=SUMS + "ROWS.append(dict(ROWS[0], id='sums-1.single.1'))\n")

    def test_repeated_task_id_is_refused(self):
        """Fault: two rows with one id make two trials with one id. They write one record file, and the scorer uses the first row for both.
        Witness: a task module with a copied row that has another prompt, and a second task module with the id sums-1.
        Verdict: each run exits 1 with one line that names the module and the id, and makes no run folder."""
        more = SUMS.replace("'family': 'sums'", "'family': 'more'")
        for name, message, config, module, files in (
                ('twice', 'lab: task module sums repeats the task id sums-1', EXTERNAL, SUMS + "ROWS.append(dict(ROWS[0], prompt='Another prompt.'))\n", {}),
                ('other-module', 'lab: task module more repeats the task id sums-1', EXTERNAL.replace('task_modules = ["sums"]', 'task_modules = ["sums", "more"]'), SUMS, {'more': more})):
            with self.subTest(name=name):
                self.assertRefused(name, message, config, module, **files)

    def test_task_over_the_size_limit_is_refused(self):
        """Fault: the selection reads task.json with a limit of 32,768 bytes, so a larger task fails each trial with the class platform
        after its paid model calls. Witness: a task module whose task has a field of 32,768 bytes.
        Verdict: the run exits 1 before a model call, with one line that names the task and the limit, and makes no run folder."""
        self.assertRefused('large', 'lab: task module sums: the task of sums-1 has more than 32768 bytes as JSON',
                           module=SUMS + "ROWS[0]['task']['pad'] = 'x' * 32768\n")

    def test_task_over_the_body_limit_of_plane_is_refused(self):
        """Fault: plane sends the prompt and the files of a task as one body of at most 65,536 bytes, so a larger task of a task module
        fails in the step pod during the run. Witness: validation on the profile plane of a task module whose tool has 70,000 bytes.
        Control: the same module with its own tool. Verdict: validation stops with one line that names the task and the limit,
        before it reads the binding of the plane. The control gives its trial."""
        from types import SimpleNamespace
        from unittest.mock import patch
        from lab import tasks
        from lab.glue import experiment
        folder = self.root / 'plane'
        folder.mkdir()
        (folder / 'e.toml').write_text(EXTERNAL)
        plane = SimpleNamespace(binding=dict, pool_entry=id, gateway_entry=id)  # The kernel SDK is not installed here.
        for tool, refused in (("TOOL = '#' * 70000\n", True), ('', False)):
            (folder / 'sums.py').write_text(SUMS + tool)
            with self.subTest(refused=refused), patch.dict(tasks.EXTRA), patch.object(sys, 'path', list(sys.path)), \
                    patch.dict(sys.modules, {'lab_plane.profile': plane}):
                sys.modules.pop('sums', None)
                if refused:
                    self.assertRaisesRegex(ValueError, '^profile plane cannot send the task sums-1: its body has more than 65536 bytes$',
                                           experiment, folder / 'e.toml', 'plane')
                else:
                    self.assertEqual([trial['id'] for trial in experiment(folder / 'e.toml', 'plane')[1]], ['sums-1.single.1'])


def write_rows(path, *items):
    path.write_text(''.join(json.dumps(item) + '\n' for item in items))


def reply(agent, seq, start, end, tokens, cost):
    """The CallModel row and the ModelReply row of one model call."""
    return ({'agent': agent, 'seq': seq, 'time': start, 'type': 'CallModel', 'prompt': 'p'},
            {'agent': agent, 'seq': seq + 1, 'time': end, 'type': 'ModelReply', 'text': 't', 'tokens': tokens, 'cost': cost})


class ResultTests(unittest.TestCase):
    """A run folder with a trial that is done after one cut attempt, a trial in flight, a waiting trial, and a format trial."""

    @classmethod
    def setUpClass(cls):
        cls.root = cls.enterClassContext(temporary_root())
        trials = [{'id': f't.{arrangement}.{repeat}', 'task': 't', 'arrangement': arrangement, 'repeat': repeat}
                  for arrangement, repeat in (('single', 1), ('cooperative', 1), ('single', 2), ('independent', 1))]
        (cls.root / 'trials').mkdir()
        (cls.root / 'run.json').write_text(json.dumps({'trials': trials}))
        header = lambda attempt, time: {'type': 'Trial', 'attempt': attempt, 'time': time}
        start = lambda agent, time: {'agent': agent, 'seq': 1, 'time': time, 'type': 'Start', 'task': 'p'}
        write_rows(cls.root / 'trials/t.single.1.1.jsonl', header(1, 100), start('solver-a', 100), *reply('solver-a', 2, 101, 103.5, 5, 0.25))
        write_rows(cls.root / 'trials/t.single.1.jsonl', header(2, 200), start('solver-a', 200), *reply('solver-a', 2, 201, 202, 7, 0.5),
                   {'agent': 'solver-a', 'seq': 4, 'time': 202, 'type': 'Run', 'command': 'c', 'files': {}},
                   {'agent': 'solver-a', 'seq': 5, 'time': 203, 'type': 'RunResult', 'output': 'o', 'exit': 0, 'timed_out': False},
                   *reply('solver-a', 6, 203, 206, 3, 0.25),
                   {'type': 'End', 'class': 'scored', 'quality': 1, 'tokens': 10, 'cost': 0.75, 'time': 206, 'answer': '{"x":1}',
                    'agent': 'solver-a', 'selection': {}, 'detail': 'quality=1'})
        (call_a, reply_a), (call_b, reply_b) = reply('solver-a', 2, 300, 302, 4, None), reply('solver-b', 2, 301, 305, 4, None)
        write_rows(cls.root / 'trials/t.cooperative.1.jsonl', header(1, 300), start('solver-a', 300), start('solver-b', 300),
                   call_a, call_b, reply_a, reply_b)  # The rows of the two agents interleave, as on plane.
        write_rows(cls.root / 'trials/t.independent.1.jsonl', header(1, 400),
                   {'type': 'End', 'class': 'format', 'quality': 1, 'tokens': 0, 'cost': None, 'time': 401, 'answer': None,
                    'agent': None, 'selection': {}, 'detail': 'solver-a: answer refused'})

    def report(self, form):
        """Print a report in a new process, and check that the reader imports no Inspect module."""
        script = ('import sys; from lab.__main__ import main; '
                  f'main(["report", {str(self.root)!r}, {form!r}]); '
                  'assert not any(n.startswith("inspect_ai") for n in sys.modules)')
        result = subprocess.run([sys.executable, '-B', '-c', script], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)
        return [json.loads(line) for line in result.stdout.splitlines()]

    def test_report_json_gives_one_record_for_each_trial(self):
        """Fault: another program must parse the text report or the raw rows, and it misses the cost of a cut attempt or counts a format trial as quality 1.
        Witness: lab report --json on the run folder, and results.load in this process. Verdict: one record of schema 1 for each trial in run.json order,
        with the state, the End fields, the quality of a non-scored trial as 0, and the tokens and cost of each attempt."""
        from lab import results
        empty = dict.fromkeys(('class', 'quality', 'answer', 'agent', 'detail'))
        expected = [
            {'schema': 1, 'id': 't.single.1', 'task': 't', 'arrangement': 'single', 'repeat': 1, 'state': 'done', 'attempts': 2,
             'class': 'scored', 'quality': 1, 'tokens': 15, 'cost': 1.0, 'answer': '{"x":1}', 'agent': 'solver-a', 'detail': 'quality=1'},
            {'schema': 1, 'id': 't.cooperative.1', 'task': 't', 'arrangement': 'cooperative', 'repeat': 1, 'state': 'in_flight', 'attempts': 1,
             **empty, 'tokens': 8, 'cost': None},
            {'schema': 1, 'id': 't.single.2', 'task': 't', 'arrangement': 'single', 'repeat': 2, 'state': 'waiting', 'attempts': 0,
             **empty, 'tokens': 0, 'cost': 0},
            {'schema': 1, 'id': 't.independent.1', 'task': 't', 'arrangement': 'independent', 'repeat': 1, 'state': 'done', 'attempts': 1,
             **empty, 'class': 'format', 'quality': 0, 'tokens': 0, 'cost': 0, 'detail': 'solver-a: answer refused'}]
        self.assertEqual(self.report('--json'), expected)
        self.assertEqual(results.load(self.root), expected)

    def test_report_calls_gives_each_model_call_with_its_think_time(self):
        """Fault: a trace export loses the model calls of a cut attempt, mixes the agents of a pair, or measures the gap from the row of another agent.
        Witness: lab report --calls on the run folder, with the rows of the two agents of the cooperative trial interleaved.
        Verdict: one object for each ModelReply row in record order, with the attempt, the agent,
        the time of the previous row of that agent as start, and the gap from that row as think."""
        call = lambda trial, attempt, arrangement, agent, start, end, tokens, cost: {
            'schema': 1, 'trial': trial, 'attempt': attempt, 'arrangement': arrangement, 'agent': agent,
            'start': start, 'end': end, 'think': end - start, 'tokens': tokens, 'cost': cost}
        self.assertEqual(self.report('--calls'), [
            call('t.single.1', 1, 'single', 'solver-a', 101, 103.5, 5, 0.25), call('t.single.1', 2, 'single', 'solver-a', 201, 202, 7, 0.5),
            call('t.single.1', 2, 'single', 'solver-a', 203, 206, 3, 0.25), call('t.cooperative.1', 1, 'cooperative', 'solver-a', 300, 302, 4, None),
            call('t.cooperative.1', 1, 'cooperative', 'solver-b', 301, 305, 4, None)])


TEAMS = '''"""An arrangement outside the lab: three agents without messages, each with a third of the budget."""
from lab import arrangements, contract


def trio(*, calls, tokens, messages):
    agents = {name: contract.Agent({'calls': calls // 3, 'used': 0, 'peer': None, 'messages': 0, 'sent': 0}, calls // 3, tokens // 3)
              for name in ('solver-a', 'solver-b', 'solver-c')}
    return contract.Arrangement('trio', arrangements.step, agents)


def broken(*, calls, tokens, messages):
    return 'no arrangement'
'''
TRIO = EXTERNAL.replace('arrangements = ["single"]', 'arrangements = ["single", "teams:trio"]').replace('calls = 8', 'calls = 9')


class ArrangementTests(unittest.TestCase):
    def test_arrangement_module_runs_from_the_experiment_folder(self):
        """Fault: a project cannot run its own arrangement, the trial runs another arrangement, or the code digest misses the arrangement module.
        Witness: the records of runs with the arrangement teams:trio next to the experiment file, before and after a change of its module.
        Verdict: the trial teams:trio has three agents with three calls each and quality 1, and the change of the module changes the digest."""
        from test_glue import rows
        with temporary_root() as root:
            code = []
            for name, module in (('first', TEAMS), ('second', TEAMS + '# A changed module.\n')):
                _, out = external_run(root, name, TRIO, teams=module)
                record = rows(out / 'trials/sums-1.teams:trio.1.jsonl')
                calls = [row['agent'] for row in record if row['type'] == 'ModelReply']
                self.assertEqual({agent: calls.count(agent) for agent in calls}, {'solver-a': 3, 'solver-b': 3, 'solver-c': 3})
                self.assertEqual((record[-1]['class'], record[-1]['quality']), ('scored', 1), record[-1]['detail'])
                self.assertEqual(rows(out / 'trials/sums-1.single.1.jsonl')[0]['code'], record[0]['code'])
                code.append(record[0]['code'])
            self.assertNotEqual(*code)

    def test_arrangement_over_the_budget_is_refused(self):
        """Fault: a custom arrangement gives its agents more calls or tokens than the experiment, so its trials have a larger budget
        than the built-in trials, and the record does not show it. Witness: the trio with all calls or all tokens for each agent.
        Verdict: the run exits 1 with one line that names the arrangement and the key, and makes no run folder."""
        with temporary_root() as root:
            for key, share, rule in (('calls', 'calls, tokens // 3)', 'gives its agents more calls than the experiment has'),
                                     ('tokens', 'calls // 3, tokens)', 'gives its agents more tokens than the experiment has'),
                                     ('negative', '-1, tokens // 3)', 'must give each agent an integer number of calls of 0 or more'),
                                     ('none', 'calls // 3, None)', 'must give each agent an integer number of tokens of 0 or more')):
                with self.subTest(key=key):
                    result, out = external_run(root, key, TRIO, teams=TEAMS.replace('calls // 3, tokens // 3)', share), check=False)
                    message = 'lab: arrangement teams:trio ' + rule
                    self.assertEqual((result.returncode, result.stderr.splitlines()[-1][:len(message)]), (1, message), result.stderr)
                    self.assertFalse(out.exists())

    def test_bad_arrangement_fails_with_a_clear_message(self):
        """Fault: a bad arrangement name gives a traceback or writes a record outside the trial folder, or plane accepts a module that its
        image does not have, so each agent faults at its first step on the kernel. Witness: experiment files with a path as the name, a missing
        module, a missing function, a function that returns no Arrangement, and on plane that function and a dotted module name.
        Verdict: each run or validation stops with one line that names the arrangement or the modules of the image, and no run folder exists."""
        from unittest.mock import patch
        from lab.glue import experiment
        with temporary_root() as root:
            for name, arrangement, message in (('path', '../x:trio', 'lab: unknown arrangement: ../x:trio'),
                                               ('module', 'nosuch:trio', 'lab: arrangement nosuch:trio: ModuleNotFoundError'),
                                               ('function', 'teams:absent', 'lab: arrangement teams:absent: AttributeError'),
                                               ('result', 'teams:broken', 'lab: arrangement teams:broken must return a contract.Arrangement')):
                with self.subTest(name=name):
                    config = TRIO.replace('teams:trio', arrangement)
                    result, out = external_run(root, name, config, teams=TEAMS, check=False)
                    self.assertEqual((result.returncode, result.stderr.splitlines()[-1][:len(message)]), (1, message), result.stderr)
                    self.assertFalse(out.exists())
            for arrangement in ('teams:broken', 'teams.deep:trio'):
                (root / 'path/e.toml').write_text(TRIO.replace('task_modules = ["sums"]\n', '').replace('teams:trio', arrangement))
                with self.subTest(profile='plane', arrangement=arrangement), patch.object(sys, 'path', list(sys.path)), patch.dict(sys.modules):
                    self.assertRaisesRegex(ValueError, f'^arrangement {re.escape(arrangement)}: profile plane runs only the modules of its image: naming$', experiment, root / 'path/e.toml', 'plane')
                    self.assertNotIn('teams', sys.modules)  # The module does not run on the host.


class SandboxKeyTests(unittest.TestCase):
    def test_image_reaches_the_compose_file_and_the_chart_values(self):
        """Fault: the key image does not reach the sandbox, or it changes the runtime class or the network of a profile.
        Witness: the sandbox spec of each profile for an experiment with an image pinned by digest. Verdict: the compose file and a values
        file of the run folder have the image, the compose file keeps no network, and the values of k8s-kata keep the runtime class kata."""
        image = 'ghcr.io/owner/sandbox@sha256:' + 'a' * 64
        with temporary_root() as root:
            root = root.resolve()
            (root / 'e.toml').write_text((ROOT / 'examples/external/agents.toml').read_text() + f'image = "{image}"\n')
            shutil.copyfile(ROOT / 'examples/external/my_tasks.py', root / 'my_tasks.py')
            result = outside(root, SPECS, root / 'site', root / 'e.toml', root)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            specs = json.loads(result.stdout.splitlines()[-1])
            chart = str(root / 'site/lab/deploy/k8s')
            self.assertEqual(specs, {'docker': str(root / 'docker/compose.yaml'), 'k8s-gvisor': [chart, str(root / 'k8s-gvisor/values.yaml')],
                                     'k8s-kata': [chart, str(root / 'k8s-kata/values.yaml')]})
            compose = (root / 'docker/compose.yaml').read_text()
            self.assertIn(f'image: "{image}"', compose)
            self.assertIn('network_mode: none', compose)
            self.assertNotIn('python:3.12', compose)
            self.assertEqual((root / 'k8s-gvisor/values.yaml').read_text(), f'image: "{image}"\n')
            self.assertEqual((root / 'k8s-kata/values.yaml').read_text().splitlines()[-2:], ['runtimeClassName: kata', f'image: "{image}"'])

    def test_run_seconds_reaches_each_sandbox(self):
        """Fault: the key run_seconds does not reach the time limit of a run. Witness: a tool that sleeps 8 s on the profile local with
        run_seconds = 1, and the exec that each other adapter sends. Verdict: the local run times out after about 1 s, and each run script
        has the limit with the exec timeout 20 s above it."""
        import anyio
        from types import SimpleNamespace
        from unittest.mock import patch
        from lab import glue
        from test_glue import rows
        slow = SUMS.replace("TOOL = \"\"\"import json", "TOOL = \"\"\"import json, time\ntime.sleep(8)")
        with temporary_root() as root:
            _, out = external_run(root, 'slow', EXTERNAL + 'run_seconds = 1\n', slow)
            record = rows(out / 'trials/sums-1.single.1.jsonl')
            run, result = (next(row for row in record if row['type'] == kind) for kind in ('Run', 'RunResult'))
            self.assertTrue(result['timed_out'], result)
            self.assertLess(result['time'] - run['time'], 4)
        calls = []
        class Box:
            async def exec(self, command, **options):
                calls.append((command[-3], options['timeout']))
                return SimpleNamespace(returncode=0, stdout='\n\n[lab-run-end 0 0]\n', stderr='')
        with patch('inspect_ai.util.sandbox', return_value=Box()):
            for adapter in (glue.docker_run, glue.k8s_run, glue.microvm_run):
                anyio.run(lambda: adapter('a', 'true', {}, seconds=45))
        self.assertEqual([('KILL 45' in script, timeout) for script, timeout in calls], [(True, 65)] * 3)

    def test_bad_image_and_run_seconds_are_refused(self):
        """Fault: a value of image breaks out of its YAML line, a profile ignores a key it cannot apply, or run_seconds has no bound.
        Witness: experiment files with bad values, and keys on profiles that cannot apply them. Verdict: each validation names the key."""
        from lab.glue import experiment
        cases = (('image = "x\\nprivileged: true"', 'docker', 'image must be an image reference'), ('image = ""', 'docker', 'image must be'),
                 ('image = 5', 'k8s-gvisor', 'image must be'), ('image = "python:3.13"', 'local', 'profile local cannot set image'),
                 ('image = "python:3.13"', 'microvm', 'profile microvm cannot set image'), ('run_seconds = 0', 'docker', 'run_seconds must be'),
                 ('run_seconds = 601', 'local', 'run_seconds must be'), ('run_seconds = 1.5', 'docker', 'run_seconds must be'),
                 ('run_seconds = true', 'docker', 'run_seconds must be'), ('run_seconds = 60', 'plane', 'profile plane cannot set run_seconds'))
        with temporary_root() as root:
            for line, profile, message in cases:
                with self.subTest(line=line, profile=profile):
                    file, _ = experiment_files(root, CONFIG + line + '\n')
                    self.assertRaisesRegex(ValueError, message, experiment, file, profile)

    def test_each_key_rule_is_refused_before_any_import(self):
        """Fault: the schema of the experiment file lets a bad value through, names another key, or imports the code of the experiment
        before it refuses the file. Witness: experiment files with one bad key each, an unknown key next to a key of another profile,
        and a bad image next to an arrangement module that does not exist. Verdict: each refusal names the key and its rule."""
        from lab.glue import experiment
        integer, names, three = 'must be an integer within its limit', 'must be a nonempty list of distinct names', '["single", "independent", "cooperative"]'
        cases = (('name = "test"', 'name = ""', 'local', 'name must be one folder name'), ('name = "test"', 'name = 5', 'local', 'name must be one folder name'),
                 ('name = "test"', 'name = ".."', 'local', 'name must be one folder name'), ('name = "test"', 'name = "a/b"', 'docker', 'name must be one folder name'),
                 ('model = "stub"', 'model = " "', 'docker', 'model must be a nonempty string'), ('model = "stub"', 'model = 5', 'docker', 'model must be a nonempty string'),
                 ('calls = 8', 'calls = -1', 'local', 'calls ' + integer), ('tokens = 36000', 'tokens = 1.5', 'local', 'tokens ' + integer),
                 ('messages = 1', 'messages = true', 'local', 'messages ' + integer), ('repeats = 1', 'repeats = 0', 'plane', 'repeats ' + integer),
                 ('tasks = ["my_tasks"]', 'tasks = []', 'local', 'tasks ' + names),
                 ('tasks = ["my_tasks"]', 'tasks = ["my_tasks", "my_tasks"]', 'local', 'tasks ' + names),
                 ('arrangements = ' + three, 'arrangements = [1]', 'local', 'arrangements ' + names),
                 ('task_modules = ["my_tasks"]', 'task_modules = "my_tasks"', 'local', 'task_modules ' + names),
                 ('messages = 1', 'messages = 1\nimage = "python:3.13"', 'plane', 'profile plane cannot set image: only docker, k8s-gvisor and k8s-kata can'),
                 ('messages = 1', 'messages = 1\ntypo = 1\nimage = "python:3.13"', 'local', 'unknown key: typo$'),
                 ('arrangements = ' + three, 'arrangements = ["absent_module:make"]\nimage = 5', 'docker', 'image must be an image reference'))
        with temporary_root() as root:
            for old, new, profile, message in cases:
                with self.subTest(line=new, profile=profile):
                    self.assertRaisesRegex(ValueError, message, experiment, experiment_files(root, CONFIG.replace(old, new))[0], profile)
        self.assertNotIn('absent_module', sys.modules)


class PackagingTests(unittest.TestCase):
    def test_openrouter_field_goes_only_to_openrouter(self):
        """Fault: json_replies sends the OpenRouter field provider.require_parameters to another provider.
        Witness: the extra request body for an OpenRouter, an OpenAI and the stub model. Verdict: each gets the JSON format, and only OpenRouter gets provider."""
        from lab.glue import request_body
        json_format = {'response_format': {'type': 'json_object'}}
        self.assertEqual(request_body({'model': 'openrouter/qwen/qwen3.8-27b', 'json_replies': True}), {**json_format, 'provider': {'require_parameters': True}})
        self.assertEqual(request_body({'model': 'openai/gpt-5', 'json_replies': True}), json_format)
        self.assertEqual(request_body({'model': 'stub', 'json_replies': True}), json_format)
        self.assertIsNone(request_body({'model': 'openrouter/qwen/qwen3.8-27b'}))

    def test_pin_off_keeps_the_request_body_of_each_experiment(self):
        """Fault: the provider pin changes the request of an experiment that does not set it. Witness: the bytes that the OpenRouter
        client of Inspect sends for each model and JSON setting of the experiment files of G4 and G5, without provider and
        temperature. Verdict: each body has the SHA-256 that the lab v0.1.5 gave for that model and JSON setting."""
        for (model, json_replies), body in BODIES.items():
            with self.subTest(model=model, json_replies=json_replies):
                self.assertEqual(hashlib.sha256(wire({'model': model, 'json_replies': json_replies})).hexdigest(), body)

    def test_pin_asks_for_one_provider_and_a_fixed_temperature(self):
        """Fault: the pin does not reach the request, lets OpenRouter fall back to another provider, drops require_parameters, or goes
        to a request that cannot carry it. Witness: the request bytes of the client of Inspect with and without the pin, and experiment
        files with bad values. Verdict: the pin adds only provider.order with one name, allow_fallbacks false, require_parameters true (so
        a variant such as deepinfra/bf16 cannot go to an endpoint that ignores a setting), service_tier default (so a priority endpoint
        such as deepinfra/fp8/priority gets no call), the temperature, and max_tokens with reply_tokens. A request with no pin has no
        service_tier."""
        from lab.glue import experiment
        for extra in ({}, {'json_replies': True}):
            config = {'model': 'openrouter/qwen/qwen3.5-9b', **extra}
            with self.subTest(json_replies=bool(extra)):
                off, on, short = (json.loads(wire({**config, **pin})) for pin in ({}, {'pin': {'provider': 'deepinfra', 'temperature': 0.7}},
                                                                                 {'pin': {'provider': 'deepinfra', 'temperature': 0.7, 'reply_tokens': 16}}))
                provider = {**off.get('provider', {}), 'order': ['deepinfra'], 'allow_fallbacks': False, 'require_parameters': True}
                self.assertNotIn('service_tier', off)
                self.assertEqual(on, {**off, 'provider': provider, 'service_tier': 'default', 'temperature': 0.7})
                self.assertEqual(short, {**on, 'max_tokens': 16})
        bad = ('pin = 1', 'pin = {provider = "deepinfra"}', 'pin = {temperature = 1}', 'pin = {provider = 1, temperature = 1}',
               'pin = {provider = "", temperature = 1}', 'pin = {provider = "deep infra", temperature = 1}',
               'pin = {provider = "deepinfra", temperature = 3}', 'pin = {provider = "deepinfra", temperature = -0.1}',
               'pin = {provider = "deepinfra", temperature = true}', 'pin = {provider = "deepinfra", temperature = "1"}',
               'pin = {provider = "deepinfra", temperature = nan}', 'pin = {provider = "deepinfra", temperature = 1, order = 2}',
               'pin = {provider = "deepinfra", temperature = 1, reply_tokens = 0}', 'pin = {provider = "deepinfra", temperature = 1, reply_tokens = 2049}',
               'pin = {provider = "deepinfra", temperature = 1, reply_tokens = 16.0}', 'pin = {provider = "deepinfra", temperature = 1, reply_tokens = true}')
        good = 'pin = {provider = "deepinfra/fp8", temperature = 0, reply_tokens = 16}\n'
        cases = [(CONFIG + line + '\n', 'docker', 'pin must be') for line in bad] + [
                 (CONFIG + good, 'plane', 'profile plane cannot set pin: the kernel gateway makes the request'),
                 (CONFIG.replace('model = "stub"', 'model = "openai/gpt-5"') + good, 'docker', 'pin needs')]
        with temporary_root() as root:
            for text, profile, message in cases:
                with self.subTest(line=text.splitlines()[-1], profile=profile):
                    self.assertRaisesRegex(ValueError, message, experiment, experiment_files(root, text)[0], profile)
            self.assertEqual(experiment(experiment_files(root, CONFIG + good)[0], 'local')[0]['pin'],
                             {'provider': 'deepinfra/fp8', 'temperature': 0, 'reply_tokens': 16})

    def test_pin_can_name_the_provider_of_one_label_and_the_reasoning_of_one_model(self):
        """Fault: the agents of one label go to the provider of another label, a model with no reasoning setting still gets one (then no
        endpoint takes the request), or a wrong name in the pin has no effect and no error. Witness: the request bytes of two labels of one
        experiment, also with the same model, and experiment files with a name that the experiment does not have. Verdict: only the named
        label has the other provider, only the named model has no reasoning, and the file is refused."""
        from lab.glue import experiment, of_label
        one, other = 'openrouter/qwen/qwen3.5-9b', 'openrouter/openai/gpt-4o-mini'
        pin = {'provider': 'parasail', 'temperature': 0.5}
        def sent(second, pin):
            config = {'model': one, 'models': {'b': second}, 'pin': pin}
            return {name: json.loads(wire(of_label(config, label))) for name, label in (('first', ''), ('second', 'b'))}
        plain, split = sent(other, pin), sent(other, {**pin, 'providers': {'b': 'openai'}, 'no_reasoning': [other]})
        self.assertEqual(split['first'], plain['first'])
        self.assertEqual(plain['first']['reasoning'], {'effort': 'none'})
        want = {**plain['second'], 'provider': {**plain['second']['provider'], 'order': ['openai']}}
        del want['reasoning']
        self.assertEqual(split['second'], want)
        same = sent(one, {**pin, 'providers': {'b': 'inferact-vllm/nvfp4'}})  # One model at two providers.
        self.assertEqual(same['second'], {**same['first'], 'provider': {**same['first']['provider'], 'order': ['inferact-vllm/nvfp4']}})
        text = CONFIG.replace('model = "stub"', f'model = "{one}"')
        with temporary_root() as root:
            for line, name in (('providers = {b = "openai"}', 'b'), (f'no_reasoning = ["{other}"]', other)):
                with self.subTest(line=line):
                    file = experiment_files(root, text + f'pin = {{provider = "parasail", temperature = 0.5, {line}}}\n')[0]
                    self.assertRaisesRegex(ValueError, f"pin names '{name}', and the experiment has no such model", experiment, file, 'docker')
            for line in ('providers = {}', 'providers = {b = 1}', 'no_reasoning = []', 'no_reasoning = "stub"'):
                with self.subTest(line=line):
                    file = experiment_files(root, CONFIG + f'pin = {{provider = "parasail", temperature = 0.5, {line}}}\n')[0]
                    self.assertRaisesRegex(ValueError, 'pin must be', experiment, file, 'docker')

    def test_pin_reaches_the_model_through_the_call_site_and_sets_the_reserve(self):
        """Fault: the call site of the lab drops the pin, or reply_tokens sets the request but not the reserve of the driver, or the reverse.
        Witness: a trial on the profile local with the stub model and a pin with reply_tokens = 16, with the settings that the mock model
        gets; and the driver with one agent of 100 tokens and one call. Verdict: the model gets max_tokens 16, the temperature and the
        provider order with no fallback. The driver reserves 16 tokens and makes the call. With the reserve of 2,048 it gives a tokens Limit."""
        import asyncio
        from types import SimpleNamespace
        from lab.contract import Agent, Arrangement, CallModel, Start, Submit
        from lab.drive import drive
        from lab.local import stub
        from test_glue import rows, script_run, trial_config
        with temporary_root() as root:
            seen = root / 'seen.json'
            setup = f'''import json
from inspect_ai.model._providers.mockllm import MockLLM
base = MockLLM.generate
async def generate(self, *args, **kwargs):
    config = kwargs['config']
    open({str(seen)!r}, 'a').write(json.dumps([config.max_tokens, config.temperature, config.extra_body]) + '\\n')
    return await base(self, *args, **kwargs)
MockLLM.generate = generate
'''
            result, out = script_run(root, setup, trial_config() + 'pin = {provider = "deepinfra/fp8", temperature = 0.5, reply_tokens = 16}\n')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertNotEqual(rows(next((out / 'trials').glob('*.jsonl')))[-1]['class'], 'platform')
            calls = [json.loads(line) for line in seen.read_text().splitlines()]
            self.assertTrue(calls)
            pinned = {'service_tier': 'default', 'provider': {'order': ['deepinfra/fp8'], 'allow_fallbacks': False, 'require_parameters': True}}
            self.assertTrue(all(call == [16, 0.5, pinned] for call in calls), calls)

        def step(state, event):
            return state, [CallModel('Pick one word.')] if isinstance(event, Start) else [Submit('done')]
        task = SimpleNamespace(prompt='x', files={})
        for reserve, kinds in ((16, ['Start', 'CallModel', 'ModelReply', 'Submit']), (None, ['Start', 'CallModel', 'Limit', 'Submit'])):
            with self.subTest(reply_tokens=reserve):
                record = []
                arguments = (Arrangement('one', step, {'a': Agent({}, 1, 100)}), task, stub(['dax']), None, record.append)
                asyncio.run(drive(*arguments, *([reserve] if reserve else [])))
                self.assertEqual([row['type'] for row in record], kinds)

    def test_models_gives_each_agent_its_model(self):
        """Fault: an agent with a model label calls the model of the experiment, or gets the request settings of another model, or the
        record does not name the second model. Witness: a trial on the profile local with two agents, one with the label b, and the model
        name and the extra body of each call that the mock model gets (json_replies adds a provider field for an openrouter/ model only).
        Verdict: the agent with no label calls model, the agent with the label calls models.b, each with the body of its own model, and the
        Trial row has models."""
        from test_glue import rows, script_run, trial_config
        module = """from lab.contract import Agent, Arrangement, CallModel, ModelReply, Start, Submit
def step(state, event):
    return state, [CallModel(state['ask'])] if isinstance(event, Start) else [Submit(event.text if isinstance(event, ModelReply) else '')]
def make(calls, tokens, messages):
    return Arrangement('two', step, {name: Agent({'ask': 'I am ' + name}, 1, 9999, model=label) for name, label in (('x', ''), ('y', 'b'))})
"""
        with temporary_root() as root:
            (root / 'two_models.py').write_text(module)
            seen = root / 'seen.jsonl'
            setup = f"""import json
from lab import glue
import inspect_ai.model as models
real, checked = models.get_model, glue.experiment
def experiment(*args):  # The profile local takes only the stub model, so the names change after the check of the file.
    config, trials = checked(*args)
    return {{**config, 'model': 'openai/a', 'models': {{'b': 'openrouter/x/b'}}}}, trials
glue.experiment = experiment
def get_model(name, **options):
    def output(messages, tools, choice, settings):
        open({str(seen)!r}, 'a').write(json.dumps([name, messages[-1].text, settings.extra_body]) + '\\n')
        return models.ModelOutput.from_content(name, 'no')
    return real('mockllm/model', custom_outputs=output, memoize=False)
models.get_model = get_model
"""
            result, out = script_run(root, setup, trial_config('two_models:make', calls=2) + 'json_replies = true\nmodels = {b = "stub"}\n')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            body = {'response_format': {'type': 'json_object'}}
            self.assertEqual(sorted(json.loads(line) for line in seen.read_text().splitlines()),
                             [['openai/a', 'I am x', body], ['openrouter/x/b', 'I am y', {**body, 'provider': {'require_parameters': True}}]])
            record = rows(next((out / 'trials').glob('*.jsonl')))
            self.assertEqual((record[0]['model'], record[0]['models']), ('openai/a', {'b': 'openrouter/x/b'}))

    def test_models_refuses_a_bad_table_and_an_unknown_label(self):
        """Fault: a label with no model starts a paid run, a second model skips a rule of model, or the profile plane drops the key.
        Witness: experiment files. Verdict: each refusal names the key, before any trial. A file with no models gives a config with no models."""
        from lab.glue import experiment
        two = CONFIG.replace('arrangements = ' + re.search(r'(?m)^arrangements = (.+)$', CONFIG)[1], 'arrangements = ["two_models:make"]')
        pin = 'pin = {provider = "deepinfra/fp8", temperature = 0}\n'
        real = CONFIG.replace('model = "stub"', 'model = "openrouter/x/a"')
        cases = [(CONFIG + f'models = {value}\n', 'docker', 'models must be') for value in ('1', '{}', '{b = 1}', '{b = " "}', '{"" = "stub"}')] + [
                 (CONFIG + 'models = {b = "stub"}\n', 'plane', 'profile plane cannot set models: the kernel gateway calls one model'),
                 (CONFIG + 'models = {b = "openrouter/x/b"}\n', 'local', 'profile local requires model stub'),
                 (real + pin + 'models = {b = "openai/gpt-5"}\n', 'docker', 'pin needs'),
                 (two, 'local', "arrangement two_models:make has an agent with the model label 'b', and models has no such key"),
                 (two + 'models = {c = "stub"}\n', 'local', "model label 'b'")]
        with temporary_root() as root:
            (root / 'two_models.py').write_text("from lab.contract import Agent, Arrangement\n"
                                                "def make(calls, tokens, messages):\n    return Arrangement('two', None, {'y': Agent({}, 1, 99, model='b')})\n")
            for text, profile, message in cases:
                with self.subTest(line=text.splitlines()[-1], profile=profile):
                    self.assertRaisesRegex(ValueError, message, experiment, experiment_files(root, text)[0], profile)
            self.assertEqual(experiment(experiment_files(root, two + 'models = {b = "stub"}\n')[0], 'local')[0]['models'], {'b': 'stub'})
            self.assertNotIn('models', experiment(experiment_files(root, CONFIG)[0], 'local')[0])

    def test_plane_extra_pins_the_kernel_sdk(self):
        """Fault: lab_plane imports runtime_orchestrator, and the package gives no way to install it. Witness: the optional dependencies
        of pyproject.toml. Verdict: the extra plane names runtime-orchestrator from sdk/python of the kernel at one full commit."""
        extras = tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']['optional-dependencies']
        self.assertRegex(extras.get('plane', [''])[0], r'^runtime-orchestrator @ git\+https://github\.com/eren23/runtime-orchestrator\.git@[0-9a-f]{40}#subdirectory=sdk/python$')

    def test_direct_dependencies_have_the_tested_versions(self):
        """Fault: the install from a tag resolves the newest inspect-k8s-sandbox, openai and psutil, which no test ran.
        Witness: the dependencies of pyproject.toml and the pins of measure/requirements.lock. Verdict: each dependency has == and its version in the lock."""
        lock = dict(re.findall(r'^([\w.-]+)==([^\s\\]+)', (ROOT / 'measure/requirements.lock').read_text(), re.M))
        for dependency in tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']['dependencies']:
            name = re.match(r'[\w.-]+', dependency)[0]
            self.assertEqual(dependency, f'{name}=={lock.get(name)}')

    def test_dependencies_pin_the_agent_client_protocol(self):
        """Fault: inspect-ai 0.3.287 imports acp.helpers and asks only for agent-client-protocol>=0.12.0. Version 1 has no acp.helpers,
        so each trial of an install from a tag stopped with a platform fault. Witness: the dependencies of pyproject.toml.
        Verdict: agent-client-protocol is a dependency. The test above checks that its version is the version in the lock."""
        names = [re.match(r'[\w.-]+', d)[0] for d in tomllib.loads((ROOT / 'pyproject.toml').read_text())['project']['dependencies']]
        self.assertIn('agent-client-protocol', names)

    def test_test_runner_finds_python_on_the_path(self):
        """Fault: tests/run.sh needs the .venv of the main checkout or a Homebrew path. Witness: a copy of the script in a new git repository
        without .venv, with a python3.12 stub first on PATH. Verdict: the script runs the stub."""
        with temporary_root() as root:
            (root / 'tests').mkdir()
            (root / 'bin').mkdir()
            shutil.copyfile(ROOT / 'tests/run.sh', root / 'tests/run.sh')
            (root / 'bin/python3.12').write_text('#!/bin/sh\necho "stub python $*"\n')
            (root / 'bin/python3.12').chmod(0o755)
            subprocess.run(['git', 'init', '-q', str(root)], check=True)
            result = subprocess.run(['bash', str(root / 'tests/run.sh')], capture_output=True, text=True,
                                    env={**os.environ, 'PATH': f"{root / 'bin'}{os.pathsep}{os.environ['PATH']}"}, timeout=30)
            self.assertIn('stub python -B -m unittest discover -s tests', result.stdout, result.stderr)


class ExampleTests(unittest.TestCase):
    def test_example_project_runs_from_an_installed_package(self):
        """Fault: the example of another project does not run, or it needs the source tree of the lab. Witness: a copy of the shipped
        package, a working folder outside the source tree, examples/external/agents.toml with the stub model on the profile local, and
        lab report --json and --calls. Verdict: each trial is scored with quality 1, and each trial has 8 model calls with a think time."""
        example = ROOT / 'examples/external/agents.toml'
        script = 'import sys\nfrom lab.__main__ import main\nsys.exit(main(sys.argv[1:]))\n'
        with temporary_root() as root:
            root = root.resolve()
            result = outside(root, script, 'run', example, '--profile', 'local', '--out', root / 'run')
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            trials = [json.loads(line) for line in outside(root, script, 'report', root / 'run', '--json').stdout.splitlines()]
            self.assertEqual(len(trials), 4)
            self.assertEqual({(t['class'], t['quality']) for t in trials}, {('scored', 1)}, trials)
            calls = [json.loads(line) for line in outside(root, script, 'report', root / 'run', '--calls').stdout.splitlines()]
            self.assertEqual(len(calls), 32)
            self.assertTrue(all(call['think'] >= 0 and call['end'] - call['start'] == call['think'] for call in calls))
