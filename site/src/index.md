# emergence

emergence is a lab for experiments with groups of AI agents. One result: in a game, two agents score if they say the same word. If about [one agent in six](experiments.md#stubborn-agents) always says another word, the group changes to it in half of the games.

An experiment file names the model, the tasks, the groups and the budget. The lab gives each task to each group, several times. Each time is a trial. The lab records each prompt and each reply, and reports the score, the tokens and, with OpenRouter, the cost.

```toml
name = "agents"
model = "openrouter/qwen/qwen3.8-27b"
task_modules = ["my_tasks"]                # your Python file my_tasks.py
tasks = ["my_tasks"]                       # all problems of this file
arrangements = ["single", "cooperative"]   # one agent, and two agents that talk
repeats = 10
calls = 8                                  # for the whole group
tokens = 36000                             # for the whole group
messages = 1                               # for each agent that can talk
```

```sh
lab run agents.toml --profile docker --out results/agents
lab report results/agents
```

- **Groups.** A group can mix models. A Python function decides what each agent does and to whom it can send messages. The largest group in an experiment had 200 agents.
- **Platforms.** The same file runs in Docker on a laptop and on Kubernetes.
- **Limits.** Each trial has a limit on calls and tokens. The lab does not limit the cost of a run, so set a spending limit on the model key.
- **Resume.** The same command continues a run that stopped.

[Getting started](try-it.md) runs a demo with no key and no cost. [Write your own experiment](your-own.md) explains the files, [Architecture](architecture.md) shows the parts, and [Experiments](experiments.md) has all results.

emergence is a research tool, and its file formats can change between versions. The code is on [GitHub](https://github.com/eren23/emergence), with the Apache 2.0 license.
