# Try it

You need Python 3.12 and Git. You do not need a key or Docker. The demo costs nothing, because it uses a small stand-in for a model.

```sh
git clone https://github.com/eren23/emergence.git
cd emergence
python3.12 -m venv .venv
. .venv/bin/activate
pip install -e .
```

Run the demo and read its report:

```sh
lab run experiments/smoke.toml --profile local --out results/demo
lab report results/demo
```

```text
naming:n4h3c1: trials=1 scored=1 format=0 budget=0 platform=0 quality=1 tokens=30 cost=unknown
```

## What just happened

Four players played a naming game for 10 rounds. In each round, each player picks the word A or the word B, and pairs of players compare their words.
Three players started with A. One stubborn player always said B.

This command shows each round. Each letter is one player, and the stubborn one comes first:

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

The word B spread from one player to most of the group. `quality=1` means that the group changed its word. The names `format`, `budget` and `platform` in the report count the trials that failed, by cause.

## Check a real study

This plays a real study again from its saved replies, in a few seconds and with no key:

```sh
python studies/g7/reproduce.py
```

## Use a real model

You need Docker and a key of a model provider, for example [OpenRouter](https://openrouter.ai). **This costs money.** Set a spending limit on the key first.

```sh
export OPENROUTER_API_KEY=...
lab run my-experiment.toml --profile docker --out results/my-run
```

The next pages show what is in such a file.
