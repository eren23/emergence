# Walkthrough of the lab

This file takes you through the lab in about 45 minutes. At the end you change one line and see the effect in a record.
The commands run on the profile `local` with the stub model. They need no key and no Docker.
The walkthrough reads the source, so it needs a checkout of this repository. Make the `.venv` of the checkout one time:

```
python3.12 -m venv .venv && .venv/bin/pip install --require-hashes -r measure/requirements.lock
```

With the installed package (README, "Use from another project"), `lab` replaces `.venv/bin/python -m lab`.

## 1. Run one experiment (2 minutes)

```
.venv/bin/python -m lab run experiments/smoke.toml --profile local --out /tmp/first
.venv/bin/python -m lab status /tmp/first
.venv/bin/python -m lab report /tmp/first
```

The demo is the naming game of study G7. The lab imports the task module `naming` from the folder of the experiment file.
There, `experiments/naming.py` loads `studies/g7/naming.py`.
`status` prints one line:

```
/tmp/first waiting=0 in_flight=0 done=1 scored=1 format=0 budget=0 platform=0
```

The file `experiments/smoke.toml` names one task (the word pair `naming-1-a`) and one arrangement, so the run has one trial.
The arrangement `naming:n4h3c1` has 4 players with a memory of 3 games. 1 of them is committed and always plays the word B.
40 calls give 10 rounds. In each round, a hub pairs the players at random and tells each player the word of its partner.
`report` prints one line for each arrangement:

```
naming:n4h3c1: trials=1 scored=1 format=0 budget=0 platform=0 quality=1 tokens=30 cost=unknown
```

The stub model plays the word that most of the remembered partners played (`majority` in `lab/local.py`).
Quality 1 means that the population changed from the word A to the word B. The cost is `unknown` because the stub model has no price.
This command prints the plays of each round, with the committed player first:

```
.venv/bin/python -c "import json; from lab import results; print(json.loads(results.load('/tmp/first')[0]['answer'])['rounds'])"
```

```
['BAAA', 'BAAA', 'BAAA', 'BBAA', 'BBAA', 'BBAA', 'BABB', 'BABB', 'BBBA', 'BBBA']
```

## 2. Read the code in this order (30 minutes)

| Order | File | Read it for |
|---|---|---|
| 1 | `README.md` | Commands, run folders, and classes |
| 2 | `lab/contract.py` | Five events, four actions, four limits, and the budget checks |
| 3 | `lab/arrangements.py` | One step function, three budget allocations, and message rounds |
| 4 | `lab/drive.py` | The loop that calls the step function and writes records |
| 5 | `lab/local.py` | The local sandbox and stub model |
| 6 | `lab/tasks/__init__.py` | The task modules, public selection and hidden scoring |
| 7 | `lab/glue.py` | Inspect adapters, trial metadata, and provider errors |
| 8 | `lab/__main__.py`, `lab/results.py` | Commands, resume, reports, and the readers of a run folder |
| 9 | `studies/g7/naming.py` | The task module and the arrangements of the demo |
| 10 | `tests/test_*.py` | Each docstring states the fault, the witness and the verdict. |

Three facts make the code easy to follow.

- **One step function.** `step(state, event)` in `lab/arrangements.py` returns a new state and a list of actions. It reads no file and calls no model.
  The three arrangements differ only in the first state of each agent. That state tracks calls, message rounds, and the peer name.
- **One driver.** `drive` in `lab/drive.py` gives each event to the step function and does each action.
  It gets model, sandbox, and record callables. The profile selects the model and sandbox adapters.
- **One record.** Each event and each action is one row of `trials/TRIAL.jsonl`. The commands `status` and `report` read these records and `run.json`.

## 3. Read one record (5 minutes)

```
cut -c1-110 '/tmp/first/trials/naming-1-a.naming:n4h3c1.1.jsonl'
```

The record has 190 rows. Each agent has its own sequence numbers. The agents are the hub and the players `p01` to `p03`.
The hub plays the committed player `p00` itself and makes no model call. These are the rows of one round of `p01`:

| seq | Row type | Meaning |
|---:|---|---|
| — | `Trial` | The identifier, task, arrangement, repeat, attempt, run, profile, model, code digest, and configured budgets. |
| 1 | `Start` | The agent gets the task: the two words and the seed of the pairs. |
| 2 | `Message` | The hub shows the two words in the order of this round. |
| 3 | `CallModel` | The prompt has the two words and the last 3 games of the player. |
| 4 | `ModelReply` | The model names one word. |
| 5 | `Send` | The player sends its word to the hub. |
| 6 | `Message` | The hub gives the word of the partner and the order of the next round. |
| 42 | `Submit` | After the last round, the player gives an empty answer. |
| — | `End` | The selected answer and agent, class, quality, billed tokens, cost, the public rank or refusal of each answer (`selection`), and each cause (`detail`). |

The hub submits the record of the population: the plays of each round. The lab selects this record, because each player gives an empty answer.
The `detail` of the `End` row has the result of the scorer: `passed`, the first round of the change (`round`) and the B share of each round (`shares`).
The `Trial` row has no agent sequence number. The `End` row names the selected agent, or null without an answer.
A raised step adds a `Fault` row with its traceback, cut to 2,000 bytes.

A trial that fails has the cause in its record:

| Class in the `End` row | Where to look |
|---|---|
| `format` | The `Fault` row of each agent. It comes before the empty `Submit` row and names the reply that the step function refused. A `Limit` row with kind `size` or `stalled` is a second cause. An answer that the public check refused has its reason in `selection` and in `detail`. |
| `budget` | The `Limit` row. Its `kind` is `calls` or `tokens`. It has the numbers `used` and `limit`. A tokens refusal before a call also has `needed`. A tokens Limit after a reply has the real use in `used`. |
| `platform` | The `detail` field of the `End` row. It has the error of the sandbox, the model provider or the driver. A paid reply that failed has a `ModelReply` row with empty text, its use and `error`. |

The `detail` field of the `End` row starts with the error of a platform failure. Then it repeats each Limit, Fault and refused answer that is not empty, and the detail of the scorer. It has at most 2,000 bytes.
A `Limit` row of kind `size` has `used` and `limit`. A `stalled` Limit has no number.
A scorer that runs a command in the sandbox adds rows of the agent `scorer`: `Run` with the command and the file names, and `RunResult` with `output`, `exit` and `timed_out`.
An `End` row that the driver writes after a failure of setup or of Inspect has `answer`, `agent` and `selection` empty.

A record without `End` marks an incomplete trial. The next `lab run` with the same `--out` runs that trial again.

## 4. The exercise: remove the committed player (10 minutes)

The committed player pushes the population to the word B. Remove it and inspect the plays.

1. Copy `experiments/smoke.toml` to `experiments/no-minority.toml`. The lab finds the task module `naming` in that folder.
2. Open the copy and change `naming:n4h3c1` to `naming:n4h3c0`.
3. Run the experiment in a new folder:
   ```
   .venv/bin/python -m lab run experiments/no-minority.toml --profile local --out /tmp/second
   .venv/bin/python -m lab report /tmp/second
   ```
   The line has `quality=0`, because the population did not change to B. The trial remains `scored`.
   With the command of section 1 and `/tmp/second`, each round is `AAAA`. The stub model makes 40 calls, so `tokens=40`.
4. Delete the copy: `rm experiments/no-minority.toml`. The exercise then leaves no new file in the repository.
5. Run `bash tests/run.sh`. The tests of `tests/test_g7.py` check the hub, the players and the analysis of the study.

A real model can change the plays. `studies/g7/README.md` has the design of the study, and `docs/study-report-g7.md` has the result.

## 5. What this state does not have

- These tests exercise mock providers and trusted local commands. They do not verify real provider behavior.
- The sandbox tests require `LAB_DOCKER=1`, `LAB_K8S=1`, `LAB_KATA=1` or `LAB_MICROVM=1`. The profile `plane` needs a running kernel (`lab_plane/`).
- The lab allows at most 3,000 lines of code. The tests have no line limit, but each test names a real fault.
  Count tests with `cat tests/*.py tests/run.sh | wc -l`.

## 6. Questions for your verdict

1. Can you say what each file of the reading order does after one read?
2. Did the exercise work with no help?
3. Which part was hard to follow? That part is the next one to make simpler.
