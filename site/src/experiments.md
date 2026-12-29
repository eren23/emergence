# Experiments

| Experiment | Result | Files |
|---|---|---|
| [Stubborn agents](#stubborn-agents) | If 16 to 18% of the agents never change their word, the group changes to it within 30 rounds in half of the games | [`studies/g7`](https://github.com/eren23/emergence/tree/main/studies/g7) |
| [Two groups with different words](#two-groups-with-different-words) | One word takes over if the groups meet often. Both words stay if they rarely meet | [`studies/g9`](https://github.com/eren23/emergence/tree/main/studies/g9) |
| [Which word wins](#which-word-wins) | The word itself can decide it, or the model, or only the company that hosts the model | [`studies/g10`](https://github.com/eren23/emergence/tree/main/studies/g10) |
| [One agent or two](#one-agent-or-two) | No general gain from a second agent on the same budget | [report](https://github.com/eren23/emergence/blob/main/docs/earlier-studies.md), [`studies/g8`](https://github.com/eren23/emergence/tree/main/studies/g8) |
| [Two models write the same function](#two-models-write-the-same-function) | Equal functions are wrong in 1 to 7% of the pairs from two models, and in 7 to 29% of the pairs from one model | [`studies/g13`](https://github.com/eren23/emergence/tree/main/studies/g13) |
| [Tests written by a model](#tests-written-by-a-model) | On hard tasks, one test in eight is wrong | [`studies/g12`](https://github.com/eren23/emergence/tree/main/studies/g12) |
| [When to ask an expensive model](#when-to-ask-an-expensive-model) | Asking it only when cheap models disagree saves half of the money, but 80% of the programs are right, not 89%. A simpler rule is as good | [`studies/g14`](https://github.com/eren23/emergence/tree/main/studies/g14) |

## The naming game

The first three experiments use this game. In each round, the agents meet in pairs, and each agent picks a word from the same short list. Both score if the words are the same.
An agent remembers its last three meetings, and it does not know that there are groups. To start a group with a word, the lab gives each agent a memory of three meetings in which both said this word. The words are made up.
The game shows how a habit spreads between agents, not how well they work. Related work: [Emergent social conventions and collective bias in LLM populations](https://arxiv.org/abs/2410.08948).

<details>
<summary>The prompt of an agent</summary>

```text
You and a partner each pick one word from this list: rop, kib.
You both score if the words are the same.
Your last 3 picks, oldest first:
You: kib. Partner: kib. Score.
You: kib. Partner: kib. Score.
You: kib. Partner: kib. Score.
Reply with one word from the list.
```

</details>

## Stubborn agents

**Question.** Some agents never change their habit, because of a bug, an attack or a model with a strong preference. How many such agents are enough to change the habit of the whole group?

**Result.** About 16 to 18% of the group. With this share, the group changes to the word of the stubborn agents in half of the games, within 30 rounds. The share is nearly the same in groups of 20, 50, 100 and 200 agents.

| Setup | |
|---|---|
| Agents | 20 to 200. The stubborn agents are plain code, and all others use Qwen 3.8 27B |
| Start | The stubborn agents always say one word. All others start with another word |
| Games | 12 for each number of stubborn agents, with 30 rounds each and six word pairs |
| A group changes | if the other agents say the new word in at least two thirds of their answers in the last three rounds |

One game with 2 stubborn agents and one with 5:

<div class="viz" data-viz="stubborn"></div>

All games:

<div class="viz" data-viz="curve"></div>

<details>
<summary>Numbers</summary>

| Agents | Stubborn agents that change the group in half of the games | Share |
|---|---|---|
| 20 | between 3 and 4 | 16% |
| 50 | 8 | 16% |
| 100 | 18 | 18% |
| 200 | 36 | 18% |

</details>

**Limits.**

- The share depends on the length of the game. With 20 agents, it is 20% within 20 rounds, and 11% within 60 rounds in a simulation.
- The curve comes from one model. Gemma 4 31B needs 21%, in groups of 20.
- With 200 agents, the games cannot tell 16% from 20%.
- The word pairs are ones that stay stable without stubborn agents. 10 of 18 pairs did not pass this test.

**Data.** [`studies/g7`](https://github.com/eren23/emergence/tree/main/studies/g7) and the [report](https://github.com/eren23/emergence/blob/main/docs/study-report-g7.md). `python studies/g7/reproduce.py` checks the saved games.

## Two groups with different words

**Question.** Two groups of agents have different habits and start to work together. Does one habit take over?

**Result.** It depends on how often they meet. When half of all meetings were between the groups, one word took over in 20 of 20 games. At 1 in 14, both words stayed in 16 of 20.

| Setup | |
|---|---|
| Agents | 20: ten on Gemma 4 31B and ten on Qwen 3.8 27B. Each group starts with its own word |
| Varied | Meetings between the groups: 1 in 2, 4, 5, 7 or 14 |
| Games | 100, with 45 rounds each and five word pairs |
| A group has a word | if it is in at least 80% of its answers in the last three rounds |
| End of a game | One word took over: both groups have it. Both words stayed: each group has its own word. Not decided: all other games |

One game, round by round:

<div class="viz" data-viz="tribes">

```text
Half of the meetings are between the     1 in 14 meetings is between the
groups: one word takes over              groups: both words stay

round   gemma       qwen                 round   gemma       qwen
  1   kkkkkkkkkk rrrrrrrrrr                1   kkkkkkkkkk rrrrrrrrrr
  5   krkkkrkkrk kkrrrrkkrr                5   kkkkkkkkkk rrrrrrrrrr
 10   krkkkkkkrk kkkkkkkkkr               10   kkkkkkkkkk rrrrrrrrrr
 14   kkkkkkkkkk kkkkkkkkkk               14   kkkkkkkkkk rrrrrrrrrr
 45   kkkkkkkkkk kkkkkkkkkk               45   kkkkkkkkkk rrrrrrrrrr

k = kib, r = rop
```

</div>

All 100 games:

<div class="viz" data-viz="results"></div>

<details>
<summary>Numbers</summary>

| Meetings between the groups | Gemma's word won | Qwen's word won | Both words stayed | Not decided |
|---|---|---|---|---|
| 1 in 2 | 9 | 11 | 0 | 0 |
| 1 in 4 | 12 | 6 | 0 | 2 |
| 1 in 5 | 12 | 2 | 2 | 4 |
| 1 in 7 | 7 | 2 | 10 | 1 |
| 1 in 14 | 2 | 0 | 16 | 2 |

</details>

**Limits.** One pair of models, and made-up words. With more than 45 rounds, more games can end with one word.

**Data.** [`studies/g9`](https://github.com/eren23/emergence/tree/main/studies/g9). `python studies/g9/posthoc.py` compares the saved games with a simulation that was made before them. To play the games again, you need Docker, an OpenRouter key and about 2 USD:

```sh
lab run studies/g9/g9.toml --profile docker --out results/tribes --parallel 10
python studies/g9/study.py result results/tribes
```

## Which word wins

**Question.** Two groups start with different words, and one word takes over. What decides which one?

**Result.** The word itself can decide it, and so can the model, or only the provider (the company that hosts the model). In each case, agents give up the winning word less often after two partners in a row said the other word.

| Setup | |
|---|---|
| Agents | 20 in two groups, or 40 in four groups. Six models play |
| Games | 200, with 45 rounds each, or 150 rounds with four groups |
| A word wins | if it is in at least 80% of the answers of each group in the last three rounds |
| Predictions | Before the games, a simulation gave a range for 12 results, such as 11 to 18 wins of 18. All 12 are in their range |

**The word.** Gemma and Qwen play with six word pairs. Each word starts with Gemma in half of the games, and with Qwen in the other half. The simulation predicted a winner for three pairs: "kib", "sul" and "wob". They won 15 of 18 games. The other three pairs have no clear winner.

How often each model changes its word after two partners in a row said the other one:

<div class="viz" data-viz="pull">

| Model | From "rop" to "kib" | From "kib" to "rop" |
|---|---|---|
| Gemma | 100% | 50% |
| Qwen | 62% | 72% |

</div>

On average over both models, agents give up "kib", "sul" and "wob" less often than the other word of the pair. With an empty memory, the models pick the other word more often, so this preference does not decide it.

**The model and the provider.** Here, each agent has private names for the two options, and the program translates them. So no word can help one side.

| Winner and its provider | Loser and its provider | Games won | How often the winner and the loser give up their word |
|---|---|---|---|
| Gemma 4 31B (PrimeIntellect) | Qwen 3.8 27B (Parasail) | 18 of 20 | 64%, 68% |
| DeepSeek V4.1 Flash (Parasail) | Qwen 3.8 27B (Parasail) | 18 of 20 | 59%, 68% |
| MiniMax M3 (Parasail) | DeepSeek V4.1 Flash (Parasail) | 15 of 20 | 8%, 59% |
| gpt-4o-mini (OpenAI) | MiniMax M3 (Parasail) | 14 of 20 | 2%, 8% |
| Qwen 3.8 27B (Inferact) | Qwen 3.8 27B (Parasail) | 20 of 20 | 19%, 68% |
| Gemma 4 31B (Inworld) | Gemma 4 31B (CoreWeave) | 20 of 20 | 27%, 94% |

The last column is the same share, as a mean over 12 word pairs and measured before the games. Gemma and Qwen are close there. But after only one partner with the other word, Gemma never changes its word, and Qwen does in 15% of the cases.
gpt-4o-mini (2%) and Granite 4.2 8B (1%) almost never change their word. They agreed in 0 of 20 games.

**Four groups.** Each group has ten agents and starts with its own word. With free mixing, 3 in 4 meetings are between groups. With "mostly at home", it is 1 in 5.

One game of each kind:

<div class="viz" data-viz="groups"></div>

| Setup | Result in 8 games |
|---|---|
| Qwen, Gemma, DeepSeek and Granite, free mixing | The word of Granite won 7 |
| The same four models, mostly at home | All groups agreed in 1. In 6, the groups of Gemma and Granite both kept their word |
| Four groups of Qwen, mostly at home | All groups agreed in 5 |

The difference between 1 and 5 games is too small to be sure.

**Limits.**

- The reason in the result was found after the games.
- Without "wob", which won all six of its games, the effect of the word is too small to be sure.
- The words and the models were selected with the simulation for large effects. Others can show less.
- Two providers of a model can also use different precisions (quantization). The games cannot separate the two.

**In practice.** If agents choose between options, repeat the run with other names for the options, and record the provider together with the model.

**Data.** [`studies/g10`](https://github.com/eren23/emergence/tree/main/studies/g10), with each prediction and its result in `result.md`. `python studies/g10/study.py why` compares the reason with the preference of the models, in the simulation.

## One agent or two

**Question.** Do two agents that talk solve more tasks than one agent with the same budget?

**Result.** No general gain. In 30 comparisons with one agent or with two silent agents, the pair that talks was better in 2, and chance can explain both. In a second run, it was better in none of 30.

If each agent has only a part of the facts, a pair that talks is better than a silent pair. But in one of two kinds of task, one agent with all the facts solved 51 of 60 trials, and the pair 20.

One agent can also play each member of a group, one after the other, with the same calls ([the argument and its limits](https://github.com/eren23/emergence/blob/main/studies/g8/protocol.md#why-a-group-cannot-win-on-the-same-budget)).

| Setup | |
|---|---|
| Groups | One agent, two agents that cannot talk, or two agents that talk |
| Budget | 8 model calls and 36,000 tokens for the whole group |
| Tasks | 15 tasks of five kinds, and two kinds of task in which each agent has a part of the facts |

**Limits.** The tasks and the records are not public, and the report does not name the models, so these numbers cannot be checked. A pair gives two answers, and the lab keeps the one with the higher rank, which favors a pair. Without this advantage, one agent with all the facts is better in both kinds of task.

**Report.** [`docs/earlier-studies.md`](https://github.com/eren23/emergence/blob/main/docs/earlier-studies.md)

## Two models write the same function

**Question.** A model turns written rules into a function, and nobody has the right answer. Can a second function show a mistake?

**Result.** Yes, and more often if a different model writes it. Of the functions of Gemma, 13.3% are wrong. If two functions of Gemma are equal, which a solver can prove, both are wrong in 6.9% of the pairs. If a function of Gemma and one of GPT-6 Luna are equal, it is 1.3%.

In all six mixes of the four models, equal functions of two models are wrong less often than equal functions of either model alone.
The price is more work: Gemma and GPT-6 Luna differ in 41 of 100 pairs, and then somebody must look.

| Setup | |
|---|---|
| Texts | 160 texts with rules, such as the late fees of a library. A program made them from templates, together with their exact meaning |
| Models | Gemma 4 31B, GPT-6 Luna, DeepSeek V4.1 Flash and Hy 4.1 Flash. Each writes three functions for each text |
| Comparison | The solver Z3 proves that two functions give the same price in every possible case, or it finds a case where they differ |
| Right or wrong | A function is right if Z3 proves that it always gives the same price as the exact meaning of the text |

<div class="viz" data-viz="agree">

| Who wrote the two functions, for 100 pairs (rounded) | The same, and right | The same, and wrong | Different |
|---|---|---|---|
| Gemma twice | 76 | 6 | 19 |
| GPT-6 Luna twice | 59 | 8 | 33 |
| Gemma and GPT-6 Luna | 59 | 1 | 41 |

</div>

<details>
<summary>Numbers</summary>

| Who wrote the two functions | Equal | Wrong if equal (95% interval) |
|---|---|---|
| Gemma and GPT-6 Luna | 59% | 1.3% (0.1 to 3.0) |
| Gemma and DeepSeek | 52% | 1.3% (0.4 to 2.6) |
| Gemma and Hy | 38% | 2.2% (0.2 to 5.2) |
| GPT-6 Luna and DeepSeek | 49% | 5.4% (2.7 to 8.9) |
| GPT-6 Luna and Hy | 36% | 6.5% (2.6 to 11.6) |
| DeepSeek and Hy | 31% | 7.4% (3.6 to 12.3) |
| Gemma twice | 81% | 6.9% (3.3 to 11.1) |
| GPT-6 Luna twice | 67% | 11.8% (7.1 to 17.3) |
| DeepSeek twice | 52% | 14.3% (9.2 to 20.2) |
| Hy twice | 39% | 29.3% (21.0 to 38.6) |

</details>

<details>
<summary>Example</summary>

One text says: "The late fee goes down by 3 euros if the return is at most 14 days late." Gemma took off 4 euros in all three functions, and GPT-6 Luna took off 3. The solver found a reader who pays 40 euros with one function and 39 with the other.

</details>

**Limits.**

- The 1.3% comes from mistakes in only 4 of the 160 texts, and this comparison was not planned before the run.
- Only the mixes of Gemma with GPT-6 Luna and with DeepSeek are clearly better than the better model alone.
- A group of models did not write more right functions than the best model alone with the same number of calls.
- The texts have one exact meaning. Real rules are often less clear.

**In practice.** The group in [`examples/two_writers`](your-own.md#different-models-in-one-group) works like this.

**Data.** [`studies/g13`](https://github.com/eren23/emergence/tree/main/studies/g13). Related work: [A Neurosymbolic Approach to Natural Language Formalization and Verification](https://arxiv.org/abs/2511.09008) checks text against written policies with a solver.

## Tests written by a model

**Question.** A program fails a test that a model wrote. Is the program wrong, or the test?

**Result.** On hard tasks, often the test. One test in eight is wrong. A test file has 7 or 8 tests, and one wrong test is enough to reject a right program. One file rejects 36% to 60% of the right programs, depending on the model that wrote it.

The programs of other models can check a failed test: run it on the programs of three other models, and count it only if at least two of them pass it. Then few right programs are rejected, but more wrong programs pass:

| Programs | Which failed tests count | Wrong programs rejected | Right programs rejected |
|---|---|---|---|
| Of the four models that wrote the tests (111 tasks) | All | 69% | 45% |
| | Only tests that most of the three programs pass | 25% | 3% |
| Of four other models (97 tasks) | All | 77% | 42% |
| | Only tests that most of the three programs pass | 40% | 3% |

| Setup | |
|---|---|
| Tasks | 136 Python tasks from [CodeAssay](https://github.com/Code-Assay/CodeAssay). In each, a model had written a wrong program that passes the visible tests |
| Tests | Gemma 4 31B, GPT-OSS 120B, DeepSeek V4 Flash and Qwen 3.6 35B each write four test files for each task. The table with the two rules uses two of them |
| Programs | Stored programs of these four models, and of DeepSeek V4 Pro, GPT-OSS 20B, Llama 4 Maverick and Mistral Small 3.2 |
| Right or wrong | A program is right if it passes the hidden tests of the task. A test is right if the reference program passes it |

<details>
<summary>Example</summary>

A password gets one point for each of these: an uppercase letter, a lowercase letter, a digit, a special character, and a length of 8 or more. One model wrote this test:

```python
# one digit, one special, length>=8 -> 3 points
result = check_password("1!abcdefg")
assert result["score"] == 3
```

The right score is 4, because the lowercase letters count too. All 17 right programs fail this test.

</details>

**Limits.** The tasks are hard ones, so these are not the numbers of normal work.

**Data.** [`studies/g12`](https://github.com/eren23/emergence/tree/main/studies/g12). Related work: [CodeT](https://arxiv.org/abs/2207.10397) lets the programs and the tests of one model vote for each other.

## When to ask an expensive model

**Question.** Several cheap models write the same Python program. If at least two of the programs do the same on many inputs, take one of these. If not, an expensive model writes it. Does this save money without losing right programs?

**Result.** With three cheap models, it saves half of the money, but it loses right programs. A simpler rule with no comparison is as good: take the program of Gemma if all three programs pass the visible tests, and ask the expensive model if not.

| Who writes the program | Right programs, of 85 tasks | Cost of 1,000 tasks |
|---|---|---|
| Gemma for every task | 53.9% | 0.53 USD |
| Gemma, and the expensive model if a visible test fails | 67.1% | 5.63 USD |
| The same, and the expensive model for more tasks, chosen at random | about 75.5% | about 15.40 USD |
| The comparison of three programs | 79.9% | 15.24 USD |
| The simpler rule | 80.5% | 15.63 USD |
| The expensive model for every task | 88.9% | 30.97 USD |

With only two cheap models, the comparison adds 3.4 points to the simpler rule at the same use of the expensive model (95% interval: 2.0 to 4.8, on 54 tasks). This was not planned before the run, and the price of the inputs is not in it.

| Setup | |
|---|---|
| Tasks | Python tasks from [CodeAssay](https://github.com/Code-Assay/CodeAssay), with stored programs of each model. The 85 tasks have plain functions, which are easy to compare |
| Cheap models | Gemma 4 31B, GPT-OSS 120B and DeepSeek V4 Flash. The pairs also use Qwen 3.6 35B |
| Expensive model | GPT-5.6 Sol |
| Inputs | For 54 tasks, the calls in six test files that models wrote. For the other 31, the calls of the visible tests and changed copies of them |

**Limits.**

- The two rules were the best of many on these 85 tasks. On 116 other tasks, the simpler rule was not clearly better than the random choice for the same money: +2.2 points (95% interval: −0.2 to +4.7). The comparison was not tested there.
- An input can be outside the rules of a task, and then two right programs can differ.

**Data.** [`studies/g14`](https://github.com/eren23/emergence/tree/main/studies/g14)
