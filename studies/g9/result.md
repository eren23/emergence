# Study G9: the result

The run is complete, and the three predictions of [README.md](README.md) hold. I wrote them on 2026-12-26, before the first paid call.
It ran on 2026-12-27 and 2026-12-28. All 100 worlds scored, and each stop rule held.

- **Gemma converts qwen (H1).** In the partly closed worlds, the word of gemma won 33 of the 43 decided worlds (p = 0.0006). That is 77%, and the simulation gave 76%.
- **A closed tribe keeps its word (H2).** Two words stayed in 0 of 20 worlds at a home preference of 60 percent, and in 16 of 20 at 90 percent (p = 0.00000008).
- **The simulation holds (H3).** Each of the ten counts is inside its band. Half of the worlds keep two words at a home preference of 80.0 percent. The prediction was 81.3 (78.2 to 83.8).

| Home preference | B wins (gemma) | Predicted | A wins (qwen) | Two words | Predicted | Open |
|---|---|---|---|---|---|---|
| 0 | 9 | 11.4 (8 to 15) | 11 | 0 | 0.0 (0 to 0) | 0 |
| 60 | 12 | 12.6 (9 to 16) | 6 | 0 | 0.8 (0 to 3) | 2 |
| 70 | 12 | 11.6 (7 to 15) | 2 | 2 | 3.2 (0 to 7) | 4 |
| 80 | 7 | 7.0 (3 to 11) | 2 | 10 | 8.9 (5 to 13) | 1 |
| 90 | 2 | 2.3 (0 to 5) | 0 | 16 | 16.3 (13 to 19) | 2 |

With random pairs, one word always won: 9 times the word of gemma and 11 times the word of qwen.

`data/result.txt` is the output of `study.py result`. `data/worlds.jsonl.xz` has each play of each world, and a test computes the verdicts from it again.
A separate script gave the same outcome for each world from the raw replies. It uses no code of the study.

## What I saw after the run

`python studies/g9/posthoc.py` gives the numbers of this section. I looked at them when I knew the result, so they are not tests of the plan.

- **With random pairs, the word decided almost every world.** Each word pair has a favorite word, and it won 19 of the 20 worlds with random pairs.
  Each word starts in each tribe equally often. So the count of 9 to 11 looks like a coin flip, but a world is not one.
  The simulation of the plan has the same five favorites. It uses the replies of G7 only. There, the favorite wins 79% of these worlds (65% to 90% in 90% of the studies). The 95% of the run is above this range.
  I saw no effect of the tribe here, but 20 worlds are too few to exclude one. The simulation expects a small one.
- **In partly closed worlds, the word and the tribe both count.** The favorite word won 33 of 43 decided worlds, and the simulation gives 78%.
  The word of gemma also won 33 of 43, but these are not the same worlds. The table shows how gemma leads: it keeps a favorite word almost always, and it beats the favorite word of qwen in half of the worlds.

| The favorite word won | Gemma started with it | Simulated | Qwen started with it | Simulated |
|---|---|---|---|---|
| Random pairs | 9 of 10 | 86% | 10 of 10 | 72% |
| Partly closed worlds | 24 of 25 | 96% | 9 of 18 | 52% |

- **The lead of gemma is not the same for each word pair.** The simulation also expects this. It expects a lead of qwen on the pair 3.

| Word pair, partly closed worlds | 3 | 4 | 5 | 7 | 8 |
|---|---|---|---|---|---|
| Favorite word | kib | kel | zav | fep | yot |
| Won by gemma | 4 | 6 | 4 | 7 | 12 |
| Won by qwen | 5 | 3 | 0 | 2 | 0 |
| Simulated, gemma | 3.0 | 7.7 | 4.9 | 9.2 | 8.6 |
| Simulated, qwen | 5.4 | 2.8 | 0.6 | 1.0 | 0.6 |
| H1 without this pair | 29 to 5 | 27 to 7 | 29 to 10 | 26 to 8 | 21 to 10 |

- **The pair 8 carries much of H1.** Without it, p is 0.07. Without any other pair, p stays below 0.004.
- **H3 alone is a weak test.** The bands are wide. With qwen in both tribes, all ten bands also hold in 44% of the simulated studies. But then H1 almost never finds gemma.

## What to keep in mind

- **H1 is a result for these five word pairs.** The study cannot say how often gemma wins with other words.
- **The simulation knew almost all that decides a world.** A player sees only its last 3 games. The counts agree with a simulation of two models that G7 measured apart. This does not show a new force between groups.
- **The 80 percent is a value for 45 rounds.** With more rounds, more worlds with two words end with one.
- The section "What the study cannot show" of README.md stays valid.

## The run

- **Calls:** 90,000 calls count for the 100 worlds. All replies named exactly one word. Each of these calls had the right model, provider and price.
- **A pause.** The run stopped at 84 worlds, because the Mac changed to battery power. It continued on the next day.
  The 10 open worlds started again from the first round, and their 4,783 earlier replies do not count. The run script shows only the spend and the counts of worlds, and I read no outcome before the 100 worlds were complete.
  The stop came before the lab wrote the log of one of these 10 worlds. So `data/result.txt` counts 630 replies fewer (94,153 calls).
  It also has 10 calls with no reply. The stop cancelled 9 of them. The provider refused one because of its rate limit, and the lab sent it again.
  Six of the 10 already had a clear outcome when they stopped. Five of them ended with the same outcome in the second try, and one changed from two words to open.
- **The first start** made no call, because the key had expired.
- **Cost:** 1.94 USD, and the estimate was 1.85 USD. The replies that do not count cost 0.10 USD.
- **The fresh probes** show no large change of a model since G7 (`data/result.txt`).
