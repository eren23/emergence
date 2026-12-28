# Write your own experiment

An experiment has two files in one folder. This example is in the repository, in [`examples/external`](https://github.com/eren23/emergence/tree/main/examples/external).

## 1. The experiment file

`agents.toml` says what to run:

```toml
name = "agents"
model = "stub"                            # the free stand-in, or a real model
task_modules = ["my_tasks"]               # your Python file
tasks = ["my_tasks"]
arrangements = ["single", "cooperative"]  # one agent, and two that talk
repeats = 1
calls = 8                                 # for the whole group
tokens = 36000                            # for the whole group
messages = 1
```

One agent and two agents get the same total number of calls and tokens.
One difference stays: two agents give two answers, and the lab keeps the one that passes the open check best. This favors the group.

## 2. The task file

`my_tasks.py` has the problems and the check of the answers:

| Name | What it is |
|---|---|
| `ROWS` | The list of problems. Each has a prompt, the data that the agent sees, and the answer that it does not see |
| `validate` | Does the answer have the right form? |
| `evaluate` | Is the answer right? |
| `TOOL` | Optional: a small program that the agent can run |

## 3. Run it

```sh
lab run examples/external/agents.toml --profile local --out results/words
lab report results/words
```

```text
single: trials=2 scored=2 format=0 budget=0 platform=0 quality=1 tokens=16 cost=unknown
cooperative: trials=2 scored=2 format=0 budget=0 platform=0 quality=1 tokens=16 cost=unknown
```

When it works, change `model` to a real one, for example `"openrouter/qwen/qwen3.8-27b"`, and `--profile` to `docker`.

## Different models in one group

Give the second model a short name, and let your own arrangement say which agents use it. That is a Python function, and the [README](https://github.com/eren23/emergence#the-experiment-file) describes it:

```toml
model = "openrouter/qwen/qwen3.8-27b"
models = {b = "openrouter/google/gemma-4-31b-it"}
```

The experiment [Two tribes](experiments.md#2-two-tribes) does this. It needs a version of the lab after v0.7.0.

## Before you spend money

1. Run it with `model = "stub"` first.
2. Write down what you expect, and what result would prove you wrong.
3. Compute the price: the number of trials × the calls × the price of a call.
4. Set a spending limit on the key.

Your task file is Python code that runs on your machine. Only run experiments that you trust.
