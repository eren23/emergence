# Study G10: words, tokens and larger worlds (pre-registration)

This file fixes the study before the paid calls. Part 1 is fixed before the word map. Part 2 is fixed after the word map and before the first game.

## The questions

In study G9, two groups of model players met, and each group had its own word. The word "kib" won 12 of the 13 decided games of its word pair.

1. **How much does each model like some words more than others, and why?** The cause can be the tokens, or how common a word is.
2. **Does the word win or the model?** Players can agree on a word because all of them like it. That is not a result of the group.
3. **What happens with more groups, more words and longer games?**

## Part 1: the word map

`atlas.py` shows single prompts of the game to 12 models. Each call returns the 20 most likely first tokens with their chances.
Two words of one list never have the same first letter, so a token belongs to at most one word.
One call then gives the chance of each word. The calls use the temperature 1. The chances at another temperature follow from the same numbers.

`python studies/g10/atlas.py plan` prints the calls and the price of each model.

| Cells | What they show to each model | Calls |
|---|---|---|
| `two` | 220 words. Each word is in 12 random pairs, in both orders, with no memory | 2,640 |
| `four`, `eight` | Random lists of 4 and 8 words, with no memory | 450 |
| `plain`, `title`, `upper`, `lines`, `choose` | 60 pairs in both orders and in five forms: the text of the game, capital letters, one word on each line, and another sentence | 600 |
| `memory` | All 64 memories of 3 games, on the word pairs 1 to 12 of G7, in both orders | 1,536 |
| `pattern4`, `pattern8` | Each way in which 3 remembered games can repeat their words, on 6 random lists of 4 and of 8 words | 2,340 |
| `six`, `ten`, `six4` | Random memories of 6 and 10 games with 2 words, and of 6 games with 4 words | 1,500 |

The words are 140 made-up words of three lengths, 30 common words, 30 rare words, 10 letters and 10 digits (`words.py`).

### The pilot

The first 200 cells of each model are the pilot. A model must pass all these rules. The map uses the first 12 models of `MODELS` in `atlas.py` that pass, or all of them if fewer pass. It needs at least 8.

| Rule | Limit |
|---|---|
| Provider | The one of `MODELS` in `atlas.py` for each call |
| Reasoning tokens | 0 |
| Price | At most 5% above the list price in 99% of the calls |
| Valid replies | 95% or more |
| Chance on the words of the list | 90% or more on average |
| All chances of the words are known: each word is in the top 20, or the last token of the top 20 has a chance under 1% | 95% or more of the calls with no memory |
| Sampled replies against the stated chances | The z value is between -4 and 4 |

### The first pilot, and two changes before the map

The first pilot tried 14 models at Parasail. The map did not start, because only 6 models passed and it needs 8.

| Model | Result |
|---|---|
| qwen3.8-27b, qwen3.5-9b, qwen3.6-35b-a3b, gemma-4-26b-a4b-it, mistral-nemo, minimax-m3 | Passed |
| gemma-4-31b-it | Failed one rule: some words were not in the top 20. Its first choice often has a chance above 99.99% |
| gemma-3-27b-it, gemma-3-4b-it | Failed: Parasail gave the chances of the last token of the reply, not of the first |
| mistral-small-3.2-24b-instruct, llama-4-maverick, llama-3.2-3b-instruct, deepseek-v4-flash | Failed: too many replies start with a sentence and not with a word |
| glm-5.3-flash | Failed: this endpoint cannot turn reasoning off |

1. **The rule for the top 20 was wrong.** It refused a model for being sure. The purpose of the rule is that each chance is known. A word that is not in the list has a smaller chance than the last token of the list. So the rule now accepts a call if that last chance is under 1%.
2. **New models replace the models that failed.** They use other providers where Parasail has no usable endpoint. The two Gemma 3 models get a reply limit of 1 token, so their last token is also the first.

No result about words or memory was used for these changes.

### The check against G9, and one more measurement

The map has 12 models. Then the simulation of the 100 worlds of G9 used the chances of the map. It failed.

| Chances in the simulation | Worlds in which the word of Gemma wins (real: 42 of 100) | z |
|---|---|---|
| The map: both models at Parasail | 55.3 | -3.8 |
| Qwen from the map, Gemma from the replies of G7 at DeepInfra | 47.1 | -1.5 |
| Both from the replies of G7 at DeepInfra | 45.3 | -1.0 |

Qwen reacts the same way at both providers. Gemma 4 31B does not, although both endpoints state the same precision (fp8).
One prompt has 100 tokens at DeepInfra and 99 at Parasail, so the hidden text around the prompt can be different.
For the pair "rop, kib", a player remembers one success with "rop" and then two partners that said "kib". At DeepInfra it always changed to "kib" (246 of 246 replies). At Parasail the chance is about 3%.

So the provider can be a part of the result. `atlas.py places` measures how large this part is, before any game:

- Three models: Gemma 4 31B at 9 providers, Qwen 3.8 27B at 11 and DeepSeek V4.1 Flash at 12. Each endpoint gets the 640 memory cells of the word pairs of G9.
- The provider of the map is measured again. This shows how much two runs at one endpoint differ.
- Gemma 4 31B at PrimeIntellect gets all cells, as a second full map.

**The rule for the games, fixed before this measurement:** a game uses the same endpoint as the map of its model. DeepInfra gives no chances, so no game uses it.

### What the map must answer

- **Taste.** The taste of a word is its value in a fit of the log ratios of the `two` cells. The fit also has one value for the first place in the list.
- **Shared taste.** The rank correlation of the tastes of each two models. I also compare models of one maker with models of two makers.
- **Cause.** Facts about each word: its kind, its length, its count of tokens, the number of its first token in the vocabulary, and its likeness to a real word. A fit on 80% of the words must predict the other 20%.
- **Memory.** The chance of a word against how often, how late and by whom it was played in the memory.
- **Stability.** The same tastes in another form of the text, in longer lists, and at another temperature.
- **G9 again.** The simulation with these chances must give the outcomes of the 100 worlds of G9 inside its bands. G9 used another provider, so a difference is also a result. The section above has the first answer.

## Part 2: the games

This part was fixed after the word map and before the first game. It has 200 games in 10 files (`game-*.toml`).

### What the provider measurement says

28 of the 32 endpoints gave complete data. `study.py places` prints all of them.

| Comparison | Mean difference of the chance of a word |
|---|---|
| One endpoint, measured two times | 0.01 to 0.02 |
| DeepSeek V4.1 Flash, two providers | 0.04 to 0.05 |
| Qwen 3.8 27B, two providers | 0.03 to 0.06 for most of them, 0.15 for Inferact |
| Gemma 4 31B, two providers | 0.06 to 0.13 |

So the name of a model does not fully fix its behavior. The endpoints differ in the provider and often also in the stated precision, and this measurement cannot separate the two. The clearest case is the chance to change to the word of two partners.
It is 0.68 for Qwen 3.8 at Parasail and 0.19 at Inferact.

The G9 failure above has the same cause. The simulation fits G9 better with Gemma from PrimeIntellect (z = -1.8), CoreWeave (-0.7) or Modal (-0.6) than with Gemma from Parasail (-4.0).
The games use Gemma from PrimeIntellect. This endpoint has a complete second map, as the rule for the games needs.

### Why a word wins: its pull, not its taste

`study.py why` compares two properties of a word, for the 12 word pairs of the map.

- **Taste:** how much a model prefers the word when it remembers nothing.
- **Pull:** how much more often a player changes to this word than to the other one, after partners that played the other word than the player itself.

In simulated games of Qwen 3.8 against Gemma 4, the pull says which word wins (rank correlation 0.92). The taste says almost nothing (0.17).
With one model in both groups, the pull has a correlation of 0.72 to 0.99 and the taste of -0.21 to 0.65, for the 7 models with enough decided games.

The next table has the word pairs of the games. An "even" model treats both words of a pair the same.
Each number is the share of the decided games that the second word wins in the simulation.

| Pair | Both models as measured | Even Qwen | Even Gemma | Both even |
|---|---|---|---|---|
| rop, **kib** | 0.90 | 0.93 | 0.48 | 0.52 |
| jas, **sul** | 0.92 | 0.55 | 0.76 | 0.50 |
| ruv, **wob** | 1.00 | 0.68 | 1.00 | 0.51 |
| wug, vap | 0.47 | 0.48 | 0.49 | 0.49 |
| mep, kel | 0.49 | 0.35 | 0.67 | 0.48 |
| nef, zav | 0.66 | 0.54 | 0.62 | 0.49 |

So "kib" wins because of Gemma, and "wob" because of Qwen. The main cause of "kib" is one memory: a player with its own word, and then two partners in a row with the other word.
Then Gemma always changes to "kib", but to "rop" in only 50% of the cases. If Gemma is even in this memory only, "kib" wins 0.62 of the games.
With no memory, Gemma prefers "rop".

The pull comes from the same chances as the simulation. So this explains the simulation, and the real games must test it.
I chose the pairs of the list `lean` by their simulated wins. The mean taste of the two models is against "kib", "sul" and "wob".
So the test A-lean separates two explanations: the simulation predicts these three words, and the taste predicts the other three.

### The games

All games use the temperature 0.5 and memories of 3 games. A group starts with 3 remembered successes on its own word.
"Home" is the chance that a player looks for a partner in its own group first.
With private words, each player has its own random word for each option. Two players can have the same word, but not more often for the same option than for another one. So no property of a word helps one side.

| File | Groups | Words | Home | Rounds | Games |
|---|---|---|---|---|---|
| `a-shared` | Qwen 3.8, Gemma 4 | 2 shared: 3 pairs in which one word wins in the simulation (`lean`), 3 pairs in which no word wins with both models (`fair`) | 60% | 45 | 18 + 18 |
| `a-own` | Qwen 3.8, Gemma 4 | 2 private | 60% | 45 | 20 |
| `b1` | Qwen 3.8, DeepSeek | 2 private | 0% | 45 | 20 |
| `b2` | DeepSeek, MiniMax | 2 private | 0% | 45 | 20 |
| `b3` | MiniMax, gpt-4o-mini | 2 private | 0% | 45 | 20 |
| `b4` | gpt-4o-mini, Granite | 2 private | 0% | 45 | 20 |
| `c1` | Qwen 3.8, Gemma 4, DeepSeek, Granite | 4 private | 0% and 80% | 150 | 8 + 8 |
| `c2` | 4 groups of Qwen 3.8 | 4 private | 80% | 150 | 8 |
| `d1` | Qwen 3.8 at Parasail and at Inferact | 2 private | 0% | 45 | 20 |
| `d2` | Gemma 4 at CoreWeave and at Inworld | 2 private | 0% | 45 | 20 |

Two groups have 20 players, and four groups have 40. In `a-shared`, each word starts with each model equally often.

The files `d1` and `d2` are an addition. I decided to run them after the provider measurement. Their endpoints have the memory cells of the G9 pairs only, and their games use only these pairs.
All other games use endpoints with a complete map.

### The predictions

`study.py predict` plays each game one time in each of 2,000 simulated studies. It uses only the word map.
With two words, a simulated study also has the noise between two runs of one endpoint. With four words, half of the studies give each player the rest of one measured list, and half use the mean.
A band leaves out 0.42% of the simulated studies at each end (0.10 / 12 counts / 2). The command writes `data/predictions.json`, and `study.py result` reads it.
A group has a word if 80% or more of its plays in the last 3 rounds are this word. A word wins if all groups have it.

| Name | Count | Expected | Band |
|---|---|---|---|
| A-lean | Shared words, one wins with both models in the simulation: that word (kib, sul, wob) wins | 14.6 of 18 | 11 to 18 |
| A-fair | Shared words, none wins with both models in the simulation: the word of Gemma wins | 13.9 of 18 | 10 to 17 |
| A-own | Private words: the word of Gemma wins | 16.3 of 20 | 11 to 20 |
| B1 | DeepSeek wins against Qwen | 17.7 of 20 | 14 to 20 |
| B2 | MiniMax wins against DeepSeek | 17.0 of 20 | 13 to 20 |
| B3 | gpt-4o-mini wins against MiniMax | 15.2 of 20 | 11 to 19 |
| B4 | gpt-4o-mini and Granite agree on one word | 0.0 of 20 | 0 to 0 |
| C-mixed-open | Four models, free mixing: the word of Granite wins | 7.5 of 8 | 5 to 8 |
| C-mixed-home | Four models, 80% home: all groups agree on one word | 0.1 of 8 | 0 to 1 |
| C-same-home | Four groups of Qwen, 80% home: all groups agree on one word | 7.5 of 8 | 5 to 8 |
| D1 | Qwen at Inferact wins against Qwen at Parasail | 18.9 of 20 | 15 to 20 |
| D2 | Gemma at Inworld wins against Gemma at CoreWeave | 19.4 of 20 | 17 to 20 |

In words:

1. **A: both the word and the model count.** For three pairs, one word wins with both models. For the other pairs and for private words, Gemma wins, because it changes its word less often.
2. **B: the model that changes its word less often wins.** Two models that almost never change never agree.
3. **C: one model that never changes decides for four groups that mix.** If the groups stay mostly at home, four different models do not agree in 150 rounds. Four groups of Qwen do.
4. **D: the endpoint of one model can decide who wins.** An endpoint is a provider and its precision.

### The verdicts

- **A prediction held** if its count is inside its band. All 12 bands hold together in 97.5% of the simulated studies. A band alone is weak evidence where it is wide: a fair coin lands in the bands of A-fair, A-own and B3 in 41% of the cases. So a band needs its test next to it.
- **An effect is shown** by an exact test at the level 0.05 over all 11 tests (Holm). A-lean, A-fair, A-own, B1, B2, B3, D1 and D2 have a two-sided sign test of the predicted side against the other side. Three one-sided tests of Fisher compare two counts: B3 against B4, C-mixed-open against C-mixed-home, and C-same-home against C-mixed-home.
- **Power:** each test finds its effect in 89% or more of the simulated studies.
- **Lost games:** in the tests, a lost game counts against the prediction. A count is "undecided" if the lost games alone decide whether it is inside its band.
- **A file gives no verdict** if it breaks a stop rule, did not run, or lost more than 10% of its games and more than one game. Its tests count as p = 1, and the number of tests stays 11.
- **The cause of a failure:** `study.py result` also prints how often the players change their word, in the games and by the map. This shows if the endpoint changed or if the simulation is wrong. It also shows if the endpoints use the temperature 0.5 as the simulation assumes. It gives no verdict.

### The stop rules

`study.py check` reads each logged call of a file.

- Each call uses the model of its player. At most 0.5% of the calls have another provider, reasoning tokens, or a price above the list price by more than 5%.
- 95% or more of the replies of each model are valid.
- Before the first game, each file plays 3 rounds as a check of its endpoints. If one of them breaks a rule, no game starts. These rounds are not a part of the result.
- A game that did not score, or that has an incomplete log, runs one more time.
- If a file breaks a rule, it stops, and the other files go on.
- The study stops when the map and the games together cost 9.50 USD. The estimate for all games is 6.25 USD, and the map cost 2.06 USD. The files run in this order: `a-shared`, `a-own`, `d1`, `d2`, `b1`, `b2`, `b3`, `b4`, `c1`, `c2`.

### What I knew before, and the limits

- I used the simulation to choose the groups, the word pairs, the home preference and the length, so that each test can find its effect. The same is true for the list `lean`. So the games test if the simulation is right. They do not search for new effects.
- With four words, the chances come from a fit to random lists and not from exact cells. The predictions of C are less sure than their bands say.
- The map and the games run at one time. A provider can change an endpoint after that.
- The players only pick words. The result says nothing about agents that do useful work together.
