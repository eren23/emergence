# Study G7 on a second model (pre-registration)

This file fixes the study of G7 on a second model before any data of that study. I wrote it on 2026-12-01, and I changed it after review 1 of the same day.
The study has two stages, and each stage has its own paid calls. Stage 1 is the pre-check, the probe and the pair screen. Stage 2 is the population.
Nobody changes this file after the first paid call, the first call of the pre-check. The one exception is the section "Set after the probe". It gets its values before the first paid call of stage 2.
Those values come from the screen and from the spend of the probe by fixed rules of this file. A change after the first paid call of a stage makes a new study.
The evidence of the design (the endpoint JSON, the price, the power and the review) is in the lab workspace, `runtime-orchestrator/.work/lab-v1/g7-model2/`.
The run script `g7m-go.sh` of that folder runs both stages. No model call, no key and no droplet ran for this design.
Attempt 1 of 2026-12-01 stopped at rule 0. Attempt 2 runs with a fixed pin. The section "Attempt 1 (2026-12-01)" at the end gives the facts and the rules of attempt 2.

## What the study tests

- **The question.** Does the result of G7 hold for a model of another family?
  G7 has a result for one model only, `qwen3.8-27b` on DeepInfra (`docs/study-report-g7.md`, "Limits").
  This study runs the same protocol on `gemma-4-31b-it` of Google.
- **Three parts of the result.**
  1. The threshold: the flip rate within 30 rounds rises with the committed count c. It goes from no flip at c = 0 to a flip at the top of the grid.
  2. The need for peer feedback: at the live dose, the population flips with the real partner words. It does not flip when the hub shows each uncommitted partner as A.
  3. The critical mass: c50 within 30 rounds of model 2 against c50 of qwen (3.29 at N = 20).
- **The same protocol.** The kit (N = 20, H = 3, R = 30), the prompt, the parse, the flip rule and the rows stay the same.
  The probe, the pair screen, the window rule, E, H1, H2 and the four falsifiers of `protocol.md` also stay the same. Only the model changes. So the probe and the screen run again for model 2 (decision 1).
- **This is not an isolation test.** G7 runs no command in the sandbox (`naming.py` makes no `Run`). The profile is `docker`, as in the first run.
- **The reference is the published qwen runs.** No qwen trial runs again on the day of model 2. So a change of the qwen endpoint after 2026-11-30 shows as a difference between the models. The report names this limit.

## The model and the pin

| Item | Value |
|---|---|
| Model | `openrouter/google/gemma-4-31b-it` (Hugging Face `google/gemma-4-31B-it`, Gemma tokenizer) |
| Pin | `pin = {provider = "deepinfra/fp8", temperature = 0.5, reply_tokens = 16}`, the pin of qwen. The request sets `allow_fallbacks = false`, `require_parameters = true` and the reasoning effort `none` (test `test_G7_model2_probe_file_and_the_request`) |
| The endpoints on 2026-12-01 | The pin can match two DeepInfra endpoints of this model: `deepinfra/fp8` at 0.20 and 0.40 USD for each million prompt and reply tokens, and `deepinfra/fp8/priority` at 0.30 and 0.60 USD. Both are fp8 with discount 0. Qwen had one DeepInfra endpoint only |
| The check of the endpoint | Rule 0 checks the cost of each call against the list price of `deepinfra/fp8` for its tokens, within 5% (`repeat.PRICE`). A call at the priority price fails rule 0 |
| Reasoning | Not mandatory, and off by default. The lab asks for the effort `none` in each call |
| The price of one call | About 2.2e-05 USD (100 prompt and 5 reply tokens). A qwen probe call had 96.5 prompt and 2.75 reply tokens |

Why this model:
- It is of another family. Google DeepMind made it, with its own tokenizer and training.
- It is a dense model of 30.7B parameters. The qwen model is a dense model of 27B parameters. So a difference is less likely to come from the size or from a mixture of experts.
- DeepInfra serves it with the same tag `deepinfra/fp8` as qwen. So the provider, the quantization and the pin stay the same.
- Its reasoning is off by default. So the effort `none` keeps the default, and the reply limit of 16 tokens holds.
- The price has no discount that can end. It is about the price of a qwen call (1.94e-05 USD measured).

**The fallback model.** `deepseek/deepseek-v4-flash` on `deepinfra/fp8`, at 0.09 and 0.18 USD for each million tokens (about 1.0e-05 USD for each call). Its reasoning is on by default, and it supports the effort `none`.
- It runs only if Gemma fails the pre-check or rule 0 in stage 1. Each other outcome of Gemma stays the outcome of this study.
  In attempt 2, a rule 0 failure ends the study, and the fallback does not run (see "Attempt 1 (2026-12-01)").
- Then one commit changes the model line of `g7-precheck-m2.toml` and `g7-probe-m2.toml` and the model of the test.
  The fallback runs its own pre-check and its own probe in a new folder. Each other rule of this file applies to it.
- If OpenRouter does not report the reasoning field for Gemma, rule 0 cannot be checked, so the switch to the fallback is the right result.
- The report gives the stage 1 outcome of Gemma in each case.

## What stays the same

| Item | Value |
|---|---|
| Rows | The rows of `naming.py`. The probe runs the first incumbent of the pairs 3 to 20, as `g7-probe-main-mid.toml` |
| Kit | N = 20 players, memory H = 3, R = 30 rounds (600 calls for each trial), the flip rule 2/3 or more B over the last 3 rounds |
| Probe | `probe3`, 5 passes over the 64 memory states, 320 calls for each pair, 5,760 calls. `g7-probe-m2.toml` differs from `g7-probe-main-mid.toml` only in `name` and `model` (test) |
| Screen | `analysis.py screen` with the rules of `protocol.md`: stop rule 2 and the bound at c = 0 of 0.05 or less for both rows, the first 6 pairs that pass, the fallback of 4 or 5 pairs, a stop under 4 pairs |
| Window and doses | L = round(c_pred) - 2, kept inside 1 to 5. The doses c = 0, L to L + 4 and 10 with feedback, and the live no-feedback arm at L + 4. 12 trials for each dose and arm (2 for each pair), 96 trials |
| Fit | The fit of the study (`simulate.policies`), with the clip 0.01, for the screen, the window, p_nf and H2 (decision 3) |
| Hypotheses and falsifiers | E (primary for the claim), H1, H2 and falsifiers 1 to 4 of `protocol.md`, with the same seeds and sizes (200 x 200 runs, 10,000 draws) |
| Code of the records | `lab/`, `lab_plane/` and `naming.py` of `main` at 21f3e80. Since the qwen runs, only the handling of a key limit changed in `lab/` (0ea8cbf, 6f6638a). The request and the records do not change, except `service_tier` default in a request with a pin (see "Attempt 1 (2026-12-01)") |
| Platform | `docker` on the Mac of the owner, `--parallel 6` |

## What changes

- **The model.** `openrouter/google/gemma-4-31b-it`.
- **The names.** The pre-check file is `g7-precheck-m2.toml`. The probe file is `g7-probe-m2.toml` (experiment `g7-probe-m2`). The screen writes `g7-m2.toml` (experiment `g7-m2`).
- **The probe, the screen and the window are new** (decision 1). So the pairs and the doses of model 2 can differ from those of qwen.
- **The date.** The day of the run, after 2026-12-01.
- **The code of the analysis.**
  - `analysis.py` takes the model, the pin and the name of the population file from the probe (`MAIN`). For the qwen probe it writes the committed `g7-main-mid.toml` to the byte (test).
  - `repeat.py` takes the c50 band of R4 from the live dose and the trials for each dose (`BAND`), and `repeat.py bands` computes the bands again. At the live dose 5 and 12 trials the band is the band of `repeat.md`.
  - `repeat.decide` does not class c50 when the flip rate at L is 0.5 or more (decision 4).
  - `repeat.rule0` checks the list price of each call for a model of `repeat.PRICE`.
  - `simulate.log_calls` also gives the usage of each call, for that check. `naming.py` and `lab/` do not change.

## Decision 1: a new probe and a new screen for model 2

**Decision:** stage 1 runs the probe of the pairs 3 to 20 on model 2, and the screen selects the pairs and the window of model 2.

1. A word bias is a property of the model. For qwen, 10 of 18 pairs failed the screen. The pairs that are stable for qwen can drift for model 2.
2. p_nf, the band of H2 and the window come from the policy of the model that runs. The qwen probe cannot give them.
3. The rows and the pair order do not change. So model 2 gets the same candidate pairs, and the same rule selects from them.

What this costs: the pairs of model 2 can differ from the 6 pairs of qwen (3, 4, 5, 7, 8 and 10). Then the comparison of c50 is a comparison of two models, each on its own screened pairs.
The report gives the pairs that both models use.

## Decision 2: no pilot

**Decision:** the study has no pilot trials. Stage 1 is the gate before the population.

1. The pilot of 2026-11-28 tested the kit: the prompt, the parse, the hub, the simulation and the cost. Three runs used that kit since then, and the kit does not depend on the model.
2. Stage 1 applies each stop rule of the pilot to model 2: rule 0, rule 1, rule 2 (as the screen), rule 3 (the window) and rule 5 (the price). The pre-check applies rule 0 before the probe.
3. Rule 4 of the pilot compared 12 trials with the simulation. In stage 2, falsifiers 3 and 4 and H2 make the same checks with 96 trials.
4. A pilot costs about 0.13 USD. The key has about 2.30 USD.

What this costs: a wrong window shows only in stage 2. Then H2 or E fails, and that is a result of the study.

## Decision 3: the fit of the study

**Decision:** the fit of the study (`simulate.policies`), as in the qwen run and at N = 50. No code of the fit changes.

1. The two models then have the same instrument for the screen, the window, p_nf and H2. A change of the fit could change the pairs or L, and then a difference could come from the fit.
2. The comparison of c50 (R4) uses no simulation. Its bands come from the flip counts of qwen only.
3. The post-hoc notes of the report advise a joint fit with no clip for a new study. The lab has no such fit in the screen, and the change of the instrument has the cost of item 1. The clip 0.01 makes the screen stricter. Stage 1 stops if fewer than 4 pairs pass.

## Decision 4: the comparison with qwen

**The reference.** The first qwen run of 2026-11-28: 0, 0, 1, 4, 11, 12 and 12 flips of 12 at c = 0, 1 to 5 and 10. c50 within 30 rounds is 3.29. The repeat of 2026-11-30 gave the same c50.
`repeat.py` compares model 2 with this run: `FIRST_ANALYSIS` and `FIRST_POPULATION` are the qwen run, and `REPEAT_ANALYSIS` and `REPEAT_POPULATION` are model 2.
R0 to R5 of `repeat.md` are then the criteria of model 2. The output of `repeat.py` says "repeat" for model 2.

**The bands of R4.** Under the hypothesis "model 2 has the curve of qwen", c50 of model 2 falls in this band with the chance 0.95.
- A draw takes the flips of each dose of the qwen grid from Binomial(12, p), at the Jeffreys rate (k + 0.5) / 13 of the first run.
- It takes the flips of each dose of the grid of model 2 from Binomial(n, p) of the same curve, linear between the qwen doses.
  n is the trials for each dose of model 2: 12 with 6 pairs, 10 with 5 pairs and 8 with 4 pairs.
- The band is 3.29 plus the 2.5th and 97.5th percentile of the difference of the two c50 values.
  `repeat.py bands` uses 100,000 draws and the seed 0. `repeat.BAND` keeps the edges rounded to 2 decimals, as in `repeat.md`. A test computes two bands again.
- The reference is the first run only, as in R4 of `repeat.md`. So the qwen repeat and model 2 use the same band at L = 1 and 12 trials.
  `n50.md` takes both N = 20 runs, because its band compares two sizes and not two runs.

A grid with no dose under L cannot see a step under L. So the band moves with L:

| L | Doses with feedback | Live dose | 12 trials | 10 trials | 8 trials |
|---:|---|---:|---|---|---|
| 1 | 0, 1, 2, 3, 4, 5, 10 | 5 | [2.66, 3.91] (`repeat.md`) | [2.61, 3.94] | [2.51, 3.95] |
| 2 | 0, 2, 3, 4, 5, 6, 10 | 6 | [2.66, 3.91] | [2.62, 3.93] | [2.51, 3.95] |
| 3 | 0, 3, 4, 5, 6, 7, 10 | 7 | [2.34, 3.91] | [2.23, 3.93] | [2.09, 3.95] |
| 4 | 0, 4, 5, 6, 7, 8, 10 | 8 | [1.60, 3.09] | [1.56, 3.14] | [1.50, 3.29] |
| 5 | 0, 5, 6, 7, 8, 9, 10 | 9 | [1.93, 3.21] | [1.88, 3.24] | [1.81, 3.33] |

**c50 at or below L is not classed (B1 of review 1).** Sometimes the flip rate with feedback at L is 0.5 or more. Then c50 falls between c = 0 and L, and its value comes almost only from the rate at L.
So R4 fails, and the verdict says "c50 is at or below L". The band classes c50 only when the rate at L is under 0.5.
At L = 1 and 2 (N1 of review 2), L is under each band of its row. Then c50 is under the band, and R4 fails with no note, as LOWER.

**The power.** Let the true curve of model 2 be the qwen curve moved by d agents. The table gives the chance of each class at each L, with 12 trials (10,000 studies, seed 1, `power.out` of the workspace).
Each cell gives SAME / HIGHER / LOWER / NOT RESOLVED. No c50 did not occur.

| d (true c50) | L = 1 | L = 2 | L = 3 | L = 4 | L = 5 |
|---|---|---|---|---|---|
| -2.0 (1.29) | 0 / 0 / 1.00 / 0 | 0 / 0 / 1.00 / 0 | 0 / 0 / 0 / 1.00 | 0 / 0 / 0 / 1.00 | 0 / 0 / 0 / 1.00 |
| -1.0 (2.29) | 0.01 / 0 / 0.99 / 0 | 0.01 / 0 / 0.99 / 0 | 0 / 0 / 0 / 1.00 | 0 / 0 / 0 / 1.00 | 0 / 0 / 0 / 1.00 |
| -0.5 (2.79) | 0.59 / 0 / 0.41 / 0 | 0.58 / 0 / 0.42 / 0 | 0.13 / 0 / 0 / 0.87 | 0 / 0 / 0 / 1.00 | 0 / 0 / 0 / 1.00 |
| 0 (3.29) | 0.99 / 0 / 0.01 / 0 | 0.99 / 0 / 0.01 / 0 | 0.80 / 0 / 0 / 0.20 | 0 / 0 / 0 / 1.00 | 0 / 0 / 0 / 1.00 |
| +0.5 (3.79) | 0.72 / 0.28 / 0 / 0 | 0.71 / 0.29 / 0 / 0 | 0.69 / 0.28 / 0 / 0.04 | 0 / 0.13 / 0 / 0.87 | 0 / 0 / 0 / 1.00 |
| +1.0 (4.29) | 0.08 / 0.92 / 0 / 0 | 0.08 / 0.92 / 0 / 0 | 0.08 / 0.92 / 0 / 0 | 0 / 0.80 / 0 / 0.20 | 0 / 0 / 0 / 1.00 |
| +2.0 (5.29) | 0 / 1.00 / 0 / 0 | 0 / 1.00 / 0 / 0 | 0 / 1.00 / 0 / 0 | 0 / 1.00 / 0 / 0 | 0 / 0.80 / 0 / 0.20 |

- At L = 1 and 2 the class finds a move of 1 agent or more, up or down, with the chance 0.92 or more. It misses most moves of 0.5 agents.
- At L = 3 it finds a move of 1 agent or more up with the chance 0.92 or more. A move down gives NOT RESOLVED.
- At L = 4 and 5 the qwen curve flips in about 11 of 12 trials at c = 4. So the study cannot give SAME or LOWER there. It gives HIGHER or NOT RESOLVED.
- L = 4 or 5 comes from a c_pred of 5.5 or more. The qwen pilot predicted 5.0 against a true 3.29, so a wrong prediction of this size can occur.
- The model of the power has the shape of the qwen curve and only the binomial noise of the trials. The pairs and the schedules of model 2 add more noise.

## Stage 1: the pre-check, the probe and the screen

**Calls:** 4 + 5,760. **Estimate:** 0.13 USD. **Hard stop:** 0.19 USD (1.5 x the estimate, the pre-check included).

The owner starts `g7m-go.sh probe` in a plain Terminal window. The script does these steps in this order:

1. **The checks before the key**, with no model call:
   - The Mac is on AC power. The lab worktree is a clean checkout of the reviewed head, and that head is on GitHub (`git ls-remote`).
   - The G7 tests pass. The plan of `g7-probe-m2.toml` gives 5,760 calls.
   - 18 stub trials of `g7-probe-m2.toml` (the model `stub`, no pin, no call) run on `docker` at `--parallel 6`. Each ends in the class `scored`, and no container stays.
   - `deepinfra/fp8` serves the model with `max_tokens`, `temperature` and `reasoning`. Its list price is `repeat.PRICE` within 5%, and its discount is 0.
     Else the script refuses before the key (N2 of review 2). A new price needs a reviewed commit of `repeat.PRICE`.
   - The key credit is above the hard stop plus 0.40 USD.
2. **The pre-check** (S2 of review 1): `lab run studies/g7/g7-precheck-m2.toml` in a folder of its own. It makes 4 calls with the pin of the probe.
   `repeat.rule0` must hold on exactly 4 calls. Each call must show the provider DeepInfra, a reasoning field with 0 reasoning tokens and the list price.
   A call that fails rule 0 is final: the script stops before the probe, and Gemma fails stage 1 at rule 0.
   Another count of calls, or no call in the log, is not final (N3 of review 2). The script stops and asks the owner, and the fallback does not start.
   Then the script projects the spend of stage 1 before the probe starts: the spend so far plus 5,760 calls at the mean cost of a pre-check call plus 24 prompt tokens.
   The probe prompts (H = 3) are about 24 tokens longer than the pre-check prompts (H = 1). If the projection reaches 0.95 x the hard stop, the script stops before the probe.
   No file lets the probe go on (P1 of the delta check of review 2). A higher price needs a new hard stop, a review and a new REV1.
3. **The probe:** `lab run studies/g7/g7-probe-m2.toml --profile docker --parallel 6`, with a watcher each minute.
   The watcher stops the lab at the hard stop of stage 1 and after 3 failed reads in a row. It also stops it with no spend for 5 minutes, on battery power, after a sleep and after 6 hours.
4. **Stop rule 0** (with the list price) when the first probe trial has ended. A failure is final. The trials run in parallel, so many calls can be paid before rule 0 runs. In attempt 1, 4,727 calls (0.0969 USD) were paid. The hard stop of stage 1 limits the spend. After the probe, the rule runs again on each call.
5. **The probe runs one time.** A trial of the class `platform`, `budget` or `format` runs again one time.
   The script moves `TRIAL.jsonl` to the first free `TRIAL.N.jsonl` with `mv -n` and resumes. A new full probe makes a new study.
6. **Stop rule 5 (the price).** The measured cost of a probe call (`plan.measured`) must not be above 1.5 x the estimate of one call at the list price of the model (`repeat.PRICE`, 100 prompt and 5 reply tokens: 3.3e-05 USD for Gemma).
   If it is, stop. The owner decides if stage 2 runs at the measured price (the file `rule5-stage2-go`).
7. **The screen:** `analysis.py screen PROBE --out g7-m2.toml`, into the workspace folder. It applies stop rule 1, stop rule 2 as a filter, the bound at c = 0, the choice of pairs, the fallback and stop rule 3.
8. `simulate.py PROBE --rows ROW ...` with the rows of `g7-m2.toml`. It gives the no-feedback curve, the curves at R = 20 and 60, and c_pred.
9. The script prints the values of the section "Set after the probe" and stops.

**The outcomes of stage 1 that stop the study:**

| Outcome | What it means | Next step |
|---|---|---|
| The pre-check fails, or stop rule 0 fails | The pin did not hold: the reasoning is not off, the provider is not DeepInfra, the log has no reasoning field, or a call is not at the list price | Stop. Report it. In attempt 1, the fallback model could run (see "The model and the pin"). In attempt 2, the study ends (see "Attempt 1 (2026-12-01)") |
| Stop rule 1 fails (under 95% of the replies are valid) | Model 2 does not reply with one word of the list | Stop and ask. The prompt does not change in this study |
| Fewer than 4 pairs pass, and more than half of the failed pairs fail stop rule 2 | NOT TESTABLE: model 2 does not use its memory in the sense of rule 2, as the small qwen model | Stop. Report the counts of the screen as the finding |
| Fewer than 4 pairs pass, in each other case | NOT TESTABLE: model 2 has a word bias on most pairs | Stop. Report the share of the pairs that fail |
| Stop rule 3 (no window) | The simulation of model 2 has no c50 up to c = 9 within 30 rounds | Stop and ask. Report the curves of `simulate.py` |
| Stop rule 5 fails | The price is above the design | Stop. The owner decides |

**The report of stage 1, in each case.** It describes model 2 against the qwen probe of 2026-11-28:
- the share of the pairs that pass the screen (qwen: 8 of 18),
- the count of the pairs that fail stop rule 2, and the count that fail only the bound at c = 0 (qwen: 2 and 8),
- c_pred and L (qwen: c_pred 2.93 at R = 30, L = 1),
- the valid share of the replies and the measured price of a call.

Else stage 1 passes. Copy `g7-m2.toml` to `studies/g7/`, fill the section below, commit and push before the first paid call of stage 2.

## Set after the probe

These values come from stage 1 of attempt 2 (2026-12-01, `gemma-4-31b-it/attempt2/set.txt`) by the rules above. Rule 0 held on each of the 5,760 probe calls. 16 of 18 pairs pass the screen: 0 fail stop rule 2, and 2 fail only the bound at c = 0.

| Item | Rule | Value |
|---|---|---|
| Pairs | The first 6 pairs that pass the screen (or 4 or 5) | 3, 4, 5, 7, 8 and 9 (12 rows) |
| L, doses and live dose | The window rule | L = 2: doses 0, 2 to 6 and 10, live dose 6 |
| Band of R4 | The cell of L and of the trials for each dose (12, 10 or 8) in the table of decision 4 | [2.66, 3.91] (L = 2, 12 trials for each dose) |
| Measured price | The spend of the probe folder over its calls with a cost (`plan.measured`) | 0.00002046 USD for each call |
| Estimate of stage 2 | The calls of `g7-m2.toml` (`plan.py`) x the measured price | 44,640 calls x 0.00002046 = 0.9133 USD |
| Hard stop of stage 2 | 1.5 x the estimate of stage 2 | 1.3700 USD |
| Projected spend | Over the last 10 minutes: a mean cost of a priced call above 1.40 x the measured price, or mean tokens of a call above 1.15 x the mean of the probe (`results.calls` of the probe folder, the field `tokens`) | a mean cost above 1.40 x 0.00002046 USD, or mean tokens above 115.9 |
| Commit of `g7-m2.toml` | The commit of the screen output | debd22258eb2e88210376fcba9cfa924ce6f96b8 |

## Stage 2: the population

**Calls:** 46,800 at L = 1 (the most) to 38,160 at L = 5.
**Estimate:** 1.03 USD at L = 1 and 0.84 USD at L = 5.
**Hard stop:** 1.5 x the estimate at the measured price.

The owner starts `g7m-go.sh population` in a plain Terminal window. The script does these steps in this order:

1. The checks before the key of stage 1, with these changes:
   - From the head of stage 1 to the new head, only `g7-m2.toml` and the section "Set after the probe" of `model2.md` change.
   - `studies/g7/g7-m2.toml` is the screen output of stage 1, byte for byte.
   - The stub trials are the rows of `g7-m2.toml` at c = 0 with the model `stub`.
2. Run the population: `lab run studies/g7/g7-m2.toml --profile docker --parallel 6`.
3. Apply stop rule 0 (with the list price) when the first trial ends and again at about 30 minutes, as in `n50.md`. A read error is not a failure. A failure is final: the run stops and does not resume.
4. Watch the spend each minute (`plan.measured`, with a call with no cost at the bound price of one call). Stop at the hard stop (final). Stop at the projected spend, at 3 failed reads in a row, or when the watcher wrote no spend for 5 minutes. These stops resume only after the owner writes the cause in the log.
5. **Stop rule 7.** Do not look at a contrast before all trials end. Do not run `lab report` on the population. The analysis runs one time.
6. A trial of the class `platform` or `budget` runs again: move `TRIAL.jsonl` to the first free `TRIAL.N.jsonl` with `mv -n`, and resume. A trial of the class `format` does not score. If more than 2 trials have no record, the study has no result.
7. After all trials: rule 0 on each call, `analysis.py` one time, then `repeat.py`.

## The verdict and what each outcome means

After all trials end:
1. Run `PYTHONPATH=. python studies/g7/analysis.py results/g7-probe-m2 results/g7-m2` one time, through `heavy.sh` (about 10 minutes). Keep the output as `analysis.txt`.
2. Run `PYTHONPATH=. python studies/g7/repeat.py QWEN/analysis.txt QWEN/main-mid analysis.txt results/g7-m2`. QWEN is `emergence-design/main` of the workspace.

R0 of `repeat.py` decides rule 0. The rule 0 line of `analysis.py` does not check the price.
If more than 2 trials have no record (`analysis.py` names each one), the verdict is NO RESULT, and the table below does not apply.
Else the verdict of model 2 comes from the output of `repeat.py`, in this order:

| `repeat.py` gives | Verdict of model 2 | What it means |
|---|---|---|
| NO VERDICT (R0 fails) | NO VERDICT | The pin did not hold. The study says nothing |
| NULL NOT TRUSTED (falsifier 3 is true) | NULL NOT TRUSTED | A live trial flipped where p_nf does not permit it. So E is not valid. The report gives the flips of the live arm and of the arm with feedback at L + 4 |
| DOES NOT REPEAT (R1 fails), and the flip rate at c = 10 is 0.75 or more or c50 is above L + 4 | THRESHOLD ABOVE THE WINDOW: E NOT SHOWN | The window is too low for model 2. The population flips at the top dose, but E has no dose with a flip |
| DOES NOT REPEAT (R1 fails), in each other case | NO EMERGENCE | The population of model 2 does not flip more than the same calls without the real partner words |
| R5 failed | DRIFT | c = 0 flips in 2 or more of 12 trials. The convention of model 2 is not stable, so c50 is not a critical mass |
| R4 failed, "c50 is at or below L" (L = 3 to 5) | AT OR BELOW L: NOT RESOLVED AGAINST QWEN | The flip rate at L is 0.5 or more. c50 is L or less, and the band cannot class it |
| R4 failed with c50 None | NO THRESHOLD | No dose up to c = 10 reaches a flip rate of 0.5 within 30 rounds |
| REPEATS, or only R2 or R3 failed | SAME THRESHOLD | The claim holds for model 2, and c50 is in the band of qwen |
| R4 failed, c50 above the band | HIGHER THRESHOLD | The claim holds, and model 2 needs more committed agents than qwen |
| R4 failed, c50 under the band (at L = 1 and 2 also a c50 at or below L) | LOWER THRESHOLD | The claim holds, and model 2 needs fewer committed agents than qwen |

- A failed R2 adds "without shown control" to the verdict: H1 is not positive.
- A failed R3 adds "with a weaker step at the live dose": the flip rate with feedback at L + 4 is under 0.75.
- "The claim holds" means: rule 0 holds, E passes, falsifier 3 is false, and c = 0 flips in fewer than 2 of 12 trials.
- Each verdict holds for this model, this provider, its screened pairs, N = 20, H = 3 and R = 30 only. Two models do not give a law for all models.
- The report also gives the flip counts of both models side by side, c50 within 20 rounds and the step width.
  It gives the live arm row by row, the pairs that both models use, and the invalid plays.

## The cost

| Stage | Calls | Estimate (USD) | Hard stop (USD) |
|---|---:|---:|---:|
| 1: the pre-check and the probe | 5,764 | 0.13 | 0.19 |
| 2: the population at L = 1 | 46,800 | 1.03 | 1.54 |
| Total | 52,564 | 1.16 | 1.73 |

- The estimate takes 100 prompt and 5 reply tokens for each call at the list price of the endpoint (2.2e-05 USD). With the tokens of a qwen call it is 2.04e-05 USD.
- For qwen, the list price times the tokens of the Inspect log gives 1.96e-05 USD for each call. The probe measured 1.94e-05 USD. The discount on the endpoint page did not show in the spend.
- The bound of one call is 8.64e-05 USD (400 prompt and 16 reply tokens).
- With the fallback model, stage 1 is about 0.06 USD and stage 2 about 0.46 USD at L = 1.
- The key has about 2.30 USD. The total hard stop leaves about 0.57 USD.
- No droplet runs.

## The stop rules before the key

- The lab is at the pushed head of `study/g7-model2`, and the working tree has no change. The G7 tests pass: `python -B -m unittest discover -s tests -p 'test_g7.py'`.
- Stage 1: 18 stub trials of `g7-probe-m2.toml`. Stage 2: the stub trials of the rows of `g7-m2.toml` at c = 0. Each runs on `docker` at `--parallel 6` and ends in the class `scored`.
- The endpoint and the list price pass the check of stage 1, step 1.
- The key credit (`limit_remaining`) is above the hard stop of the stage plus 0.40 USD.
- The Mac is on AC power. The lab runs under `caffeinate -i -s`, through `heavy.sh`, in a Terminal window.

## Attempt 1 (2026-12-01)

I added this section after attempt 1. It is the one change of this file after the first paid call of attempt 1. It changes three things:
the request of the pin (`service_tier` default), the step after a rule 0 failure (the study ends, and the fallback does not run) and the output folder (`gemma-4-31b-it/attempt2/`). It loosens no rule.
By the rule at the top of this file ("A change after the first paid call of a stage makes a new study"), attempt 2 is a new study with the same rules.
It replaces the pre-registered step after a rule 0 failure, which was the fallback model. The coordinator chose attempt 2 before any screen of attempt 1.
The freeze of this file applies again from the first paid call of attempt 2.

**What stopped it.** The pre-check passed with 4 calls at the list price. Then rule 0 stopped the probe 15 minutes after its start.
- 15 of 4,727 probe calls cost exactly 1.485 x the list price of `deepinfra/fp8` (1.5 x 0.99). That is the price of `deepinfra/fp8/priority`.
- The Inspect log has 4,727 probe calls. 4,721 of them have a reply and a cost in the records. The stop cut the other 6, so they have no cost.
- Rule 0 found 13 of these calls in the first 3,840 calls that it read. 12 of the 18 probe trials ended. No screen was computed.
- Attempt 1 spent 0.0969 USD. Its data is in `gemma-4-31b-it/` of the workspace folder (`go.log`, `g7-probe-m2/` and `state-probe` with `rule0=failed`).

**The cause.** The pin of the lab sends only `provider.order`, `provider.allow_fallbacks` and `provider.require_parameters` (`lab/glue.py`, `request_body`).
The OpenRouter docs (https://openrouter.ai/docs/guides/features/service-tiers.md) say that "priority endpoints of open-weight models also compete for default traffic".
They also say that `service_tier: "default"` "keeps priority endpoints of open-weight models out of the pool".
The qwen model has only `deepinfra/fp8` on DeepInfra, so no published qwen run is affected.

**The fix.** `request_body` adds `service_tier: "default"` to each request with a pin. Nothing else in the request changes.
Before the key, `g7m-go.sh` reads the request bytes of the pin as the OpenRouter client of Inspect sends them, with no model call. It refuses if `service_tier` is not `default`.
Rule 0 does not check the `service_tier` field of the reply. The price check already finds a priority call (1.485 x the list price is far outside 5%).

**Attempt 2.**
- Attempt 2 runs stage 1 and stage 2 of this file with no change and with the fixed pin. Its output folder is new: `gemma-4-31b-it/attempt2/`.
- Only the spend of attempt 2 counts against the hard stops of attempt 2. The key had about 2.30 USD before attempt 1. So about 0.47 USD stays above the total hard stop of attempt 2.
- The report gives the data of attempt 1. No result of this study uses it.
- A rule 0 failure in attempt 2 is final, as before. Then the study ends, and the fallback model does not run.
  The reason: `deepseek/deepseek-v4-flash` also has the endpoint `deepinfra/fp8/priority`. Its requests get the same fix. So it has the same endpoint risk if the fix does not hold.
