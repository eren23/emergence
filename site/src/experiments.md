# Experiments

The short version: **a group of agents can change its own habits, but we did not see a group solve tasks better than one agent with the same budget. For exact rules, two different models are a useful check for each other.**

| Question | Answer | How sure |
|---|---|---|
| [1. Can a few stubborn agents change a whole group?](#1-a-few-stubborn-agents) | Yes. For one model, about 16 to 18% of the group flips half of the groups | Good for that model and six word pairs. A second model needed 21%, in groups of 20 |
| [2. What happens when two groups with different habits meet?](#2-two-tribes) | If they meet often, one habit takes over. If they almost never meet, both stay | Good for 20 players, 45 rounds and five word pairs |
| [3. Why does one word win?](#3-why-one-word-wins) | Because of the word, the most stubborn model, or the provider of the model | Predicted first, then tested in 200 games. Two results are not sure |
| [4. Do two agents that talk beat one agent?](#4-one-agent-or-two) | We did not see it | Tested in small tasks only |
| [5. Can two models check each other?](#5-checking-each-other) | Yes, as an alarm. If two different models write the same function, it is rarely wrong. If they differ, somebody must look | Good for rules that a solver can compare. The best number comes from four texts |

## The game

Experiments 1 to 3 use the same small game:

- In each round, the players meet in pairs, and each one says a word. If both say the same word, both score.
- A player is an AI model. It remembers only its last three meetings.
- The words are made up. Nobody tells the players which word is right, or that there are groups.

<details>
<summary>What one player reads before it answers</summary>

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

It is a small game and not real work. It shows how a habit spreads between agents, and it says nothing about people.

## 1. A few stubborn agents

Sometimes a few agents never change their mind: because of a bug, an attack, or one model with a strong habit. How many does it take to change everybody?

Here, 20 players all agree on the word "rop". Then a few stubborn players always say "kib".
With 2 stubborn players, "kib" spreads for some time and then it fades. With 5, it takes over. These are real games.

<div class="viz" data-viz="stubborn"></div>

Does a larger group need more stubborn players? We tried groups of 20 to 200 players, 12 groups for each point. Press the two buttons. If you count the stubborn players, the four lines lie far apart. If you look at their share of the group, the lines lie close together.

<div class="viz" data-viz="curve"></div>

**So the share counts, and not the number.**

<details>
<summary>The numbers, and how to check them</summary>

| Group | Stubborn members that flip half of the groups | Share |
|---|---|---|
| 20 | 3.3 | 16% |
| 50 | 8 | 16% |
| 100 | 18 | 18% |
| 200 | 36 | 18% |

The [report](https://github.com/eren23/emergence/blob/main/docs/study-report-g7.md) has the details, and [Try it](try-it.md#check-a-real-study) shows how to check it.

</details>

## 2. Two tribes

When the people of two villages meet every day, they end up with the same words. When they almost never meet, each village keeps its own. Is it the same for AI agents? This matters when different models work together: a habit can spread through the whole group, and nobody decided it.

There are 20 players. 10 use the AI model **gemma**, and 10 use the AI model **qwen**. One group starts with "kib" and the other one with "rop". We change one thing: **how often the two groups meet**.

These are real games. Press **Play**, then try the other buttons.

<div class="viz" data-viz="tribes">

```text
The groups meet often:             The groups almost never meet:
one word takes over                both words stay alive

round   gemma       qwen           round   gemma       qwen
  1   kkkkkkkkkk rrrrrrrrrr          1   kkkkkkkkkk rrrrrrrrrr
  5   krkkkrkkrk kkrrrrkkrr          5   kkkkkkkkkk rrrrrrrrrr
 10   krkkkkkkrk kkkkkkkkkr         10   kkkkkkkkkk rrrrrrrrrr
 14   kkkkkkkkkk kkkkkkkkkk         14   kkkkkkkkkk rrrrrrrrrr
 45   kkkkkkkkkk kkkkkkkkkk         45   kkkkkkkkkk rrrrrrrrrr

k = kib, r = rop
```

</div>

- **1 in 2:** the groups mix freely. After 14 rounds, everybody says "kib".
- **1 in 5:** "kib" still takes over, but it takes 40 rounds.
- **1 in 14:** the groups almost never meet. Each group keeps its own word.

We played 100 games like these, with five pairs of words:

<div class="viz" data-viz="results"></div>

**The more the groups meet, the more easily they agree on something that nobody chose.**

Now let **qwen** start with "kib" in the first picture. The word "kib" wins again. So here the word won, and not the model. The next experiment finds out why.

<details>
<summary>The numbers, and how to run it</summary>

| Meetings between the groups | Gemma's word won | Qwen's word won | Both words stayed | Not decided |
|---|---|---|---|---|
| 1 in 2 | 9 | 11 | 0 | 0 |
| 1 in 4 | 12 | 6 | 0 | 2 |
| 1 in 5 | 12 | 2 | 2 | 4 |
| 1 in 7 | 7 | 2 | 10 | 1 |
| 1 in 14 | 2 | 0 | 16 | 2 |

A game has 45 rounds. A word wins if both groups use it in at least 80% of their answers in the last three rounds.

Everything is in [`studies/g9`](https://github.com/eren23/emergence/tree/main/studies/g9): the plan (`README.md`), the game (`tribes.py`), the full result (`result.md`) and each answer of each game (`data/`). There, a game is called a world. The "home preference" is how often a player looks for a partner in its own group first: 0% is the first row of the table, and 90% is the last.

This compares the saved games with a simulation that we made before the games. It is free and needs no account:

```sh
python studies/g9/posthoc.py
```

This plays the 100 games again. It needs Docker and an OpenRouter key, and it **costs about 2 USD**:

```sh
lab run studies/g9/g9.toml --profile docker --out results/tribes --parallel 10
python studies/g9/study.py result results/tribes
```

</details>

## 3. Why one word wins

You ask ten agents, and all ten give the same answer. Did the group find it, or did all ten have the same habit before they talked? From the outside, both look the same. But the second one is a bias that you see ten times.

### Models have favorite words

We showed two words to 12 models and asked for one of them, with no game before it. How often does a model pick the ordinary word and not the made-up one?

<div class="viz" data-viz="likes">

| Six of the 12 models | An ordinary word wins against a made-up word |
|---|---|
| gemma-4-31b-it | 100% |
| deepseek-v4.1-flash | 92% |
| qwen3.8-27b | 90% |
| gpt-4o-mini | 88% |
| minimax-m3 | 67% |
| mistral-nemo | 49% |

</div>

So if several models agree, this can be a habit that they share. But the words of our game are all made up, so this habit is not the reason for "kib".

### But "kib" does not win because it is liked

With nothing to remember, gemma likes "rop" more than "kib". The reason is in the middle of the game. A player says one word. Then it meets two partners in a row that say the other word. **Does it change its word?**

<div class="viz" data-viz="pull">

| Model | From "rop" to "kib" | From "kib" to "rop" |
|---|---|---|
| gemma | 100% | 50% |
| qwen | 62% | 72% |

</div>

Gemma always changes from "rop" to "kib". In the other direction, it changes only half of the time. It is like a door that opens more easily from one side: over time, more players are on the "kib" side. Qwen leans a little to "rop", but less than gemma leans to "kib".

We call this the **pull** of a word. We simulated games with 12 pairs of words. The pull showed which word wins (a rank correlation of 0.92, where 1 is perfect). How much the models like a word showed almost nothing (0.17). We do not know why a model has such a pull.

### Is it true in real games?

We wrote down 12 predictions from these measurements. Then we played 200 games. All 12 results are inside the range that we expected.

<div class="viz" data-viz="predictions">The table under "The numbers" has the same content.</div>

**A word can win, whichever model brings it.** "kib" won 5 of 6 games against "rop", also when qwen started with it. "wob" won 6 of 6 against "ruv", and "sul" won 4 of 6 against "jas". We chose these words because the simulation expected a large effect.

**The model counts too.** To test this, we gave each player its own private words. One player chooses between "kib" and "rop", and its partner chooses between "vap" and "wug" for the same two options. The program that runs the game translates. So no word can help one side. Gemma's side still won 18 of 20 games.

**The most stubborn model wins.** Before the games, we measured how often each model changes its word when its partners say the other one:

| Model | After one partner | After two in a row |
|---|---|---|
| qwen | 15% | 68% |
| gemma | 0% | 64% |
| deepseek | 3% | 59% |
| minimax | 1% | 8% |
| gpt-4o-mini | 5% | 2% |
| granite | 1% | 1% |

Minimax won against deepseek, and gpt-4o-mini won against minimax. Gemma and deepseek both won against qwen. After two partners these three are close, but qwen changes more easily after only one. To win does not make a model better. It only means that the others came to it.

**One model can be two different players.** The same model runs at many companies, and each one can run it in its own way. We let two copies of qwen play against each other, from two providers. One copy won 20 of 20 games. It was the same with gemma.

### Four groups

Now there are four groups of ten players, and each group starts with its own word. With **free mixing**, 3 in 4 meetings are between two groups. **Mostly at home** means that only 1 in 5 meetings is. These are three real games.

<div class="viz" data-viz="groups">

| Setup | What happened in 8 games |
|---|---|
| Four models, free mixing | Granite's word won 7 |
| Four models, mostly at home | All four groups agreed in 1. In 6, gemma's group and granite's group both kept their word |
| Four groups of qwen, mostly at home | All four groups agreed in 5 |

</div>

- **Four models that mix freely:** granite almost never changes its word, so the others come to it. Its word took over in 7 of 8 games, after about 25 to 35 rounds.
- **Four models that stay mostly at home:** two habits stay in most games, and not four. The words of qwen and deepseek almost disappear. The words of gemma and granite stay.
- **Four groups of the same model:** all four groups agreed in 5 of 8 games.

### What to do with this

If you build a system with many agents:

- **Do not count agreement as proof.** Ask each agent alone first. If they already agree, the talk may have added nothing.
- **Change the names and run it again.** Call the options X and Y, or give each agent other names. Do this more than one time. If the winner changes with the names, the name decides and not the content.
- **Write down the provider, not only the model.** Keep it the same when you compare two runs.

### What we are not sure of

- With words that have no strong pull, gemma's word won 12 of 18 games and qwen's word won 3. That is what we expected, but it is not enough to be sure.
- Four groups of one model agreed more often than four different models: 5 of 8 games against 1 of 8. That is also not enough to be sure.
- Each pair of words has only six games. "wob" gives much of the evidence that a word can win. Without it, the result is not clear enough.
- We chose the words and the models with our simulation, so that the effects are large. Other words can show less.
- Two providers can also store the numbers of a model with a different precision (quantization). We cannot say which difference counts.

<details>
<summary>The numbers, and how to run it</summary>

| Test | What we counted | Expected | Range | Real |
|---|---|---|---|---|
| Shared words, one with a strong pull | That word wins | 14.6 of 18 | 11 to 18 | 15 |
| Shared words, none with a strong pull | Gemma's word wins | 13.9 of 18 | 10 to 17 | 12 |
| Private words | Gemma's side wins | 16.3 of 20 | 11 to 20 | 18 |
| deepseek against qwen | deepseek wins | 17.7 of 20 | 14 to 20 | 18 |
| minimax against deepseek | minimax wins | 17 of 20 | 13 to 20 | 15 |
| gpt-4o-mini against minimax | gpt-4o-mini wins | 15.2 of 20 | 11 to 19 | 14 |
| gpt-4o-mini and granite | Both agree on one word | 0 of 20 | 0 to 0 | 0 |
| qwen at two providers | The copy from Inferact wins | 18.9 of 20 | 15 to 20 | 20 |
| gemma at two providers | The copy from Inworld wins | 19.4 of 20 | 17 to 20 | 20 |
| Four models, free mixing | Granite's word wins | 7.5 of 8 | 5 to 8 | 7 |
| Four models, mostly at home | All agree on one word | 0.1 of 8 | 0 to 1 | 1 |
| Four groups of qwen, mostly at home | All agree on one word | 7.5 of 8 | 5 to 8 | 5 |

A game with two groups has 20 players and 45 rounds. A game with four groups has 40 players and 150 rounds. A word wins if all groups use it in at least 80% of their answers in the last three rounds.

Everything is in [`studies/g10`](https://github.com/eren23/emergence/tree/main/studies/g10): the plan and the predictions (`README.md`), the experiment files (`game-*.toml`), the game (`worlds.py`), the full result (`result.md`), and the data (`data/`).

These commands read the saved data. They are free and need no account:

```sh
python studies/g10/study.py map    # the favorite words of each model
python studies/g10/study.py why    # liking against pull
```

This plays the 20 games of deepseek against qwen again. It needs Docker and an OpenRouter key, and it **costs about 0.30 USD**. All 200 games cost about 6 USD:

```sh
lab run studies/g10/game-b1.toml --profile docker --out results/g10/game-b1 --parallel 10
python studies/g10/study.py result results/g10
```

</details>

## 4. One agent or two

Two agents that talk did not reliably beat one agent on the same budget. When each agent has only a part of the facts, talking helps them. But in one kind of task, one agent with all the facts was better: 51 of 60 against 20 of 60. The data of this part is not public.

There is a simple reason. An agent here is a rule with a memory, so one agent can play all the roles of a group, one after the other, with the same number of calls. A group can still win on time, because its members work at the same moment.

The [earlier studies](https://github.com/eren23/emergence/blob/main/docs/earlier-studies.md) page has the numbers. [This note](https://github.com/eren23/emergence/blob/main/studies/g8/protocol.md) explains the reason in detail.

## 5. Checking each other

An AI model writes a function for you, and it looks right. How do you find out if it is wrong, when nobody has the right answer?

An easy idea is to ask a second time and to look where the two answers differ. We tried this with long texts of rules, and we also tried tests that models write. Code decided what is right, and never the opinion of a model.

### Two functions for the same rules

Each model got 160 texts with rules, such as the late fees of a library, and wrote three functions for each text. Then we took two functions for the same text, and a solver (Z3) looked at all possible cases at once: do both always give the same price?

One text says: "The late fee goes down by **3** euros if the return is at most 14 days late." Gemma took off **4** euros, in all three of its functions. GPT-6 Luna took off 3 in all three. The solver found a reader who pays 40 euros with one function and 39 with the other.

**The same model repeated its mistake, and another model showed it.** This is the result for all pairs of functions of the 160 texts:

<div class="viz" data-viz="agree">

| Who wrote the pair, for 100 pairs | The same, and right | The same, and wrong | Different |
|---|---|---|---|
| gemma and gemma | 76 | 6 | 19 |
| luna and luna | 59 | 8 | 33 |
| gemma and luna | 59 | 1 | 41 |

</div>

The numbers are rounded. The orange part is the dangerous one: both functions are the same, both are wrong, and nobody sees it. With two different models, it is only about 1 in 100 pairs.
This has a price. In 41 of 100 pairs the two functions differ, and somebody must look. The solver gives a case to look at.

<details>
<summary>The numbers, as shares</summary>

| Who wrote the two functions | They are always the same | If they are the same, they are wrong |
|---|---|---|
| gemma and gemma | 81% | 6.9% (3.3 to 11.1) |
| gpt-6-luna and gpt-6-luna | 67% | 11.8% (7.1 to 17.3) |
| gemma and gpt-6-luna | 59% | 1.3% (0.1 to 3.0) |

The numbers in brackets are 95% intervals. The other models and all details are in [`studies/g13`](https://github.com/eren23/emergence/tree/main/studies/g13/result.md).

</details>

### A failed test can be wrong too

Cheap models also wrote tests for small Python tasks. **One in eight of these tests was wrong.**

In one task, a password gets one point for each of these: an uppercase letter, a lowercase letter, a digit, a special character, and 8 characters or more. A model wrote this test:

```python
# one digit, one special, length>=8 -> 3 points
result = check_password("1!abcdefg")
assert result["score"] == 3
```

The right score is 4, because the lowercase letters count too. All 17 right programs in our data fail this test.

One wrong test is enough to stop a right program, and a test file has 7 or 8 tests. On average, a file stopped 36% to 60% of the right programs. This depends on the model that wrote the tests.

What helps is to ask three other models for the same program. A failed test counts only if most of their programs pass it:

| Which failed tests count | Wrong programs stopped | Right programs stopped |
|---|---|---|
| all of them | 77% | 42% |
| only tests that most of the other programs pass | 40% | 3% |

This removes almost all false alarms, but it also misses more of the wrong programs. If a missed mistake and a false alarm cost you the same, it is the better choice only if less than about half of your programs are wrong.

### What to do with this

- **Do not let an agent change a program only because a test of a model fails.** Look at the test first.
- **If you can compare two functions exactly, let two different models write them.** Then look at the cases where they differ.

### What we are not sure of

- The pairs of two different models that are the same and wrong come from only 4 of the 160 texts, and we made this comparison after the run. The real number can be two or three times as large.
- Two different models also differ more often, and a pair that differs hides no mistake. This explains a part of the gain, but not all of it.
- In a test with Python programs and no solver, a second model was not clearly better than a second try of the same model.
- We did not show that this saves money. "Use a cheap model first, and an expensive one if a cheap program fails a test" was not clearly better than to pick the tasks for the expensive model at random.
- A team of models did not write more right functions than the best model alone with the same number of calls.
- The rule texts come from templates. The Python tasks are hard: in each of them, a cheap model had already failed. So these are not the numbers of normal work.

Other people work on this too: [CodeT](https://arxiv.org/abs/2207.10397) lets programs and tests vote for each other, and [this paper](https://arxiv.org/abs/2511.09008) checks rules with a solver.
Our data is in [`studies/g12`](https://github.com/eren23/emergence/tree/main/studies/g12) (tests), [`studies/g13`](https://github.com/eren23/emergence/tree/main/studies/g13) (rules) and [`studies/g14`](https://github.com/eren23/emergence/tree/main/studies/g14) (programs with no solver).
