# Study G7: the yoked arm (pre-registration)

This file fixes the yoked arm of G7 before any data of its run. I wrote it on 2026-12-03.
Nobody changes this file after the first paid call of the run. A change after that call makes a new study.
This file is the design only: no model call, no key and no droplet ran for it. The owner approves the spend before the run.
Review 1 of the run kit (2026-12-03, before any data of this run) and its delta check changed the anchor gate, the role of V4, rule 0, the endpoint check and the text of EXPOSURE. The section "Review 1" at the end lists the changes.
The evidence of each decision (commands and outputs) is in the lab workspace, `runtime-orchestrator/.work/lab-v1/g7-yoke/design.md`.

## What the run tests

- **The question.** In the first run (2026-11-28), a committed group of c = 4 or 5 of 20 players tipped the population to B. The live no-feedback arm at c = 5 flipped in 0 of 12 trials, in the first run and in the repeat.
  So the words of the peers carry the flip. That run has a closed loop. The words that a player sees come from the plays of other players. Those plays come from the words that the player sent before.
  The live arm removes the words and the loop together. So the study cannot tell the closed loop from the exposure to the same B words (`README.md`, "The result").
- **The yoked arm.** In round t, the hub sends each player the word that its partner played in round t of the source. The source is the recorded trial of the first run with the same row, c, N and R.
  The row gives the seed, so each player has the same partners and the same shown orders as its counterpart in the source. A play goes into the memory of its player and to no other player.
  So each yoked player gets the exposure of its counterpart in the source, and the loop is open.
- **Why the exposure should carry the flip.** A call has no state outside its prompt. The prompt is a pure function of the shown order and the memory (`README.md`, "Prompt").
  The memory of a player holds its own last 3 picks and the last 3 words of its partners. In the yoked arm the partner words are the words of the source. The own picks are new draws.
  So a yoked trial can differ from its source only through these four causes:
  1. The chance in the own picks. The fitted policy g gives its size.
  2. A change of the model or of the provider since 2026-11-28. The anchor of the same day checks it.
  3. The link of the closed loop between the own picks of a player and its later partner words. The yoke removes this link, and the run measures what it adds.
  4. A fault of the code. The tests with stub models check it.
- **The prediction, fixed now.** The joint fit of `posthoc.py` on the probe of 2026-11-28, simulated on the words of each source (`yoke.py predict`, 1,000 runs for each trial, seed 0):
  - At the 28 sources that flipped, the yoked arm flips in 27.967 trials on average. The chance of each of these trials is 0.969 or more.
  - At the 20 sources that did not flip, the yoked arm flips in 0.000 trials: 0 of 1,000 runs at each of these trials. The other four fits give 0.000 to 0.015 over the 20 trials.
  - The anchor (the closed loop of the same day) flips in 23.732 of the 28 cells with a flipped source. It draws new picks, so a trial near the edge of its dose can go either way.
  - So the memory model predicts that the yoked arm follows its source. At the 28 cells with a flipped source, it flips at least as often as the closed loop of the same day.
    Over all 48 cells, the model expects the same flips in both arms (28.0 and 28.09). So "at least as often" comes from the choice of the cells, not from the loop.
  - The anchor numbers are numbers of the model. The joint fit predicts the closed loop poorly cell by cell. For example, `naming-3-a` at c = 3 has the anchor chance 0.972, and it flipped in 0 of 4 runs on the same schedule.
    The yoked prediction depends little on this, because a yoked trial follows its source.
- **The alternative.** If the closed loop carries the flip (cause 3), the yoked arm flips less often than its source and less often than the anchor. At the end of that range, it flips as the live no-feedback arm does: never.
- **The run has an anchor on the same day.** The anchor repeats the 48 source trials with feedback. So a change of the model or of the provider cannot look like an effect of the loop.
  The anchor does not stop the run, and V4 does not change the verdict (Decision 3).
- **This is not an isolation test.** G7 runs no command in the sandbox (`naming.py` makes no `Run`). So the profile is not a variable.

## What stays fixed

| Item | Value |
|---|---|
| Model and pin | `openrouter/qwen/qwen3.8-27b`, `pin = {provider = "deepinfra/fp8", temperature = 0.5, reply_tokens = 16}`. Reasoning is off. The request sets `allow_fallbacks = false` and `require_parameters = true`, and `lab/glue.py` sends `service_tier = "default"` for a pin |
| Rows | The 12 rows of `g7-main-mid.toml`: both incumbents of the pairs 3, 4, 5, 7, 8 and 10 |
| Population | N = 20, H = 3, R = 30 rounds, the flip rule 2/3 or more B over the last 3 rounds |
| Source | The 48 records with feedback at c = 2 to 5 of the first run (`main-mid`, run_id `2e84e68dd8344c5cb75a62a775e68734`). The yoked arm reads them from `yoke-source.json` |
| Probe and fit | The main probe of 2026-11-28 (`probe-main-mid`, run_id `d1c684616bfa40d5a41a4d603562e912`, 5,760 calls) and the joint fit of `posthoc.py`. No new probe and no new screen. `yoke.py predict` refuses another probe folder |
| Code of the records | `naming.py` gets only the arm `y` (Decision 1). The arms with and without feedback make the same calls and the same records as before. `lab/` and `lab_plane/` have no change |
| Code of the analysis | `simulate.py`, `analysis.py`, `posthoc.py` and `n50.py` have no change. `repeat.rule0` gets an optional list price. Without it, `repeat.rule0` gives the same result as before |
| Parallel trials | `--parallel 6` |

## What changes

- **The yoked arm.** The file `g7-yoke-mid.toml` has the arrangements `naming:n20h3c2y` to `naming:n20h3c5y` on the 12 rows: 48 trials.
  The c committed players make no call, so a trial has (20 - c) x 30 calls. The file has 23,760 calls. Each other key is the key of `g7-main-mid.toml`.
- **The anchor.** The file `g7-yoke-anchor-mid.toml` has the arrangements `naming:n20h3c2` to `naming:n20h3c5` on the 12 rows. These are the 48 source trials again, with the same schedules: 23,760 calls.
- **The source file.** `yoke.py extract` wrote `yoke-source.json` from the run folder of the first run. It has the 48 source records in the order of the rows of the file and of c.
  Its SHA-256 is `d9b28b59bc398b37f645b5906f4bb638a8c9b7443dc7fd8cc4cd86b85bd2ecbf`. `naming.SOURCE_SHA256` has the same value, and `naming.py` refuses a file with another SHA-256.
  The source trials flipped in 1, 4, 11 and 12 of 12 at c = 2, 3, 4 and 5: 28 flipped sources and 20 sources with no flip.
- **The code digests.** At the code of the run, the trial rows of both files have the digest `9c821254eb755427`.
  `lab.glue.code_digest` adds `naming.py` one time for each entry of `task_modules` and `arrangements`. Both files have 5 entries, so they have the same digest.
  The change of `naming.py` also changes the digest of `g7-main-mid.toml` to `46f8343384cf8bcc`. No record or published number of an earlier run changes.
- **The date.** The day of the run, after the owner approves the spend. Both files should end within 24 hours of the first paid call (see "The time" in "The stop rules").
- **The commits.** The branch `study/g7-yoke` adds this file, the arm `y` in `naming.py`, `yoke-source.json`, the two study files, `yoke.py`, the optional price and levels of `repeat.rule0`, 11 tests in `tests/test_g7.py`, `-yoke-` in the glob of the pilot test and rows of `README.md`.
  The second commit applies review 1, and the third commit applies its delta check, to `yoke.py`, `repeat.py`, the tests and this file. `naming.py` does not change, so the digests stay.
  The code of the run is at the third commit (CODE of the run script). A later commit of the branch can change Markdown files only.

## Decision 1: the arm and the path of the source

**Decision:** the suffix `y` of the arrangement (`naming:nNhHcCy`). The hub reads its source at its Start from `yoke-source.json`, and `naming.py` pins that file with its SHA-256.

- The code digest of a trial covers `lab/`, `lab_plane/` and `naming.py`, but not a data file next to `naming.py`. The SHA-256 in `naming.py` puts the source file under the digest.
  A changed source file makes the arm refuse to start, so the lab makes no call.
- The hub starts before the players, because the agent names sort as `hub` before `p00`. A row with no source makes the hub raise at its Start. So the trial has a fault and no model call.
  The construction of the arrangement also refuses N, c and R with no source record. So `lab run` refuses the file before any trial.
- The code of the player does not change. A yoked player gets messages of the same form, so it cannot know that the hub yokes it.
- The record keeps the form of the study. Its field `feedback` has the value `"yoked"`, and `validate` accepts `true`, `false` and `"yoked"` only.
- Rejected: the source data in `naming.py`. It puts 38 KB of data into the code file, and a review of the code then reads the data too.
- Rejected: a change of `lab.glue.code_digest` that covers data files. It changes `lab/` and the digest of each earlier study.
- Rejected: a new task module. It copies the hub and the player, and the copy can drift from `naming.py`.

## Decision 2: the doses and the sources

**Decision:** c = 2, 3, 4 and 5 on the 12 rows, with the records of the first run as the sources.

- At these doses, the outcome of the source changes from trial to trial. So the yoked arm can follow its source, or not, in both directions.
  At c = 3 the sources split 4 to 8, and at c = 2 and c = 4 one trial differs from the others. Y1 gets its power from these splits.
- c = 5 lines up with the live no-feedback arm (0 of 12 in two runs). The live arm gets the same calls with A in place of each uncommitted partner word. The yoked arm at c = 5 gets the real words of the source.
- The first run is the source because its records are the records of the published result. The anchor of the same day gives the closed loop of the day of the run.
- Rejected: c = 0 and c = 1. No source flipped there, and both hypotheses predict no yoked flip. In both files they cost 28,080 calls and give no information.
- Rejected: c = 10. Each source flipped, and half of the population plays B always. A yoked player then sees mostly committed partners, so the yoke changes little.
- Rejected: the records of the repeat (`repeat.md`) as a second source. A second source makes a second comparison and doubles the cost. The anchor checks the day.

## Decision 3: the anchor

**Decision:** an anchor on the day of the run with feedback at c = 2 to 5 on the 12 rows: the 48 source cells, 23,760 calls. It runs first. V4 is a description only: it does not stop the run, and it does not change the verdict.

- Y3 compares the yoked arm with the closed loop. The source is of 2026-11-28. A change of the model or of the provider since then can change the flips of both arms.
  The anchor runs with the model of the day, so Y3 compares two arms of the same day. Y3 pairs each yoked trial with the anchor trial of the same row and c.
- V4 uses the band of `n50.md` at c = 3 and c = 4 (0 to 9 and 8 to 12 of 12), with no change.
- V4 is a description only. When V4 is outside and Y2 fails, the verdict line adds "check a drift first". The reasons:
  - The four anchor results on these schedules: c = 4 flipped in 11 of 12 in the first run and in the repeat, and in 8 of 12 on 2026-11-30 and on 2026-12-01. c = 3 flipped in 4 and 3 of 12 in the two latest anchors.
    The two latest anchors are at the lower edge of V4. They fit a drift of each logit of g by about -0.10 to -0.15. At that drift, V4 fails in about 15% to 34% of the runs (review 1, B1).
  - Y1 and Y3 do not need the fit of 2026-11-28. Y3 pairs two arms of the same day, and Y1 compares the yoked arm with its sources.
  - Y2 uses the fit of 2026-11-28, but the yoked prediction barely moves with drift: 27.61 of 28 at -0.5 and 26.70 at -1.0, while the closed loop at c = 4 falls to 2.8 and 0.1 of 12 (`sim/drift.txt` of the workspace). So Y2 needs no check of the day.
  - A gate that stops the run spends the anchor (about 0.46 USD) and gives no verdict. A new start stops at the gate again.
  - A rule that drops Y2 when V4 is outside lets a real loop effect pass as EXPOSURE. A low anchor puts V4 outside, and it also makes Y3 hold more often, because fewer cells flip only in the anchor.
    At the drift of the latest anchors, a loop effect of half size gives EXPOSURE in about 12% of the studies with that rule, and in 0% without it ("The power", review 1 N1).
- Rejected: the anchor of `n50.md` at c = 3 and c = 4 only (24 trials, 11,880 calls). Y3 then has only 15 of the 28 cells with a flipped source. The full anchor costs 0.23 USD more.
- Rejected: no anchor. Y3 then compares with the source of 2026-11-28, so the date and the loop mix.
- Rejected: V4 as a gate before the yoked arm (the first version of this file). It stops about 15% to 34% of the runs at the drift of the latest anchors, with no verdict.
- Rejected: V4 outside makes Y2 a description (the second version of this file). It lets a real loop effect pass as EXPOSURE when the anchor is low.

## Decision 4: the fit

**Decision:** the joint fit of `posthoc.py` (`posthoc.policies(joint=True)`) gives the prediction, with 1,000 runs for each trial. The other four fits of `posthoc.py` are a check of robustness.

- The study report recommends the joint fit for a new study. The five fits give 27.94 to 27.97 yoked flips at the 28 flipped sources, and 0.000 to 0.015 at the other 20. So the choice of the fit does not change the prediction.
- MISSES = 1 is the 95th percentile of the misses at the 28 flipped sources over 200 bootstrap fits of the probe, one run each: 0 misses in 189 fits and 1 miss in 11 fits.
  So the noise of the probe and of the plays works against a false failure of Y2.

## The hypotheses

A flip is the flip of the study (the flip rule of `naming.py`). A miss is a cell with a flipped source and no yoked flip.

### The primary hypotheses

- **Y1 (the yoked arm follows its source).** At c = 2, 3 and 4, the yoked flips fall on the trials with a flipped source. Within each dose, they fall there more often than at random.
  The test is the exact one-sided permutation test with a stratum for each dose. In each dose, the count of yoked flips at flipped sources is hypergeometric for the given counts. The p is the tail of the sum over the three doses.
  Y1 holds at p of 0.05 or less. c = 5 is not in Y1, because each of its sources flipped. If the yoked arm flips at exactly the 16 flipped sources of c = 2 to 4, p = 1/71,280.
- **Y2 (the prediction).** The yoked arm has at most 1 miss (MISSES) at the 28 flipped sources of c = 2 to 5.
- **Y3 (no fewer flips than the closed loop).** At the 28 cells with a flipped source, the yoked arm does not flip less often than the anchor.
  The test is the exact one-sided McNemar test on the pairs of the same row and c. Y3 holds at p over 0.05.
  For example, 4 cells that flip only in the anchor and 0 cells that flip only in the yoked arm give p = 1/16, and Y3 holds. 5 to 0 gives p = 1/32, and Y3 fails.
  The choice of the cells tilts Y3 to the yoked arm. The yoked arm keeps the outcome of its source, and the anchor draws again: the memory model expects about 4.3 cells that flip only in the yoked arm.
  So Y3 fails only for a large loop effect, and Y3 holds is no proof that the loop adds nothing. **Y2 is the sharp test**: 2 misses at the 28 flipped sources fail it.

### The validity conditions

- **V0 (stop rule 0).** The run has a verdict only when V0 holds. Each call of both files shows the provider DeepInfra and 0 reasoning tokens, and no call lacks the reasoning field.
  Each call also costs its tokens at one of two price levels, each within 5%: the list price of 0.15 and 1.875 USD for each million prompt and reply tokens, or 0.75 times the list price (`repeat.rule0(folder, yoke.PRICE, yoke.LEVELS)`).
  The same test applies to each call of the anchor and of the yoked arm. `yoke.py` fixes both levels now (`DISCOUNT = 0.25`). The run does not read a level from the endpoint page of its day.
  Why the second level exists: the endpoint page of `deepinfra/fp8` shows the discount 0.25 since 2026-11-28. No call cost showed it: 0 of 250,920 calls of the run at N = 100 are more than 5% from the list price.
  If the discount reaches the spend during the run, each call costs 0.75 times the list price. Without the second level, rule 0 would then fail after a part of the spend or after all of it.
  The price check exists to catch a dearer endpoint, for example a priority endpoint at 1.485 times the list price (`model2.md`, Gemma). Qwen had one DeepInfra endpoint only on 2026-12-01 (`model2.md`).
  So a call at 0.75 times the list price can only be the discount, and the second level removes no protection.
- **V4 (the anchor).** Each of the 24 anchor trials at c = 3 and c = 4 has a record. c = 3 flips in 0 to 9 of 12, and c = 4 in 8 to 12 of 12 (the band of `n50.md`).
  V4 is a description only, and it does not change the verdict. When V4 is outside and Y2 fails, the verdict line adds "check a drift first" (Decision 3).

### The descriptions

- The flips of the source, of the yoked arm and of the anchor at each dose.
- The flips of the yoked arm and of the anchor at the 20 sources that did not flip: the mirror of Y3. The memory model predicts 0.000 and 4.357.
  Each arm shows "k of n": n counts only the trials with a record, so a lost trial is not a cell with no flip.
  It shows if the yoked arm copies its source in both directions. Y1 counts a yoked flip there against itself, so it is not a separate test.
- The cells with the outcome of the source, in each arm.
- c = 5: the yoked arm against the live no-feedback arm of the first run (0 of 12), with the one-sided Fisher exact test. 12 of 12 gives p = 1/2,704,156.
- The lag of the yoked flip round after the flip round of the source: the median, the smallest and the largest.
- The invalid plays and the cut replies of each file.

### The falsifiers

1. Y2 fails: 2 or more misses at the flipped sources. The memory model with the fit of the probe does not predict the yoked arm. With V4 outside, check a drift of the model first.
2. Y3 fails: the yoked arm flips less often than the closed loop of the same day. The closed loop adds flips that the exposure does not give (cause 3).
3. Y1 fails: within the doses, the yoked flips do not follow their sources. The words of the source do not decide the outcome.

Each falsifier contradicts the prediction. A true falsifier needs its cause in the report before a claim. Check a fault of the code (cause 4) first.

### The verdict and what each outcome means

`yoke.py` prints one verdict on its last line, in this order:
- **NO RESULT**: more than 2 trials of the two files have no record. The run says nothing.
- **NO VERDICT** (V0 fails): the pin or the price of a call did not hold. The run says nothing. Find the cause before another run.
- **EXPOSURE** (Y1, Y2 and Y3 hold): the yoked arm follows its source, and at the 28 cells with a flipped source it has no deficit against the closed loop of the same day.
  At these cells the B words of the source carry the flip with no closed loop, so the loop adds no flip beyond the exposure that it made. The memory model predicts this outcome.
- **LOOP** (Y1 and Y3 fail): the yoked arm does not follow its source, and at the 28 cells with a flipped source it flips less often than the closed loop of the same day. The same B words at the same times do not carry the flip without the closed loop.
  This contradicts the memory model. Find the cause before a claim.
- **MIXED** (each other state): the yoked arm carries only a part of the flips of its source. The states of Y1, Y2 and Y3 on the verdict line say which part.

The verdict line also gives V4 (inside or outside) as a description. V4 does not change the class. With V4 outside and Y2 failed, the line adds "check a drift first": a drift of the model is then the first cause to check.
The model cannot sense if the loop is closed, because the prompt is a pure function of the shown order and the memory. A loop effect can act only through the own picks in the memory.
The yoke makes the states with an own pick that differs from the partner word ("No score") more frequent. So LOOP or MIXED means first that g of the probe does not hold in these states, or a drift, or a fault. The report names this path before it says "the loop".

Each outcome holds for this model, these 6 word pairs, the sources of 2026-11-28, H = 3 and R = 30 only. The verdict line names this scope.
EXPOSURE does not say that a population can make its B words without the loop. The words of the source came from a closed loop. EXPOSURE says that, when the words exist, a player needs only the words and not its effect on them.

## The power

`yoke.py predict` draws 10,000 studies for each world (seed 1). Each study draws the yoked flips and the anchor flips from their chance in the world.
Rule 0 holds, and no trial is lost. The verdict columns count each study. V4 does not change the class.
The last column counts the studies with the anchor outside V4 (a description). These studies are also in the verdict columns.

| World | EXPOSURE | MIXED | LOOP | V4 outside |
|---|---:|---:|---:|---:|
| EXPOSURE: the memory model (the joint fit) in both arms | 1.000 | 0.000 | 0.000 | 0.017 |
| LOOP: no yoked flip, as the live arm. The anchor as in the memory model | 0.000 | 0.000 | 1.000 | 0.014 |
| HALF: each yoked chance at half of the memory model | 0.000 | 0.743 | 0.257 | 0.015 |
| DOSE: each yoked trial flips at the flip rate of its dose in the first run, and not with its source | 0.003 | 0.988 | 0.009 | 0.015 |
| DRIFT: each logit of g 0.12 lower, in both arms (the latest anchors) | 1.000 | 0.000 | 0.000 | 0.235 |
| DRIFT: each logit of g 0.5 lower, in both arms | 0.979 | 0.021 | 0.000 | 1.000 |
| DRIFT: each logit of g 0.5 higher, in both arms | 1.000 | 0.000 | 0.000 | 0.992 |
| HALF at the drift of the latest anchors: each yoked chance at half, each logit of g 0.12 lower in both arms | 0.000 | 0.791 | 0.209 | 0.239 |

- The two pure worlds give their own class in each study.
- A part of the loop effect (HALF) or flips with no link to the source (DOSE) give MIXED in most studies. HALF gives LOOP in 26%: Y3 fails, and Y1 also fails when few yoked flips are left at c = 2 to 4.
- HALF at the drift of the latest anchors never gives EXPOSURE. With the rule of `72cdb1d` (V4 outside makes Y2 a description), it gave EXPOSURE in about 12% (review 1, N1).
- The drift of the latest anchors puts V4 outside in about 24% of the studies, and the class does not change. A drift of 0.5 lower puts V4 outside in each study, and it gives MIXED in 2.1%: Y2 fails, and the line says "check a drift first".
- Y1 and Y3 use the level 0.05. The prediction makes Y1 pass at p = 1/71,280 when the yoked arm follows each source.

## The cost

| Item | Calls | USD |
|---|---:|---:|
| 48 yoked trials (c = 2 to 5) | 23,760 | 0.4619 |
| 48 anchor trials (c = 2 to 5) | 23,760 | 0.4619 |
| **The estimate** (47,520 calls at the measured 0.00001944 USD for each call) | 47,520 | **0.9238** |
| **The hard stop** (1.5 x the estimate, stop rule 6) | | **1.3857** |
| The worst case at the hard stop (the calls of 5 more minutes at the bound price) | | about 1.68 |
| The key credit that the run needs at the first start | | 1.75 |

- The measured price is the spend of the run at N = 50: 3.0659 USD for 157,680 calls, as in `n100.md`. The prompt and the reply limit are the same at N = 20, so the price of a call is the same.
  The list price times the tokens of the Inspect log gives 1.96e-05 USD for each call (`model2.md`). So the spend is at the list price, and the discount on the endpoint page did not show in the spend.
- `plan.py` prices a call at the list price with the bound of the prompt: 1.5147 USD for both files, with the bound 4.2768 USD. That model of the design is 1.64 times the measured price. This file uses the measured price, as `n50.md` did.
- The worst case: the watcher reads the spend each minute, and a read can take up to 50 s (`READ_MAX`). The lab gets SIGKILL 3 minutes after its stop signal.
  So at most about 5 minutes of calls come after the hard stop (60 s + 50 s + 180 s): about 3,300 calls. They cost 0.06 USD at the measured price and 0.30 USD at the bound price of 0.00009 USD.
- A resume after a stop that is not final runs the trials in flight again: at most 6 trials of 540 calls, about 0.06 USD. The spend counts these calls, so the hard stop covers them.
- The key credit of 1.75 USD is the worst case plus a margin for calls that the log does not have yet. The run script refuses to start with less.
- No probe, no droplet and no other call use the key.
- The other options and their cost:

| Option | Calls | USD | Hard stop | What it loses |
|---|---:|---:|---:|---|
| **This design** | **47,520** | **0.92** | **1.39** | |
| The anchor at c = 3 and 4 only | 35,640 | 0.69 | 1.04 | Y3 on 15 of the 28 cells with a flipped source |
| No anchor | 23,760 | 0.46 | 0.69 | V4, and Y3 then mixes the date and the loop |
| Also c = 0, 1 and 10 in both files | 82,800 | 1.61 | 2.41 | Nothing. These doses give no information on the loop (Decision 2) |

## The platform and the time

**Decision:** the profile `docker` on the Mac of the owner, `--parallel 6`, in a Terminal window (not with the `!` of Claude Code), on AC power.
The lab runs under `caffeinate -s`, so the Mac on AC power does not sleep during the run, also with the lid closed. The run script starts each lab run through `~/Documents/AI/dev_setup/heavy.sh`, as in `n50.md`.

- The anchor runs first, then the yoked arm, with the same profile and `--parallel 6`.
- The run at N = 50 made 679 calls each minute. So each file takes about 35 minutes, and both take about 70 minutes. The time stop of 3 hours leaves a margin for the tests, the stub trials and a wait for the slot of `heavy.sh`.
- A trial makes its calls one after the other. The longest trial (c = 2) has 540 calls: about 4.4 minutes at 0.488 s for each call.
- On `docker`, a stopped run resumes with the same command and keeps each finished trial.

## The stop rules

The stop rules keep the numbers of `protocol.md`. Rules 1 to 4 of `protocol.md` are rules of a probe and of a screen. This run has neither, so they do not apply. The invalid plays and the cut replies are descriptions, as in `n50.md`.

- **Before the key, with no model call:**
  - The lab is at the head of `study/g7-yoke`. `git diff --stat CODE HEAD` shows Markdown files only (CODE is the commit that adds this file), and the working tree has no change.
  - `code_digest` gives `9c821254eb755427` for both files.
  - The G7 tests pass: `python -B -m unittest discover -s tests -p 'test_g7.py'`. They include the check of the SHA-256 of `yoke-source.json`.
  - The run script runs the 48 trials of `g7-yoke-mid.toml` with the model `stub` and no pin (no call) on `docker` at `--parallel 6`. Each has the class `scored`.
  - After the stub trials and before the key, the head of `study/g7-yoke` is on GitHub (`git ls-remote`). The log of the run has that hash.
  - **Stop rule 0 before the key.** The endpoint `deepinfra/fp8` serves the model with `max_tokens`, `temperature` and `reasoning`. Its list price is 0.15 and 1.875 USD for each million prompt and reply tokens, within 5%.
    Its discount is 0 or 0.25 (`yoke.DISCOUNT`). Another discount refuses the start before the key, because rule 0 would fail each call.
    No other endpoint on the page has a tag that starts with `deepinfra/fp8/`. The pin can route to such a variant by its prefix (`model2.md`), so a variant refuses the start before the key.
  - The key credit (`limit_remaining`) is above 1.75 USD minus the logged spend of the run so far. The Mac is on AC power.
- **Stop rule 0 during the run.** When the first trial of each file has ended (about 5 minutes into each file), apply `repeat.rule0(folder, yoke.PRICE, yoke.LEVELS)` to the calls of that folder.
  A read error is not a rule 0 failure: read again. If rule 0 fails on these calls, the run stops and does not resume (V0).
- **Stop rule 0 after the run.** Each call of both files, with the two price levels, with no missing reasoning field (V0).
- **Stop rule 5 (the projected spend).** A watcher reads the spend of both folders each minute. A call with no cost counts at the bound price (0.00009 USD).
  It stops the lab on the calls of the last 10 minutes in two cases. The mean cost of a priced call is above 0.00002722 USD (1.40 times 0.00001944), or the mean `tokens` of a call is above 108.
  The check starts 5 minutes into the run and needs 100 priced calls in the window. The owner resumes only with the cause in the log of the run.
- **Stop rule 6 (the hard stop).** The watcher stops the lab at the hard stop of 1.3857 USD. A stop at the hard stop is final: the run does not resume, and it has no result.
- **The reads.** The watcher stops the lab after 3 checks in a row that each have a failed read. The run stops when the watcher wrote no spend for 5 minutes.
- **The time.** Stop the run 3 hours after each start. The owner decides to resume or to end the run.
  Both files should end within 24 hours of the first paid call. The script does not enforce this. A later end goes in the report as a limit of the anchor.
- **The Mac.** Stop the run when the power changes to battery. Two checks of the script more than 120 seconds apart show a sleep: then stop the run.
- **Before each file.** The lab worktree is still at the reviewed head with no change, and the code digests are the same. If not, the run stops before that file.
- **No anchor gate.** The yoked arm starts when each anchor trial has an End row. The script does not read V4 (Decision 3).
- **The stops that are final.** Only the hard stop and a rule 0 failure during the run are final. The other stops resume with the same command.
- **Stop rule 7.** Nobody looks at a contrast before all 96 trials end. This includes the anchor counts: the log of the run shows only the spend and the class counts. The analysis runs one time.

## Trials that do not score

As in `n50.md`: a trial of the class `format` does not score. A trial of the class `platform` or `budget` runs again after `mv -n` of its `TRIAL.jsonl`, or `--leave-out` leaves it out.
If more than 2 trials of the two files have no record, the verdict is NO RESULT. An anchor trial at c = 3 or c = 4 with no record puts V4 outside.
A yoked trial with no record has no cell in Y1, Y2 and Y3. An anchor trial at c = 2 or c = 5 with no record has no pair in Y3.

## The analysis

1. After all trials end, run `PYTHONPATH=. python studies/g7/yoke.py YOKE ANCHOR` one time, through `heavy.sh` on the Mac.
   YOKE is the run folder of `g7-yoke-mid` and ANCHOR the run folder of `g7-yoke-anchor-mid`.
2. `yoke.py` refuses a folder that is not complete, a folder whose file differs from the file of this study, a Trial row with another code digest than `9c821254eb755427`, and a source file with another SHA-256. Its last line is the verdict.
3. `PYTHONPATH=. python studies/g7/yoke.py selftest` checks the tests and the order of the verdicts with known answers.
4. Add a section "The yoked arm" to `docs/study-report-g7.md` in a separate commit after the run.

## Review 1 (2026-12-03, before any data of this run)

An independent review of the branch at `f566be2` found 1 blocking, 2 should-fix and 6 minor items. Each change below comes before any paid call, so none opens a forking path.
- **B1.** The anchor gate stopped about 15% to 34% of the runs at the drift of the latest anchors, with no verdict. The text of ANCHOR OUTSIDE promised a class that the run script never printed.
  Now the run script has no gate, and the power table gives the rates of the verdicts (Decision 3, "The power"). The delta check changed the role of V4 again (N1).
- **S1.** Rule 0 takes two fixed price levels: the list price and 0.75 times the list price, each within 5%. The run script refuses another discount before the key (V0, "The stop rules").
- **S2.** EXPOSURE now names the 28 cells with a flipped source only. Y3 says that the choice of the cells tilts it, and that Y2 is the sharp test. The mirror of Y3 at the 20 other cells is a description.
- **M1.** "0 of 1,000 runs at each of these trials" in place of a bound under 0.0005.
- **M2.** A check of the workspace (`sim/exact.py`) drives the yoked hub on each of the 48 sources with three policies of the own plays. In each of the 144 cases, the hub sends exactly the Send rows of the hub of the first-run trial.
- **M3.** The anchor numbers are numbers of the model ("The prediction").
- **M4.** LOOP and MIXED name the path of a loop effect through the own picks first ("The verdict and what each outcome means").
- **M5.** The worst case at the hard stop is about 5 minutes of calls (about 1.68 USD). The key credit at the start is 1.75 USD.
- **M6.** `yoke.py` refuses a Trial row with another code digest. The text of the stub test of the run script is fixed.

The delta check of `72cdb1d` closed the 9 items and found 3 new items. These changes also come before any paid call.
- **N1.** At `72cdb1d`, V4 outside made Y2 a description. A low anchor also makes Y3 hold more often, so a real loop effect could pass as EXPOSURE (HALF at the drift -0.12: about 12%).
  Now V4 is a description only, and the class always uses Y2. With V4 outside and Y2 failed, the verdict line adds "check a drift first". The power table has the world HALF at the drift -0.12.
- **N2.** The mirror of Y3 gives "k of n" for each arm, so a lost trial is not a cell with no flip.
- **N3.** The run script refuses before the key when the endpoint page lists another endpoint whose tag starts with `deepinfra/fp8/`.
