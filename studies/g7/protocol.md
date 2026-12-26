# Study G7 main study: the protocol

This file fixes the main study of G7 before its first paid call.
The design is candidate 1 of `candidates.md` (parts 6 to 9), in the lab workspace.
`README.md` gives the kit, the pilot steps and the limits.
Nobody changes this file after the first main call. A change after that call makes a new study.

## The pilot result

The pilot ran on 2026-11-28 at lab commit 74a3eaa. The log is `pilot/pilot.log` in the design workspace.

- **The small rung stopped at stop rule 2.** Its model (`qwen3.5-9b`) does not use its memory.
  For `naming-1-a`, g(ABABAB) is 0.65 and g(AAAAAA) is 0.65. For `naming-2-b`, g(ABABAB) is 1.00 and g(AAAAAA) is 0.96.
  The rule needs g(ABABAB) at 0.8 or more and g(AAAAAA) at 0.2 or less. The small model plays B after 3 successful games on A.
  So no memory state predicts its play, and the small rung has no main study.
- **The mid rung passed stop rules 0 to 5.** Its model is `qwen3.8-27b`.
  - Rule 0: each probe call shows the provider DeepInfra and 0 reasoning tokens.
  - Rule 1: 0 invalid replies and 0 cut replies of 640.
  - Rule 2: g(ABABAB) / g(AAAAAA) is 0.98 / 0.00 for `naming-1-a` and 0.97 / 0.00 for `naming-2-b`.
  - Rule 3: the predicted c50 at R = 30 is 5.0, so the window L is 3.
  - Rule 4: c = 0 flipped in neither pair, and c = 10 flipped in both. The live no-feedback trials at c = 7 did not flip.
  - Rule 5: the measured cost of a mid call is under 1.5 times the estimate, so the plan does not re-price.
- The pilot trials are not main trials. The main study does not use them.

## The main design

- **The rung.** The mid rung only: the model `openrouter/qwen/qwen3.8-27b` with the pin
  `{provider = "deepinfra/fp8", temperature = 0.5, reply_tokens = 16}`.
- **The kit.** N = 20 players, memory H = 3, R = 30 rounds (600 calls // N). The flip rule is 2/3 or more B over the last 3 rounds.
- **The probe.** `probe3` on the first incumbent of the pairs 3 to 20, 5 passes over the 64 memory states (320 calls for each pair).
  The probe gives the pair screen, the window, p_nf for E and the band of H2. `simulate.py` swaps A and B for the row of the other incumbent.
  The pairs 13 to 20 are new rows of `naming.py`. They come from the same random stream after the pairs 1 to 12, so the pilot rows do not change.
- **The size.** 6 word pairs x 2 incumbents: the first 6 pairs that pass the pair screen, both rows of each pair.
  Each row has 8 trials: the 7 doses and the no-feedback arm. So the population has 96 trials.
- **The window.** The screen applies the window rule of part 7 to the selected rows of the main probe (see "The pair screen").
  The doses are c = 0, L to L + 4 and 10, and the live no-feedback arm is at L + 4. E uses the window doses L to L + 4.

### The size from the sizing rule (part 7)

`sizing.py` in the design workspace applies the rule. `sizing.md` next to it has the numbers.

- The truth curve is the feedback curve of `simulate.py` at R = 30 from the mid pilot probe (rows `naming-1-a` and `naming-2-b`).
  The flip rates at c = 0 to 10 are 0.00, 0.00, 0.01, 0.19, 0.44, 0.50, 0.51, 0.60, 0.86, 0.95 and 0.99.
- The null is the upper bound of the no-feedback curve (p_nf of `simulate.null`, 200 x 200): 0.00 up to c = 9 and 0.04 at c = 10.
- The placement is a shift with SD 3 agents for each pair and incumbent, and a window 2 agents too high (doses 5 to 9).
- `toy.power` with 200 studies for each size gives these values:

| Size | E power, excess halved | Trend power, curve as it is |
|---|---:|---:|
| 4 pairs x 2 (fallback only) | 0.995 | 0.96 |
| 5 pairs x 2 (fallback only) | 1.00 | 0.995 |
| 6 pairs x 2 | 1.00 | 1.00 |
| 8 pairs x 2 | 1.00 | 1.00 |
| 10 pairs x 2 | 1.00 | 1.00 |

Rule 5 takes the smallest of 6, 8 and 10 pairs x 2 with an E power of 0.9 or more and a trend power of 0.8 or more. That size is 6 pairs x 2.
The rows of 4 and 5 pairs give the power of the fallback of the screen. The rule does not choose them.

### The pair screen

The pilot rows hold one incumbent of each pair. The main study runs both incumbents.
The mid pilot probe predicts these flip rates at R = 30 for each row (500 runs for each dose):

| Row | c = 0 | c = 3 | c = 5 | c = 7 | c = 10 |
|---|---:|---:|---:|---:|---:|
| `naming-1-a` | 0.00 | 0.40 | 1.00 | 1.00 | 1.00 |
| `naming-1-b` | 0.00 | 0.39 | 0.99 | 1.00 | 1.00 |
| `naming-2-a` | 0.68 | 1.00 | 1.00 | 1.00 | 1.00 |
| `naming-2-b` | 0.00 | 0.00 | 0.00 | 0.18 | 0.99 |

The model prefers one word of pair 2. Its row with the other word as the incumbent flips at c = 0 in the simulation.
Stop rule 2 does not find this bias: `naming-2-a` passes rule 2 and still drifts.

The claim is about a stable convention: a committed minority tips a convention that holds without it.
A row that drifts at c = 0 has no stable convention, so the main study screens such pairs out before the population run.
The screen reads only the main probe. It cannot use a contrast of the main trials, so it agrees with stop rule 7.

- `analysis.py screen` fits the pooled policy of the main probe over all probed pairs, as `simulate.null` does for p_nf.
  Each pair has its own shift. The row b of a pair takes the swap of A and B.
- A row passes if it passes stop rule 2 and if its bound at c = 0 is 0.05 or less.
  The bound is the 95th percentile of the flip rate at c = 0 with feedback at R = 30, over 200 bootstrap fits of the main probe.
  Each fit has 200 runs. It is the construction of p_nf, so the noise of the probe works against a pass. The screen uses a fixed seed (`random.Random(0)`).
- A pair passes if both of its rows pass.
- The screen takes the first 6 pairs that pass, in pair order. The pair order comes from a fixed seed that does not know the model.
- **The fallback, fixed now.** If only 4 or 5 pairs pass, the main study runs these pairs. The screen prints the power of that size from the table above.
  If fewer than 4 pairs pass, the main study stops at this rung. The report gives the share of the pairs that fail the screen as the finding.
- **The window.** c_pred is the c50 of the feedback curve at R = 30 of the selected rows. It uses the same pooled fit and 1,000 runs for each dose.
  L = round(c_pred) - 2, kept inside 1 to 5, with a tie (x.5) to the smaller c (`simulate.window`).
  If no dose up to 9 reaches 0.5 (stop rule 3), the screen exits with an error. Then stop and ask.
  The pilot c50 (5.0, L = 3) came from `naming-2-b`, the hard row of the biased pair 2. The stable rows of pair 1 have a c50 of about 3.2.
- The screen writes `g7-main-mid.toml` with both rows of the selected pairs and the doses of L. It prints the table of each pair.
- `analysis.py` repeats the screen and the window from the probe folder. It refuses a population file whose rows, doses, model, pin or other values differ.

What the screen changes:
- The claim becomes narrower: "for word pairs where the model has no strong word bias". The count of pairs that fail the screen is a result about drift.
- The screen prints the count of pairs that fail stop rule 2. In the design, rule 2 stops the rung. Here it is a filter, so the report gives that count.
- After the screen, p_nf is about 0 at the window doses. So E passes when the population flips in the window (README, "E is almost automatic").
  The tests that can still discriminate are H1, the c50 against the prediction (H2), and falsifiers 3 and 4.
- Selected fits regress to the mean. So the live rates at low doses tend to be above the prediction, and a fail of H2 there is partly a selection effect.
- Falsifier 4 then checks the prediction of the screen out of sample, not the stability of the conventions of the model.

### The cost

The dry plan (`plan.py`) gives these values. The calls of the population file depend on L. L = 1 makes the most calls, so this table is the bound for each L.

| File | Trials | Calls | Estimate (USD) | Bound (USD) | At the measured cost (USD) |
|---|---:|---:|---:|---:|---:|
| `g7-probe-main-mid.toml` | 18 | 5,760 | 0.1836 | 0.5184 | 0.1048 |
| `g7-main-mid.toml` at L = 1 | 96 | 46,800 | 1.4918 | 4.2120 | 0.8513 |
| Total | 114 | 52,560 | 1.6754 | 4.7304 | 0.9561 |

- The measured cost of a mid call is 0.00001819 USD (5,920 calls of the mid pilot). The estimate of the plan is 0.000031875 USD.
- The pilot spent 0.114 USD at both rungs.
- Stop rule 6: the main study stops at 1.5 times its estimate, 2.51 USD at L = 1.
  With the pilot, the committed key cost is then 2.63 USD at most. The hard stop is 6.0 USD.

## Hypotheses

- **E (primary, emergence).** E is the mean of flip - p_nf over the main trials with feedback at the window doses L to L + 4.
  p_nf is the flip rate without feedback for the same row and dose.
  It is the 95th percentile over 200 bootstrap fits of the main probe, each with 200 runs.
  The test is the one-sided 5% bootstrap over word pairs, with 10,000 draws. E passes if the 5th percentile is above the margin 0.
- **H1 (secondary, the knob).** T is the mean over the 7 doses and all trials with feedback of (c - mean dose) x flip.
  The mean dose is the mean c of these trials, so T has a null mean of 0 also if a trial drops out.
  T > 0 by the same bootstrap over word pairs (`over_tasks` of `experiments/g5_contrasts.py`). The trend test alone cannot show emergence, because aggregation also passes it.
- **H2 (descriptive, control by prediction).** Each observed flip rate is in one joint 90% band over the 7 doses (Bonferroni).
  The band has the noise of the probe bootstrap and the binomial noise of the trial count (`simulate.h2`). It checks the simulator and drift, not a theory.
  The report gives the result and the observed and predicted c50.
- **Descriptions.**
  - c50 within 30 rounds and within 20 rounds, each with a 90% bootstrap interval over the word pairs.
  - The width of the step (from 0.2 to 0.8) of the population curve.
  - The width of the step of the no-feedback curve and the simulated c50 at R = 60, from `simulate.py` on the main probe.
  - The live no-feedback trials against p_nf.
  - The share of invalid replies, with the cut replies, and the provider of each call.
- The persistence arm (optional in the design) is not part of this study.

## Falsifiers

1. E is not positive: the population does not flip more than the same calls without feedback. No emergence at this rung.
2. E is positive and H1 is not: feedback adds flips, but the knob does not order them over the 7 doses.
   The report states emergence without shown control.
3. The live no-feedback trials flip more often than the upper bound of p_nf permits (the Poisson binomial tail of p_nf, one-sided 5%).
   Then the null is not trusted, and the report says that E is not valid.
4. The arm c = 0 flips in 2 or more of its 12 trials: the convention is not stable.
   The report gives this, and E stays valid, because c = 0 is not in E.

A trial with an End row but no record (a cut record, class `format`) does not score as a flip or as no flip.
The analysis leaves it out and counts it.
A trial of the class `platform` or `budget` (the platform or the key stopped it) refuses the analysis.
Run it again: move `TRIAL.jsonl` to `TRIAL.N.jsonl` and resume the run, which keeps its paid rows.
If it cannot run again, `--leave-out TRIAL` leaves it out, and the output names it.
With 200 runs, a p_nf of 0.00 is a Monte Carlo zero. Then one live no-feedback flip makes falsifier 3 true, as the design asks.

## Stop rules of the main study

- **Rule 0 (log check).** After the first probe trial, read the Inspect log.
  Each call must show the provider DeepInfra and 0 reasoning tokens. If not, stop and find the cause.
- **Rule 1 on the main probe.** If under 95% of the replies of all probed pairs are valid, the screen exits with an error. Then stop and ask.
- **Rule 2 on the main probe.** A pair with a row that fails rule 2 does not pass the screen.
- **Rule 3 on the main probe.** If the selected rows have no window, the screen exits with an error. Then stop and ask.
- **The screen.** If fewer than 4 pairs pass, stop at this rung and report the share of the pairs that fail.
- **Rule 6 (cost).** Stop the main study at 1.5 times the estimate of step 8 (2.51 USD at L = 1).
  Stop the candidate at 6.0 USD of committed key cost for both rungs together.
- **Rule 7.** Do not look at a contrast before all main trials end. Do not add trials after a look.
  `analysis.py` refuses a run folder with a trial that has no End row, or with a missing trial.
  Do not read the population records one by one before the end. `lab status` gives the progress.

## The order and the commands

Run each command from the root of the repository, with the key in the environment.

1. Run the dry plan of the probe: `PYTHONPATH=. python studies/g7/plan.py studies/g7/g7-probe-main-mid.toml`.
   It gives 5,760 calls, an estimate of 0.1836 USD and a bound of 0.5184 USD.
2. Before the first paid call, make sure on OpenRouter that the endpoint `deepinfra/fp8` serves `qwen/qwen3.8-27b`.
3. Run the probe: `lab run studies/g7/g7-probe-main-mid.toml --profile docker --out results/g7-probe-main-mid`.
4. Apply stop rule 0 after the first probe trial.
5. Run the pair screen: `PYTHONPATH=. python studies/g7/analysis.py screen results/g7-probe-main-mid`.
   It applies stop rules 1 to 3 and the fallback, and writes `studies/g7/g7-main-mid.toml`. It takes about 4 minutes.
   If it exits with an error, do what the error says. Keep the output: it has the table of each pair.
6. Commit `studies/g7/g7-main-mid.toml` before the population run.
7. Run `PYTHONPATH=. python studies/g7/simulate.py results/g7-probe-main-mid --rows ROW ...` with the rows of the population file.
   Keep the output: it has the no-feedback curve and the curves at R = 20 and 60 for the descriptions.
8. Run the dry plan of both files: `PYTHONPATH=. python studies/g7/plan.py studies/g7/g7-probe-main-mid.toml studies/g7/g7-main-mid.toml`.
   At L = 1 it gives 52,560 calls, an estimate of 1.6754 USD and a bound of 4.7304 USD.
9. Run the population: `lab run studies/g7/g7-main-mid.toml --profile docker --out results/g7-main-mid`.
   Watch the spend with `PYTHONPATH=. python studies/g7/plan.py studies/g7/g7-main-mid.toml --pilot results/g7-probe-main-mid results/g7-main-mid`.
   It prints the spend of the folders and no flip. Apply stop rule 6. If a run stops, the same command resumes it.
   Do not run `lab report` on the population before the end. It prints the flip rate of each arm, and that is a contrast.
10. After all trials end, run the analysis one time:
    `PYTHONPATH=. python studies/g7/analysis.py results/g7-probe-main-mid results/g7-main-mid`.
    It uses the design values: the screen and p_nf from 200 x 200 runs (about 10 minutes) and 10,000 draws. Keep the output with the report.
