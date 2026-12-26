# Study report of G7: a committed minority tips a naming convention (2026-11-28)

`studies/g7/protocol.md` has the pre-registered protocol. `studies/g7/README.md` has the kit, the simulation and the limits of the kit.
`studies/g7/data/` has each prompt and each reply of the main study, and the result of each trial of the runs that this report compares. `studies/g7/reproduce.py` plays the main study again and computes the flip rates and c50 of each run, with no model call.

**What a reader cannot check here.** The study ran in a private development repository. This public repository starts from one later state of it, without the history.
So the commit hashes and the pull request numbers in the G7 documents name commits that are not here. The report says that each pre-registration was on GitHub before the first paid call of its run. This repository cannot prove that order.
The run folders of the runs after the main study, the logs, the run scripts and the design notes are also not here (for example `go.log`, `main/main.log`, `main-go.sh`, `candidates.md` and `review-main.md`). The report keeps their names, so that each number has its source.

## Summary

- The main study ran a probe of 18 word pairs and 96 population trials on the mid rung.
  The model is `qwen3.8-27b` on the DeepInfra endpoint `deepinfra/fp8`.
- Each of the 96 trials has the class `scored`. No play is invalid, and no reply is cut. Each of the 52,560 calls went to DeepInfra with 0 reasoning tokens.
- **E (primary) passes.** E = 0.467 over the window doses 1 to 5, and the 5th percentile of the bootstrap is 0.350 (margin 0).
- E is almost automatic here. p_nf is about 0 at the window doses, so E is the window flip rate (28 of 60). The live no-feedback arm at c = 5 is the main check of the null.
- **H1 (secondary) passes.** T = 1.133, and the 90% bootstrap interval (one-sided 5%) [0.75, 1.54422] is positive.
- **H2 (descriptive) passes.** Each observed flip rate is in the joint 90% band of the simulation with feedback.
- No falsifier is true. The arm c = 0 flipped in 0 of 12 trials.
- At c = 5, the live no-feedback arm flipped in 0 of 12 trials. This arm shows each uncommitted partner as playing A, with the same rows, schedules, calls and committed players.
  The arm with the real partner words flipped in 12 of 12.
- The critical mass within 30 rounds is c50 = 3.29 of N = 20. Its 90% interval over the word pairs is [2.83, 3.56]. The simulation predicted 2.91 (2.93 before the run).
  A post-hoc check finds that the fit of the simulation explains most of this gap ("Post-hoc notes").
- The population ran on 6 of the 8 pairs that passed the screen. The screen took out 10 of the 18 probed pairs: the pairs where the probe does not exclude a drift at c = 0 (a bound over 0.05) or where stop rule 2 fails.
  So the result is for these 6 pairs, and it says nothing about the pairs that failed.
- The pilot and the main study cost 1.1363 USD of model calls (0.1139 USD and 1.0224 USD).
- **What the study shows, and no more.** For this model and these 6 word pairs, the flip at c = 5 needs the real words of the uncommitted partners. When the hub shows each of them as A, no trial flips. The flip rate rises with c.
  The live control is at c = 5 only. By itself it cannot tell a closed feedback loop from the exposure to the same B words. The yoked arm of 2026-12-03 separates the two (see below).
  The default arms of G7 run no command in the sandbox, so the profile is not a variable of these arms.
- **The repeat (2026-11-30) gives the verdict REPEATS.** It ran the same 96 trials on `k8s-gvisor`, with the same rows and schedules. At c = 5, 11 of 12 trials flipped with feedback, and 0 of 12 in the live arm.
  The c50 within 30 rounds is 3.29 again, and each of the pre-registered criteria R0 to R5 held (section "The repeat"). Its model calls cost 0.9097 USD.
- **The run at N = 50 (2026-11-30) gives the verdict SHARE.** It ran 120 trials at N = 50 and 24 anchor trials at N = 20 on `docker`, with the rows, the pin and the probe of the main study.
  c50 within 30 rounds is 8.00 at N = 50 (16.0% of N), against 3.29 at N = 20 (16.4%). This fits the same share of N, and a fixed count is excluded. Its model calls cost 3.0659 USD.
- **The second model (2026-12-01) gives the verdict HIGHER THRESHOLD.** `gemma-4-31b-it` on `deepinfra/fp8` ran the protocol at N = 20, with its own probe and screen (pairs 3, 4, 5, 7, 8 and 9).
  At c = 6, 12 of 12 trials flipped with feedback, and 0 of 12 in the live arm. E and H2 pass, H1 is positive, and no falsifier is true. So the claim holds for this model.
  c50 within 30 rounds is 4.20, above the qwen band [2.66, 3.91]. So this model needs more committed agents than qwen.
  Attempt 1 stopped at stop rule 0: 13 of the first 3,840 calls that the rule read cost the price of a priority endpoint (15 of all 4,727 probe calls). No result uses it. The model calls cost 1.1149 USD, with 0.0969 USD for attempt 1.
- **The plays in the sandbox (2026-12-01 and 2026-12-08) give SAME on `docker` and SAME in parts (96 of 96) on `k8s-gvisor`.** With the option `sb`, each play goes through the sandbox of the trial. A replay gives the recorded replies of the first run, with no model call.
  On `docker` the verdict is SAME: 0 of 46,800 plays changed, and 96 of 96 records are equal to the source.
  On `k8s-gvisor` two parts on two droplets ran the 96 trials. 0 of 18,360 plays changed in part 1 (36 trials), and 0 of 28,440 plays in part 2 (60 trials). Each of the 96 records is equal to the source.
  `k8s-kata` did not run, so it has no verdict.
- **The run at N = 100 (2026-12-01) gives the verdict SHARE.** It ran 96 trials at N = 100 and 24 anchor trials at N = 20 on `docker`, with the rows, the pin and the probe of the main study.
  c50 within 30 rounds is 18.00 at N = 100 (18.0% of N), in the share band [13.0952, 20.8]. A fixed count of N = 50 is excluded.
  The slope of ln c50 on ln N over N = 20, 50 and 100 is 1.05. This is a description of three sizes, not a scaling law. Its model calls cost 4.8791 USD.
- **The yoked arm (2026-12-03) gives the verdict EXPOSURE.** Each player got the partner words of its source trial of the first run, at the same rounds, so the loop was open. 48 trials ran at c = 2 to 5, N = 20.
  The yoked arm flipped at 28 of the 28 flipped sources and at 0 of the 20 other sources. The closed loop of the same day (the anchor) flipped at 23 of the 28.
  At the 28 cells whose source flipped, the B words of the source carry the flip, and the closed loop adds no flip beyond the exposure that it made.
  At the 20 other cells, the closed loop of the same day flipped 4 times and the yoked arm 0 times, so the loop can make new B words. The memory model predicted both. Its model calls cost 0.9259 USD.
- **The run at N = 200 (2026-12-07) gives the verdict SHARE.** It ran 96 trials at N = 200 and 24 anchor trials at N = 20 on `docker`, with the rows, the pin and the probe of the main study.
  c50 within 30 rounds is 36.00 at N = 200 (18.0% of N), in the share band [26.1904, 46.2858]. A fixed count of N = 100 is excluded: c50 is above the count band [8.6666, 19.6001], and c = 24 flipped in 2 of 12 trials, against 11 of 12 at N = 100.
  H2 (descriptive) fails at c = 40 (0.50, band [0.58, 1.00]). The run flips less often near c50 than the simulator predicts.
  The slope of ln c50 on ln N over N = 20, 50, 100 and 200 is 1.05. This is a description of four sizes, not a scaling law. Its model calls cost 9.3732 USD.

## The question

Can peer feedback between private memories make a critical mass within 30 rounds in a population of LLM agents?
A population of N = 20 players keeps a convention on the word A. A committed minority of c players always plays the word B.
The claim: above a dose c, the population flips to B within 30 rounds. The same calls do not flip it when the hub shows each uncommitted partner as playing A.
The committed count c is the knob. A probe of one agent and a simulation predict the critical mass before the population runs.

### Why this is a population claim

- A model call has no memory. An agent of the lab is a rule that makes prompts and keeps a state.
  So one agent can run the protocol of any group with the same calls (`candidates.md`, "Two kinds of claim").
- G4 to G6 compared a group with one agent. Each gain that they measured came from one of four sources.
  The sources are an information split, a selection that differed between arms, the framing of the prompt and a limit on one agent.
  So those comparisons tested these sources, not emergence. The list comes from three studies, not from a proof.
- One agent with 20 memory slots could also run the naming game of G7. So the count of agents is not the variable.
  The variable is the information structure: private memories, random pairs and the feedback of the partner word.
- The fair baseline is the same protocol in which the words of the uncommitted partners do not spread.
  It has the same policy, schedule and calls, but the hub shows A in place of the word of each uncommitted partner. The committed partners still show B.
  A skip of the memory update would fill the memory with games against committed players only. That raises the exposure to B (`candidates.md`, candidate 1, part 3).
  A dose-response alone is not enough, because a threshold on a mean of independent plays also gives a step (`challenge.md`, B1).

## The design

| Item | Value |
|---|---|
| Population | N = 20 players, memory H = 3 games, R = 30 rounds (600 calls // N). The hub pairs all players at random in each round. |
| Start | Each memory holds 3 successful games on the incumbent A. |
| Flip | Over the last 3 rounds, 3 x (B plays of the uncommitted players) >= 2 x (all their plays). The same rule over rounds 18 to 20 gives the flip within 20 rounds. |
| Rows | Word pairs of 3-letter strings that are not English words, from a fixed seed. Each pair has two rows, one for each incumbent. |
| Arms | `naming:n20h3cC` (feedback on) and `naming:n20h3cCnf` (the live no-feedback arm: each uncommitted partner shows A) |
| Probe | `naming:probe3` on the first incumbent of the pairs 3 to 20: the 64 memory states, 5 calls each, 320 calls for each pair |
| Model and pin | `openrouter/qwen/qwen3.8-27b`, `{provider = "deepinfra/fp8", temperature = 0.5, reply_tokens = 16}`, reasoning off |
| Platform | The lab profile `docker` on a Mac, `--parallel 6` (the repeat: `k8s-gvisor` on one droplet). No step runs a command in the sandbox, so the profile is not a variable (see Limits). |

- **The simulation** (`simulate.py`). The probe gives the policy g: the chance of B in each memory state.
  The fit pools the states over all probed pairs and gives each pair its own shift. The row of the other incumbent takes the swap of A and B.
  The simulation runs the hub with g on the schedule of each row, with feedback on or off.
- **E (primary).** E is the mean of flip - p_nf over the trials with feedback at the 5 window doses.
  p_nf is a bound on the simulated flip rate of the no-feedback arm for the same row and dose.
  It is the 95th percentile over 200 bootstrap fits of the probe, with 200 runs for each fit.
  The test is the one-sided 5% bootstrap over word pairs, with 10,000 draws. E passes if the 5th percentile is above 0.
- **H1 (secondary, the knob).** T is the mean over all trials with feedback of (c - mean dose) x flip. T > 0 by the same bootstrap over word pairs.
- **H2 (descriptive).** Each observed flip rate is in one joint 90% band over the 7 doses (Bonferroni). The band has the noise of the probe and of the trial count.
- **The falsifiers.** E is not positive. E is positive and H1 is not. The live no-feedback trials flip more often than p_nf permits (Poisson binomial tail, one-sided 5%). The arm c = 0 flips in 2 or more of its 12 trials.
- **The pre-registered protocol.** `protocol.md` fixes the hypotheses, the falsifiers, the screen, the stop rules and the commands.
  Its last commit (969243e) is from 08:52Z on 2026-11-28. The main run started at 09:07Z.

### The pair screen and its reason

- The mid pilot probe showed a word bias in pair 2. The row `naming-2-a` flipped at c = 0 in 0.68 of the simulated runs (`protocol.md`).
  Stop rule 2 did not find this bias: `naming-2-a` passes rule 2 and still drifts.
- The claim is about a stable convention. A row that drifts at c = 0 has no stable convention, so the screen takes such pairs out before the population runs.
- A row passes if it passes stop rule 2 and if its bound at c = 0 is 0.05 or less.
  The bound is the 95th percentile of the flip rate at c = 0 with feedback within 30 rounds.
  It uses 200 bootstrap fits of the main probe with 200 runs each, as p_nf does.
- A pair passes if both rows pass. The screen takes the first 6 pairs that pass, in pair order. With 4 or 5, it runs those. With fewer than 4, the rung stops.
- The screen also sets the window: L = round(c50) - 2, kept inside 1 to 5, from the feedback curve of the selected rows. The doses are c = 0, L to L + 4 and 10, and the no-feedback arm is at L + 4.
- The screen reads only the probe. `analysis.py` repeats the screen, and it refuses a population file whose values differ from the file of the screen.

## The pilot

The pilot ran on 2026-11-28 from 07:49Z to 08:07Z at lab commit 74a3eaa (`pilot/pilot.log`).

- **The small rung failed stop rule 2.** The probe of its 2 pilot rows shows no effect of the memory in `qwen3.5-9b`.
  g(ABABAB) / g(AAAAAA) is 0.65 / 0.65 for `naming-1-a` and 1.00 / 0.96 for `naming-2-b`. The rule needs 0.8 or more and 0.2 or less.
- **The mid rung passed stop rules 0 to 5.** The probe had 0 invalid and 0 cut replies of 640.
  g(ABABAB) / g(AAAAAA) is 0.98 / 0.00 for `naming-1-a` and 0.97 / 0.00 for `naming-2-b`. The predicted c50 was 5.0, so L = 3.
- **The mid pilot trials** (12 of 12 records, rule 4 pass):

| Row | c = 0 | c = 3 | c = 5 | c = 7 | c = 7, no feedback | c = 10 |
|---|---|---|---|---|---|---|
| `naming-1-a` | no flip | flip (round 25) | flip (round 14) | flip (round 9) | no flip | flip (round 8) |
| `naming-2-b` | no flip | no flip | no flip | flip (round 25) | no flip | flip (round 15) |

- The pilot spent 0.1139 USD: 0.0062 USD for 640 small calls and 0.1077 USD for 5,920 mid calls.
- The pilot trials are not main trials. The main study does not use the pairs 1 and 2.

## The main study

The run script `main-go.sh` ran the steps of `protocol.md` on 2026-11-28 from 09:07Z to 10:37Z (`main/main.log`).
It ran the lab at 969243e. Its only commit on top is 50866f7, the population file that the screen wrote.
Up to the merge of the study (dec1922), only `tests/test_g7.py` and the docs changed after the run. `git diff --stat 969243e dec1922` shows no change of the code of `studies/g7/` or `lab/`.
On 2026-11-30 the audit fix added `simulate.rule0` and `studies/g7/posthoc.py`, and changed the line of the calls in `analysis.py` (stop rule 0). The analysis gives the same 44 lines for the kept data before and after this change.

### The screen of the main probe

The probe of the pairs 3 to 20 passed stop rule 0: 5,760 calls, all DeepInfra, 0 reasoning tokens and 0 calls with no reasoning field.
It passed stop rule 1 with 0 cut replies.

| Result | Pairs |
|---|---|
| Pass (8 of 18) | 3, 4, 5, 7, 8, 10, 11, 20 |
| Fail stop rule 2 (2) | 15 (row a), 19 (row b) |
| Fail only the bound at c = 0 (8) | 6 (0.69), 9 (0.17), 12 (1.00), 13 (0.18), 14 (0.16), 16 (0.17), 17 (1.00), 18 (0.13) |

- The number after a pair is the bound of its row that fails. The other row of each of these pairs has the bound 0.00.
- Pair 15 also has the bound 1.00 on its row b, and pair 19 has the bound 1.00 on its row a.
- The screen selected the first 6 passing pairs: 3, 4, 5, 7, 8 and 10, both rows of each. Pairs 11 and 20 also passed and did not run.
- The window of the selected rows is L = 1. So the doses are c = 0, 1 to 5 and 10, and the live no-feedback arm is at c = 5.
- Each row has 8 trials, so the population has 96 trials and 46,800 calls.

### The flip rates

Each dose has 12 trials: 6 word pairs x 2 incumbents.
The simulated columns come from `simulate.py` on the main probe for the selected rows, 1,000 runs for each dose (`main/curves.txt`).

| c | Flip rate within 30 rounds | Flip rate within 20 rounds | H2 band (joint 90%) | Simulated, feedback on | Simulated, feedback off |
|---:|---:|---:|---|---:|---:|
| 0 | 0.00 | 0.00 | [0.00, 0.00] | 0.00 | 0.00 |
| 1 | 0.00 | 0.00 | [0.00, 0.17] | 0.00 | 0.00 |
| 2 | 0.08 | 0.08 | [0.00, 0.58] | 0.14 | 0.00 |
| 3 | 0.33 | 0.17 | [0.17, 0.83] | 0.53 | 0.00 |
| 4 | 0.92 | 0.50 | [0.58, 1.00] | 0.87 | 0.00 |
| 5 | 1.00 | 0.83 | [0.75, 1.00] | 0.99 | 0.00 |
| 5, live no feedback | 0.00 (0 of 12) | | | | 0.00 |
| 10 | 1.00 | 1.00 | [1.00, 1.00] | 1.00 | 0.18 |

The simulated columns are at R = 30.

### The hypotheses and the falsifiers

| Test | Result | Verdict |
|---|---|---|
| E (primary) | E = 0.467 over the window [1, 2, 3, 4, 5], 5th percentile 0.350, margin 0 | pass |
| H1 (secondary) | T = 1.133, 90% interval (one-sided 5%) [0.75, 1.54422] | positive |
| H2 (descriptive) | Each of the 7 doses is in its band | pass |
| Falsifier 1: E is not positive | | no |
| Falsifier 2: E is positive and H1 is not | | no |
| Falsifier 3: the live no-feedback trials flip more often than p_nf permits | 0 of 12 flip, P(K >= 0) = 1.0000 under p_nf | no |
| Falsifier 4: c = 0 flips in 2 or more trials | 0 of 12 trials flip | no |

### The descriptions

- **c50 within 30 rounds:** 3.29, 90% bootstrap interval over the word pairs [2.83, 3.56]. The analysis predicted 2.91 (1,000 runs for each dose).
  `main/curves.txt` gives 2.93 from its own 1,000 runs for each dose.
- **c50 within 20 rounds:** 4.00, interval [3.40, 4.60]. The simulation gives 3.83.
- **The simulated c50 within 60 rounds:** 2.12. So the critical mass depends on the horizon.
- **The width of the step** (from 0.2 to 0.8): 1.33 doses within 30 rounds and 1.80 within 20 rounds.
- **The no-feedback curve** of the simulation stays at 0.18 or less up to c = 10 within 30 rounds. So it has no step from 0.2 to 0.8 in the doses of the study, and no c50.

## The data quality

- All 96 population trials have the class `scored`. No trial has the class `format`, `platform` or `budget`.
- Invalid plays: 0 of 46,800 plays of the uncommitted players, and 0 cut replies (0.000%).
- Providers: DeepInfra for all 5,760 probe calls and all 46,800 population calls. The reasoning tokens are 0 for each call, and no call has a missing reasoning field (`main/main.log` for the probe, `main/population-calls.txt` for the population).

## The cost

| Part | Calls | Estimate of the plan (USD) | Spend (USD) |
|---|---:|---:|---:|
| Pilot, both rungs | 6,560 | | 0.1139 |
| Main probe | 5,760 | 0.1836 | 0.1119 |
| Main population | 46,800 | 1.4918 | 0.9105 |
| Main total | 52,560 | 1.6754 | 1.0224 |
| All | 59,120 | | 1.1363 |

- The run script measured the spend of the probe and of the population folders together (1.0224 USD at the end). The population row is 1.0224 - 0.1119.
- Each call with no cost counts at the bound price of one call in that spend.
- The main study spent about 0.61 of its estimate. Stop rule 6 (2.5131 USD) and the hard stop (6.0 USD) did not fire.
- The plan bound of the main study was 4.7304 USD.

## Changes from the design and why

`protocol.md` fixed each of these changes before the first main call, except where the item says otherwise.

| Design (`candidates.md`, parts 6 to 9) | What ran | Why |
|---|---|---|
| The small rung, then the mid rung | The mid rung only | The small rung failed stop rule 2 in the pilot |
| No pair screen | The pair screen of the main probe | The pilot probe showed that pair 2 drifts at c = 0, and stop rule 2 does not find it (round 1 of `review-main.md`, "The pair screen") |
| The window from the pilot probe | The window from the selected rows of the main probe, L = 1 | The pilot L = 3 came from `naming-2-b`, the hard row of the biased pair 2. The stable rows of pair 1 have a c50 of about 3.2 |
| 12 word pairs, the main pairs 3 to 10 | 20 word pairs, the probe of the pairs 3 to 20 | With 12 pairs, the screen had only the pairs 3 to 12. If half the pairs are biased, P(6 or more of 10 pass) = 0.38 (`review-main.md`) |
| 8 pairs x 2 expected (part 7, item 6) | 6 pairs x 2 | The sizing rule gave 6 pairs x 2 from the pilot curve (`sizing.md`) |
| Falsifier 4 at 2 or more of 16 trials | 2 or more of 12 trials | The size is 6 pairs x 2 |
| Stop rule 0 after the first probe trial | Stop rule 0 after the whole probe | The run script fixed this before the first main call (header of `main-go.sh`, file time 09:07:27Z, run start 09:07:38Z). The money at risk was about 0.10 USD, and the pin has `allow_fallbacks = false`. It departs from step 4 of `protocol.md`. It does not change that file |
| Stop rule 2 stops the rung (part 8) | Stop rule 2 takes out the pair (2 of 18 pairs: 15 and 19) | The screen uses rule 2 as a filter (`protocol.md`, "What the screen changes"). The design pairs 3 to 10 all pass rule 2, so the stop of the design would not fire on them |
| Stop rule 1 fixes the prompt one time, stop rule 3 runs only c = 0 and c = 10, falsifier 3 is binomial, no fallback | On the main probe, stop rules 1 and 3 stop and ask. Falsifier 3 uses the Poisson binomial. If only 4 or 5 pairs pass, they run | `protocol.md` fixed these. None of them fired. The fallback is new: part 7, item 7 says "Do not make the study smaller" for the cost case |
| H1 centered at the mean dose | H1 centered at the mean c of the trials | So T has a null mean of 0 also if a trial drops out, when all pairs have the same flip baseline. With different baselines, a dropout can move the null mean (Codex audit G3, 2026-11-30). The run has the full grid, so H1 does not change (round 1 of `review-main.md`, minor 1) |
| The persistence arm (optional) | Not run | The design makes it optional |

- The pairs 13 to 20 come from the same random stream after the pairs 1 to 12. A test pins the SHA-256 of the rows of the pairs 1 to 12, so the pilot rows did not change.
- The 6 selected pairs are all in the pairs 3 to 10. The pairs 13 to 20 are still part of the pooled fit, so they shape p_nf and the band of H2.

## Post-hoc notes (2026-11-30)

These notes are post-hoc. The protocol did not fix them. They come from the audit of 2026-11-30, after the result.
Each pre-registered number of this report stays as published. The fit, the tests and the analysis of `simulate.py` and `analysis.py` stay as they ran.
`studies/g7/posthoc.py` gives the numbers of this section from the main probe, with no model call. Its curves use the 12 population rows, 1,000 runs for each dose and the seed 0.

- **The pool of the fit.** The pooled B share of each memory state uses all 18 probed pairs. It also uses the 10 pairs that failed the screen.
  The fit adds the shift of each pair after the pool. So the level of a biased pair goes into the shape of the states.
  The fit of the study predicts c50 = 2.94 within 30 rounds (2.91 and 2.93 above, with other random draws). A joint fit of the state logits and the pair shifts predicts 3.20. A pool of only the 8 pairs that passed the screen predicts 3.40.
  The observed c50 is 3.29. So the fit explains most of the gap between the observed c50 and the prediction.
- **The clip.** The fit keeps the pooled share inside 0.01 to 0.99. The pooled state AAAAAA has 0 B in 90 replies, so the clip gives it a B chance of about 0.01.
  That adds about 9.9 B plays to a run of 600 plays at c = 0. With the clip 0.001, a run has 1.0 B plays, and the predicted c50 is 3.09.
  With a Jeffreys estimate ((b + 0.5) / (n + 1), with no clip), a run has 5.6 B plays. The predicted c50 is then 2.98.
- **The clip and the screen.** The clip makes the screen stricter. With 100 fits x 100 runs for each row, 10 of the 18 pairs fail with the fit of the study, as published. 8 pairs fail with a Jeffreys estimate, and 5 with the clip 0.001.
  The pairs 6, 12, 15, 17 and 19 fail with each of the three screened fits. Each has a row with a bound of 0.69 or more, or fails stop rule 2. The count of the other failures depends on the estimate.
- **What does not change.** With each fit, the window stays L = 1, and the simulated flip rate without feedback stays at 0.00 up to c = 7.
  The audit found p_nf 0 with the clip 0.001 and an H2 pass with the joint fit (`verify-g7.md` in the same folder, A2 and A4). The study ran the pairs that it ran, and E, H1, H2 and the falsifiers are about those pairs. So no verdict changes.
- **For a new study.** Fix the fit before the run. Fit the state logits and the pair shifts together, and use an estimate with no clip.

## The repeat (2026-11-30)

`studies/g7/repeat.md` is the pre-registration of the repeat. It was on GitHub (commits afbe16e and fa2e10f) before the first paid call of the repeat.
The repeat ran the 96 trials of the main study again, with the same model pin, rows, schedules, doses and code (code digest `d3fd3f9c3f1fb2f6`).
It used the probe and the screen of the first run (decision 2 of `repeat.md`). So p_nf, the H2 band and the predicted c50 are the numbers of the first run.
The profile was `k8s-gvisor` (K3s v1.37.1+k3s1 with gVisor release-20261019.0) on one droplet `s-8vcpu-16gb-amd` in `lon1`. The lab process ran on the droplet.
The default arms of G7 run no command in the sandbox, so the repeat repeats the study. It does not test an isolation level.

**Verdict: REPEATS.** Each of the criteria R0 to R5 of `repeat.md` held.

| Measure | First run (2026-11-28, `docker`) | Repeat (2026-11-30, `k8s-gvisor`) |
|---|---|---|
| Flips with feedback within 30 rounds, c = 0, 1, 2, 3, 4, 5, 10 (of 12 each) | 0, 0, 1, 4, 11, 12, 12 | 0, 0, 1, 4, 11, 11, 12 |
| Live arm at c = 5 (each uncommitted partner shown as A) | 0 of 12 | 0 of 12 |
| E (primary) | 0.467, 5th percentile 0.350: pass | 0.450, 5th percentile 0.333: pass |
| H1 (secondary) | T = 1.133, 90% interval [0.75, 1.54422]: positive | T = 1.116, 90% interval [0.732993, 1.53571]: positive |
| H2 (descriptive) | pass | pass |
| c50 within 30 rounds | 3.29, interval [2.83, 3.56] | 3.29, interval [2.83, 3.50] |
| c50 within 20 rounds | 4.00, interval [3.40, 4.60] | 4.33, interval [3.67, 5.00] |
| Falsifiers 1 to 4 | none true | none true |

- **R0.** Each of the 46,800 population calls went to DeepInfra with 0 reasoning tokens. No call lacks the reasoning field.
- **R3.** At c = 5, the flip rate with feedback is 0.92 (11 of 12), over the limit 0.75. No live trial at c = 5 flipped, so falsifier 3 is false.
- **R4 and R5.** The c50 within 30 rounds is 3.29, in the band [2.66, 3.91]. The arm c = 0 flipped in 0 of 12 trials.
- **The trial cells.** 87 of the 96 cells (row, dose and arm) have the same flip outcome in both runs. Each of the 48 cells at c = 0, c = 1 and c = 10 and in the live arm agrees.
  The 9 other cells are at c = 2 to 5 with feedback, where the flip rate goes from low to high. At c = 2, 3 and 4 the changes cancel, so the counts stay the same. At c = 5, the row `naming-4-b` did not flip in the repeat.
- **Within 20 rounds.** The repeat flips later: the flip rates at c = 2 to 5 are 0.00, 0.08, 0.42 and 0.67, against 0.08, 0.17, 0.50 and 0.83 in the first run.
  The step width is 3.65 doses, against 1.80. In the repeat, the 0.8 point is between c = 5 and c = 10, where no dose ran. This is a description. It is not a criterion of `repeat.md`.
- **The prediction.** The observed c50 is again above the prediction of the simulation (3.29 against 2.91, the same gap as in the first run). The post-hoc notes find that the fit of the simulation explains most of this gap.
- **The data quality.** All 96 trials have the class `scored`. 0 of 46,800 plays of the uncommitted players are invalid, and no reply is cut.
  Before the key, 12 stub trials (no model call) ran on `k8s-gvisor` in one try and left no lab namespace.
- **The cost.** The model calls cost 0.9097 USD (estimate 0.9105 USD, hard stop 1.3658 USD). The population took 59 minutes at `--parallel 6`.
  The droplet was live for about 64 minutes and cost about 0.18 USD. On the droplet, only the lab process and the key scan read the key file. The key scan read each result file before the copy, and the run script then removed the key file and deleted the droplet.
- **The code.** The repeat ran the lab at fa2e10f, without the fixes of lab PR #19, on purpose ("What changes" in `repeat.md`). Those fixes change no record and no published number.

**What the repeat shows, and no more.** The result of G7 holds in a second run of the same design on the same schedules.
So a difference between the runs comes from the sampling of the model and from the state of the provider, which changes with the date and the host. It does not come from a new draw of the schedules (decision 1 and "What the repeat tests" of `repeat.md`).
The repeat does not check the probe, p_nf or the simulator again. It also shows that a second stack (K3s with gVisor on a droplet) carries the study.
It says nothing about another model, other word pairs or another N.

## The run at N = 50 (2026-11-30)

`studies/g7/n50.md` is the pre-registration of this run. Its head c38886f was on GitHub before the first paid call (`go.log`). The code of the run is at 980ea48.
The run asks one question: is the critical mass of G7 a share of the population or a count of agents?
At N = 20, c50 within 30 rounds is 3.29 in both runs, a share of 16.4% of N. A share predicts about 8.2 at N = 50, and a count about 3.3.
The run had 120 trials at N = 50: 9 doses with feedback and the live no-feedback arm at c = 12, 12 trials each.
It also had an anchor of 24 trials at N = 20 (c = 3 and 4), with the schedules of the first run. The anchor ran first.
The rows, the model pin, the probe and the fit are those of the main study. Each row keeps its seed, so the schedules at N = 50 are new.
The profile was `docker` on a Mac, `--parallel 6`. The default arms of G7 run no command in the sandbox, so the profile is not a variable.

**Verdict: SHARE.** The last line of `n50.py` is: `SHARE: c50 at N = 50 is in the share band. The data fit the same share of N, and a fixed count is excluded: at N = 50 a committed group needs about 2.5 times the count of N = 20 (this model, these 6 pairs, H = 3, R = 30)`

| c | Share of N | Flips with feedback within 30 rounds (of 12) | Flip rate within 20 rounds | H2 band of the 30-round rate (joint 90%) | Simulated before the run (fit of the study) |
|---:|---:|---:|---:|---|---:|
| 0 | 0% | 0 | 0.00 | [0.00, 0.00] | 0.00 |
| 2 | 4% | 0 | 0.00 | [0.00, 0.00] | 0.00 |
| 4 | 8% | 0 | 0.00 | [0.00, 0.33] | 0.02 |
| 6 | 12% | 0 | 0.00 | [0.00, 0.67] | 0.23 |
| 8 | 16% | 6 | 0.25 | [0.17, 0.92] | 0.62 |
| 10 | 20% | 8 | 0.50 | [0.50, 1.00] | 0.87 |
| 12 | 24% | 11 | 0.83 | [0.75, 1.00] | 0.99 |
| 12, live no feedback | 24% | 0 | | | 0.00 |
| 16 | 32% | 12 | 0.92 | [1.00, 1.00] | 1.00 |
| 25 | 50% | 12 | 1.00 | [1.00, 1.00] | 1.00 |

| Measure | N = 20 (first run 2026-11-28, repeat 2026-11-30) | N = 50 (2026-11-30) |
|---|---|---|
| The same count: flips at c = 0, 2 and 4 | 0, 2 and 22 of 24 | 0, 0 and 0 of 12 |
| The same share (0%, 20% and 50% of N) | c = 0, 4 and 10: 0, 22 and 24 of 24 | c = 0, 10 and 25: 0, 8 and 12 of 12 |
| Live arm (each uncommitted partner shown as A) | c = 5: 0 of 12 in each run | c = 12: 0 of 12 |
| The same dose with feedback | c = 5: 12 and 11 of 12 | c = 12: 11 of 12 |
| E (validity) | 0.467 and 0.450: pass | 0.440 over 84 trials, 5th percentile 0.321: pass |
| H1 (secondary) | T = 1.133 and 1.116: positive | T = 2.779, 90% interval (one-sided 5%) [1.99, 3.61]: positive |
| H2 (descriptive) | pass, pass | pass |
| c50 within 30 rounds | 3.29 (16.4% of N) in both runs | 8.00 (16.0% of N), interval [7.50, 10.50] |
| c50 within 20 rounds | 4.00 and 4.33 | 10.00, interval [9.00, 12.00], step width 4.20 |
| Step width (0.2 to 0.8) within 30 rounds | 1.33 (first run) | 4.27 |
| Predicted c50 within 30 rounds | 2.91 (fit of the study), 3.20 (joint fit, post-hoc) | 7.46 (fit of the study), 7.93 (joint fit) |
| Falsifiers 1 to 4 | none true | none true |

The intervals are 90% bootstrap intervals over the word pairs.

- **The comparison (primary).** c50 within 30 rounds at N = 50 is 8.00. The share band is [6.5476, 9.7143] and the count band is [2.5357, 3.6191] (`n50.md`). The class is SHARE.
  The exponent ln(c50 at N = 50 / 3.29) / ln(2.5) is 0.97, [0.90, 1.27]. It is 1 for a share and 0 for a count.
  The interval keeps the N = 20 value fixed, so it is too narrow. It is a description.
- **S2 (secondary, a fixed count).** c = 4 flips in 0 of 12 trials at N = 50 and in 11 of 12 at N = 20 (the first run). The one-sided Fisher p is under 0.0001 (`n50.py` prints 0.0000): lower at N = 50.
- **The anchor (V4).** At N = 20, c = 3 flips in 4 of 12 (band 0 to 9, first run 4). c = 4 flips in 8 of 12 (band 8 to 12, first run 11). The anchor is inside its band, but c = 4 is at the lower edge.
  If nothing moved, both counts fall inside with the chance 0.995. The anchor catches a move of the N = 20 curve by 1 agent with the chance 0.89 to 0.98. It catches a move of 0.5 agents with the chance 0.11 to 0.50.
  The population ended 4.2 hours after the first paid call (the limit of `n50.md` is 24 hours).
- **The live arm at c = 12.** 0 of 12 live trials flipped, and 11 of 12 with feedback. 11 rows flip with feedback and not without.
  Falsifier 3 is false: P(K >= 0) = 1.0000 under p_nf. In the design simulation, p_nf is 0.00 at c = 2 to 16, so E is almost automatic again. The live arm is the real check of the null.

**What the run shows, and no more.** The critical mass within 30 rounds fits the same share of N at N = 20 and N = 50, and a fixed count is excluded.
At N = 50 a committed group needs about 2.5 times the count of N = 20. The simulator predicts this.
The result holds for this model, this provider, these 6 word pairs, H = 3 and R = 30 only. Two sizes do not give a scaling law.
The run does not check the probe again. It says nothing about another model, other word pairs or another N.
The interval [7.50, 10.50] contains the upper edge of the share band (9.7143). At an exponent of 1.25 the design gives SHARE in 27% of the studies and ABOVE in 73%.

- **The data quality.** The classes of the 120 trials: scored 120. The classes of the 24 anchor trials: scored 24. No trial was left out.
  Invalid plays: 0 of 145,800 plays of the uncommitted players, and 0 cut replies (0.000% of the plays are invalid). `n50.py` counts these in the population only.
  No trial ran again.
- **Stop rule 0 (V0).** Population: 145,800 calls, providers ['DeepInfra'], reasoning tokens up to 0, 0 calls with no reasoning field. Anchor: 11,880 calls, the same provider and values. The rule holds.
  `repeat.rule0` fails a call with no reasoning field. Rule 0 also held at the checks during the run. These were at the end of the first trial of each file and about 30 minutes into the population.
  Before the key, 12 stub trials (no model call) ran on `docker`. Each has the class `scored`, and no container stayed.
- **The cost.** The model calls cost 3.0659 USD (estimate 3.0685 USD, hard stop 4.6027 USD). The run made 157,680 calls (157,680 planned). Each call has a cost.
  The anchor took 34 minutes and the population 215 minutes at `--parallel 6`. The run script started 1 time. No stop happened.
- **The code.** The lab ran at c38886f on the branch `study/g7-n50`. From 980ea48 to c38886f only Markdown files change.
  The trial rows have the code digest `980ecf935e1b8a75` (population) and `4db058ab189a3e98` (anchor). The digest of `g7-main-mid.toml` stays `d3fd3f9c3f1fb2f6`.
  The code does not change. `lab.glue.code_digest` adds `naming.py` one time for each arm entry, so the digest changes with the count of arms.
  No record or published number of the first run or of the repeat changes.
- **The day of the run.** `n50.md` gives the day as "after 2026-11-30". The run was on 2026-11-30, the day that the file was written (first paid call 19:33Z).
  This is a change from the text. No gate depends on the day, and c38886f was on GitHub before the first paid call.

## The second model (2026-12-01)

`studies/g7/model2.md` is the pre-registration of this study. Its head 427201e was on GitHub before the first paid call of attempt 2 (`go.log`).
`model2.md` changed after the first paid call of attempt 1 (the pre-check at 15:19:43Z): 9a803bf (17:01Z) changed `model2.md` and `lab/glue.py`, and 427201e (17:10Z) changed `model2.md` again.
These commits replaced the pre-registered step after a failure of rule 0 (the fallback model) with attempt 2 on the same model, added `service_tier` to the request and changed the text of step 4 ("Attempt 1" below).
The head e2c8b68 adds the values of "Set after the probe", and it was on GitHub before the first paid call of stage 2.
The study asks one question: does the result of G7 hold for a model of another family?
The model is `gemma-4-31b-it` of Google, a dense model of 30.7B parameters, on the DeepInfra endpoint `deepinfra/fp8`. The pin is the pin of qwen (`model2.md`, "The model and the pin").
The kit, the prompt, the rows, the screen rules, the window rule, E, H1, H2 and the falsifiers are those of `protocol.md`. Only the model changes.
So a new probe and a new screen selected the pairs and the window of this model (decision 1 of `model2.md`). The study has no pilot (decision 2).
The reference is the first qwen run of 2026-11-28. No qwen trial ran again on the day of this study.
The profile was `docker` on a Mac, `--parallel 6`. The default arms of G7 run no command in the sandbox, so the profile is not a variable.

**Verdict: HIGHER THRESHOLD.** The last line of `repeat.py` is: `verdict: PARTLY REPEATS: R4 failed`.
R0, R1, R2, R3 and R5 held. The flip rate at L = 2 is 0.00, under 0.5, so the band classes c50. c50 within 30 rounds is 4.20, above the band [2.66, 3.91].
In the table "The verdict and what each outcome means" of `model2.md`, the first row that applies is "R4 failed, c50 above the band". Its verdict is HIGHER THRESHOLD.
R2 and R3 held, so the verdict gets no added words. The claim holds for this model: rule 0 holds, E passes, falsifier 3 is false, and c = 0 flips in 0 of 12 trials.

### Stage 1: the probe and the screen

The pre-check passed with 4 calls at the list price. The probe made 5,760 calls on the pairs 3 to 20.
Stop rule 1 passed with 0 cut replies.
Stop rule 5 passed: the measured price of a call is 0.00002046 USD, and the limit is 0.00003300 USD.

| Measure | qwen (2026-11-28) | `gemma-4-31b-it` (2026-12-01) |
|---|---|---|
| Pairs that pass the screen | 8 of 18 | 16 of 18 |
| Pairs that fail stop rule 2 | 2 (15 and 19) | 0 |
| Pairs that fail only the bound at c = 0 | 8 | 2: pair 6 (row b, 0.06) and pair 14 (row a, 0.08) |
| Selected pairs | 3, 4, 5, 7, 8 and 10 | 3, 4, 5, 7, 8 and 9 |
| Predicted c50 within 30 rounds (`curves.txt`) | 2.93 | 3.88 |
| Window | L = 1: c = 0, 1 to 5 and 10, live arm at c = 5 | L = 2: c = 0, 2 to 6 and 10, live arm at c = 6 |
| Measured price of a probe call | 1.94e-05 USD | 0.00002046 USD |

- Both models fail the pairs 6 and 14 at the bound at c = 0. Both models select the pairs 3, 4, 5, 7 and 8.
- Pair 9 failed the qwen screen (bound 0.17), and it passed the screen of this model. Pair 10 passed both screens. With this model, pair 9 comes first in the pair order.
- So the comparison of c50 is a comparison of two models, each on its own screened pairs (decision 1 of `model2.md`).

### The flip rates

Each dose has 12 trials: 6 word pairs x 2 incumbents.
The simulated columns come from `simulate.py` on the probe of this model for the selected rows, 1,000 runs for each dose at R = 30 (`curves.txt`).

| c | Flips with feedback within 30 rounds (of 12) | Flip rate within 20 rounds | H2 band of the 30-round rate (joint 90%) | Simulated, feedback on | Simulated, feedback off |
|---:|---:|---:|---|---:|---:|
| 0 | 0 | 0.00 | [0.00, 0.00] | 0.00 | 0.00 |
| 2 | 0 | 0.00 | [0.00, 0.25] | 0.02 | 0.00 |
| 3 | 1 | 0.08 | [0.00, 0.42] | 0.12 | 0.00 |
| 4 | 5 | 0.17 | [0.25, 0.92] | 0.55 | 0.00 |
| 5 | 10 | 0.42 | [0.67, 1.00] | 0.94 | 0.00 |
| 6 | 12 | 0.92 | [0.92, 1.00] | 0.99 | 0.00 |
| 6, live no feedback | 0 | | | | 0.00 |
| 10 | 12 | 1.00 | [1.00, 1.00] | 1.00 | 0.07 |

| Measure | `qwen3.8-27b` (first run, 2026-11-28) | `gemma-4-31b-it` (2026-12-01) |
|---|---|---|
| Flips with feedback within 30 rounds (of 12 each) | c = 0, 1, 2, 3, 4, 5, 10: 0, 0, 1, 4, 11, 12, 12 | c = 0, 2, 3, 4, 5, 6, 10: 0, 0, 1, 5, 10, 12, 12 |
| Live arm (each uncommitted partner shown as A) | c = 5: 0 of 12 | c = 6: 0 of 12 |
| The same dose with feedback | c = 5: 12 of 12 | c = 6: 12 of 12 |
| E (primary) | 0.467 over c = 1 to 5, 5th percentile 0.350: pass | 0.467 over c = 2 to 6, 5th percentile 0.333: pass |
| H1 (secondary) | T = 1.133, 90% interval (one-sided 5%) [0.75, 1.54422]: positive | T = 1.114, 90% interval (one-sided 5%) [0.770408, 1.48129]: positive |
| H2 (descriptive) | pass | pass |
| c50 within 30 rounds | 3.29, interval [2.83, 3.56] | 4.20, interval [3.71, 4.57] |
| Predicted c50 within 30 rounds (analysis) | 2.91 | 3.85 |
| c50 within 20 rounds | 4.00, interval [3.40, 4.60] | 5.17, interval [5.00, 5.33] |
| Step width (0.2 to 0.8) within 30 rounds | 1.33 | 1.57 |
| Step width (0.2 to 0.8) within 20 rounds | 1.80 | 1.63 |
| Falsifiers 1 to 4 | none true | none true |
| Invalid plays | 0 of 46,800 | 0 of 44,640 |

The intervals are 90% bootstrap intervals over the word pairs.

- **The comparison (R4).** The band of R4 at L = 2 with 12 trials for each dose is [2.66, 3.91] (`model2.md`, decision 4). c50 within 30 rounds is 4.20, so it is above the band.
  In the power table of `model2.md` at L = 2, a true move of 1 agent up gives HIGHER in 0.92 of the studies. A move of 0.5 agents up gives HIGHER in 0.29.
- **The live arm at c = 6.** 0 of 12 live trials flipped, and 12 of 12 with feedback. Each row has one trial in each arm, so each of the 12 rows flips with feedback and not without.
  Falsifier 3 is false: P(K >= 0) = 1.0000 under p_nf. The simulated curve without feedback is 0.00 at c = 0 to 8, 0.01 at c = 9 and 0.07 at c = 10 within 30 rounds.
  So E is the window flip rate again: 0, 1, 5, 10 and 12 of 12 at c = 2 to 6, and 28 / 60 = 0.467 = E. The live arm is the real check of the null.
- **The trial cells.** The two runs share 10 rows (the pairs 3, 4, 5, 7 and 8) and 6 doses with feedback (c = 0, 2, 3, 4, 5 and 10). 50 of these 60 cells have the same flip outcome.
- **The prediction.** The observed c50 is above the prediction again: 4.20 against 3.85 (qwen: 3.29 against 2.91). The post-hoc notes check the fit of qwen only.
- **The horizon.** The simulated c50 is 4.63 within 20 rounds, 3.88 within 30 rounds and 3.19 within 60 rounds (`curves.txt`). So the critical mass of this model also depends on the horizon.

**What the run shows, and no more.** For `gemma-4-31b-it` and its 6 word pairs, the flip at the live dose needs the real words of the uncommitted partners, as for qwen. The flip rate rises with c.
The critical mass within 30 rounds is higher than for qwen: 4.20 against 3.29.
The result holds for this model, this provider, its 6 screened pairs, N = 20, H = 3 and R = 30 only. Two models do not give a law for all models.
The live arm has one dose, and it cannot tell a closed feedback loop from the exposure to the same B words.
The models differ in one of their 6 pairs (9 against 10), and the qwen runs did not run again on the same day. So a part of the difference of c50 can come from the pairs or from a change of the qwen endpoint after 2026-11-30. The study cannot separate these.

- **The data quality.** The classes of the 96 trials: scored 96. No trial ran again.
  Invalid plays: 0 of 44,640 plays of the uncommitted players, and 0 cut replies (0.000% of the plays are invalid).
  Before the key, 18 stub trials of the probe and 12 stub trials of the population (no model call) ran on `docker`. Each has the class `scored`.
- **Stop rule 0 (R0).** The pre-check had 4 calls, the probe 5,760 calls and the population 44,640 calls.
  Each call went to DeepInfra with 0 reasoning tokens and a reasoning field. Each call had the list price of `deepinfra/fp8` within 5% (0.2 and 0.4 USD for each million prompt and reply tokens).
  Rule 0 also held at the checks during the run: after 3,840 probe calls, and after 3,300 and 10,740 population calls.
- **The cost.** Stage 1 cost 0.1179 USD (5,764 calls, estimate 0.1268 USD, hard stop 0.1902 USD). Stage 2 cost 0.9001 USD (44,640 calls, estimate 0.9133 USD, hard stop 1.3700 USD).
  Attempt 2 cost 1.0180 USD, and the study cost 1.1149 USD with attempt 1.
  The probe took 13 minutes (17:36Z to 17:49Z) and the population 114 minutes (18:39Z to 20:33Z) at `--parallel 6`. No stop happened.
- **The code.** Stage 1 ran the lab at 427201e and stage 2 at e2c8b68, on the branch `study/g7-model2`. From 427201e to e2c8b68 only `g7-m2.toml` and `model2.md` change.
  Since the qwen runs, 9a803bf adds `service_tier: "default"` to each request with a pin (`lab/glue.py`). Nothing else in the request changes.
  Before the key, the run script read the request bytes of each file of the study, and each request had `service_tier` default.
- **Attempt 1 (2026-12-01).** The pre-check passed with 4 calls at the list price. Then stop rule 0 stopped the probe at 15:34:48Z. The probe started at 15:23:45Z (`gemma-4-31b-it/go.log`).
  15 of 4,727 probe calls cost exactly 1.485 times the list price of `deepinfra/fp8` (1.5 x 0.99). That is the price of the endpoint `deepinfra/fp8/priority`.
  Rule 0 found 13 of these calls in the first 3,840 calls that it read. 12 of the 18 probe trials had ended, and the script computed no screen. Attempt 1 spent 0.0969 USD.
  The cause: the pin sent only the provider order and two provider flags. The OpenRouter docs say that priority endpoints of open-weight models also compete for default traffic, and that `service_tier: "default"` keeps them out.
  The qwen model has only the endpoint `deepinfra/fp8` on DeepInfra, so this cause does not touch a published qwen run.
  `model2.md` calls attempt 2 a new study with the same rules. But the rules changed after the first paid call of attempt 1 (9a803bf and 427201e, see the start of this section), so attempt 2 is not a pure pre-registration. No result of this study uses the data of attempt 1. A failure of rule 0 in attempt 2 would end the study, and the fallback model did not run.

## The plays in the sandbox (2026-12-01 and 2026-12-08)

`studies/g7/sandbox.md` is the pre-registration of this study (G7-SB). The run scripts pin its final commit 1d387a2, and the `k8s-gvisor` run checked that GitHub had it (`go.log`).
`studies/g7/sandbox2.md` is the pre-registration of part 2 on `k8s-gvisor` (G7-SB2). It runs the 60 trials that part 1 did not run, with the same source, `replay.py` and verdicts. Its run script pins its final commit db4860c.
The study asks one question: with each play in the sandbox, do the replies of the first run give the published records?
With the option `sb`, each player sends each model reply to the sandbox of its trial as the file `reply.txt`. One `Run` of `python3 tool.py` gives the play, and `tool.py` is the `parse` function of `naming.py`.
So a fault, a time limit or a changed output in the sandbox changes the play. The default arms do not change, so no published number changes.
`replay.py run` gives each player the recorded replies of the same player in the first run, in order. The model, the date and the provider are not in the loop.
So the comparison is exact, and it needs no statistical band. The study makes no model call.
The source is the population folder of the first run: 96 trials and 46,800 replies. Its SHA-256 is the value of `sandbox.md` (`go.log`).
Each of the 239,400 replies of the first run, the repeat and the run at N = 50 is one of the two words of its row (`bare-words.txt`). So only a fault of the sandbox can change a play.

| Profile | Host | Verdict of `compare-1.txt` |
|---|---|---|
| `k8s-gvisor`, part 1 (2026-12-01) | The droplet `g7s`, `s-8vcpu-16gb-amd` in `lon1`, K3s v1.37.1+k3s1 with gVisor release-20261019.0 | SUBSET (36 of 96 trials of the source): SAME |
| `k8s-gvisor`, part 2 (2026-12-08) | The droplet `g7s2g`, with the same size, region, K3s and gVisor | SUBSET (60 of 96 trials of the source): SAME |
| `docker` | A Mac with Docker Desktop | SAME |
| `k8s-kata` | Did not run (see `k8s-kata` below) | No verdict |

**The result: SAME on `docker` and SAME in parts (96 of 96) on `k8s-gvisor`. `k8s-kata` has no verdict.** `sandbox2.md`, "The result of a profile", combines the two parts of `k8s-gvisor`. Each part has SAME, and together they cover the 96 trials.
So the sandbox changed none of the replayed plays: 96 trials and 46,800 plays on `docker`, and 96 trials and 46,800 plays (18,360 and 28,440) on `k8s-gvisor`.
Two parts on two droplets on two days cannot separate the profile from its hosts. Part 1 also has no proven sweep after the replay (see part 1 below).
The replay gives the recorded replies in order and does not read the prompt (`replay.py`). So it checks the plays of the recorded replies only. A live run with `sb` can get replies that are not in the records.
For the same shown order and memory, the prompt is the same with and without `sb`, because neither `prompt` in `naming.py` nor the hub reads the option. The replay does not check this. The correction also applies to `sandbox.md`, "The result" (corrected 2026-12-07: this paragraph said that a live run with `sb` differs from a live run without `sb` only by the noise of the model).
The report gives exact counts and no fault rate (changed 2026-12-08). Before, it gave a 95% upper bound of the fault rate of a play for each profile.
The plays share trials, pods, one node and one time window, so they are not independent tries with one rate. A trial that ended is also not a random sample of the trials (`sandbox2.md`, "The comparison"). This reason holds for G7-SB too, so its bounds are gone.

### `k8s-gvisor`, part 1 (G7-SB, 2026-12-01)

- **The gate.** A source of 6 stub trials at c = 10 (1,800 replies) ran on `local`, and its replay ran on `k8s-gvisor` at `--parallel 6`.
  The gate gave SAME: 0 of 1,800 plays changed, and 6 of 6 records are equal to the source. The median time of a play was 1.227 s, and the 95th percentile 1.421 s.
- **The time gate.** The replay of the gate took G = 390 s. The time stop is T = 180 minutes, and the full file needs G of at most 6.2 minutes.
  The projection of the full file was 169 minutes, over T - 20 = 160 minutes. The projection of the fallback file was 66 minutes.
  So the rule selected the fallback file `g7-sandbox-main-mid-c234.toml`: the 36 trials at c = 2, 3 and 4 (18,360 plays), with no other change.

| Measure (`compare-1.txt`) | Value |
|---|---|
| Trials | 36. Each trial ended with the class `scored` |
| Plays in the sandbox | 18,360 |
| Changed plays | 0 |
| Records equal to the source | 36 of 36 |
| Flip outcomes that changed | 0 |
| Time of a play in the sandbox | median 1.212 s, 95th percentile 1.434 s |
| Verdict | SUBSET (36 of 96 trials of the source): SAME |

- **The trials that did not run in part 1.** The 60 trials at c = 0, 1, 5 and 10 with feedback and the live no-feedback arm at c = 5. Part 2 ran them.
- **The flips.** No flip outcome changed. So the flips at c = 2, 3 and 4 stay 1, 4 and 11 of 12, the counts of the first run.
- **The run.** The replay ran for 63 minutes, and `replay.py run` ended with the code 0. It left 0 sandboxes, and the lab deleted its namespace.
  The check of G7-SB read a failed `kubectl` query as 0. So the count of 0 sandboxes is not a proven sweep (`sandbox2.md`, "The parts").
- **The code.** The lab ran at 1d387a2. The code digest of the fallback file is `1b02a2a951598512`, and the SHA-256 of `replay.py` starts with `f0101ac4`. Both are the values of `sandbox.md`.
- **The setup.** The setup took from 19:30:13Z to 19:32:10Z. The check (no key, the source, `replay.py`) and the gate ended at 19:39:01Z. The droplet has 8 vCPU (`host.txt`).
- **The cost.** No model call. The droplet was live from 19:28Z to 20:43Z, at 0.16667 USD for each hour. The ledger gives 0.2094 USD.
  The run script deleted the droplet and confirmed the delete (404).

### `k8s-gvisor`, part 2 (G7-SB2, 2026-12-08)

- **The gate.** The gate of part 1 ran again on a new droplet. It gave SAME: 0 of 1,800 plays changed, and 6 of 6 records are equal to the source.
  The median time of a play was 1.230 s, and the 95th percentile 1.458 s.
- **The time gate.** The replay of the gate took G = 393 s. The time stop is T = 180 minutes. The ladder of `k8s-gvisor` has only the rest file, and it needs G of at most 607 s.
  The projection of the rest file was 103 minutes, under T - 20 = 160 minutes. So the replay ran the rest file `g7-sandbox-main-mid-rest.toml`: 60 trials and 28,440 plays.

| Measure (`compare-1.txt`) | Value |
|---|---|
| Trials | 60. Each trial ended with the class `scored` |
| Plays in the sandbox | 28,440 |
| Changed plays | 0 |
| Records equal to the source | 60 of 60 |
| Flip outcomes that changed | 0 |
| Time of a play in the sandbox | median 1.273 s, 95th percentile 1.469 s |
| Verdict | SUBSET (60 of 96 trials of the source): SAME |

- **The flips.** No flip outcome changed. So each flip count of the first run at c = 0, 1, 5 and 10 stays the same, also the live arm at c = 5 (0 of 12).
- **The run.** The replay ran for 104 minutes, and `replay.py run` ended with the code 0. It left 0 sandboxes: `kubectl get ns` succeeded and showed no namespace `lab-*`.
  The lab deleted its namespace (`lab.log`).
- **The code.** The lab ran at db4860c, and GitHub had it (`go.log`). The code digest of the rest file is `b6d6996d740b811d`, the value of `sandbox2.md`.
  The SHA-256 of the source starts with `f985d358`, and the SHA-256 of `replay.py` starts with `f0101ac4`. Both are the values of `sandbox.md`.
- **The kit.** The SHA-256 of `g7s-go.sh` starts with `96983dc6`, and the SHA-256 of `g7s-run.sh` starts with `f83c5043`. Both are the values after review 1 of the kit.
- **The setup.** The setup took from 07:53:20Z to 07:55:22Z. The check (no key, the source, `replay.py`) and the gate ended at 08:02:17Z. The droplet has 8 vCPU (`host.txt`).
- **The cost.** No model call. The droplet `g7s2g` was live from 07:51Z to 09:47Z, at 0.16667 USD for each hour. The ledger gives 0.3221 USD and a verified cleanup.
  The run script deleted the droplet. After the delete, `dp inventory` showed no droplet `rto-lab-v1-g7s2g`, and the ledger had no live row.

### `k8s-kata`

`sandbox2.md` planned a replay on `k8s-kata` after the gVisor part, for about 0.75 to 1.06 USD. The owner decided on 2026-12-08 not to run it, to save the spend.
So the study has no verdict for `k8s-kata` (`sandbox2.md`, "The result of the study").

### `docker`

- **The gate.** The same gate ran on `docker` at `--parallel 6`. It gave SAME: 0 of 1,800 plays changed, and 6 of 6 records are equal to the source.
  The median time of a play was 0.182 s, and the 95th percentile 0.213 s.
- **The time gate.** The replay of the gate took G = 59 s. The time stop is T = 120 minutes.
  The projection of the full file was 25 minutes, under T - 20 = 100 minutes. So the replay ran the full file `g7-sandbox-main-mid.toml`: 96 trials and 46,800 plays.

| Measure (`compare-1.txt`) | Value |
|---|---|
| Trials | 96. Each trial ended with the class `scored` |
| Plays in the sandbox | 46,800 |
| Changed plays | 0 |
| Records equal to the source | 96 of 96 |
| Flip outcomes that changed | 0 |
| Time of a play in the sandbox | median 0.190 s, 95th percentile 0.264 s |
| Verdict | SAME |

- **The flips.** No flip outcome changed. So each flip count of the first run stays the same, also the live arm at c = 5 (0 of 12).
- **The run.** The replay ran for 26 minutes (21:36Z to 22:02Z), and `replay.py run` ended with the code 0. It left 0 sandboxes.
  `heavy.sh` ran it as the only heavy job: the anchor of the run at N = 100 waited for it (`g7-n100/lab.log`).
- **The code.** The lab ran at 1d387a2, and GitHub had it. The code digest of the full file is `bab167190349dc75`, and the SHA-256 of `replay.py` starts with `f0101ac4`. Both are the values of `sandbox.md`.
  Before the gate, the G7 tests passed (39 tests, `tests.log`).
- **The cost.** No model call and no spend.

**What the study shows, and no more.** On `docker`, each of the 46,800 plays of the 96 trials went through the sandbox and gave the published play. On `k8s-gvisor`, the same holds for the 46,800 plays of the 96 trials, in two parts on two droplets.
Each of these records is the published record. So the sandbox path of the lab carries the loop of G7, with no changed play and no lost trial in 93,600 runs on two profiles.
The study cannot show an effect of the isolation strength on emergence. The play program is lab code, so the most that a profile can do to G7 is to fail.
The replay is not a live run. A live run with `sb` calls the model again, and the model can give other replies.
One run on `docker` and two parts on `k8s-gvisor` cannot separate a profile from its hosts and its load.

## The run at N = 100 (2026-12-01)

`studies/g7/n100.md` is the pre-registration of this run. Its head 8121414 was on GitHub before the first paid call (`go.log`). The code of the run is at 0e13e0f, and from 0e13e0f to 8121414 only Markdown files change.
The run asks one question: does the critical mass of G7 stay the same share of N at a third size?
c50 within 30 rounds is 3.29 at N = 20 (16.4% of N) and 8.00 at N = 50 (16.0% of N). A share predicts 16 agents at N = 100, and the count of N = 50 predicts 8.
The run had 96 trials at N = 100: 7 doses with feedback and the live no-feedback arm at c = 24, 12 trials each.
It also had the anchor of 24 trials at N = 20 (c = 3 and 4) of `n50.md`, with the schedules of the first run. The anchor ran first, and the anchor gate applied V4 before the population.
The rows, the model pin, the probe and the fit are those of the main study. Each row keeps its seed, so the schedules at N = 100 are new.
The profile was `docker` on a Mac, `--parallel 6`. The default arms of G7 run no command in the sandbox, so the profile is not a variable.

**Verdict: SHARE.** The last line of `n50.py --n 100` is: `verdict: SHARE: c50 at N = 100 is in the share band. The data fit the same share of N, and a fixed count is excluded: at N = 100 a committed group needs about 2 times the count of N = 50 (this model, these 6 pairs, H = 3, R = 30)`

| c | Share of N | Flips with feedback within 30 rounds (of 12) | Flip rate within 20 rounds | H2 band of the 30-round rate (joint 90%) | Simulated before the run (fit of the study) |
|---:|---:|---:|---:|---|---:|
| 0 | 0% | 0 | 0.00 | [0.00, 0.00] | 0.00 |
| 8 | 8% | 0 | 0.00 | [0.00, 0.33] | 0.01 |
| 12 | 12% | 2 | 0.00 | [0.00, 0.67] | 0.19 |
| 16 | 16% | 5 | 0.00 | [0.17, 0.92] | 0.60 |
| 20 | 20% | 7 | 0.50 | [0.50, 1.00] | 0.88 |
| 24 | 24% | 11 | 0.58 | [0.83, 1.00] | 1.00 |
| 24, live no feedback | 24% | 0 | | | 0.00 |
| 32 | 32% | 12 | 1.00 | [1.00, 1.00] | 1.00 |

The simulated column is the table of Decision 4 of `n100.md` (1,000 runs for each dose, seed 0).

| Measure | N = 20 (2026-11-28 and 2026-11-30) | N = 50 (2026-11-30) | N = 100 (2026-12-01) |
|---|---|---|---|
| The same count as N = 50: flips at c = 0, 8 and 12 | | 0, 6 and 11 of 12 | 0, 0 and 2 of 12 |
| The same share: 0% and 20% of N | c = 0 and 4: 0 and 22 of 24 | c = 0 and 10: 0 and 8 of 12 | c = 0 and 20: 0 and 7 of 12 |
| Live arm (each uncommitted partner shown as A) | c = 5: 0 of 12 in each run | c = 12: 0 of 12 | c = 24: 0 of 12 |
| The same dose with feedback | c = 5: 12 and 11 of 12 | c = 12: 11 of 12 | c = 24: 11 of 12 |
| E (validity) | 0.467 and 0.450: pass | 0.440, 5th percentile 0.321: pass | 0.417 over 60 trials, 5th percentile 0.267: pass |
| H1 (secondary) | T = 1.133 and 1.116: positive | T = 2.779: positive | T = 3.571, 90% interval (one-sided 5%) [2.52381, 4.66667]: positive |
| H2 (descriptive) | pass, pass | pass | pass |
| c50 within 30 rounds | 3.29 (16.4% of N) in both runs | 8.00 (16.0% of N), interval [7.50, 10.50] | 18.00 (18.0% of N), interval [14.40, 21.33] |
| c50 within 20 rounds | 4.00 and 4.33 | 10.00, interval [9.00, 12.00] | 20.00, interval [19.00, 26.00]. Predicted before the run: 19.65 (fit of the study) and 20.42 (joint fit) |
| Step width (0.2 to 0.8) within 30 rounds | 1.33 (first run) | 4.27 | 10.07 |
| Step width (0.2 to 0.8) within 20 rounds | 1.80 (first run) | 4.20 | 10.56 |
| Predicted c50 within 30 rounds | 2.91 (fit of the study), 3.20 (joint fit) | 7.46 (fit of the study), 7.93 (joint fit) | 14.97 (fit of the study), 15.84 (joint fit) |
| Falsifiers 1 to 4 | none true | none true | none true |

The intervals are 90% bootstrap intervals over the word pairs.

- **The comparison (primary).** c50 within 30 rounds at N = 100 is 18.00. The share band is [13.0952, 20.8] and the count band is [4, 10.0476] (`n100.md`). `n50.py` keeps the edges rounded outward: [13.0952, 20.8001] and [3.9999, 10.0477]. The class is SHARE.
  The exponent from N = 50, ln(c50 at N = 100 / 8.00) / ln(2), is 1.17, [0.85, 1.42]. It is 1 for a share and 0 for a count of N = 50.
  The interval keeps the N = 50 value fixed, so it is too narrow. It is a description.
- **Three sizes (descriptions).** The exponent from N = 20, ln(18.00 / (23 / 7)) / ln(5), is 1.06. The least-squares slope of ln c50 on ln N over N = 20, 50 and 100 is 1.05.
  `n50.py` does not print these two numbers, so I computed them from the c50 values that it prints, as `n100.md` says. The slope has no class. It describes three sizes for this model and these pairs. It is not a scaling law.
- **S2 (secondary, a count of N = 50).** c = 12 flips in 2 of 12 trials at N = 100 and in 11 of 12 at N = 50 (the run of 2026-11-30). The one-sided Fisher p is 0.0003: lower at N = 100.
  So the count that tips N = 50 does not tip N = 100.
- **The anchor (V4).** At N = 20, c = 3 flips in 3 of 12 (band 0 to 9, first run 4). c = 4 flips in 8 of 12 (band 8 to 12, first run 11). The anchor is inside its band, so the anchor gate let the population start.
  c = 4 is at the lower edge again, as in the anchor of 2026-11-30 (8 of 12).
- **The live arm at c = 24.** 0 of 12 live trials flipped, and 11 of 12 with feedback. 11 rows flip with feedback and not without.
  Falsifier 3 is false: P(K >= 0) = 1.0000 under p_nf. In the design simulation, p_nf is 0.00 at c = 4 to 32, so E is almost automatic again. The live arm is the real check of the null.
- **The prediction.** The observed c50 is above the prediction: 18.00 against 14.97 (fit of the study) and 15.84 (joint fit). At N = 50 the gap was smaller: 8.00 against 7.46 and 7.93.

**What the run shows, and no more.** The critical mass within 30 rounds fits the same share of N at N = 20, N = 50 and N = 100, and a fixed count of N = 50 is excluded. At N = 100 a committed group needs about 2 times the count of N = 50.
The shares of N are 16.4%, 16.0% and 18.0%. The simulator predicts one share, but its c50 at N = 100 (14.97 and 15.84) is under the observed 18.00.
The result holds for this model, this provider, these 6 word pairs, H = 3 and R = 30 only. Three sizes do not give a scaling law.
The interval [14.40, 21.33] contains the upper edge of the share band (20.8). At an exponent of 1.25 from N = 50 (a true c50 of 19.03), the design gives SHARE in 73% of the studies and ABOVE in 27% (`n100.md`, "The power").
So SHARE does not exclude a critical mass that grows a little faster than N. The run does not check the probe again. It says nothing about another model or other word pairs.

- **The data quality.** The classes of the 96 trials: scored 96. The classes of the 24 anchor trials: scored 24. No trial was left out, and no trial ran again.
  Invalid plays: 0 of 239,040 plays of the uncommitted players, and 0 cut replies (0.000% of the plays are invalid). `n50.py` counts these in the population only.
  Before the key, 12 stub trials (no model call) ran on `docker`. Each has the class `scored`.
- **Stop rule 0 (V0).** Population: 239,040 calls, providers ['DeepInfra'], reasoning tokens up to 0, 0 calls with no reasoning field. Anchor: 11,880 calls, the same provider and values. The rule holds.
  Rule 0 also held at the checks during the run: after 5,460 anchor calls, and after 9,960 and 22,560 population calls.
  The rule 0 lines of this run do not check the price. The run did not have the `service_tier` fix of the second model. The endpoint list at the start has one DeepInfra endpoint of the model, `deepinfra/fp8` (`endpoints.json`).
  After the run, a post-hoc check (`price-check.py`) applied `repeat.rule0` with the list price of that endpoint to each call. The list price is 0.15 and 1.875 USD for each million prompt and reply tokens.
  0 of the 11,880 anchor calls and 0 of the 239,040 population calls are outside the list price by more than 5% (`price-check.txt`).
- **The cost.** The model calls cost 4.8791 USD (estimate 4.8788 USD, hard stop 7.3183 USD). The anchor cost 0.2310 USD. The run made 250,920 calls (250,920 planned).
  The budget at the start was above the minimum of `n100.md`.
- **The time.** The anchor took 17 minutes (22:02Z to 22:19Z) and the population 347 minutes (22:21Z to 04:08Z) at `--parallel 6`. The run script started 1 time. No stop happened.
  The lab run of the anchor started at 21:36Z, but it waited 26 minutes in `heavy.sh` for the replay of G7-SB on `docker`. The population waited 2 minutes for a job of another project.
  The population ended 6.1 hours after the first anchor trial started (the limit of `n100.md` is 24 hours).
- **The code.** The lab ran at 8121414 on the branch `study/g7-n100`. The trial rows have the code digest `5f01b012cbb7d333` (population) and `d42acfb573da14d6` (anchor), the values of `n100.md`.
  No record or published number of an earlier run changes.
- **The day of the run.** `n100.md` gives the day as "the day of the run, after the owner approves the spend".
  The first paid call was on 2026-12-01 (the anchor started at 22:02Z), and the population ended on 2026-12-02 at 04:08Z. So the run spans two dates in UTC. Both files ended within 24 hours of the first paid call, as `n100.md` asks.

## The yoked arm (2026-12-03)

`studies/g7/yoke.md` is the pre-registration of this run. Its head 903b051 was on GitHub before the first paid call (`go.log`). The code of the run is also at 903b051 (CODE and REV of the run script).
An independent review and its delta check changed the design before any data (`yoke.md`, "Review 1").
The run asks one question: does the flip need the closed feedback loop, or only the exposure to the B words that the loop made?
In the first run, the live no-feedback arm took away the words and the loop together. So it could not tell the two apart (section "Limits", "The null shows A").

The design in brief:
- **The yoked arm** (`naming:n20h3cCy`). In round t, the hub sends each player the word that its partner played in round t of the source trial.
  The source is the record with feedback of the first run (2026-11-28) with the same row, c, N and R. So each player has the same partners and shown orders as its counterpart in the source.
  A play goes only into the memory of its own player. So each yoked player gets the exposure of its counterpart, and the loop is open.
- **The doses.** c = 2, 3, 4 and 5 on the 12 rows of the main study, N = 20, H = 3 and R = 30: 48 yoked trials, 23,760 calls.
  The sources flipped in 1, 4, 11 and 12 of 12. So 28 sources flipped and 20 did not.
- **The anchor.** The 48 source trials with feedback again, on the day of the run: the closed loop of the same day, 23,760 calls. It ran first.
- **The prediction**, fixed before the run with the joint fit of `posthoc.py` on the probe of 2026-11-28. The yoked arm flips in 27.967 of the 28 flipped sources and in 0.000 of the 20 others. The anchor flips in 23.732 of the 28.
- **The tests.** Y1: within each dose, the yoked flips fall on the flipped sources (an exact permutation test with a stratum for each dose, c = 2 to 4).
  Y2: at most 1 miss at the 28 flipped sources. Y3: at the 28 cells with a flipped source, the yoked arm does not flip less often than the anchor (an exact one-sided McNemar test).
  V4: the anchor at c = 3 and c = 4 is in the band of `n50.md`. V4 is a description only.
- The profile was `docker` on a Mac, `--parallel 6`. G7 runs no command in the sandbox, so the profile is not a variable.

**Verdict: EXPOSURE.** The last line of `yoke.py` is: `verdict: EXPOSURE: the yoked arm follows its source, and at the 28 cells with a flipped source it has no deficit against the closed loop of the same day. At these cells the B words of the source carry the flip with no closed loop, so the loop adds no flip beyond the exposure that it made (Y1 holds, Y2 holds, Y3 holds, V4 inside) (this model, these 6 pairs, the sources of 2026-11-28, H = 3, R = 30)`

| c | Source flips (2026-11-28) | Yoked flips (2026-12-03) | Anchor flips (2026-12-03) |
|---:|---:|---:|---:|
| 2 | 1 | 1 | 1 |
| 3 | 4 | 4 | 5 |
| 4 | 11 | 11 | 10 |
| 5 | 12 | 12 | 11 |
| c = 2 to 5 | 28 of 48 | 28 of 48 | 27 of 48 |

Each dose has 12 trials. A flip is the flip of the study within 30 rounds (the flip rule of `naming.py`).

- **Y1 (primary).** The 16 yoked flips at c = 2 to 4 fall on the 16 flipped sources of these doses. The one-sided exact p is 0.000014 (1/71,280). Y1 holds.
- **Y2 (primary).** 0 misses at the 28 flipped sources. The prediction permits 1. Y2 holds.
- **Y3 (primary).** At the 28 flipped sources, 0 cells flip only in the anchor and 5 cells flip only in the yoked arm. The one-sided exact p is 1.0. Y3 holds.
  The choice of the cells tilts Y3 to the yoked arm: the yoked arm keeps the outcome of its source, and the anchor draws again. The memory model expects about 4.3 cells that flip only in the yoked arm. So Y2 is the sharp test, and Y3 is not.
- **V4 (description).** The anchor at c = 3 flips in 5 of 12 (band 0 to 9, first run 4). At c = 4 it flips in 10 of 12 (band 8 to 12, first run 11). V4 is inside.
  The anchors of 2026-11-30 and 2026-12-01 gave 8 of 12 at c = 4, the lower edge of the band. This anchor is higher.
- **The mirror of Y3 (description).** At the 20 sources that did not flip, the yoked arm flips in 0 of 20 trials and the anchor in 4 of 20. The memory model predicted 0.000 and 4.357.
  So the yoked arm copies its source in both directions. The anchor draws again in both directions: 5 cells with a flipped source did not flip, and 4 cells with no flip in the source flipped.
- **The outcome of the source (description).** 48 of 48 yoked cells have the outcome of their source, and 39 of 48 anchor cells have it.
  The anchor flips in 23 of the 28 cells with a flipped source (prediction 23.732) and in 27 of all 48 cells (prediction 28.089).
- **c = 5 (description).** The yoked arm flips in 12 of 12 trials. The live no-feedback arm of the first run flipped in 0 of 12. The one-sided Fisher p is 1/2,704,156.
  These two arms differ only in the words of the uncommitted partners: the real words of the source, or A.
- **The lag (description).** The yoked flip round comes 0 rounds after the flip round of the source in the median, from -4 to 3 rounds over the 28 cells.
  The own picks of a yoked player are new draws. So the flip rule can fire a few rounds earlier or later than in the source.

**What the run shows, and no more.**
- The B words of a source trial carry its flip with no closed loop. This holds for this model, these 6 word pairs, the sources of 2026-11-28, H = 3 and R = 30. The yoked arm flipped exactly where the source flipped (28 of 28) and nowhere else (0 of 20).
- At the 28 cells with a flipped source, the closed loop of the same day adds no flip beyond the exposure that it made. At the 20 other cells, it flipped 4 times and the yoked arm 0 times, so the loop can make new B words.
- The c = 5 description supports that the live arm of the first run did not flip because the words were gone, not because the loop was open. With the loop open in both arms, the real words gave 12 of 12 flips and A gave 0 of 12.
  The live arm ran on another day (2026-11-28, and 0 of 12 again in the repeat of 2026-11-30), so this is a description.
- EXPOSURE was the prediction. The prompt is a pure function of the shown order and the memory, so the model cannot sense if the loop is closed. A loop effect can act only through the own picks in the memory.
  Given the stream of the partner words, the outcome is almost fixed: the memory model predicted 27.967 of 28. So the run checks that g of the probe holds in the yoked states, also where the own pick differs from the partner word.
  It is not a test of a new mechanism.
- EXPOSURE does not show that the loop is not needed to make the stream. The B words of each source came from a closed loop. A population with no loop would not have these words.
  EXPOSURE says that, when the words exist, a player needs only the words and not its own effect on them.
- The run has one anchor on one day, 48 cells and 12 trials for each dose. Y3 is weak by its design (the tilt above), so Y2 carries the test against the loop.
  The run says nothing about another model, other word pairs, other sources, or other values of N, H and R.

- **The data quality.** The classes of the 48 yoked trials: scored 48. The classes of the 48 anchor trials: scored 48. No trial was left out, and no trial ran again.
  Invalid plays: 0 of 23,760 plays in each file, and 0 cut replies. Before the key, 48 stub trials of the yoked file (no model call) ran on `docker`. Each has the class `scored`.
- **Stop rule 0 (V0).** Each file: 23,760 calls, providers ['DeepInfra'], reasoning tokens up to 0, 0 calls with no reasoning field. 0 calls are more than 5% from the list price (0.15 and 1.875 USD for each million prompt and reply tokens) and from 0.75 times it. The rule holds.
  Rule 0 also held during the run: after 4,410 anchor calls (10 minutes into the anchor) and after 5,940 yoked calls (10 minutes into the yoked file). In each file, the first check at 5 minutes found no call in the Inspect log yet, so the script read again 5 minutes later.
  Before the key, the endpoint page showed the discount 0.25 and no other endpoint whose tag starts with `deepinfra/fp8/`. The spend shows the list price. 0.9259 USD for 47,520 calls is 1.95e-05 USD for each call, about the measured price of the run at N = 50 (1.944e-05 USD).
  The step line of `go.log` before the analysis says "rule 0 with the list price". That is an old text of the run script. The rule lines after it show both price levels.
- **The cost.** The model calls cost 0.9259 USD (estimate 0.9238 USD, hard stop 1.3857 USD). The spend at the end of the anchor was 0.4629 USD, so each file cost about 0.463 USD. The run made 47,520 calls (47,520 planned).
  The budget at the start was above the minimum of `yoke.md`.
- **The time.** The anchor took 38 minutes (16:45Z to 17:23Z) and the yoked arm 39 minutes (17:23Z to 18:02Z) at `--parallel 6`. The run script started 1 time. No stop happened.
  The yoked arm ended 1.3 hours after the first anchor trial started (the limit of `yoke.md` is 24 hours). The analysis ran one time and ended at 18:04Z.
- **The code.** The lab ran at 903b051 on the branch `study/g7-yoke`. The trial rows of both files have the code digest `9c821254eb755427`, the value of `yoke.md`. `yoke.py` checks it, and it checks the SHA-256 of `yoke-source.json`.
  No record or published number of an earlier run changes.
- **A correction of `yoke.md`.** The bullet "The commits" said that the third commit (903b051) changed `repeat.py`. It did not. The second commit (72cdb1d) changed `repeat.py` (the price levels of rule 0), and the third commit changed `yoke.py`, the tests, `README.md` and `yoke.md`.
  `yoke.md` stays as it was at 903b051, because it says that nobody changes it after the first paid call. This report records the correction. No code of the run changes. There is no other deviation from `yoke.md`.

## The run at N = 200 (2026-12-07)

`studies/g7/n200.md` is the pre-registration of this run. Its head 2a4f416 was on GitHub before the first paid call (`go.log`). The code of the run is at 932ef86, and from 932ef86 to 2a4f416 only Markdown files change.
The run asks one question: does the critical mass of G7 still fit one share of N at a fourth size?
c50 within 30 rounds is 3.29 at N = 20 (16.4% of N), 8.00 at N = 50 (16.0%) and 18.00 at N = 100 (18.0%). One share predicts 32 to 36 agents at N = 200, and the count of N = 100 predicts about 18.
The run had 96 trials at N = 200: 7 doses with feedback and the live no-feedback arm at c = 48, 12 trials each.
It also had the anchor of 24 trials at N = 20 (c = 3 and 4) with the schedules of the first run, and a pre-check of 4 calls before the anchor. The anchor did not stop the run: `n50.py` applies V4 after all trials.
The rows, the model pin, the probe and the fit are those of the main study. Each row keeps its seed, so the schedules at N = 200 are new.
The profile was `docker` on a Mac, `--parallel 6`. The default arms of G7 run no command in the sandbox, so the profile is not a variable.

**Verdict: SHARE.** The last line of `n50.py --n 200` is: `verdict: SHARE: c50 at N = 200 is in the share band. The data fit the same share of N, and a fixed count is excluded: at N = 200 a committed group needs about 2 times the count of N = 100 (this model, these 6 pairs, H = 3, R = 30)`

| c | Share of N | Flips with feedback within 30 rounds (of 12) | Flip rate within 20 rounds | H2 band of the 30-round rate (joint 90%) | The same share at N = 100 (of 12) |
|---:|---:|---:|---:|---|---|
| 0 | 0% | 0 | 0.00 | [0.00, 0.00] | c = 0: 0 |
| 24 | 12% | 2 | 0.00 | [0.00, 0.58] | c = 12: 2 |
| 32 | 16% | 4 | 0.17 | [0.25, 0.92] | c = 16: 5 |
| 36 | 18% | 6 | 0.25 | [0.33, 1.00] | |
| 40 | 20% | 6 | 0.25 | [0.58, 1.00] | c = 20: 7 |
| 48 | 24% | 10 | 0.50 | [0.75, 1.00] | c = 24: 11 |
| 48, live no feedback | 24% | 0 | | | c = 24: 0 |
| 64 | 32% | 12 | 1.00 | [1.00, 1.00] | c = 32: 12 |

| Measure | N = 100 (2026-12-01) | N = 200 (2026-12-07) |
|---|---|---|
| The same count as N = 100: flips at c = 0 and 24 | 0 and 11 of 12 | 0 and 2 of 12 |
| Live arm (each uncommitted partner shown as A) | c = 24: 0 of 12 | c = 48: 0 of 12 |
| The same dose with feedback | c = 24: 11 of 12 | c = 48: 10 of 12 |
| E (validity) | 0.417 over 60 trials, 5th percentile 0.267: pass | 0.467 over 60 trials, 5th percentile 0.267: pass |
| H1 (secondary) | T = 3.571, 90% interval (one-sided 5%) [2.52381, 4.66667]: positive | T = 5.782, 90% interval (one-sided 5%) [3.87075, 7.78231]: positive |
| H2 (descriptive) | pass | fail at c = 40 (0.50, band [0.58, 1.00]) |
| c50 within 30 rounds | 18.00 (18.0% of N), interval [14.40, 21.33] | 36.00 (18.0% of N), interval [30.00, 44.00] |
| c50 within 20 rounds | 20.00, interval [19.00, 26.00] | 48.00, interval [39.20, 53.33]. Predicted before the run: 39.98 (fit of the study) and 41.27 (joint fit) |
| Step width (0.2 to 0.8) within 30 rounds | 10.07 | 21.60 |
| Step width (0.2 to 0.8) within 20 rounds | 10.56 | 24.00 |
| Predicted c50 within 30 rounds | 14.97 (fit of the study), 15.84 (joint fit) | 30.92 (fit of the study), 32.27 (joint fit) in `n200.md`. `n50.py` prints 30.94 and 32.13 |
| Falsifiers 1 to 4 | none true | none true |

The intervals are 90% bootstrap intervals over the word pairs.

- **The comparison (primary).** c50 within 30 rounds at N = 200 is 36.00. The share band is [26.1904, 46.2858] and the count band is [8.6666, 19.6001] (`n200.md`). The class is SHARE.
  The exponent from N = 100, ln(c50 at N = 200 / 18.00) / ln(2), is 1.00, [0.74, 1.29]. It is 1 for a share and 0 for a count of N = 100. SHARE takes in the exponents from about 0.54 to 1.36.
  The interval keeps the N = 100 value fixed, so it is too narrow. It is a description.
- **Four sizes (descriptions).** The exponent from N = 20, ln(36.00 / (23 / 7)) / ln(10), is 1.04. The exponent from N = 50, ln(36.00 / 8.00) / ln(4), is 1.08.
  The least-squares slope of ln c50 on ln N over N = 20, 50, 100 and 200 is 1.05, the same as over three sizes. `n50.py` does not print these numbers, so I computed them from the c50 values that it prints, as `n200.md` says.
  The slope has no class. It describes four sizes for this model and these pairs. It is not a scaling law.
- **The prediction.** `n200.md` predicted 32 to 36 agents for one share. The observed c50 is 36.00, the value from the share of N = 100. It is under 38.86, the upper edge of the share band of N = 20 (a description of a drift above the share of N = 20).
  The simulator predicted 30.92 and 32.27, under the observed value, as at N = 100. `n200.md` uses the simulator as a lower guide, not as the prediction.
- **S2 (secondary, a count of N = 100).** c = 24 flips in 2 of 12 trials at N = 200 and in 11 of 12 at N = 100 (the run of 2026-12-01). The one-sided Fisher p is 0.0003: lower at N = 200.
  So the count that tips N = 100 does not tip N = 200.
- **The anchor (V4).** At N = 20, c = 3 flips in 4 of 12 (band 0 to 9). c = 4 flips in 8 of 12 (band 6 to 12). The anchor is inside its band, and also inside the band of `n50.md` (c = 4 in 8 to 12), at its lower edge.
  At c = 4, the anchors gave 8 of 12 on 2026-11-30, on 2026-12-01 and on 2026-12-07, against 22 of 24 in the first run and the repeat. At c = 3, they gave 4, 3 and 4 of 12 on the same days, against 8 of 24.
  So the N = 20 curve stays where the anchors of the runs at N = 50 and N = 100 put it. It is lower than on the days of the first run and the repeat, which give the share of N = 20.
- **The live arm at c = 48.** 0 of 12 live trials flipped, and 10 of 12 with feedback. 10 rows flip with feedback and not without.
  Falsifier 3 is false: P(K >= 0) = 1.0000 under p_nf. E = 0.467 is the flip rate of the 60 trials at c = 24 to 48 (28 of 60), so p_nf takes almost nothing away. The live arm is the real check of the null.
- **H2 (descriptive) fails at one dose.** At c = 40 the rate is 0.50, under the band [0.58, 1.00]. The other 6 doses are inside their bands, and c = 32 and c = 48 are one trial above their lower edges.
  So near c50 the run flips less often than the simulator predicts, as the c50 above the prediction also shows. H2 is a description, so this changes no class and no verdict.
- **The paired comparison (post hoc, a description).** `paired.py` fits one logistic curve of the flip on ln(c / N) over two or three of the runs at N = 50, 100 and 200. The fit has an effect for each row and a term for the size. Its interval is a jackknife t interval over the 6 word pairs.
  I chose the method after I saw the runs at N = 50 and N = 100, and I wrote it before the result at N = 200. After the verdict, I pinned the run_id of N = 200 in `paired.py` (SHA-256 `c20828875a28b00c...`).
  No pre-registration names it, so it has no class here. The pairing does not remove the date or the schedules, and no interval includes a drift between the days of the runs.
  In the fit of N = 100 and N = 200, the ratio of the shares is 1.051, 90% interval [0.953, 1.159] (exponent 1.07, [0.93, 1.21]).
  In the fit of the three sizes, it is 1.058, [0.964, 1.161], and the ratio of N = 200 to N = 50 is 1.058, [0.945, 1.185] (exponent 1.04, [0.96, 1.12]).
  With no pairing, the ratio of the c50 shares of N = 200 and N = 100 has the interval [0.769, 1.429]. The pairing uses that each row ran at each size.

**What the run shows, and no more.** The critical mass within 30 rounds is consistent with one share of N, between about 16% and 18%, at N = 20, 50, 100 and 200. A fixed count of N = 100 is excluded. At N = 200 a committed group needs about 2 times the count of N = 100.
The shares of N are 16.4%, 16.0%, 18.0% and 18.0%. The result holds for this model, this provider, these 6 word pairs, H = 3 and R = 30 only. Four sizes do not give a scaling law.
With 12 trials for each dose, the run cannot tell 16% of N from 18% or 20% of N. A share that drifts up at the rate of the step from N = 50 to N = 100 reads SHARE in 96% of the studies (`n200.md`, "What a fourth size cannot show").
So SHARE does not exclude a mild drift or a mild bend. The paired comparison is narrower, but it is post hoc, and its exponent interval [0.93, 1.21] still contains 1.17.
The share of N = 20 comes from the first run and the repeat, when c = 4 flipped in 22 of 24. Since the anchor of the run at N = 50, c = 4 flips in 8 of 12 on each day.
So part of the step from 16.4% to 18% can come from the date and not from N (`n200.md`, "The date is a second cause"). The anchor counts at N = 50, N = 100 and N = 200 are the same, so the anchor does not explain the step from 16.0% at N = 50.
The run is a scaling test, not an isolation test.

- **The data quality.** The classes of the 96 trials: scored 96. The classes of the 24 anchor trials: scored 24. The pre-check trial is scored. No trial was left out, and no trial ran again.
  Invalid plays: 0 of 470,880 plays of the uncommitted players, and 0 cut replies (0.000% of the plays are invalid). `n50.py` counts these in the population only.
  Before the key, the G7 tests passed (53 tests), and 12 stub trials (no model call) ran on `docker`. Each has the class `scored`.
- **Stop rule 0 (V0).** Each call of the pre-check (4), the anchor (11,880) and the population (470,880) shows the provider DeepInfra and 0 reasoning tokens and has the reasoning field.
  Each call costs its tokens at the list price 0.15 and 1.875 USD for each million prompt and reply tokens, within 5%. The rule holds.
  Rule 0 also held at the checks during the run: after 5,940 anchor calls, and after 14,280 and 30,600 population calls.
- **The cost.** The model calls cost 9.3732 USD (estimate 9.3873 USD, hard stop 14.0809 USD). The anchor cost about 0.23 USD. The run made 482,764 calls (482,764 planned).
  The budget at the start was above the minimum of `n200.md`.
- **The time.** The pre-check took 1 minute, the anchor 18 minutes (05:54Z to 06:12Z) and the population 732 minutes (06:12Z to 18:24Z) at `--parallel 6`. No stop happened.
  The population took 2.1 times as long as at N = 100, for 1.97 times the calls. Before 10:00Z, the run logged about 7,200 calls in 10 minutes (6,100 to 7,900). After that, it logged about 6,800 (5,600 to 7,900). The time stop of 14 hours did not come.
  The run script started 2 times. The first start (04:37Z) refused before the key, because it came from a Claude Code session and not from a plain Terminal. The second start ran.
  The population ended 12.5 hours after the first anchor trial started (the limit of `n200.md` is 24 hours).
- **The code.** The lab ran at 2a4f416 on the branch `study/g7-n200`. Before the key, the run script found the code digests `b5ec33ed2ae10bc6` (population), `702000b1a6e129db` (anchor) and `c233dafa6b96d8c9` (pre-check), the values of `n200.md`.
  After all trials ended, I merged `main` into the branch (7fdb735). The merge changes `lab/glue.py`, six files of `lab_plane/`, `naming.py` and `repeat.py`, and it adds `yoke.py` and `yoke-source.json`.
  This is a deviation from `n200.md` ("The commits": a later commit of the branch can change Markdown files only). It came after all trials ended, so it changes no record. The code digest of each G7 file changes again, and `n50.py` does not read the digest.
  `n50.py` at 7fdb735 gave the same 34 lines as at 2a4f416, byte for byte (`analysis-7fdb735.txt`). This rerun is a check of reproduction, not a second analysis. The verdict is the output of 2a4f416.
  No record or published number of an earlier run changes.

## Limits

- **Two models.** `qwen3.8-27b` and `gemma-4-31b-it`, each on the DeepInfra endpoint `deepinfra/fp8`, at the temperature 0.5 and a reply limit of 16 tokens. The small qwen model failed stop rule 2.
  The second model has one run at N = 20, on its own screened pairs (5 of its 6 pairs are pairs of qwen). The qwen runs did not run again on its day. Two models do not give a law for all models.
- **The platform variable.** The first run used the lab profile `docker` on one Mac, and the repeat used `k8s-gvisor` on one droplet. The hub and the players run in the lab process, and the model calls go out from the host.
  In the default arms no step runs a command in the sandbox: `naming.py` makes no `Run`, and only a `Run` goes to the sandbox (`lab/drive.py`). So the profile is not a variable of these arms. The runs at N = 50, N = 100 and N = 200 and the second model used `docker` again.
  A run of the default arms on another profile repeats the study, but it does not test an isolation level. The profile `plane` runs the steps in the kernel. Since 2026-12-03 it runs the task module of G7 with the stub model: a live check with 4 players gave the same record as `local`. At N = 20 it did not run on one node with 8 vCPU (`docs/kernel-driver.md` D13). It refuses the key `pin`, so it cannot run G7 with its model.
  The option `sb` makes the profile a variable: each play is the output of one `Run` in the sandbox. The replay found no change on two profiles: 0 of 46,800 plays on `docker` and 0 of 46,800 plays on `k8s-gvisor` (in two parts).
  The replay checks the plays of the recorded replies only. It gives exact counts, not a fault rate. It does not read the prompt, and a live run can get other replies.
  So the replay does not show that a live run with `sb` differs from a live run without `sb` only by the noise of the model (corrected 2026-12-07).
- **The replay on `k8s-gvisor` ran in two parts, and `k8s-kata` did not run.** Part 1 (2026-12-01) ran the 36 trials at c = 2, 3 and 4. Part 2 (2026-12-08) ran the other 60 trials on another droplet.
  Two hosts cannot separate the profile from its host, and part 1 has no proven sweep after the replay. The owner did not run `k8s-kata`, so the replay covers two isolation levels: Docker and gVisor.
  The replay cannot show an effect of the isolation strength on emergence, because the play program is lab code.
- **Four N, one H and one R.** N = 20, 50, 100 and 200, H = 3 and R = 30. Four sizes do not give a scaling law. The slope of ln c50 on ln N over the four sizes (1.05) is a description.
  The c50 within 30 rounds is 3.29 at N = 20 in both runs, 8.00 at N = 50, 18.00 at N = 100 and 36.00 at N = 200. Within 20 rounds it is 4.00 and 4.33 at N = 20, 10.00 at N = 50, 20.00 at N = 100 and 48.00 at N = 200. The simulation gives 2.12 within 60 rounds at N = 20.
- **The runs at N = 50, 100 and 200 check no probe.** They used the probe and the 6 pairs of 2026-11-28. The pairs came from that probe, so the results at these sizes hold for these 6 word pairs only.
- **New schedules at N = 50, 100 and 200.** The seed of each row gives new pairs and shown orders at each N. The anchors have the schedules of the first run.
  The bands count the two runs at N = 20 as 12 trials, because they have the same schedules. With new schedules, the simulator gives a c50 noise of sd 0.41 to 0.46 at N = 50. The bands use sd 0.63, so they are wider.
  `n100.md` and `n200.md` did not repeat this simulation at N = 100 and N = 200.
- **SHARE at N = 100 does not exclude a faster growth.** c50 is 18.00 (18.0% of N), and its interval [14.40, 21.33] contains the upper edge of the share band (20.8). At the exponent 1.25 from N = 50, the design gives SHARE in 73% of the studies.
  The observed c50 is also above both predictions of the simulator (14.97 and 15.84).
- **SHARE at N = 200 does not exclude a mild drift or a mild bend.** With 12 trials for each dose, the run cannot tell 16% of N from 18% or 20% of N (32, 36 and 40 agents).
  A share that drifts up at the rate of the step from N = 50 to N = 100 reads SHARE in 96% of the studies. A bend to the exponent 0.5 from N = 100 reads SHARE in 32% (`n200.md`).
  The observed c50 (36.00) is above both predictions of the simulator (30.92 and 32.27), and H2 fails at c = 40. The paired comparison is narrower, but it is post hoc, and its exponent interval [0.93, 1.21] still contains 1.17.
- **The bands come from a binomial model.** Each dose takes the Jeffreys rate of the counts at N = 20. The rate is linear between the doses and flat above c = 10.
  The lower edge of the share band moves with the Monte Carlo seed (6.5476 or 6.5714). With 10 to 12 trials for each dose, this changes no class.
- **The exponent intervals are too narrow.** The interval at N = 50 keeps the c50 of N = 20 fixed, and the interval at N = 100 keeps the c50 of N = 50 fixed. The interval at N = 200 keeps the c50 of N = 100 fixed. So they are descriptions.
- **The anchor misses small moves.** V4 catches a move of 1 agent at N = 20 with the chance 0.89 to 0.98. It catches a move of 0.5 agents with the chance 0.11 to 0.50.
  At c = 4 the anchor gave 8 of 12 on 2026-11-30, on 2026-12-01 and on 2026-12-07, the lower edge of the band of `n50.md` (11 of 12 in both runs before).
  At N = 200 the anchor was no gate, and its V4 band is wider (c = 4 in 6 to 12). A small move of the N = 20 curve after 2026-11-28 stays inside it, and the run cannot tell it from a drift of the share over the sizes.
- **The live arms at N = 50, 100 and 200 have one dose each.** They ran at c = 12, c = 24 and c = 48 with 12 trials each. In the design simulations, p_nf is 0.00 at c = 2 to 16 at N = 50, at c = 4 to 32 at N = 100 and at each dose of the grid at N = 200. So E is almost automatic at these sizes too.
  In the count world, c = 12 is on the plateau of the curve at N = 50, c = 24 at N = 100 and c = 48 at N = 200.
- **Screened pairs.** 10 of the 18 probed pairs failed the screen: 2 on stop rule 2 and 8 only on the bound at c = 0.
  3 pairs have a row with a bound of 0.69 or more, and the 2 pairs that fail stop rule 2 have a row at 1.00. These 5 pairs fail with each of the three screened fits of the post-hoc notes.
  The other 5 pairs have a bound of 0.13 to 0.18. That bound is an upper bound, so it does not show a strong bias. The 0.01 clip of the fit makes it stricter ("Post-hoc notes").
  The result holds only for the 6 pairs that ran. The pooled fit also uses the 10 pairs that failed.
  With the second model, 2 of the 18 pairs failed the screen, both only on the bound at c = 0 (0.06 and 0.08).
- **E is almost automatic when p_nf is about 0.** In the first run, the window trials flipped in 28 of 60.
  That is 0, 1, 4, 11 and 12 of 12 at c = 1 to 5, and 28 / 60 = 0.467 = E. In the repeat, the window trials flipped in 27 of 60: 0, 1, 4, 11 and 11 of 12, and 27 / 60 = 0.450 = E.
  With the second model, the window trials flipped in 28 of 60: 0, 1, 5, 10 and 12 of 12 at c = 2 to 6, and 28 / 60 = 0.467 = E.
  So p_nf took almost nothing away. A pass of E here says that the population flips at doses where the simulation without feedback does not flip.
- **The live no-feedback arm is the real check of the null.** At c = 5, no live trial of this arm flipped: 0 of 12 in each run.
  At the same dose, the trials with the real partner words flipped in 12 of 12 in the first run and in 11 of 12 in the repeat.
  This check has one dose and 12 trials in each run, on the same schedules. At c = 1 to 4, only the simulation gives the flip rate of the arm.
  With the second model, the live arm at c = 6 flipped in 0 of 12 trials, and the trials with feedback in 12 of 12.
  At N = 50 (c = 12) and at N = 100 (c = 24), the live arm flipped in 0 of 12 trials, and the trials with feedback in 11 of 12. At N = 200 (c = 48), the live arm flipped in 0 of 12, and the trials with feedback in 10 of 12.
- **The null shows A.** The no-feedback arm shows A as the word of each uncommitted partner. So it tells a player that its peers stay on A. It does not hide the partner word.
  The arm keeps the rows, the schedules, the calls and the committed players. It differs from the arm with feedback only when an uncommitted partner really played B.
  So the contrast shows that the real words of the uncommitted partners are necessary for the flip. By itself it cannot tell a closed feedback loop from the exposure to the same B words.
  The yoked arm of 2026-12-03 replays the B words of the first run with the loop open, and it gives EXPOSURE (section "The yoked arm"). This answer holds for the 48 source cells at c = 2 to 5, this model and these pairs.
- **The yoked arm has one source and one anchor.** It replays the 48 records with feedback of 2026-11-28, with one anchor on the day of the run. Y3 is tilted to the yoked arm by the choice of the cells, so only Y2 is a sharp test against the loop.
  EXPOSURE was the prediction of the memory model, because the model cannot sense if the loop is closed. EXPOSURE does not show that the loop is not needed to make the B words.
- **Falsifier 4 after the screen.** The screen kept only rows that the probe predicts stable at c = 0. So 0 of 12 flips at c = 0 checks the prediction of the screen out of sample.
  It does not show that the conventions of the model are stable in general.
- **Selection.** The screen, p_nf and the band of H2 use the same probe data. The review expected the selected rows to flip more than the prediction at low doses.
  The observed rates at c = 2 and c = 3 (0.08 and 0.33) are under the simulation (0.14 and 0.53). The study does not test the cause.
  The post-hoc notes show that the pool of the fit explains most of this gap.
- **The trial count.** 96 trials, 12 at each dose, and the bootstrap is over 6 word pairs. The study has two runs on the same schedules and one probe.
  So the variation from new schedules or from a new probe and screen is not measured.
  The run at N = 50 has 120 trials on new schedules and 24 anchor trials on the schedules of the first run. The runs at N = 100 and N = 200 each have 96 trials on new schedules and 24 anchor trials.
  The yoked arm has 48 trials and 48 anchor trials, on the schedules of the first run.
- **The power.** The sizing rule used the pilot curve (`naming-1-a` and `naming-2-b`), not the screened rows.
- **A Monte Carlo zero.** With 200 runs, a p_nf of 0.00 means that no run flipped, not that the true rate is 0.
- **One agent in the probe.** E assumes that the players are exchangeable. The prompt has no player identity.
- **Leakage.** The model can know the naming game from its training data. A leaked rule is part of g, and the study cannot detect it.

## How to reproduce

[`studies/g7/README.md`](../studies/g7/README.md#check-the-results) has the check that needs only this repository.
The commands below gave the numbers of each run. They need the run folders. `studies/g7/data/main.tar.xz` has the folders of the main study, without the Inspect logs. The folders of the other runs are not here, but a new run makes folders of the same form.
A run that starts again in the folder of an older record stops, because the code digest of the record is not the digest of the code of today. A new run needs a new folder.

### The numbers of this report, with no model call

PROBE is the folder `probe-main-mid` of the archive, and POPULATION is `main-mid`. `python3.12 studies/g7/reproduce.py --full` does the first step below on them and compares the output with `studies/g7/data/analysis.txt`.

- Run `PYTHONPATH=. python studies/g7/analysis.py PROBE POPULATION`. The analysis repeats the screen and uses a fixed seed.
  Three later reruns gave the same 44 lines.
- For the post-hoc notes, run `PYTHONPATH=. python studies/g7/posthoc.py PROBE`. It takes about 2 minutes.
- To run the screen alone, use `PYTHONPATH=. python studies/g7/analysis.py screen PROBE --out /tmp/g7-main-mid.toml`.
  Without `--out`, the screen writes over the committed `studies/g7/g7-main-mid.toml`.

### The numbers of the repeat, with no model call

REPEAT is the run folder of the repeat, and FIRST has `probe-main-mid`, `main-mid` and the output `analysis.txt` of the main study.

- Run `PYTHONPATH=. python studies/g7/analysis.py FIRST/probe-main-mid REPEAT` (about 7 minutes). It gave `analysis.txt` of the repeat.
- Run `PYTHONPATH=. python studies/g7/repeat.py FIRST/analysis.txt FIRST/main-mid ANALYSIS REPEAT`, with ANALYSIS the output of the step before. It gave `compare.txt`.

### The numbers of the run at N = 50, with no model call

POPULATION and ANCHOR are the run folders of `g7-n50-mid.toml` and `g7-n50-anchor-mid.toml`. PROBE is `probe-main-mid` of the main study.

- Run `PYTHONPATH=. python studies/g7/n50.py PROBE POPULATION ANCHOR` (about 15 minutes). It gave `analysis.txt`. No trial was left out.
- Run `PYTHONPATH=. python studies/g7/n50.py bands` for the two bands and the anchor band (about 1 minute).

### The numbers of the second model, with no model call

PROBE and POPULATION are the run folders of `g7-probe-m2.toml` and `g7-m2.toml`. QWEN has `main-mid` and the output `analysis.txt` of the main study.

- Run `PYTHONPATH=. python studies/g7/analysis.py PROBE POPULATION` (about 10 minutes). It gave `analysis.txt`.
- Run `PYTHONPATH=. python studies/g7/repeat.py QWEN/analysis.txt QWEN/main-mid ANALYSIS POPULATION`, with ANALYSIS the output of the step before. It gave `repeat.txt`.
- To run the screen alone, use `PYTHONPATH=. python studies/g7/analysis.py screen PROBE --out /tmp/g7-m2.toml`. Without `--out`, the screen writes over the committed `studies/g7/g7-m2.toml`.
- Run `PYTHONPATH=. python studies/g7/simulate.py PROBE --rows ROW ...` with the rows of `g7-m2.toml` for the curves. It gave `curves.txt`.
- `PYTHONPATH=. python studies/g7/repeat.py bands` computes the bands of R4 again.

### The numbers of the plays in the sandbox, with no model call

FOLDER is the run folder of the replay. SOURCE is `main-mid` of the main study.

- Run `.venv/bin/python studies/g7/replay.py compare SOURCE FOLDER`. It gave `compare-1.txt`.
- A new replay needs no model call, but it needs the sandbox of the profile: `.venv/bin/python studies/g7/replay.py run SOURCE FILE --profile PROFILE --out FOLDER --parallel 6`.
  FILE is `studies/g7/g7-sandbox-main-mid.toml` (`docker`), `studies/g7/g7-sandbox-main-mid-c234.toml` (`k8s-gvisor`, part 1) or `studies/g7/g7-sandbox-main-mid-rest.toml` (`k8s-gvisor`, part 2).

### The numbers of the run at N = 100, with no model call

POPULATION and ANCHOR are the run folders of `g7-n100-mid.toml` and `g7-n100-anchor-mid.toml`. PROBE is `probe-main-mid` of the main study.

- Run `PYTHONPATH=. python studies/g7/n50.py PROBE POPULATION ANCHOR --n 100`. It gave `analysis.txt`. No trial was left out.
- Run `PYTHONPATH=. python studies/g7/n50.py bands --n 100` for the three bands of Decision 3 of `n100.md` (about 2 minutes).
- The exponent from N = 20 and the slope over the three sizes come from the c50 values of `analysis.txt` by the formulas of `n100.md`, "The exponents over three sizes".

### The numbers of the yoked arm, with no model call

YOKE and ANCHOR are the run folders of `g7-yoke-mid.toml` and `g7-yoke-anchor-mid.toml`. PROBE is `probe-main-mid` of the main study.

- Run `PYTHONPATH=. python studies/g7/yoke.py YOKE ANCHOR`. It gave `analysis.txt`. No trial was left out.
- Run `PYTHONPATH=. python studies/g7/yoke.py predict PROBE` for the prediction and the power of `yoke.md` (about 5 minutes). It gave `predict.txt`.
- Run `PYTHONPATH=. python studies/g7/yoke.py selftest` for the known answers of Y1 and Y3 and the order of the verdicts.

### The numbers of the run at N = 200, with no model call

POPULATION and ANCHOR are the run folders of `g7-n200-mid.toml` and `g7-n200-anchor-mid.toml`. PROBE is `probe-main-mid` of the main study.

- Run `PYTHONPATH=. python studies/g7/n50.py PROBE POPULATION ANCHOR --n 200` (about 45 minutes). It gave `analysis.txt`. No trial was left out.
- Run `PYTHONPATH=. python studies/g7/n50.py bands --n 200` for the two bands of Decision 3 of `n200.md` (about 2 minutes).
- The exponents and the slope over four sizes come from the c50 values by the formulas of `n200.md`. The scripts of these formulas and of the paired comparison are not in this repository.

### A new run (paid)

Run each command from the root of the repository, with the OpenRouter key in the environment. The commands are the commands of `protocol.md`.
`main-go.sh` ran `lab run` with `--parallel 6`. The probe then took about 8 minutes and the population about 69 minutes.

1. Run the dry plan of the probe: `PYTHONPATH=. python studies/g7/plan.py studies/g7/g7-probe-main-mid.toml`.
2. Make sure on OpenRouter that the endpoint `deepinfra/fp8` serves `qwen/qwen3.8-27b`.
3. Run the probe: `lab run studies/g7/g7-probe-main-mid.toml --profile docker --out results/g7-probe-main-mid`.
4. Read the Inspect log of the probe. Make sure that each call shows the provider DeepInfra and 0 reasoning tokens (stop rule 0).
   Do this check before the population. `simulate.log_calls` reads both from the log, and `simulate.rule0` applies the rule. A call with no reasoning field fails it.
   Step 3 of `main-go.sh` counted a call with no reasoning field as 0 reasoning tokens. It also printed the count of these calls, and the count was 0 (`main/main.log`).
5. Run the pair screen: `PYTHONPATH=. python studies/g7/analysis.py screen results/g7-probe-main-mid`.
6. Commit `studies/g7/g7-main-mid.toml`.
7. Run `PYTHONPATH=. python studies/g7/simulate.py results/g7-probe-main-mid --rows ROW ...` with the rows of the population file.
8. Run the dry plan of both files: `PYTHONPATH=. python studies/g7/plan.py studies/g7/g7-probe-main-mid.toml studies/g7/g7-main-mid.toml`.
9. Run the population: `lab run studies/g7/g7-main-mid.toml --profile docker --out results/g7-main-mid`.
   Watch the spend with `PYTHONPATH=. python studies/g7/plan.py studies/g7/g7-main-mid.toml --pilot results/g7-probe-main-mid results/g7-main-mid`.
   This command only prints the spend. Stop the run yourself (SIGTERM) when the spend reaches 1.5 times the estimate (stop rule 6), 2.51 USD at L = 1. `main-go.sh` does this with a watcher.
10. Do not run `lab report` on the population before the end.
11. After all trials end, run the analysis one time: `PYTHONPATH=. python studies/g7/analysis.py results/g7-probe-main-mid results/g7-main-mid`.

The screen and the analysis use a fixed seed. On the same probe folder, the screen gives the same pairs and the same window.
A new probe calls the model again, so its pairs and its window can differ.
