# Study G10: the result

The run is complete: all 200 games scored, and each stop rule held. I fixed the predictions of [README.md](README.md) before the first game.

**All 12 counts are inside their bands. 9 of the 11 tests show their effect, and 2 do not.**

| Name | Count | Expected | Band | Real | Test |
|---|---|---|---|---|---|
| A-lean | Shared words, one wins in the simulation: that word (kib, sul, wob) wins | 14.6 of 18 | 11 to 18 | 15 | shown, p = 0.0023 |
| A-fair | Shared words, none wins with both models: the word of Gemma wins | 13.9 of 18 | 10 to 17 | 12 | **not shown**, p = 0.035 |
| A-own | Private words: the word of Gemma wins | 16.3 of 20 | 11 to 20 | 18 | shown, p = 0.0004 |
| B1 | DeepSeek wins against Qwen | 17.7 of 20 | 14 to 20 | 18 | shown, p = 7.6e-05 |
| B2 | MiniMax wins against DeepSeek | 17.0 of 20 | 13 to 20 | 15 | shown, p = 0.00052 |
| B3 | gpt-4o-mini wins against MiniMax | 15.2 of 20 | 11 to 19 | 14 | shown, p = 0.00012 |
| B4 | gpt-4o-mini and Granite agree on one word | 0.0 of 20 | 0 to 0 | 0 | less than B3: shown, p = 1.7e-06 |
| C-mixed-open | Four models, free mixing: the word of Granite wins | 7.5 of 8 | 5 to 8 | 7 | more than C-mixed-home: shown, p = 0.0051 |
| C-mixed-home | Four models, 80% home: all groups agree on one word | 0.1 of 8 | 0 to 1 | 1 | |
| C-same-home | Four groups of Qwen, 80% home: all groups agree on one word | 7.5 of 8 | 5 to 8 | 5 | more than C-mixed-home: **not shown**, p = 0.059 |
| D1 | Qwen at Inferact wins against Qwen at Parasail | 18.9 of 20 | 15 to 20 | 20 | shown, p = 1.9e-06 |
| D2 | Gemma at Inworld wins against Gemma at CoreWeave | 19.4 of 20 | 17 to 20 | 20 | shown, p = 1.9e-06 |

`data/result.txt` is the output of `study.py result`. `data/games.jsonl.xz` has each play of each game, and a test computes the counts from it again.

## The answers

1. **Does the word win or the model? Both.** One word can win with both models, and Gemma wins when no word can help it.
2. **Why does a word win? Its pull, not its taste.** The simulation expected "kib", "sul" and "wob". The mean taste of the two models expected the other three words. The real count is 15 to 2 for the simulation, and one game stayed open.
3. **The endpoint can decide.** The same model at two providers gave 20 to 0, two times.
4. **Four groups.** With free mixing, the word of Granite takes over. With 80% home, two words stay in most games: the word of Gemma and the word of Granite.

## What did not work as I expected

- **A-fair has the right direction, but not enough evidence.** Gemma won 12 games, Qwen won 3, and 3 stayed open. The test alone gives p = 0.035. The rule for 11 tests asks for 0.025 at this place.
- **C-same-home is at the low end of its band.** A count of 5 or less comes in about 4% of the simulated studies. The test had a power of 0.996 and still did not show its effect.
  In the four-word games of Qwen, a player changed its word in 13.5% of the calls, and the map gives 15.7% for the same calls. So the fit for four words is not exact. This can explain slower agreement, but I did not test it.
- **C-mixed-home is at the high end of its band.** One game or more comes in about 8% of the simulated studies.
- **One sentence of the README is wrong.** It says that the model that changes its word less often wins. DeepSeek won against Qwen, and it changed its word in 20.7% of the calls against 9.5% for Qwen.
  The next section has a better description.

## What I saw after the run

I made these comparisons when I knew the result. They are not tests of the plan.

**The model that gives in less won each of the six pairs with a winner, but for Gemma against Qwen this number does not decide.** "Gives in" is a number of the word map, so it is older than the games: the chance that a player changes its word after two partners in a row played the other one.
The players of the winning side also left their first word less often in the games. This second number is partly the effect of winning, because these players meet the other word less often.
DeepSeek leaves its word more often than the other winners, but it comes back most of the time.

| Winner against loser | Gives in, before the games | Leaves its first word, in the games |
|---|---|---|
| Gemma against Qwen (`a-own`) | 64% against 68% | 3.2% against 14.0% |
| DeepSeek against Qwen (`b1`) | 59% against 68% | 12.6% against 27.6% |
| MiniMax against DeepSeek (`b2`) | 8% against 59% | 1.9% against 44.1% |
| gpt-4o-mini against MiniMax (`b3`) | 2% against 8% | 0.3% against 6.3% |
| Qwen at Inferact against Parasail (`d1`) | 19% against 68% | 1.4% against 31.0% |
| Gemma at Inworld against CoreWeave (`d2`) | 27% against 94% | 2.4% against 35.3% |

In the games of `a-own`, Gemma gave in even more often than Qwen after two partners (70% of 184 cases against 65% of 319). The clear difference is after one partner. There, Gemma changed in 0% of 541 cases and Qwen in 11% of 593 (15% in the map).

**The words of the shared games.** Each word pair has only 6 games.

| Pair | The first word won | The second word won | Open |
|---|---|---|---|
| rop, **kib** | 1 | 5 | 0 |
| jas, **sul** | 1 | 4 | 1 |
| ruv, **wob** | 0 | 6 | 0 |
| wug, vap | 3 | 3 | 0 |
| mep, kel | 1 | 3 | 2 |
| nef, zav | 1 | 4 | 1 |

**Four models with 80% home.** At the end, the word of Granite was the most frequent word of its own group in 8 of 8 games, and the word of Gemma in 6 of 8.
The words of Qwen and of DeepSeek were the most frequent word of no group in any game.

**The open game with free mixing.** The word of Granite was the most frequent word of all four groups there too. But 3 of the 10 Granite players had another word at the end.

## How much each model likes some kinds of words

This comes from the word map, with no game and no memory. Each model picks one of two words, and one of them is always a made-up word.
The table shows how often it does not pick the made-up word, at temperature 1.

| Model | Common word | Rare word | Digit |
|---|---|---|---|
| gemma-4-31b-it | 100% | 91% | 70% |
| gemma-3-27b-it | 93% | 83% | 36% |
| deepseek-v4.1-flash-1214 | 92% | 77% | 37% |
| qwen3.8-27b | 90% | 76% | 32% |
| gpt-4o-mini | 88% | 74% | 18% |
| gemma-4-26b-a4b-it | 84% | 82% | 28% |
| gemma-3-4b-it | 77% | 60% | 23% |
| granite-4.2-8b | 73% | 60% | 17% |
| qwen3.6-35b-a3b | 73% | 60% | 40% |
| minimax-m3 | 67% | 57% | 43% |
| qwen3.5-9b | 59% | 54% | 41% |
| mistral-nemo | 49% | 55% | 23% |

So most models share a preference for common words. The words of the games are all made up, so this does not decide a game.

## How strong each result is

A separate check read the raw replies with its own code. It found the same outcome for each of the 200 games, and the same play for each player in each round. It also looked for weak places:

- **A-lean needs "wob".** Without this pair, the count is 9 to 2 (p = 0.065).
- **A-fair needs one pair too.** With "wug" and "vap", the word of Gemma won 6 of 6. The other two pairs give 6 to 3.
- **B3 depends on the 80% rule and on one word pair.** With a rule of 90%, gpt-4o-mini wins 7 games and not 14, and this is below the band. MiniMax almost never leaves its word when it has "nef" and "zav". Each of the 6 open games has two or more such players.
- **The sign tests leave out the open games**, as the README says. If each open game counts against the prediction, p is 0.12 for B3 and 0.041 for B2.
- **C-same-home was close.** One more game with one word would show this effect, and then also A-fair.
- **The files with private words share their 20 seeds.** So they are not independent samples of the possible games.
- **The expected winner always has the last group.** The check found no effect of this place in a simulation from the real replies.

## What to keep in mind

- The games test if the simulation is right. I chose the words, the models and the lengths with the same simulation, so the effects are large on purpose.
- Some bands are wide. A fair coin lands in the bands of A-fair, A-own and B3 in 41% of the cases. The tests carry the result, not the bands.
- D compares two providers that also state different precisions. The study cannot separate the two.
- The section "What I knew before, and the limits" of README.md stays valid.

## The run

- **Calls:** 302,400 calls count for the 200 games. Each file kept the rules for the model, the provider, reasoning and the price.
- **Cost:** 6.05 USD for the games with their short test games, and the estimate was 6.25 USD. The word map and the provider measurement cost 2.06 USD.
- **The endpoints did not move.** With two words, the players changed their word almost exactly as often as the map gives for the same calls (`data/result.txt`).
