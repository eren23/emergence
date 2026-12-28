# emergence

**A small lab for experiments with groups of AI agents.**

You describe an experiment in a short file: which model, which task, how many agents, and how many calls they can make. A second file has the task.
The lab runs it many times, keeps every prompt and every reply, and gives you the score and the cost.

Use it to ask questions such as:

- Does a group do better than one agent with the same budget?
- Can a few stubborn agents change the habit of a whole group?
- What happens when two different models meet?

## What you get

- **Your own setup.** You decide how many agents there are, which models they use, who can talk to whom, and what the task is. Our largest group had 200 agents.
- **Files that move with you.** The same experiment runs in Docker on your laptop or on Kubernetes.
- **A hard limit on calls and tokens** for each trial. There is no limit for the whole experiment, so set one on your key.
- **A full record.** You can read what each agent saw and said.
- **Resume.** If a run stops, the same command continues it.

## What it is not

- It is not a framework to build an AI product.
- It is not a benchmark of models.
- It is a small research tool. Things can change between versions.

## Where to go next

- [Try it](try-it.md): a few commands, no key, no Docker.
- [Experiments](experiments.md): what we asked, what happened, and how sure we are.

The code is on [GitHub](https://github.com/eren23/emergence), with the Apache 2.0 license.
