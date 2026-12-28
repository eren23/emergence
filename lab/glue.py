"""Connect experiment trials to Inspect models and sandboxes."""
import base64
import functools
import hashlib
from importlib import import_module
import io
import json
import os
import re
import subprocess
import sys
import tarfile
from pathlib import Path, PurePosixPath
import time
import tomllib
from typing import Annotated, Literal, NamedTuple, NotRequired, TypedDict, assert_never

from annotated_types import Predicate
from pydantic import ConfigDict, Field, TypeAdapter, ValidationError, with_config

from . import arrangements, contract, local, tasks
from .drive import Output, PaidError, drive, jsonl

DEPLOY = Path(__file__).resolve().parent / 'deploy'  # Package data: the Docker compose file and the Helm chart of the sandboxes.
BUILT_IN = ('single', 'independent', 'cooperative')

# The schema of an experiment file for each profile. A schema refuses a key that it does not name and a value of another type
# (strict). experiment() checks the file one time with it and returns the dict of the file, so run.json keeps its bytes.
Count = Annotated[int, Field(ge=0)]
Names = Annotated[list[str], Field(min_length=1), Predicate(lambda names: len(set(names)) == len(names))]


Provider = Annotated[str, Field(pattern=r'^[a-z0-9][a-z0-9._/-]{0,63}\Z')]


class Pin(TypedDict):  # Experiment gives it its config.
    provider: Provider
    temperature: Annotated[float, Field(ge=0, le=2)]
    providers: NotRequired[Annotated[dict[str, Provider], Field(min_length=1)]]  # A label of models with its own provider.
    no_reasoning: NotRequired[Names]  # The models with no reasoning setting. No endpoint takes the setting for them.
    reply_tokens: NotRequired[Annotated[int, Field(ge=1, le=contract.REPLY_TOKENS)]]


@with_config(ConfigDict(strict=True, extra='forbid', regex_engine='python-re'))
class Experiment(TypedDict):  # The keys of each profile. The profile plane reads only these: the kernel runs the steps and calls the model.
    name: Annotated[str, Field(pattern=r'\S'), Predicate(lambda name: Path(name).name == name and name not in ('.', '..'))]
    model: Annotated[str, Field(pattern=r'\S')]
    json_replies: NotRequired[bool]  # The files of the G4 study have no such key.
    repeats: Annotated[int, Field(ge=1)]
    calls: Count
    tokens: Count
    messages: Count
    tasks: Names
    arrangements: Names
    task_modules: NotRequired[Names]


class Sandboxed(Experiment):  # The lab runs the steps in its sandbox and calls the model. Without pin, no request changes.
    pin: NotRequired[Pin]
    models: NotRequired[Annotated[dict[Annotated[str, Field(pattern=r'\S')], Annotated[str, Field(pattern=r'\S')]], Field(min_length=1)]]
    run_seconds: NotRequired[Annotated[int, Field(ge=1, le=600)]]


class Container(Sandboxed):  # The defaults are in the compose file, in the chart values and in contract.RUN_SECONDS. The sandbox keeps no network.
    image: NotRequired[Annotated[str, Field(pattern=r'^[A-Za-z0-9][A-Za-z0-9_./:@-]{0,254}\Z')]]


# A refusal names the key and its rule. A key that only another profile can set gets the reason.
MUST = {'name': 'one folder name', 'model': 'a nonempty string', 'json_replies': 'true or false', 'run_seconds': 'an integer from 1 to 600',
        'image': 'an image reference, for example python:3.12-slim-bookworm',
        'pin': f'{{provider = "NAME", temperature = T}} and can add reply_tokens = K: one OpenRouter provider, a temperature from 0 to 2 '
               f'and a reply limit from 1 to {contract.REPLY_TOKENS} tokens. providers = {{LABEL = "NAME"}} is for a label of models, and no_reasoning = ["MODEL"] for a model',
        'models': '{NAME = "MODEL", ...}: the model of each agent with the model label NAME',
        **dict.fromkeys(('repeats', 'calls', 'tokens', 'messages'), 'an integer within its limit'),
        **dict.fromkeys(('tasks', 'arrangements', 'task_modules'), 'a nonempty list of distinct names')}
CANNOT = {'image': 'only docker, k8s-gvisor and k8s-kata can', 'run_seconds': 'the kernel sets the time of a step',
          'pin': 'the kernel gateway makes the request', 'models': 'the kernel gateway calls one model'}


# The profile of a run, parsed one time from its name. A branch that depends on the profile matches on its type.
class Local: ...  # Each run on the host, without isolation, with the stub model.


class Docker: ...


class K8s(NamedTuple):
    runtime: Literal['gvisor', 'kata']  # The one difference is the runtime class of the pods.


class MicroVM: ...  # An E2B microVM for each sandbox.


class Plane: ...  # The kernel runs the agents. The scorer keeps a k8s-gvisor sandbox.


Profile = Local | Docker | K8s | MicroVM | Plane
PROFILES: dict[str, Profile] = {'local': Local(), 'docker': Docker(), 'k8s-gvisor': K8s('gvisor'), 'k8s-kata': K8s('kata'),
                                'microvm': MicroVM(), 'plane': Plane()}
SCHEMAS: dict[type[Profile], type[Experiment]] = {Local: Sandboxed, Docker: Container, K8s: Container, MicroVM: Sandboxed, Plane: Experiment}


def explain(error: ValidationError, profile: str) -> str:
    """One line for the first fault of the file: the unknown keys, else the missing keys, else a key of another profile, else a value."""
    errors = [(e['type'], str(e['loc'][0]), len(e['loc'])) for e in error.errors()]  # A key of pin has a longer location: pin must be ...
    extra = [key for kind, key, depth in errors if kind == 'extra_forbidden' and depth == 1]
    missing = [key for kind, key, depth in errors if kind == 'missing' and depth == 1]
    unknown = sorted(set(extra) - CANNOT.keys())
    if unknown or missing:
        return f'unknown key: {", ".join(unknown)}' if unknown else f'missing key: {", ".join(sorted(missing))}'
    if extra:
        return f'profile {profile} cannot set {extra[0]}: {CANNOT[extra[0]]}'
    return f'{errors[0][1]} must be {MUST[errors[0][1]]}'


def arrangement(name):
    """Return the function that makes a built-in arrangement, or MODULE:FUNCTION from the path."""
    if name in BUILT_IN:
        return getattr(arrangements, name)
    module, function = name.split(':')
    return getattr(import_module(module), function)


def request_body(config):
    """Return the extra body of each model request. json_replies asks for a JSON object. OpenRouter also gets require_parameters,
    which keeps out providers that ignore the format. Another provider does not know that field.
    pin asks OpenRouter for one provider with no fallback, so that a probe and a population of a study meet the same provider.
    It also sets require_parameters, so a variant such as deepinfra/bf16 cannot go to an endpoint that ignores a setting.
    It also sets service_tier default. The OpenRouter docs (service tiers) say that the priority endpoints of open-weight models
    also compete for default traffic, and that service_tier default keeps them out. Without it, the pin deepinfra/fp8 sent 15 of
    4,727 calls of the G7 model 2 probe to deepinfra/fp8/priority at 1.5 x the price (studies/g7/model2.md, attempt 1).
    Its reply_tokens goes to the driver, which gives it to each call as max_tokens."""
    body = {'response_format': {'type': 'json_object'}} if config.get('json_replies') else {}
    provider = {'require_parameters': True} if body and config['model'].startswith('openrouter/') else {}
    if 'pin' in config:
        provider.update(order=[config['pin']['provider']], allow_fallbacks=False, require_parameters=True)
        body['service_tier'] = 'default'
    return {**body, 'provider': provider} if provider else body or None


def generate_config(config, max_tokens):
    """The settings of each model request. Reasoning is off, because reasoning tokens filled the reply limit of the
    pilot, and the replies were empty. The OpenAI client puts extra_body in the request. Without pin, the provider sets the temperature."""
    from inspect_ai.model import GenerateConfig
    pin = config.get('pin', {})
    return GenerateConfig(max_tokens=max_tokens, reasoning_effort=None if config['model'] in pin.get('no_reasoning', []) else 'none',
                          extra_body=request_body(config), temperature=pin.get('temperature'))


def modules(config):
    """The names of the modules of the experiment: each task module and each module of an arrangement."""
    return config.get('task_modules', []) + [name.split(':')[0] for name in config['arrangements'] if name not in BUILT_IN]


def code_digest(config):
    """The digest of the code that makes a record: lab, lab_plane, their deploy files, and the modules of the experiment.
    A package module covers each file of its folder."""
    code = hashlib.sha256()

    def add(root, paths):
        for path in sorted(paths):
            if path.suffix in ('.py', '.json', '.yaml') and '__pycache__' not in path.parts:
                code.update(str(path.relative_to(root)).encode() + b'\0' + path.read_bytes())
    root = Path(__file__).parent.parent
    add(root, [path for name in ('lab', 'lab_plane') for path in (root / name).rglob('*')])
    for name in modules(config):
        file = Path(sys.modules[name.split('.')[0]].__file__)  # A dotted module covers the folder of its top package.
        base, paths = (file.parent.parent, file.parent.rglob('*')) if file.name == '__init__.py' else (file.parent, [file])
        add(base, paths)
    return code.hexdigest()[:16]


def read_config(path: str | Path, profile: str) -> Experiment:
    raw = tomllib.loads(Path(path).read_bytes().decode('utf-8'))
    kind = PROFILES[profile]
    try:
        config = TypeAdapter(SCHEMAS[type(kind)]).validate_python(raw)
    except ValidationError as error:
        raise ValueError(explain(error, profile)) from None
    # Keep the original TOML number in run.json. Validation converts an integer temperature to a float.
    names = set(named_models(config).values())
    if isinstance(pin := config.get('pin'), dict):
        pin.update(raw['pin'])
        if unknown := sorted(pin.get('providers', {}).keys() - named_models(config).keys() | {*pin.get('no_reasoning', [])} - names):
            raise ValueError(f'pin names {unknown[0]!r}, and the experiment has no such model')
    if isinstance(kind, Local) and names != {'stub'}:
        raise ValueError('profile local requires model stub')
    if 'pin' in config and not all(name == 'stub' or name.startswith('openrouter/') for name in names):
        raise ValueError('pin needs an openrouter/ model or the stub model')
    return config


def named_models(config: Experiment) -> dict[str, str]:
    """The model of each label of an agent. The label '' has the model of the experiment."""
    models = config.get('models')
    return {'': config['model'], **(models if isinstance(models, dict) else {})}


def of_label(config: Sandboxed, label: str) -> Sandboxed:
    """The experiment as the agents with this model label see it: its model, and its provider if the pin has one for the label."""
    found = config.copy()
    found['model'] = named_models(config)[label]
    if 'pin' in config and label in (own := config['pin'].get('providers', {})):
        found['pin'] = config['pin'].copy()
        found['pin']['provider'] = own[label]
    return found


def check_budget(name: str, made: contract.Arrangement, config: Experiment) -> None:
    for key, maximum in (('calls', config['calls']), ('tokens', config['tokens'])):
        amounts = [getattr(agent, key) for agent in made.agents.values()]
        if any(type(n) is not int or n < 0 for n in amounts):
            raise ValueError(f'arrangement {name} must give each agent an integer number of {key} of 0 or more')
        if sum(amounts) > maximum:
            raise ValueError(f'arrangement {name} gives its agents more {key} than the experiment has ({key} = {maximum})')


def custom_arrangement(name: str, config: Experiment, kind: Profile) -> contract.Arrangement:
    if not re.fullmatch(r'[A-Za-z_]\w*(\.[A-Za-z_]\w*)*:[A-Za-z_]\w*', name, re.ASCII):
        raise ValueError('unknown arrangement: ' + name)
    if isinstance(kind, Plane):  # Before the import: the step pod can import only the modules of its image.
        from lab_plane.wire import MODULES
        if name.split(':')[0] not in MODULES:
            raise ValueError(f'arrangement {name}: profile plane runs only the modules of its image: ' + ', '.join(MODULES))
    try:
        made = arrangement(name)(calls=config['calls'], tokens=config['tokens'], messages=config['messages'])
    except Exception as error:
        raise ValueError(f'arrangement {name}: {type(error).__name__}: {error}') from None
    if not isinstance(made, contract.Arrangement):
        raise ValueError(f'arrangement {name} must return a contract.Arrangement')
    check_budget(name, made, config)
    if unknown := sorted({agent.model for agent in made.agents.values()} - named_models(config).keys()):
        raise ValueError(f'arrangement {name} has an agent with the model label {unknown[0]!r}, and models has no such key')
    return made


def select_tasks(config: Experiment) -> list[tasks.Task]:
    catalog, chosen = tasks.load(), []
    for task in catalog:
        if contract.event_size(contract.Start(task.prompt)) > contract.EVENT_LIMIT:
            raise ValueError(f"task {task.id} prompt exceeds {contract.EVENT_LIMIT} bytes")
    for selector in config['tasks']:
        matches = [t for t in catalog if selector in (t.id, t.family)]
        if not matches:
            raise ValueError(f'unknown task: {selector}')
        for task in matches:
            if task in chosen:
                raise ValueError(f'duplicate task: {task.id}')
            chosen.append(task)
    return chosen


def read_plan(path: str | Path, profile: str) -> tuple[Experiment, list[tasks.Task], dict[str, contract.Arrangement]]:
    """Validate the experiment and select the tasks for this profile."""
    config = read_config(path, profile)
    kind = PROFILES[profile]
    folder = str(Path(path).resolve().parent)
    if modules(config) and folder not in sys.path:  # The modules live next to the experiment file. The folder comes last, so it shadows no module of the lab.
        sys.path.append(folder)
    for name in config.get('task_modules', []):
        tasks.register(name)
    custom = {}
    for name in set(config['arrangements']) - set(BUILT_IN):
        made = custom_arrangement(name, config, kind)
        if isinstance(kind, Plane):
            custom[name] = made
    chosen = select_tasks(config)
    if len(chosen) * len(config['arrangements']) * config['repeats'] > 100_000:
        raise ValueError('The experiment exceeds 100000 trials. Reduce the tasks, arrangements or repeats.')
    if 'cooperative' in config['arrangements'] and config['messages'] > max(0, config['calls'] // 2 - 2):
        raise ValueError('messages exceeds the cooperative call budget')
    return config, chosen, custom


def experiment(path, profile):
    """Check the plane before the lab allocates trial identifiers."""
    data, chosen, custom = read_plan(path, profile)
    config = dict(data)
    if isinstance(PROFILES[profile], Plane):
        from lab_plane import quotas
        from lab_plane.profile import binding, gateway_entry, pool_entry
        plane = binding()
        quotas.check(data, chosen, custom, quotas.limits(plane))
        config['plane'] = plane
        pool_entry(config), gateway_entry(config)
    trials: list[contract.Planned] = [{'id': f'{t.id}.{a}.{r}', 'task': t.id, 'arrangement': a, 'repeat': r}
              for t in chosen for a in data['arrangements'] for r in range(1, data['repeats'] + 1)]
    return config, trials


# One run is one exec of the provider. The script runs as root and gets the files as an archive on its input.
# Only the command has the user 1001. It cannot signal the script, read its descriptors or write its output files.
# The sweep kills each process of the user 1001. The owner then opens and removes each file of that user, because root has no DAC_OVERRIDE.
# The sweep fails if a process or a file of the user stays. Each stream comes back in base64, and the end line is the last line.
# alive() reads the state in stat after the last ") ", because gVisor does not escape a process name in status. A name can hold "\nState:\tZ".
# It reads each thread, because a leader that exits shows Z while another thread lives. LC_ALL=C makes tr and sed take each byte of a name. The subshell keeps it from the command.
# One grep finds the threads of the user 1001, because each process start costs some ms on gVisor. A name cannot remove the real Uid line.
# A root thread whose name adds a false Uid line counts as alive while it lives, so the sweep fails closed. grep exits 2 when a file vanished, also with a match, so alive() reads its output.
# alive() gives 0 for alive and 1 for none. The sweep counts each other code as alive, and alive() counts a grep code above 2 as alive. So a failed fork or exec fails closed.
# 1000 threads or more also count as alive. Below that the paths take at most about 42 KB, which stays below the argument limit of exec together with the environment
# (2 MiB with the default stack, never less than 128 KiB).
# The command gets its stderr on descriptor 3 before its code starts, so only `timeout` and `setpriv` write to "$L/limit".
# The note of `timeout` is the timeout flag. Each other line of "$L/limit" goes to the stderr of the result.
RUN_SCRIPT = """as_user() { setpriv --reuid 1001 --regid 1001 --clear-groups "$@"; }
alive() ( export LC_ALL=C; set -- /proc/[0-9]*/task/[0-9]*/status; [ $# -lt 1000 ] || exit 0; l=$(grep -l '^Uid:\t1001\t' "$@" 2> /dev/null; echo "rc=$?"); case $l in *rc=[012]) ;; *) exit 0 ;; esac; for s in ${l%%rc=*}; do [ "$(tr -d '\\n' 2> /dev/null < "${s%%/status}/stat" | sed 's/.*) //' | cut -c1)" != Z ] && exit 0; done; exit 1 )
sweep() {
  for tool in grep sed tr cut find; do command -v $tool > /dev/null || return 1; done  # Without one, the sweep sees nothing.
  n=0
  while as_user sh -c 'kill -9 -1' 2> /dev/null; alive; [ $? -ne 1 ]; do n=$((n + 1)); [ $n -ge 100 ] && return 1; sleep 0.01; done
  for step in 'chmod -R u+rwX' 'rm -rf'; do
    as_user sh -c 'for d in /work /tmp /dev/shm /dev/mqueue; do [ -d "$d" ] && find "$d" -mindepth 1 -maxdepth 1 -user 1001 -exec $0 {} +; done' "$step" 2> /dev/null
  done
  [ -z "$(find /work /tmp /dev/shm /dev/mqueue -mindepth 1 -maxdepth 1 -user 1001 2> /dev/null)" ]
}
chmod 1777 /work && rm -rf /work/.lab.* && sweep || { echo '[lab-run-unclean]'; exit 1; }
L=$(mktemp -d /work/.lab.XXXXXX) && as_user sh -c 'mkdir "$1" && cd "$1" && tar -xf -' tar "/work/run-$$" || exit 97
timeout --verbose -s KILL %(limit)d setpriv --reuid 1001 --regid 1001 --clear-groups \
  sh -c 'exec 2>&3 3>&-; cd "$1" && exec sh -c "$2"' run "/work/run-$$" "$1" > "$L/out" 3> "$L/err" 2> "$L/limit" < /dev/null
code=$?
timed=0
grep -q 'sending signal' "$L/limit" && timed=1
sweep; clean=$?
head -c 16384 "$L/out" | base64 -w0; echo
{ head -c 16384 "$L/err"; grep -v 'sending signal' "$L/limit"; } | base64 -w0; echo
rm -rf "$L"
[ "$clean" = 0 ] || { echo '[lab-run-unclean]'; exit 1; }
echo "[lab-run-end $code $timed]"
"""
END = re.compile(r'([A-Za-z0-9+/=]*)\n([A-Za-z0-9+/=]*)\n\[lab-run-end (\d+) ([01])\]\n')


async def docker_run(agent, command, files, user='0:0', wrap=(), seconds=None):
    """Run one command as the user 1001 in a new directory. Kill each process of that user and remove each of its files."""
    import anyio
    from inspect_ai.util import sandbox
    archive = io.BytesIO()
    with tarfile.open(fileobj=archive, mode='w') as tar:
        for name, text in files.items():
            path = PurePosixPath(name)
            if path.is_absolute() or '..' in path.parts:
                raise ValueError('file path escapes the run directory')
            data = text.encode()
            member = tarfile.TarInfo(name)
            member.size = len(data)
            tar.addfile(member, io.BytesIO(data))
    seconds = contract.RUN_SECONDS if seconds is None else seconds
    argv = [*wrap, 'sh', '-c', RUN_SCRIPT % {'limit': seconds}, 'run', command]
    limit = seconds + 20
    try:
        with anyio.fail_after(limit + 10):
            result = await sandbox().exec(argv, input=archive.getvalue(), user=user, timeout=limit)
    except TimeoutError:
        raise RuntimeError('the sandbox did not complete the run in time') from None
    end = END.fullmatch(result.stdout)
    try:
        out, err = (base64.b64decode(part, validate=True).decode(errors='replace') for part in end.group(1, 2))
    except (AttributeError, ValueError):
        end = None
    if result.returncode or not end:
        raise RuntimeError('the sandbox did not complete the run: ' + (result.stderr + result.stdout)[-300:])
    timed = end.group(4) == '1'
    return Output(('[run timed out: processes killed]\n' if timed else '') + out + err, int(end.group(3)), timed)


async def k8s_run(agent, command, files, seconds=None):
    """Run one command in the pod. The shell of the provider has the user 0 already, and the provider accepts no user."""
    return await docker_run(agent, command, files, user=None, seconds=seconds)


async def microvm_run(agent, command, files, seconds=None):
    """Run one command in the microVM. The run script has a new network namespace with no interface up, so the command
    reaches no address, also not the metadata service of the VM or the agent of E2B on the loopback interface.
    No process of the run gets new privileges, so the setuid programs of the image (sudo, su) give no root."""
    return await docker_run(agent, command, files, user='root', wrap=('unshare', '--net', 'setpriv', '--no-new-privs'), seconds=seconds)


def cluster(folder: Path, kube: list[str], environment: dict[str, str]) -> str:
    """Return the UID of the namespace kube-system, which names one cluster, also behind an address that another cluster used before."""
    found = subprocess.run(kube + ['get', 'namespace', 'kube-system', '-o', 'jsonpath={.metadata.uid}'],
                           env=environment, capture_output=True, text=True, timeout=30).stdout.strip()
    if not found:
        raise RuntimeError('kubectl gave no UID of the namespace kube-system')
    # Each resume and the cleanup must use the cluster of the run (kube-target.json). Another one is an input of the operator, as a changed experiment file.
    if (target := folder / 'kube-target.json').exists() and (pinned := json.loads(target.read_text())['cluster']) != found:
        raise ValueError(f'the cluster of the run ({pinned}) is not the cluster that {" ".join(kube)} reaches ({found})')
    return found


def namespace(folder, run_id):
    """Make the namespace of the run and a context for it. The context file has no credential."""
    name, file = 'lab-' + run_id, folder / 'kube-context.json'
    paths = (os.environ.get('KUBECONFIG') or str(Path.home() / '.kube/config')).split(os.pathsep)
    base = os.pathsep.join(path for path in paths if Path(path).name != file.name)
    environment = {**os.environ, 'KUBECONFIG': base}
    view = subprocess.run(['kubectl', 'config', 'view', '--minify', '-o', 'json'],
                          env=environment, check=True, capture_output=True, text=True)
    context, identity = json.loads(view.stdout)['contexts'][0]['context'], cluster(folder, ['kubectl'], environment)
    (folder / 'kube-target.json').write_text(json.dumps({'cluster': identity}))  # The cleanup and each resume check this cluster.
    file.write_text(json.dumps({'apiVersion': 'v1', 'kind': 'Config', 'current-context': name, 'contexts': [
        {'name': name, 'context': {'cluster': context['cluster'], 'user': context['user'], 'namespace': name}}]}))
    os.environ['KUBECONFIG'] = str(file) + os.pathsep + base
    client = sys.modules.get('kubernetes.config.kube_config')
    if client:  # The Kubernetes client read KUBECONFIG at its import. Give it the new value.
        client.KUBE_CONFIG_DEFAULT_LOCATION = os.environ['KUBECONFIG']
    made = subprocess.run(['kubectl', 'create', 'namespace', name], env=environment, capture_output=True, text=True)
    if made.returncode and 'AlreadyExists' not in made.stderr:
        raise RuntimeError('no namespace for the run: ' + made.stderr.strip()[-300:])
    return name


def usage(rows) -> tuple[int, float | None]:
    """The tokens and the cost of the ModelReply rows of an attempt, for its End row. No row or a row without cost makes the cost unknown."""
    replies = [r for r in rows if r['type'] == 'ModelReply']
    return sum(r['tokens'] for r in replies), sum(r['cost'] for r in replies) if replies and all(r['cost'] is not None for r in replies) else None


class NotStarted(ValueError):
    """A setup error stopped trials before they started. They stay waiting. A ValueError, so the command prints one line."""


class KeyLimit(RuntimeError):
    """The model key refused a call. The trial stays in flight, and a resume runs it again."""


def evaluate(config, profile, folder, trials, run_id, parallel):
    """Run one Inspect task with one sample for each pending trial."""
    for key, name in (('XDG_DATA_HOME', '.data'), ('XDG_CACHE_HOME', '.cache'), ('XDG_CONFIG_HOME', '.config')):
        os.environ[key] = str(folder / 'inspect' / name)
    import anyio
    from inspect_ai import Task, eval
    from inspect_ai.dataset import Sample
    from inspect_ai.event import ModelEvent
    from inspect_ai.log import transcript
    from inspect_ai.model import ModelOutput, ModelUsage, get_model
    from inspect_ai.solver import solver
    from inspect_ai.util import SandboxEnvironmentSpec

    catalog = {t.id: t for t in tasks.load()}
    by_id = {t['id']: t for t in trials}
    kind = PROFILES[profile]
    stopped = None
    code = code_digest(config)  # The Trial row names the code that made the record.

    def header(trial: contract.Planned) -> contract.TrialRow:
        attempts = [int(p.stem.rsplit('.', 1)[1])
                    for p in (folder / 'trials').glob(trial['id'] + '.*.jsonl')]
        row: contract.TrialRow = {'type': 'Trial', 'id': trial['id'], 'task': trial['task'], 'arrangement': trial['arrangement'],
                'repeat': trial['repeat'], 'attempt': max(attempts, default=0) + 1,
                'run_id': run_id, 'profile': profile, 'time': time.time(),
                'model': config['model'], 'code': code, 'limits': {key: config[key] for key in ('calls', 'tokens', 'messages')}}
        if 'models' in config:
            row['models'] = config['models']
        return row
    box = {Local: local.sandbox, Docker: docker_run, K8s: k8s_run, Plane: k8s_run, MicroVM: microvm_run}[type(kind)]
    if 'run_seconds' in config:
        box = functools.partial(box, seconds=config['run_seconds'])
    @solver
    def trial_solver():
        async def solve(state, generate):
            if stopped:
                state.completed = True
                return state
            trial = by_id[state.sample_id]
            task = catalog[trial['task']]
            rows, execution_errors = [], []
            record = jsonl(folder / 'trials' / (trial['id'] + '.jsonl'))

            def emit(row):
                rows.append(row)
                record(row)
                transcript().info(row)  # The viewer of Inspect AI then shows each message and each run.

            emit(header(trial))

            def refusal(error):
                """Return KeyLimit if the key refused the call, else the error. KeyLimit stops the run.
                Status 402, or 403 with "key limit" (OpenRouter), is a key limit. The words alone stop the run as a possible key limit."""
                nonlocal stopped
                status = getattr(error, 'status_code', getattr(getattr(error, 'response', None), 'status_code', None))
                text = ' '.join(str(getattr(error, 'provider_message', None) or error).split())  # str(error) of Inspect has the request.
                known = status == 402 or status == 403 and 'key limit' in text.lower()
                if known or any(word in text.lower() for word in ('credit', 'key limit', 'insufficient')):
                    stopped = ('key limit: ' if known else 'possible key limit: ') + text
                    return KeyLimit(stopped)
                return error

            async def call(agent, prompt, max_tokens):
                if stopped:
                    raise KeyLimit(stopped)
                seen = of_label(config, made.agents[agent].model)
                try:
                    result = await models[seen['model']].generate(prompt, config=generate_config(seen, max_tokens))
                except Exception as error:
                    cause = refusal(error)
                    if cause is error:
                        raise
                    raise cause from error
                # A reply with no usage counts 1 token for each 4 bytes of prompt and reply, so the budget still binds. Its cost stays unknown.
                # An error output without usage is a refusal before billing (Anthropic 413, a prompt that is too long): no tokens.
                estimate = 0 if result.error else (len(prompt.encode()) + len(result.completion.encode())) // 4 or 1
                used = result.usage.total_tokens if result.usage else estimate
                try:  # The use comes before the error check: a failed reply can cost money too.
                    event = next((e for e in reversed(transcript().events) if isinstance(e, ModelEvent)), None)
                    raw = event.call.response if event and event.call else None
                    cost = (raw.get('usage') or {}).get('cost') if isinstance(raw, dict) else None
                except Exception:
                    cost = None
                if result.error:
                    cause = refusal(RuntimeError(result.error))
                    raise PaidError(cause, used, cost) if used or cost else cause
                return result.completion, used, cost

            scorer = iter(range(1, 1_000_000))

            def run(command, files):
                """Run a command of the scorer, and record it in the trial with the names of its files."""
                anyio.from_thread.run_sync(emit, contract.RunRow({'agent': 'scorer', 'seq': next(scorer), 'time': time.time(),
                                                  'type': 'Run', 'command': command, 'files': sorted(files)}))
                try:
                    result = anyio.from_thread.run(box, 'scorer', command, files)
                except Exception as error:
                    execution_errors.append(error)
                    raise
                anyio.from_thread.run_sync(emit, contract.RunResultRow({'agent': 'scorer', 'seq': next(scorer), 'time': time.time(), 'type': 'RunResult',
                                                  'output': result.text.encode()[:contract.EVENT_LIMIT].decode(errors='ignore'),
                                                  'exit': result.code, 'timed_out': result.timed_out}))
                return result.text

            verdict: contract.TrialClass = 'platform'
            quality, answer, selected, selection, answers, score, error = 0, None, None, {}, {}, None, None
            try:
                if isinstance(kind, Plane):
                    from lab_plane.profile import drive_trial
                    answers = await drive_trial(config, trial, task, emit, folder=folder, run_id=run_id)
                else:
                    made = arrangement(trial['arrangement'])(calls=config['calls'], tokens=config['tokens'], messages=config['messages'])
                    answers = await drive(made, task, call, box, emit,
                                          config.get('pin', {}).get('reply_tokens', contract.REPLY_TOKENS))
                selection = {}
                def judge():
                    answer = tasks.select(task, answers, notes=selection)
                    return answer, tasks.score(task, answer, run=run) if answer is not None else None
                answer, score = await anyio.to_thread.run_sync(judge)
                selected = next((name for name in sorted(answers) if answers[name] == answer), None) if answer is not None else None
                if execution_errors:
                    raise execution_errors[0]
                if any(r.get('raised') for r in rows):
                    raise RuntimeError('the step function raised')
                budget = any(r['type'] == 'Limit' and r['kind'] in ('tokens', 'calls') for r in rows)
                verdict = 'budget' if budget else ('format' if answer is None else 'scored')
                quality = score.value if verdict == 'scored' else 0
            except KeyLimit:
                state.completed = True  # No End row: the record of this attempt keeps its paid replies for the report.
                return state
            except Exception as failure:
                error = f'{type(failure).__name__}: {failure}'
            causes = [f"{r['agent']}: {r['kind']} limit" for r in rows if r['type'] == 'Limit']
            causes += [f"{r['agent']}: {r['reason']}" for r in rows if r['type'] == 'Fault']
            causes += [f"{name}: answer refused: {note['refused']}" for name, note in sorted(selection.items())
                       if answers.get(name) and 'refused' in note]
            causes = ([error] if error else []) + causes + ([score.detail] if score else [])
            detail = '; '.join(causes).encode()[:2000].decode(errors='ignore')  # The primary error comes first and survives the cut.
            tokens, cost = usage(rows)
            record(contract.EndRow({'type': 'End', 'class': verdict, 'quality': quality, 'tokens': tokens, 'cost': cost,
                                    'time': time.time(), 'answer': answer, 'agent': selected, 'selection': selection, 'detail': detail}))
            state.completed = True
            return state
        return solve

    error = 'Inspect did not complete the sample'
    context = namespace(folder, run_id) if isinstance(kind, K8s | Plane) else None  # A setup error is no trial result. The trials stay pending.
    try:
        def output(messages, tools, choice, options):
            reply = ModelOutput.from_content('stub', local.reply('solver', messages[-1].text))
            reply.usage = ModelUsage(input_tokens=0, output_tokens=1, total_tokens=1)
            return reply
        models = {name: get_model('mockllm/model', custom_outputs=output) if name == 'stub' or isinstance(kind, Plane) else get_model(name)
                  for name in set(named_models(config).values())}  # On plane the kernel gateway calls the model.
        match kind:
            case Local():
                sandbox: SandboxEnvironmentSpec | tuple[str, str] | None = None
            case Docker():
                compose = folder / 'compose.yaml'
                text = (DEPLOY / 'docker/compose.yaml').read_text().replace('LAB_RUN_ID', run_id)
                if 'image' in config:  # A JSON string is a YAML string. The image reference has no character that ends it.
                    text = text.replace('image: python:3.12-slim-bookworm', 'image: ' + json.dumps(config['image']))
                compose.write_text(text)
                sandbox = ('docker', str(compose))
            case K8s() | Plane():
                from k8s_sandbox import K8sSandboxEnvironmentConfig
                chart = DEPLOY / 'k8s'
                values = chart / 'kata.yaml' if kind == K8s('kata') else None  # The one difference is the runtime class.
                if 'image' in config:  # The values of the run override the values of the chart.
                    path = folder / 'values.yaml'
                    path.write_text((values.read_text() if values else '') + 'image: ' + json.dumps(config['image']) + '\n')
                    values = path
                sandbox = SandboxEnvironmentSpec('k8s', K8sSandboxEnvironmentConfig(chart=str(chart), values=values, context=context))
            case MicroVM():
                from . import microvm  # The import registers the sandbox type e2b.
                sandbox = SandboxEnvironmentSpec('e2b', microvm.Run(run_id=run_id))
            case _:
                assert_never(kind)
        task = Task(name='lab-' + run_id, dataset=[Sample(id=t['id'], input=catalog[t['task']].prompt) for t in trials],
                    solver=trial_solver(), sandbox=sandbox)
        logs = eval(task, model=models[config['model']], log_dir=str(folder / 'inspect'), display='none',
                    max_samples=parallel, fail_on_error=False, log_model_api=True, sandbox_cleanup=True, ctl_server=False)
        if not logs or any(log.status == 'cancelled' for log in logs):  # SIGINT: Inspect cancels and returns. The trials stay pending.
            raise KeyboardInterrupt
        errors = {str(s.id): s.error.message for log in logs for s in log.samples or [] if s.error}
        return_code = 1 if any(log.status != 'success' for log in logs) else 0
    except Exception as exc:
        error, errors, return_code = f'{type(exc).__name__}: {exc}', {}, 1
    from .results import end_row
    waiting = []
    for trial in trials:
        path = folder / 'trials' / (trial['id'] + '.jsonl')
        if stopped:
            continue  # A trial with no End row runs again at the resume.
        if not path.exists():  # The sample did not start: a setup error of the run or of its sandbox. The trial stays waiting.
            waiting.append(errors.get(trial['id'], error))
            continue
        if end_row(path) is None:
            tokens, cost = usage(json.loads(line) for line in path.read_text().splitlines() if line.strip())
            jsonl(path)(contract.EndRow({'type': 'End', 'class': 'platform', 'quality': 0, 'tokens': tokens, 'cost': cost,
                                         'time': time.time(), 'answer': None, 'agent': None, 'selection': {}, 'detail': errors.get(trial['id'], error)}))
    if stopped:
        print(stopped, flush=True)
        return 2 if stopped.startswith('key limit') else 3
    if waiting:
        causes = '; '.join(sorted(set(waiting)))
        raise NotStarted(f'{len(waiting)} trials did not start, and a resume runs them: {causes}'.encode()[:2000].decode(errors='ignore'))
    return return_code
