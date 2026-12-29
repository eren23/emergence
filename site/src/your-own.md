# Write your own experiment

An experiment is a folder with an experiment file and a task module. The example in [`examples/external`](https://github.com/eren23/emergence/tree/main/examples/external) has a simple task: count the words of a text.

## The experiment file

`agents.toml`:

```toml
name = "agents"
model = "stub"                            # the free stand-in, or a real model
task_modules = ["my_tasks"]               # your Python file my_tasks.py
tasks = ["my_tasks"]                      # all its problems, or the ids of some
arrangements = ["single", "cooperative"]  # one agent, and two agents that talk
repeats = 1
calls = 8                                 # for the whole group
tokens = 36000                            # for the whole group
messages = 1                              # for each agent that can talk
run_seconds = 30                          # the time limit of a command
```

The [README](https://github.com/eren23/emergence#the-experiment-file) describes each key.

## The task module

`my_tasks.py` has the problems and two functions that check an answer:

```python
ROWS = [
    {'id': 'my_tasks-1', 'family': 'my_tasks',
     'prompt': 'Count the words of the text in task.json. The tool counts them. Return only the JSON object {"task_id": ID, "words": N}.',
     'task': {'id': 'my_tasks-1', 'text': 'The lab runs each command in a sandbox with no network.'},
     'expected': {'words': 11}},
    ...
]

def validate(task, answer):
    ...
    if type(answer['words']) is not int:
        raise ValueError('words must be an integer')
    return (1,)

def evaluate(task, answer, run=None):
    ...
    expected = next(row['expected'] for row in ROWS if row['task']['id'] == task['id'])
    return {'words': answer['words'], 'passed': answer['words'] == expected['words']}
```

| Name | Content |
|---|---|
| `ROWS` | The problems. The agents get `prompt` as text and `task` as a file. They never get `expected` |
| `validate` | The public check. An error refuses an answer in a wrong form. Each other answer gets a rank, and the lab keeps the answer with the highest rank. In this example all ranks are equal, and then a hash of the answer decides |
| `evaluate` | The hidden check. `passed` says if the answer is right. With `run`, it can run a command in the sandbox |
| `TOOL` | Optional: a small program that the agents can run. In this example, it counts the words |

## Run it

```sh
lab run examples/external/agents.toml --profile local --out results/words
lab report results/words
```

```text
single: trials=2 scored=2 format=0 budget=0 platform=0 quality=1 tokens=16 cost=unknown
cooperative: trials=2 scored=2 format=0 budget=0 platform=0 quality=1 tokens=16 cost=unknown
```

The file has two problems, so each group plays two trials. The stand-in gives the output of the tool as its answer. So `quality=1` shows that the task module works, and not that a model solved the tasks.

## Use a real model

You need Docker and a key of a model provider, for example [OpenRouter](https://openrouter.ai). **Each run costs money.**

1. Estimate the highest cost: the number of trials × `tokens` × the price of an output token. A trial that stops and starts again costs more.
2. Set a spending limit on the key.
3. Set `model` in the experiment file, for example to `"openrouter/qwen/qwen3.8-27b"`.
4. Start the run:

```sh
export OPENROUTER_API_KEY=...
lab run examples/external/agents.toml --profile docker --out results/words-qwen
```

## Different models in one group

A Python function can make the group. [`examples/two_writers`](https://github.com/eren23/emergence/tree/main/examples/two_writers) mixes three models. Its group turns written rules, such as the late fees of a library, into a Python function:

| Agent | Model | Job |
|---|---|---|
| `writer_a` | Gemma 4 31B | Writes the function |
| `writer_b` | GPT-6 Luna | Writes the function too, and does not see the other one |
| `checker` | None | Runs the solver Z3, which looks for a case where the two functions differ |
| `judge` | Claude Sonnet 5 | Works only if they differ. It gets the rules and this case, and says how many euros it is |

The experiment file names the models and the functions that make the groups:

```toml
model = "openrouter/google/gemma-4-31b-it"
models = {luna = "openrouter/openai/gpt-6-luna", sonnet = "openrouter/anthropic/claude-sonnet-5"}
task_modules = ["two_writers"]
arrangements = ["two_writers:team", "two_writers:same_model"]   # two functions in two_writers.py
```

`team` gives each agent its first state, its calls, its tokens, the agents that it can send to, and its model:

```python
def team(calls, tokens, messages, second='luna'):
    """The empty model label is `model` of the experiment file."""
    return Arrangement('team', step, {
        'writer_a': Agent({'role': 'writer'}, 1, tokens // 3, ('checker',)),
        'writer_b': Agent({'role': 'writer'}, 1, tokens // 3, ('checker',), second),
        'checker': Agent({'role': 'checker', 'codes': {}}, 0, 0, ('judge',)),
        'judge': Agent({'role': 'judge'}, 1, tokens // 3, ('checker',), 'sonnet')})
```

`same_model` is the same group with Gemma as both writers.

`step` gets each [event](architecture.md#agents) of an agent and returns its actions. This is the part of a writer:

```python
def writer(state, event):
    match event:
        case Start(rules):
            return state, [CallModel(rules)]
        case ModelReply(text):
            return state, [Send('checker', read.code(text) or ''), Submit('')]
    return state, [Send('checker', ''), Submit('')]  # A limit: the checker gets no function.
```

If the two functions are equal, the group gives this function. If they differ, it gives the one that agrees with the judge. In all other cases it gives no function, and the trial counts as 0.
The group cannot see [a mistake that both functions share](experiments.md#two-models-write-the-same-function).

<details>
<summary>A saved trial in which the two functions differ</summary>

1. The solver finds this case: a reader of 27 years works at the library and returns one item 33 days late. The library sent a reminder, and another reader waits for the item. The function of Gemma gives **34** euros, and the function of GPT-6 Luna gives **38**.
2. The judge answers **38**.
3. The group gives the function of GPT-6 Luna, which is right in every possible case. The function of Gemma takes off the same 4 euros twice.

</details>

The folder has six saved trials on three chosen texts. All six answers are right, but six trials are too few to measure how often the group is right.
This command prints their messages, with no key:

```sh
python examples/two_writers/two_writers.py examples/two_writers
```

These commands run the example with the real models, for a few cents. The image has Python and the solver:

```sh
docker build -t emergence-g13:1 studies/g13
lab run examples/two_writers/two_writers.toml --profile docker --out results/two_writers
```
