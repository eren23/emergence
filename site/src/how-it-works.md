# How it works

<div class="flow"><div><b>Experiment file</b><small>what to run</small></div><div><b>Trials</b><small>one task, one try</small></div><div><b>Agents</b><small>call the model, act, answer</small></div><div><b>Record</b><small>each step, on disk</small></div><div><b>Report</b><small>score and cost</small></div></div>

1. You write an **experiment file**.
2. The lab makes a list of **trials**. A trial is one task, played one time by one group.
3. In each trial, the **agents** call the model, run commands and send messages, until they answer or reach a limit.
4. The lab writes each step to a **record**.
5. A hidden **scorer** gives the answer a 0 or a 1. The **report** adds up the scores and the cost.

## The words we use

| Word | Meaning |
|---|---|
| Task | A problem with an answer that a program can check |
| Arrangement | How the agents work: alone, side by side, or together |
| Trial | One task, one arrangement, one try |
| Profile | Where it runs: on your machine, in Docker, on Kubernetes |
| Record | One line for each event of a trial |

## An agent is a small rule

An agent is not a running program. It is one function: it gets its memory and an event, and it returns its new memory and what to do next.

```text
step(memory, event) -> (new memory, actions)
```

It can do four things: call the model, run a command, send a message, or give its answer.

## Where it runs

| Profile | What it is | Use it for |
|---|---|---|
| `local` | A process on your machine, with no protection and no real model | Tests |
| `docker` | One container for each trial, with no network | Most work |
| `k8s-gvisor`, `k8s-kata` | One pod for each trial, with stronger isolation | Many trials, or agents whose commands you do not trust |
| `microvm` | One small virtual machine for each trial, at E2B | The same, without your own cluster |
| `plane` | The kernel [runtime-orchestrator](https://github.com/eren23/runtime-orchestrator) | Experimental. Needs its own Linux host |

The key of the model never goes into a sandbox.

## When something goes wrong

- **You stop the run, or it crashes.** Start the same command again, with the same `--out`. Finished trials stay, and open trials start again.
- **An agent needs more than its limit.** It gets no more model calls. If the trial cannot finish, it counts as 0, under `budget`.
- **The key has no money left.** The run stops. Add credit and continue.

All the details are in the [README](https://github.com/eren23/emergence#readme).
