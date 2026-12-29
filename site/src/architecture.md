# Architecture

<div class="map">
<svg viewBox="0 0 440 602" role="img" aria-label="Your files go to lab run, which is one Python process with a plan, a driver and a scorer. The driver exchanges prompts and replies with the model provider, exchanges commands and output with a sandbox, and writes the record of each trial to the run folder. lab report reads the run folder. With the experimental profile plane, the driver sends the trials to runtime-orchestrator.">
<defs><marker id="tip" viewBox="0 0 8 8" refX="7" refY="4" markerWidth="7" markerHeight="7" orient="auto-start-reverse"><path d="M0 0L8 4L0 8z"/></marker></defs>
<rect class="box" x="1" y="1" width="438" height="48" rx="6"/>
<text class="name" x="14" y="21">Your files</text>
<text x="14" y="38">experiment file, task module, agent functions</text>
<path class="to" d="M220 49V74"/>
<rect class="box" x="1" y="76" width="438" height="150" rx="6"/>
<text class="name" x="14" y="97">lab run</text>
<text x="62" y="97">one Python process</text>
<rect class="part" x="12" y="108" width="166" height="46" rx="5"/><text class="name" x="22" y="127">Plan</text><text x="22" y="144">makes the list of trials</text>
<rect class="part" x="262" y="108" width="166" height="46" rx="5"/><text class="name" x="272" y="127">Scorer</text><text x="272" y="144">checks the answer</text>
<rect class="part" x="12" y="174" width="416" height="42" rx="5"/><text class="name" x="22" y="200">Driver</text><text x="66" y="200">plays each trial and writes its record</text>
<path class="to" d="M95 154V172"/><path class="to" d="M345 174V156"/>
<path class="to both" d="M98 218V276"/><path class="to both" d="M237 218V276"/><path class="to" d="M376 216V276"/>
<text x="106" y="246">prompts,</text><text x="106" y="261">replies</text>
<text x="245" y="246">commands,</text><text x="245" y="261">output</text>
<text x="384" y="246">records</text>
<rect class="box" x="36" y="278" width="125" height="66" rx="6"/><text class="name" x="46" y="298">Model provider</text><text x="46" y="317">for example</text><text x="46" y="332">OpenRouter</text>
<rect class="box" x="175" y="278" width="125" height="66" rx="6"/><text class="name" x="185" y="298">Sandbox</text><text x="185" y="317">one for each trial,</text><text x="185" y="332">with no network</text>
<rect class="box" x="314" y="278" width="125" height="66" rx="6"/><text class="name" x="324" y="298">Run folder</text><text x="324" y="317">one record for</text><text x="324" y="332">each trial</text>
<path class="to" d="M376 344V370"/>
<rect class="box" x="314" y="372" width="125" height="48" rx="6"/><text class="name" x="324" y="392">lab report</text><text x="324" y="409">score and cost</text>
<path class="to plan" d="M20 216V444"/>
<text x="28" y="434">only with --profile plane</text>
<rect class="box plan" x="1" y="446" width="438" height="155" rx="6"/>
<text class="name" x="14" y="467">runtime-orchestrator</text>
<text x="148" y="467">experimental</text>
<rect class="part" x="12" y="478" width="92" height="50" rx="5"/><text class="name" x="22" y="498">API</text><text x="22" y="516">takes requests</text>
<rect class="part" x="120" y="478" width="92" height="50" rx="5"/><text class="name" x="130" y="498">PostgreSQL</text><text x="130" y="516">stores steps</text>
<rect class="part" x="228" y="478" width="92" height="50" rx="5"/><text class="name" x="238" y="498">Workers</text><text x="238" y="516">do the steps</text>
<rect class="part" x="336" y="478" width="92" height="50" rx="5"/><text class="name" x="346" y="498">Temporal</text><text x="346" y="516">hands out work</text>
<path class="to" d="M104 503H118"/><path class="to" d="M228 503H214"/><path class="to" d="M336 503H322"/>
<path class="to" d="M252 528V540"/><path class="to" d="M296 528V540"/>
<rect class="part" x="120" y="542" width="150" height="50" rx="5"/><text class="name" x="130" y="562">Step pods</text><text x="130" y="580">agents and commands</text>
<rect class="part" x="278" y="542" width="150" height="50" rx="5"/><text class="name" x="288" y="562">Model gateway</text><text x="288" y="580">to the model provider</text>
</svg>
</div>

The lab uses [Inspect AI](https://inspect.aisi.org.uk/) to call the models and to run the sandboxes.

## Trials

A trial is one task, one arrangement and one repeat. An arrangement is a group of agents: their function, and for each agent its model, its budget and the agents that it can send messages to.

1. Each agent gets the task text.
2. The driver does what the agents ask for, one agent after the other: it calls the model, runs a command or delivers a message.
3. The agents are done when each of them has given its answer or has nothing left to do.
4. The scorer runs the public check of the task module. It refuses each answer in a wrong form and ranks the others. The scorer keeps the answer with the highest rank.
5. The scorer checks this answer with hidden data, for example the right answer. The score is 0 or 1. The reports call the mean score `quality`.

The lab plays several trials at the same time (`--parallel`).

## Agents

An agent is a function and not a process. It gets its state and one event, and it returns its new state and its actions:

```text
step(state, event) -> (state, actions)
```

The state is the only memory of an agent.

| Action | Event that follows |
|---|---|
| `CallModel`: send a prompt to the model | `ModelReply` with the reply |
| `Run`: run a command in the sandbox | `RunResult` with the output |
| `Send`: send a text to another agent | `Message` for the other agent |
| `Submit`: give the answer | None. The agent is done |

The driver sends two more events: `Start` with the task text, and `Limit` when an agent gets no more model calls.
The [README](https://github.com/eren23/emergence#the-contract) has the size limits of events, states and answers.

## Components

| Component | Job | Code |
|---|---|---|
| Commands | `run` plays an experiment, `status` counts its trials, `cancel` stops it, `report` prints the results, and `view` opens the log | [`lab/__main__.py`](https://github.com/eren23/emergence/blob/main/lab/__main__.py) |
| Plan | Checks the experiment file and makes the list of trials | [`lab/glue.py`](https://github.com/eren23/emergence/blob/main/lab/glue.py) |
| Driver | Gives each agent its events, does its actions, counts calls and tokens, and writes the record | [`lab/drive.py`](https://github.com/eren23/emergence/blob/main/lab/drive.py), and [`lab_plane`](https://github.com/eren23/emergence/tree/main/lab_plane) for the profile `plane` |
| Contract | The events, the actions and their limits | [`lab/contract.py`](https://github.com/eren23/emergence/blob/main/lab/contract.py) |
| Built-in groups | `single` is one agent, `independent` is two agents that cannot talk, and `cooperative` is two agents that can | [`lab/arrangements.py`](https://github.com/eren23/emergence/blob/main/lab/arrangements.py) |
| Scorer | Loads the task modules, keeps one answer of the group and checks it | [`lab/tasks`](https://github.com/eren23/emergence/tree/main/lab/tasks) |
| Sandboxes | Run the commands of the agents and of the scorer | [`lab/deploy`](https://github.com/eren23/emergence/tree/main/lab/deploy), [`lab/microvm.py`](https://github.com/eren23/emergence/blob/main/lab/microvm.py), [`lab/local.py`](https://github.com/eren23/emergence/blob/main/lab/local.py) |
| Report | Reads the run folder and adds up the score and the cost | [`lab/results.py`](https://github.com/eren23/emergence/blob/main/lab/results.py) |

## Isolation

- Each trial has its own sandbox with no network. The profile `local` has no isolation, so it only takes the stand-in model.
- Each command starts in a new folder with the task files. After the command, the lab stops its processes and deletes its files. With `k8s-gvisor`, a hostile command can still leave a process that changes later commands of the same trial.
- No prompt and no sandbox gets the model key. Only the scorer uses the hidden data of a task. It can send this data to the sandbox after the agents have finished.
- Task modules and agent functions are Python code. They run in the lab process and can read the model key and the hidden data. Run only experiments that you trust.

## Profiles

The profile sets where the sandboxes run.

| Profile | Sandbox of a trial | Use |
|---|---|---|
| `local` | A process on your machine | Tests with the stand-in model |
| `docker` | A container | Most experiments |
| `k8s-gvisor` | A Kubernetes pod with gVisor | Many trials, or commands that you do not trust |
| `k8s-kata` | A Kubernetes pod in a small virtual machine | Commands that you do not trust |
| `microvm` | A small virtual machine at E2B, a cloud service | The same, without your own cluster. At most 8 trials at the same time. E2B gets the files of the tasks and of the scorer |
| `plane` | A step pod of [runtime-orchestrator](#runtime-orchestrator) | Experimental |

`docker` needs Docker with Compose v2. The [README](https://github.com/eren23/emergence#profiles) has the requirements of the Kubernetes profiles and of `microvm`.

## Run folder

| Path | Content |
|---|---|
| `run.json` | The experiment, the profile and the list of trials |
| `trials/TRIAL.jsonl` | The record of a trial: one line for each event and each action, then the score |
| `trials/TRIAL.N.jsonl` | The record of a stopped attempt |
| `inspect/` | The log of Inspect AI |

## Failures

If a run stops or crashes, or if the model key has no credit left, the same command with the same `--out` continues it. Finished trials stay, and open trials start again.
If the model provider is down or limits the rate, the lab repeats the call until it gets a reply.

A failed trial counts as 0, even if the group gave an answer. The report counts these trials by class:

| Class | Cause |
|---|---|
| `format` | No agent gave an answer in the right form |
| `budget` | An agent needed more calls or tokens than its part of the budget |
| `platform` | The model provider refused a call, or an agent function, a sandbox or the scorer failed |

## runtime-orchestrator

[runtime-orchestrator](https://eren23.github.io/runtime-orchestrator/) is a separate program that runs groups of agents and saves each of their steps in a database. With the experimental profile `plane`, it plays the trials:

- Each agent has its own Kubernetes pods, where its function and its commands run. A gateway calls the model.
- If the lab crashes, the same command continues an open trial from its last saved step, unless the time limit of the trial is over.
- The plan, the scorer and the report stay in the lab.

This needs its own Linux host. It accepts only the built-in groups and the game of the [stubborn agents](experiments.md#stubborn-agents), with one model and no fixed provider. The [design of the profile](https://github.com/eren23/emergence/blob/main/docs/kernel-driver.md) has the details.
