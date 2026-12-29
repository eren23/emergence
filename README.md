# emergence

A small lab for experiments with groups of model agents.
The goal is to run one experiment file on laptops, Docker, Kubernetes with gVisor, and managed sandbox clouds.
The State section lists the profiles that run today.

## State

The commands run experiments on the profiles `local`, `docker`, `k8s-gvisor`, `k8s-kata`, `microvm` and `plane`.
The local profile uses the Inspect mock provider and needs no key.
The stub model plays the naming game of the demo (`experiments/smoke.toml`), and it asks for the tool of each other task.
The sandbox tests of a profile run only with its variable: `LAB_DOCKER=1`, `LAB_K8S=1` (`k8s-gvisor`), `LAB_KATA=1` (`k8s-kata`) or `LAB_MICROVM=1`.

The profile `k8s-gvisor` held 1,000 sandboxes at the same time on a cluster of virtual machines, in one test.
The profile `plane` runs a trial on the kernel [`runtime-orchestrator`](https://github.com/eren23/runtime-orchestrator) through `lab_plane/`.
It needs the package extra `plane` (the SDK of the kernel) and a dedicated Linux host with the stages of `measure/plane-spike/README.md`. The other profiles do not need the kernel.
The profiles `microvm` (E2B) and `k8s-kata` give each sandbox its own microVM and kernel (`measure/README.md`).
Inspect data and cache files stay under `RUN_FOLDER/inspect`.

The [documentation site](https://eren23.github.io/emergence/) has the [architecture](https://eren23.github.io/emergence/architecture.html), a guide for your own experiments, and the [result of each experiment](https://eren23.github.io/emergence/experiments.html).
Start with `docs/walkthrough.md` for a reading order, one record, and one change exercise.
Study G7 has its records in this repository. `python3.12 studies/g7/reproduce.py` plays its main study again from the recorded replies and computes the critical mass of each run, in a few seconds and with no key ([`studies/g7/README.md`](studies/g7/README.md#check-the-results)).
The studies before it found no general gain of a group over one agent ([`docs/earlier-studies.md`](docs/earlier-studies.md)).

## Use from another project

Install the lab into its own environment from a tag.

```
pipx install --python python3.12 "git+https://github.com/eren23/emergence.git@v0.7.0"
```

The tests run on Python 3.12, so use `--python python3.12` when the default Python of pipx is a different version.

The package pins `inspect-ai==0.3.287`, because the lab reads internal parts of Inspect. It also pins `agent-client-protocol`, which Inspect imports without an upper limit. An own environment keeps these pins away from the packages of the project.
For the profile `microvm`, install the extra in a virtual environment: `pip install "emergence-lab[microvm] @ git+https://github.com/eren23/emergence.git@v0.7.0"`.

Put the experiment file and its task modules in the project, for example in `evals/`.
`examples/external/` has a complete example: the experiment file `agents.toml` and the task module `my_tasks.py`.
"The experiment file" tells what a task module has.

```
export OPENROUTER_API_KEY=...
lab run evals/agents.toml --profile docker --out results/agents-1
lab report results/agents-1 --json > results/agents-1.jsonl
lab report results/agents-1 --calls > results/agents-1-calls.jsonl
```

- The model key goes in the variable of the Inspect provider. For `openrouter/` models it is `OPENROUTER_API_KEY`, and for `openai/` models it is `OPENAI_API_KEY`. No sandbox gets the key.
  The tests check the default image for secrets. An image that you set with the key `image` must not hold a secret itself.
- A task module and the module of a `MODULE:FUNCTION` arrangement are Python code. They run on the host, in the lab process, with its environment and the model key.
  So an experiment folder is code. Run only an experiment folder that you trust as code.
- The profile `docker` needs Docker with Compose v2. The first run downloads the image.
- The profile `local` runs only the stub model, with no isolation. The stub model asks for the tool and gives the tool output as its answer.
  So on `local`, a task module whose tool prints the right answer gets quality 1. Use this to check a task module before a paid run.
- Each `Run` starts in a fresh directory with the task files. Nothing stays for the next `Run`. A task prompt has at most 8,192 bytes. The `task` of a row has at most 32,768 bytes as JSON, its starter files included. An answer is JSON of at most 16,384 bytes.

In Python, `lab.results.load(DIR)` returns the trial records ("Read results"):

```python
from lab import results

trials = results.load('results/agents-1')
print(sum(t['quality'] or 0 for t in trials) / len(trials))
```

## The contract

An arrangement is one pure step function. A driver calls it.

```
step(state, event) -> (state, actions)
event:   start(task) | model_reply(text) | run_result(output) | message(sender, text) | limit(kind)
action:  call_model(prompt) | run(command) | send(receiver, text) | submit(answer)
```

- `state` is the only memory between two steps. Its JSON has at most 32,768 bytes.
- `start(task)` gives each agent the task text.
- Each `Run` starts in a fresh directory with the task files and action files.
- Each complete event has at most 8,192 bytes as JSON. Oversized task prompts fail validation.
- Each event and each action occupies one row in the trial record.
- A `Limit` or `RunResult` row goes on record when the driver decides it. A later fault cannot remove the row.
  The agent gets the event at a later step while it is active. A calls or tokens Limit comes before queued messages. Other events come in queue order.

## Commands

`lab` is the installed script. In a checkout, `python -m lab` does the same.

| Command | What it does |
|---|---|
| `lab preflight FILE [--limits FILE]` | Checks [plane artifact capacity](docs/kernel-driver.md#check-capacity-before-you-provision-a-plane) offline. Use it before you reserve a machine. |
| `lab run FILE --profile NAME [--out DIR] [--parallel N]` | Runs N trials at once, with a default of 4. Resume cleans leftover sandboxes and reruns incomplete trials from their beginning. It refuses a run whose code digest changed. |
| `lab status [DIR]` | Reads the run folder and counts trial states and classes. |
| `lab cancel DIR` | Stops the run and removes its sandboxes. |
| `lab report DIR [--json \| --calls]` | Reads records and reports the classes, quality and spending of each arrangement. `--json` and `--calls` print JSON lines ("Read results"). |
| `lab view DIR` | Opens the Inspect AI viewer on the run log. |

An exclusive folder lock prevents concurrent runs of one folder.
Each run removes its sandboxes after setup errors, evaluation errors and interrupts, and cancel or resume removes leftovers after SIGKILL.
If a removal fails, the run prints `cleanup unconfirmed`, and `run.json` records `cleanup`. The first error or exit code stays.
A run that stops on an error, or whose evaluation fails, records `error` in `run.json`. Status then ends with `cleanup=unconfirmed` or `error`.
A cancel, Ctrl-C, SIGTERM or SIGHUP keeps each unfinished trial without an `End` row. The run exits with code 130, and a resume runs those trials again.
On `plane`, use lab 0.6.0 or later to resume an open journal. An older reader cannot read an append log.
After the kernel confirms close, the lab tries to replace the log with one JSON snapshot. A file error does not undo the close.

On `plane`, the cleanup of a cancel also closes each kernel run of the folder. No test covers a resume after a cancel on `plane`.
A setup error before a trial starts also keeps the trial waiting. Examples: Docker is not reachable, or the pod or microVM of a trial does not start.
The run then prints the cause, records it as `error` in `run.json`, and exits with code 1.
A run folder of an earlier lab version has another code digest, so a resume refuses it. Finish that run with its version.

Provider credit refusals stop the run with exit code 2. This is not true on `plane`, where the kernel gateway calls the model.
There, a credit refusal leaves the model operation open in the kernel ledger, because an unknown outcome keeps its liability (`docs/model-v1.md` of the kernel).
The kernel run then does not close, and the final cleanup of the lab fails with a timeout.
`run.json` records `"stopped": "key limit"`, and status ends with `stopped=key-limit`.
A refusal is a key limit only with status 402, or with status 403 and "key limit" in the provider message (OpenRouter).
An error with only the words "credit", "insufficient" or "key limit" in the provider message also stops the run, but with exit code 3.
Then `run.json` records `"stopped": "possible key limit"`, and status ends with `stopped=possible-key-limit`.
A trial that got its last reply before the refusal ends with its real class.
A trial that the refusal cut has no `End` row, and status counts it as `in_flight`. Later trials stay `waiting` without records.
The next `lab run` with the same `--out` keeps the record of the cut attempt as `TRIAL.N.jsonl` and runs the trial again.

## Profiles

A profile name gives the platform and the isolation level.

| Profile | Sandbox of a trial | Model |
|---|---|---|
| `local` | A process on the machine, with no isolation | The stub model only |
| `docker` | One container with no network | Inspect model names |
| `k8s-gvisor` | One pod with the runtime class `gvisor` and no network, in one namespace for each run | Inspect model names |
| `k8s-kata` | The same pod with the runtime class `kata`: a QEMU microVM with its own kernel | Inspect model names |
| `microvm` | One E2B Firecracker microVM. Each run has a new network namespace with no interface up | Inspect model names |

One `Run` executes a command with supplied files and a time limit.
The local profile trusts command code and kills its original process group during cleanup.
After a time limit or a cancel, it also kills each process that has the variable `LAB_RUN` of the run.
After that kill, output draining lasts at most one second. The profile returns the output collected so far.
A descendant that clears its environment, or closes its output and outlives a fast parent, can stay.
Each local run removes its scratch directory before returning.

On `plane`, a `Run` is `sh -c` in the step program of the kernel pool, with the user of that program. Only a process-group kill follows it (`lab_plane/runbox.py`).
On each other profile than `local` and `plane`, one `Run` is one exec of the sandbox provider.
The command runs as the user 1001. After the command, the run script kills each process of that user.
It then reads the output and removes each file from the writable directories.
If a process or a file of that user stays, the run fails as unclean. One `grep` finds the threads of that user, and the check reads the state of each of them in `/proc/<pid>/task/<tid>/stat`.
On gVisor (`k8s-gvisor`), a kill of all processes is not atomic against a fork. A chain in which each process forks and then exits at once can outlive the sweep.
A survivor keeps the user 1001 and no network, but it can change the files of a later run of the same trial.
A process that only forks again and again stays visible, and the run fails as unclean. Linux (`docker`, `k8s-kata`, `microvm`) does not have this gap.

The profile `k8s-gvisor` needs `kubectl`, Helm and a cluster that has the runtime class `gvisor`.
Each run gets the namespace `lab-RUN_ID`. The end of a run, a cancel and a resume delete that namespace.
The profile `k8s-kata` needs the same and the runtime class `kata` (`deploy/k3s-kata.sh` on a host with `/dev/kvm`).
On a droplet Kata runs in nested virtualization, so the C2 limit of `k8s-kata` is 2 s for the median and 6 s for the 95th percentile.

The profile `microvm` needs the package extra `microvm` (`pip install -e '.[microvm]'`) and `E2B_API_KEY` in the environment of the driver.
No sandbox gets the key. In a run of `microvm` the loopback interface is down, so a command cannot use 127.0.0.1.
The E2B template `lab-microvm` has the image of the other profiles. Build it one time with `python -m lab.microvm`.
Each sandbox has the label `lab.run` with the run ID. A cancel and a resume delete the sandboxes of the run.
E2B deletes a sandbox after one hour, also when the driver was killed. At most 8 trials of a run run at one time.

## The experiment file

```toml
name = "agents"
model = "stub"                 # or an Inspect AI model name
task_modules = ["my_tasks"]    # the task modules next to this file
tasks = ["my_tasks"]           # family names or task identifiers
arrangements = ["single", "cooperative"]
repeats = 1
calls = 8                      # total model calls across the trial agents
tokens = 36000                 # total token allowance across the trial agents
messages = 1                   # drafts sent by each cooperative agent
```

A plan can contain up to 100,000 trials. Multiply the number of tasks after family expansion by the number of arrangements and repeats. The limit also applies when you resume a run. You can still read older results of any size.

Experiment files require `messages` as a nonnegative integer.
Each cooperative agent can send after calls 2 through the call before its last.
Each round waits for the peer draft from that round before revising.
With `calls = 8`, each cooperative agent gets four calls and can send at most two drafts.
The maximum is `max(0, calls // 2 - 2)`. Validation rejects larger counts.
`single` and `independent` ignore `messages`.

The optional key `json_replies = true` asks the provider for a JSON object in each reply, with the response format `json_object`.
For an `openrouter/` model it also sends the OpenRouter provider setting `require_parameters`, so that a provider that ignores the format does not get the call. Other providers do not get that field.
The default is `false`.

The optional key `pin = {provider = "NAME", temperature = T}` asks OpenRouter for one provider with no fallback, and sets a fixed temperature from 0 to 2.
Each request then has `provider.order` with the one name, `allow_fallbacks = false`, `require_parameters = true` and the temperature.
So a variant such as `deepinfra/bf16` cannot go to an endpoint that ignores a setting.
The pin can also set `reply_tokens = K` (1 to 2,048): the reply limit of each call, and the tokens that the driver reserves for each call. Without it, both stay at 2,048.
With `models`, `providers = {LABEL = "NAME"}` in the pin gives the agents of one label their own provider, for example `providers = {b = "openai"}`. So one model can also play at two providers. `no_reasoning = ["MODEL"]` names the models that have no reasoning setting. The lab turns reasoning off for all other models, and OpenRouter finds no endpoint if a model does not know that setting.
Use the pin when a probe of one agent must predict a population: without it, the two runs can meet different providers and defaults.
The key needs an `openrouter/` model or the stub model, and the profile `plane` refuses it. Without the key, no request body changes (a test pins each body).

The optional table `models = {NAME = "MODEL", ...}` gives some agents another model than `model`, for example `models = {b = "openrouter/google/gemma-4-31b-it"}`.
An arrangement names the model of an agent with its label: `Agent(state, calls, tokens, peers, model="b")`. An agent with no label uses `model`.
The lab refuses an arrangement with a label that `models` does not have. `json_replies` and `pin` apply to each model, and their rules hold for each model.
The `Trial` row of the record then has `models` too. The profile `local` takes only the stub model, and the profile `plane` refuses the key.

The optional key `task_modules` names Python modules that add task families, for example `task_modules = ["my_tasks"]`.
The lab imports each module from the folder of the experiment file. The module name is the family name, and `tasks` can name it.
A task module has these names:

| Name | Content |
|---|---|
| `ROWS` | A list of rows: `id` (letters, digits, `_` and `-`), `family` (the module name), `prompt`, `task` and private `expected` data. Only `task` enters a sandbox, as `task.json`. The files of `task['starter']` also enter it. |
| `validate(task, answer)` | The public check. It returns a rank tuple and does not read expected data. |
| `evaluate(task, answer, run)` | The hidden scorer. It returns components with a boolean `passed`. `run(command, files)` runs a command in the sandbox of the trial, after the sweep of the earlier run, and returns its output. A `ValueError` of `evaluate` marks a malformed answer, and the trial gets quality 0. Any other exception, or a `passed` that is not a boolean, gives the class `platform`. |
| `TOOL` | Optional. The text of `tool.py` for the tasks of the module. Without it the tasks have no `tool.py`. |

The agent runs `python3 tool.py` with its arguments in `arguments.json`.
The lab refuses a row if its task id is already in the module or in another task module. It also refuses a `task` of more than 32,768 bytes as JSON.
On the profile `plane` the step pod gets the prompt and the files of a task as one body. So `plane` refuses a task of more than 65,536 bytes as JSON.

An entry of `arrangements` is a built-in name (`single`, `independent`, `cooperative`) or `MODULE:FUNCTION`, for example `my_arrangements:trio`.
The lab imports the module from the folder of the experiment file. The function gets the keywords `calls`, `tokens` and `messages` and returns a `lab.contract.Arrangement`.
On the profile `plane` the step pod imports the module from `/app/modules` of the pool image. The image has only `studies/g7/naming.py`, so `plane` refuses each other module (`docs/kernel-driver.md` D13).

The optional key `image` sets the sandbox image of the profiles `docker`, `k8s-gvisor` and `k8s-kata`, for example `image = "ghcr.io/OWNER/sandbox@sha256:..."`.
The default is `python:3.12-slim-bookworm`. The other profiles refuse the key. The sandbox keeps no network.
The image must have `sh`, `base64`, `sync`, `tar`, `timeout` and `setpriv`, and `python3` for `tool.py`.
The sweep also needs `grep`, `sed`, `tr`, `cut` and `find`. Without one of them, each run fails as unclean.
The optional key `run_seconds` sets the time limit of one `Run`, from 1 to 600 seconds. The default is 10 seconds. The profile `plane` refuses the key.

The agents of a built-in arrangement share `calls` and `tokens` in equal parts. A custom arrangement can split them in other parts. The validation refuses it if the parts add up to more than `calls` or `tokens`.
A model call needs room for a full reply: 2,048 tokens, and one token for each four bytes of the prompt.
The driver refuses a call with less room, and the trial ends with the class `budget`.

A trial is one task, one arrangement, and one repeat. Its identifier is `TASK.ARRANGEMENT.REPEAT`.

## The run folder

The default run folder is `results/NAME-TIME`.

| Path | Content |
|---|---|
| `run.json` | The experiment, profile, process identifier, run identifier, trial list, stop state, and a failed cleanup or a run error |
| `trials/TRIAL.jsonl` | The metadata, events, actions, and verdict of one trial |
| `trials/TRIAL.N.jsonl` | The archived record of incomplete attempt N |
| `inspect/` | The Inspect AI log |

Each row of an agent has `agent`, `seq` (a count for each agent) and `time` (Unix seconds). The `Trial` and `End` rows have `time` and no `seq`.
The first row has the type `Trial`.
It records `id`, `task`, `arrangement`, `repeat`, `attempt`, `run_id`, `profile`, and `model`.
Its field `limits` has the configured `calls`, `tokens`, and `messages` budgets.
The `Trial` row also has `code`, a digest of the packages `lab` and `lab_plane` with their deploy files. It also covers each task module and the module of each arrangement. For a module that is a package, the digest covers each `.py`, `.json` and `.yaml` file in its folder. Two trials of one run folder have the same digest.
The digest adds a module one time for each of its arrangements, so it also depends on the arrangements of the file. Compare digests only inside one run folder.
A `Limit` row has the numbers that caused it: `used` and `limit`, and `needed` for a tokens refusal before a call. A `stalled` Limit has no number.
On `plane`, a `size` Limit can have no `used` and no `limit`. Its `ModelReply` row has empty text, because the plane driver does not release a reply over the event limit.
`ModelReply` rows record billed tokens and provider cost. A paid reply that failed has empty text and `error`. The final `End` row totals that usage.
A `RunResult` row has the output, `exit` and `timed_out`. `timed_out` is true only if the time limit stopped the command. When the hidden scorer of a task module runs a command, the record has its runs as agent `scorer`.
`End` also records the selected answer, agent, class, and quality. Its `agent` is null when selection finds no answer.
`selection` has the public rank and text hash of each answer, or the reason of its refusal. `detail` starts with the error of a platform failure. Then it lists each Limit, Fault and refused answer that is not empty, and the detail of the scorer. It has at most 2,000 bytes.
Raised step functions produce a `Fault` row with a traceback of at most 2,000 bytes.

| Class | Meaning |
|---|---|
| `scored` | The hidden scorer judged the selected answer. Quality is 0 or 1. |
| `format` | No agent gave an answer that passes the public checks. |
| `budget` | An agent asked for more calls or tokens than it had left. |
| `platform` | The sandbox, model provider, driver, or hidden scorer failed. |

Trials with two agents can return two answers.
`lab.tasks.select` selects one with public checks before the hidden scorer runs.
The expected answers stay in the driver, and no file of a run stays for the next run.
Reports count every class other than `scored` as quality 0.

Reports add billed tokens and cost from every archived attempt to the trial totals.
A killed attempt still costs money. Resume preserves its `ModelReply` rows in `TRIAL.N.jsonl`.
Earlier attempts do not add trials or change quality.
Reports also add the paid replies of an attempt that has no `End` row.
On `plane`, a resume attaches to the kernel run of the trial and records each of its rows again. Reports and `--calls` count each call of that run once. A `ModelReply` row with the `agent` and `seq` of an earlier attempt is the same call. This rule needs one kernel run for each trial, so do not remove `run.json` or the `plane` folder of a run that you resume. `lab run` refuses a folder that has trial records but no `run.json`.
Reports show `cost=unknown` when a reply with tokens has no price. The stub model and the mock models have no price.
The lab reads the price of a reply from the field `usage.cost` of the raw provider response. OpenRouter sends this field. Most other providers do not, so their cost is unknown.
A reply without token usage counts one token for each four bytes of its prompt and reply, so the budget still applies. Its cost is unknown unless the raw response has `usage.cost`.

## Read results

`lab report DIR --json` prints one JSON object for each trial, in the order of `run.json`.
`lab report DIR --calls` prints one JSON object for each model call of each attempt, in record order. On `plane` a call comes once, with the first attempt that recorded it.
In Python, `lab.results.load(DIR)` and `lab.results.calls(DIR)` return the same objects as lists. The readers do not import Inspect.
Each object has `"schema": 1`. A later lab can add fields to schema 1. A changed or removed field gets a new schema number.

| Trial field | Content |
|---|---|
| `id`, `task`, `arrangement`, `repeat` | The trial, as in `run.json` |
| `state` | `done` (the record has an `End` row), `in_flight` (a record without `End`) or `waiting` (no record) |
| `attempts` | The count of record files: each earlier attempt and the current one |
| `class`, `quality`, `answer`, `agent`, `detail` | The fields of the `End` row, or null without `End`. A class other than `scored` has the quality 0. |
| `tokens`, `cost` | The billed tokens and the provider cost of each attempt. `cost` is null if a reply with tokens has no price. |

| Call field | Content |
|---|---|
| `trial`, `attempt`, `arrangement`, `agent` | The trial identifier, the attempt from its `Trial` row, the arrangement and the agent |
| `start`, `end` | The Unix time of the `CallModel` row and of the `ModelReply` row |
| `think` | The gap in seconds since the previous row of that agent, its `CallModel` row. On the lab driver it is the time that the model took. On `plane` it is the poll gap of the driver, not the model time: each row has the time when the driver read a kernel decision. |
| `tokens`, `cost` | The billed tokens and the provider cost of the reply. `cost` is null without a price. |

## Layout

| Path | Content |
|---|---|
| `lab/__main__.py` | Commands, run metadata, resume, and text reports |
| `lab/results.py` | The readers of a run folder and the JSON records of `lab report --json` and `--calls` |
| `lab/glue.py` | Experiment validation and Inspect adapters |
| `lab/deploy/docker/compose.yaml` | The Docker sandbox configuration. The package ships it. |
| `lab/deploy/k8s/` | The Helm chart of the `k8s-gvisor` and `k8s-kata` sandboxes. The package ships it. |
| `deploy/k3s-gvisor.sh`, `deploy/k3s-kata.sh` | One K3s node with the runtime classes `gvisor` and `kata` |
| `lab/microvm.py` | The E2B sandbox of the profile `microvm` |
| `pyproject.toml` | Package metadata and the `lab` script |
| `tools/gate.py`, `tools/meter.py`, `tools/meter.go`, `.lean-cut.json` | The lean-cut gate, its meter and its baseline ("Limits") |
| `lab/contract.py` | Events, actions, limits, and the call and token budget of an agent. The driver and the step pod of `lab_plane` share it. |
| `lab/arrangements.py` | One step function and the three budget allocations |
| `lab/tasks/` | The registry of the task modules, the public selection and the scoring |
| `lab/drive.py` | The driver and event records |
| `lab/local.py` | The local sandbox and stub model |
| `measure/` | The droplet setup, the lock of the packages and the plane spike |
| `docs/walkthrough.md` | A reading order, one record, and one change exercise |
| `docs/earlier-studies.md` | The results of the studies G4, G5 and G6 |
| `docs/kernel-driver.md` | The design of the profile `plane` |
| `experiments/smoke.toml`, `experiments/naming.py` | The demo: the naming game of study G7 with 4 players and the stub model. `naming.py` loads the task module of the study. Run `python -m lab run experiments/smoke.toml --profile local`. |
| `examples/external/` | An experiment file and a task module of another project ("Use from another project") |
| `examples/two_writers/` | A team of different models: two write the same function, the solver Z3 compares the functions, and a stronger model decides if they differ |
| `experiments/g5_contrasts.py` | The analysis of study G5. The bootstrap over tasks of study G7 (`studies/g7/analysis.py`) comes from it. |
| `studies/g7/` | Study G7, a committed minority tips a naming convention: the hub and its players, the policy probe, the simulation, the dry plan, the pair screen and the analysis, the post-hoc checks, the protocol and the experiment files of the pilot and the main study. `studies/g7/README.md` has the design and the steps, and `docs/study-report-g7.md` has the result. |
| `studies/g8/` | Study G8, the design of a fair test of cooperation, with its simulation and the reason that it did not run |
| `studies/g9/` | Study G9, two tribes of two models: the design and the predictions, fixed before the run, and the result (`result.md`) |
| `studies/g10/` | Study G10, why one word wins: the word map of 12 models, a simulator that starts from it, 200 games with their predictions, and the result (`result.md`) |
| `studies/g12/` | Study G12, who should test the code: four models write tests for programs that pass the visible tests and are still wrong |
| `studies/g13/` | Study G13, who reads the rules right: four models turn written rules into functions, and the solver Z3 finds a case where two functions differ |
| `studies/g14/` | Study G14, when is a second opinion worth it: two cheap models write the same program, and an expensive model works only if the two differ |
| `site/` | The documentation site. `tests/test_site.py` writes the numbers of its pictures from the study data |
| `lab_plane/`, `tests_plane/`, `deploy/plane/` | The driver of the profile `plane`, its tests and its image |
| `tests/` | Contract, driver, selection, command, study G7 and isolation tests |

## Limits

The lab allows at most 3,000 lines of code. The tests have no line limit.
`bash tests/run.sh` runs the lean-cut gate (`tools/gate.py`) before the tests.
The gate compares three totals with `.lean-cut.json`: the code lines, branches and suppressions of `tools/meter.py`, and the ruff violations and mypy errors of each group and rule.
The `dev` extra and `measure/requirements.lock` pin ruff and mypy. The rules are in `pyproject.toml`. The engine (`lab`, `lab_plane`) gets the strict rules.
A growth fails the run. These also fail it: a code file that the meter does not count, a new group, a change of the rules, the tool pins or the meter, and a tool version that is not the pin.
After a shrink, `.venv/bin/python tools/gate.py --lower REASON` writes the lower totals.
Only `.venv/bin/python tools/gate.py --raise REASON` writes a higher total. The owner approves each raise in the PR.
Each test must name a real fault and have an independent witness.
Count tests with `cat tests/*.py tests/run.sh | wc -l`.
One fault and one witness get one test.
A new finding adds a row or an assertion to the test of its fault.

## Add a domain

A domain is a task module ("The experiment file"). `examples/external/my_tasks.py` is a complete example.
Keep the expected answers outside `task` and the prompt. Only `task.json`, `tool.py` and the starter files enter a sandbox.
Check a new module on the profile `local` with the stub model before a paid run: a tool that prints the right answer gives quality 1.

## License

Apache License 2.0 (`LICENSE`).
