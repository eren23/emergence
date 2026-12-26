# Study G8: does cooperation help on the same budget?

Status: a design of 2026-12-26. No model call ran for it. `simulate.py` gives each simulated number in this file.

## Decision

- **No-go.** Do not pay for this study, and do not pay for a pilot of it.
- **The old question has its answer for this lab.** With one model and the same budget, a group cannot beat the best single agent by cooperation. This follows from the way the lab works, with the five limits below. A paid run cannot change it.
- **One question stays open: time.** Agents that work at the same time can finish in fewer rounds. In our simulation, a fair test of this has a power of 80 percent in 4 of 36 cases. An independent simulation found 6 of 36.
- The G7 package comes next. It rests on a positive result.

## Why a group cannot win on the same budget

An agent of the lab is a pure step function with a state. A model call has no memory: the reply depends only on the prompt, the model and its settings.
Take any group. Put its calls in an order in which each message comes before the calls that use it.
One agent can make the same calls with the same prompts in this order. It pays the same calls and tokens, and its answers have the same distribution.
So for each group there is a single agent that is as good, and the best single agent is at least as good as the best group.

A study can still measure that a group beats one given single agent. Then the prompts of that single agent were weaker. It is not a gain of cooperation.

The argument has five limits:

- **Time.** One agent makes the calls one after the other. A group makes some of them at the same time.
- **State.** Each agent has a state of at most 32,768 bytes, so a group has more state in total. The tasks of G4 to G8 need far less.
- **Private information.** If the agents cannot share their facts, one agent with all the facts is another problem. G5 measured this: in `constraint_split`, the single agent passed 51 of 60 trials, and the pair passed 20 of 60.
- **More than one model.** Then compare with one agent that can call the same models.
- **Faults.** A reply above 8,192 bytes or a refused step ends one agent. The other agents of a group can still answer, but a single agent is then at its end. This is a gain of the second worker, not of messages.

The records agree:

- G4 (405 trials in each of two runs) and G5 show no reliable gain of a pair over one agent on the same budget.
- We scored each saved draft of 864 old trials again, with no model call. In most G4 families the first complete draft was about as good as the last one. In those families more calls did not help, so no arrangement could win.
- The old comparison also helped the pair. A pair gave two answers and `select` kept the better one. A single agent gave one answer.
- Published work points the same way: a synthesis with equal budgets (arXiv 2611.17610), a study of 260 configurations (arXiv 2512.08296) and a paper on the simulation of a group by one agent (arXiv 2601.12307). We read excerpts and parts of them, not the full papers.

## The open question

**When a deadline forces parallel work, do messages between the agents help, and how close does the group come to one agent with more time?**

### The task

A rota that a program makes and checks. 40 shifts in 4 teams of 10 each need one of 8 people.
Each shift has 3 bans ("Ana cannot take s03"). 100 pair rules say that two shifts need different people, and 35 of them connect two teams.
The program hides one valid plan first, so each task has a solution.
The quality is the share of the 40 shifts that have a person and break no rule. This graded score needs fewer trials than the pass or fail of G4 and G5.

### The arms

Each arm sees the whole task. Each arm makes 12 calls, with one model and at most 800 reply tokens for each call.
A call for all shifts can use more tokens than a call for one team, so equal calls are not equal tokens. This helps the two `whole` arms.

| Arm | Agents | One call covers | Messages | Rounds one after the other |
|---|---:|---|---|---:|
| `S-parts` | 1 | one team in turn | none | 12 |
| `S-whole` | 1 | all shifts | none | 12 |
| `I-parts` | 4 | the team of the agent | none | 3 |
| `I-whole` | 4 | all shifts | none | 3 |
| `C` | 4 | the team of the agent | its part, to each other agent after each round | 3 |

- **One answer for each arm.** A hub with no model call keeps each complete plan and submits the best one by the public rules. Each arm gets one scored answer. But the hub has more plans to choose from in a single agent (9 or 12) than in `C` (3). This helps the single agents.
- **No hints.** No arm gets a list of its broken rules from the program.
- In a conflict between two teams, the prompt tells the later team to change.

### The tests

The unit is the task. Each arm runs one time on each task. The margin is 0.05, which is 2 of 40 shifts.

- **H1, messages help.** C beats `I-parts` and also `I-whole`. For each one, the mean gain is 0.05 or more, and the one-sided 95 percent lower bound is above 0.
- **H2, only after H1, the loss of quality is small.** C is not worse than `S-parts` and also not worse than `S-whole`. For each one, the lower bound of the difference is above -0.05.
- Each part of a test must pass, so the number of parts does not make a false positive more likely.
- **Reported with no test:** the calls that one agent needs to match C, the quality of each arm after each round, tokens, cost and time.
- **Time.** The driver of the lab runs the agents one after the other (`lab/drive.py`). So the wall time of a record is not the time of a parallel group. The analysis adds the slowest call of each round.

Do not claim more than this: with this task, model and reply limit, messages helped, and the group was N times faster in calls.

## The power

`simulate.py` replaces the model with a noisy planner. Three numbers of the real model are unknown:

- `see`: the chance that a call for one team sees one rule. We tried 0.6 to 0.97.
- `spread`: how the care of a call divides when it covers all 40 shifts. 0 is no loss. 1 gives each shift a quarter of the effort.
- `fail`: the chance that a call gives no usable plan. We used 0.05.

With 12 planners and 3 task shapes there are 36 cases, each with 24 and 40 tasks:

- **C beats the best single agent in 0 of 36 cases.** Its loss is between 0.01 and 0.23.
- **H1 has a power of 80 percent or more in 12 of 36 cases, each with `spread` = 1.** With no loss of care (`spread` = 0), four agents that solve the whole task alone beat the talking group in each case.
- **H1 and H2 together reach 80 percent in 4 of 36 cases, each with `spread` = 1 and `see` of 0.9 or more.** One more case reaches 0.56.
- More tasks do not solve this. Where the power is low, the effect is too small or has the wrong sign.
- The reply limit of 800 tokens has a strong effect on `spread`, and we choose that limit. So a positive result can come from our choice.
- One agent needs 8 to 10 calls to match the 3 rounds of C with `spread` = 1, and 2 or 3 calls with `spread` = 0.

An independent agent wrote its own simulation from this text before it read `simulate.py`. It agrees with the no-go.

- It found one error: the first version drew a pair rule two times in one call. That version gave 2 of 36. This file has the corrected numbers.
- With budgets of equal tokens and not equal calls, it found the joint power in 8 of 36 cases.

### Why no pilot

A pilot could measure `see` and `spread` with a few single agents for about 1 USD. Then `simulate.py` could decide.
The independent check simulated such a rule for six planners that favour the study.
With 24 tasks, the only size that fits the money that is left, the pilot said "go" in at most 36 percent of the runs. With 40 tasks it said "go" in 9 to 81 percent.
So the pilot would most likely cost money and still say no.

### What could reopen it

- A reason to care about time, for example a product with a deadline. Then measure the time and the loss of quality, with no claim that a group is better.
- Two or more different models, against one agent that can call the same models.

## The price

The prices come from the saved G5 rows of `deepseek-v4-pro`: about 0.45 USD for a million prompt tokens and 2.05 USD for a million reply tokens.
With 2,000 prompt tokens and 800 reply tokens, a call costs 0.0025 USD. No host is necessary.

| Run | Calls | Cost |
|---|---:|---:|
| 24 tasks | 1,440 | 3.66 USD |
| 40 tasks | 2,400 | 6.10 USD |

The budget of this study is about 6 USD. So 40 tasks do not fit.

## Limits

- The planner is a model of a model. It misses rules at random. A real model also makes systematic errors, and its errors in one task can depend on each other.
- The bound of the tests is too loose for skewed scores. The check found false positives of H2 up to 0.11 in place of 0.05. A pass of H1 shows a gain above 0, not a gain of 0.05.
- A run needs more than this file: a fixed provider and temperature, and an analysis of the graded score, because the lab scores only pass or fail.
- One task family and one model cannot give a general law.
- A no-talk group could divide the work in a better way, for example with overlap. This design does not cover each such plan.
