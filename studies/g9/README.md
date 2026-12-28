# Study G9: two tribes of two models (pre-registration)

**The study is complete. [result.md](result.md) has the result.** The text below is the plan from before the run, with no change.

This file fixes the study before any paid call. I wrote it on 2026-12-26. No model call ran for it.
Nobody changes the predictions, the rules or `study.py` after the first paid call. A change after that call makes a new study.
The owner approves the spend before the run.

## The questions

G7 asked how many stubborn players turn a group. In G9 nobody is stubborn on purpose. Two groups with different habits meet.

1. **Who converts whom?** Ten players of `qwen3.8-27b` use the word A. Ten players of `gemma-4-31b-it` use the word B. Then they play with each other.
2. **How closed must a tribe be to keep its own word?**

## The game

- It is the naming game of G7 with N = 20 players and a memory of H = 3 games. In each round, each player picks one of two words. Two partners score if they pick the same word.
- Each player starts with a memory of three successful games on the word of its tribe.
- The prompt is the prompt of G7. It does not say that there are tribes, that the partner can be another model, or that a tribe has its own word.
- The home preference is the chance that a player looks for a partner of its own tribe first. At 0 the pairs are random.
- Each world has 45 rounds. The result uses the last 3 rounds:

| Result | Rule |
|---|---|
| B wins | Both tribes play the word B in 80% or more of their plays. B is the word of gemma |
| A wins | Both tribes play the word B in 20% or less of their plays. A is the word of qwen |
| Two words | The gemma tribe plays B in 80% or more, and the qwen tribe plays B in 20% or less |
| Open | Any other world |

## The run

| Item | Value |
|---|---|
| Worlds | 100: 20 for each home preference of 0, 60, 70, 80 and 90 percent (`g9.toml`) |
| Words | The 5 word pairs that passed the G7 screen on both models (3, 4, 5, 7 and 8). Each pair runs in both orders, so a favorite word of a model helps both tribes equally |
| Models | `openrouter/qwen/qwen3.8-27b` and `openrouter/google/gemma-4-31b-it`, both with the pin of G7: `deepinfra/fp8`, temperature 0.5, reply limit 16 tokens, no reasoning |
| Calls | 90,000: 45,000 for each model. Also 3,200 calls for two fresh probes (`g9-probe-qwen.toml`, `g9-probe-gemma.toml`) |
| Profile | `docker` on one Mac, 10 worlds at the same time |

At a home preference of 0, 60, 70, 80 and 90 percent, 47%, 77%, 82%, 86% and 93% of the games are inside a tribe.

## The predictions

`python studies/g9/study.py predict --studies 2000` gives the predictions of this section, from public data only. `tests/test_g9.py` has the counts of the replies.

- **The input is how G7 players replied.** For each model, word pair and memory of 3 games, I counted how often the reply was B: 842,200 replies of qwen and 38,800 replies of gemma.
  Many memories are rare in G7, above all for gemma (187 of its 320 cells have under 20 replies). There, a fit of the G7 probe counts as 5 more replies. Few plays of the simulation use these cells.
- **One simulated study** draws each chance from what the replies leave open, and then plays the 100 worlds of the run one time.
- **A check on known data.** On the word pairs of this study, the same chances give the flips of the G7 runs of gemma back: 1.0, 4.5, 8.8 and 10.0 of 10 at 3 to 6 committed players. The runs had 1, 4, 9 and 10.
  For qwen at 4 committed players they give 13.0 of 20, and the runs had 18. So the simulation is good, but not exact.
- **An earlier version was wrong.** The first draft used the fit of the probe alone. That fit lets a player slip in 1% of its calls when its memory has only one word. In G7 this happened in 0 of 488,204 calls.
  An independent review found this before any paid call. The draft expected gemma to win 64% of the worlds with random pairs. The table below replaces it.

| Home preference | Result | Mean of 20 worlds | Band |
|---|---|---|---|
| 0 | B | 11.4 | 8 to 15 |
| 0 | two words | 0.0 | 0 to 0 |
| 60 | B | 12.6 | 9 to 16 |
| 60 | two words | 0.8 | 0 to 3 |
| 70 | B | 11.6 | 7 to 15 |
| 70 | two words | 3.2 | 0 to 7 |
| 80 | B | 7.0 | 3 to 11 |
| 80 | two words | 8.9 | 5 to 13 |
| 90 | B | 2.3 | 0 to 5 |
| 90 | two words | 16.3 | 13 to 19 |

All ten bands hold together in 98% of the simulated studies.

- **With random pairs, one word always wins, and it is almost a coin flip.** The simulation gives gemma 11.4 of 20 worlds. The run is too small to test such a small lead, so there is no test here.
- **H1: in partly closed worlds, gemma converts qwen.** At 60 to 90 percent, the word of gemma wins more often than the word of qwen. The simulation gives gemma 76% of the decided worlds.
  - Test: the two-sided sign test at 5% over the decided worlds with a home preference above 0.
  - If the two models play in the same way, each word wins with the same chance over the two word orders of a pair, because the tribes have the same size. One word order alone can favor a word.
  - Power: 99%. With one model in both tribes, the test finds a winner in less than 1% of the simulated studies.
- **H2: a closed tribe keeps its word.** Two words stay more often at 90 percent than at 60 percent.
  - Test: the one-sided Fisher test at 5%. Power: more than 99%.
  - The home preference at which half of the worlds keep two words is about 81.3 percent (90% of the simulated studies: 78.2 to 83.8).
- **H3: the simulation holds.** Each of the ten counts is inside its band. If only 18 or 19 worlds of a home preference scored, the count is scaled to 20.

## The rules

- **Rule 0.** Each call uses the model of its player. And the calls go to DeepInfra, have 0 reasoning tokens and cost their list price within 5%. At most one call, or 0.1% of the calls, can break this second part (`study.py check`). Else the study stops with no verdict.
- **Rule 1.** 95% or more of the replies name exactly one word. Else there is no verdict.
- **Trials.** A world that ends with an error, or that has no complete log of its calls, runs again one time. The verdict needs 18 or more scored worlds for each home preference.
- **Order.** The two probes run first. The rules must hold on them before the 100 worlds start. Their results do not change the predictions. They show if a model changed since G7.
- **No early look.** During the run, only the spend and the count of finished worlds show.
- **Cost.** The estimate is 1.85 USD: 45,000 calls at 0.0000195 USD and 45,000 calls at 0.0000202 USD (the measured prices of G7), and 0.06 USD for the probes. The hard stop is 2.40 USD. A stop of the run in the middle loses the open worlds, up to about 0.18 USD.

## What the study cannot show

- A player sees only its last 3 games. So the simulation has almost all that decides a world. H3 tests if two models that G7 measured apart also behave as predicted when they play together. It is not a theory of culture.
- The result is for two models, one provider, one temperature, 20 players and made-up words.
- The bands have the noise of the chances and of the play. They do not have a change of a model since G7. The fresh probes show a large change only.
- H1 does not say why gemma wins. G7 gives one hint: gemma needed a larger committed minority than qwen (4.20 against 3.29 of 20), so it holds on to its word for longer.
- Worlds with two words are not stable for all time. With more rounds, more of them end with one word. The 81.3 percent is a value for 45 rounds.
