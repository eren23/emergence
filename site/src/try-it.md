# Getting started

You need Python 3.12 and Git.

```sh
git clone https://github.com/eren23/emergence.git
cd emergence
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e .
```

## Run the demo

The demo plays the [naming game](experiments.md#the-naming-game) for 10 rounds: four agents meet in pairs, and two agents score if they say the same word. Three of them start with the word A, and one always says B. A stand-in replaces the model, so the demo needs no key and no Docker.

```sh
lab run experiments/smoke.toml --profile local --out results/demo
lab report results/demo
```

```text
naming:n4h3c1: trials=1 scored=1 format=0 budget=0 platform=0 quality=1 tokens=30 cost=unknown
```

| Part | Meaning |
|---|---|
| `naming:n4h3c1` | The group: 4 agents, a memory of 3 meetings, and 1 agent that always says B |
| `scored` | The trials with a score. `format`, `budget` and `platform` count the trials that [failed](architecture.md#failures) |
| `quality` | The mean score. A failed trial counts as 0. Here, 1 means that the group changed its word: the other three agents say B in at least two thirds of their answers in the last three rounds |
| `cost` | In USD, if the provider sends it with each reply, as OpenRouter does |

This command prints each round. Each letter is the word of one agent. The agent that always says B comes first:

```sh
python -c "import json; from lab import results; print(*json.loads(results.load('results/demo')[0]['answer'])['rounds'], sep='\n')"
```

```text
BAAA
BAAA
BAAA
BBAA
BBAA
BBAA
BABB
BABB
BBBA
BBBA
```

## Check an experiment

This command plays the experiment with [stubborn agents](experiments.md#stubborn-agents) again from its saved replies, and compares the results with the published numbers. It takes a few seconds and needs no key:

```sh
python studies/g7/reproduce.py
```

For a run with a real model, see [Use a real model](your-own.md#use-a-real-model).
