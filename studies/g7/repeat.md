# Study G7: the repeat at N = 20 (pre-registration)

This file fixes the repeat of the G7 main study before any data of the repeat. I wrote it on 2026-11-30.
Nobody changes this file after the first paid call of the repeat. A change after that call makes a new study.
The owner chose the repeat at N = 20 first, on the profile `k8s-gvisor`, on one DigitalOcean droplet. N = 50 comes after this run, with its own design.

The run scripts are in the lab workspace (`runtime-orchestrator/.work/lab-v1/g7-repeat/`), not in this repository.
`g7r-go.sh` drives the droplet from the Mac of the owner, and `g7r-run.sh` runs on the droplet.

## What the repeat tests

- The question: does the result of the main study of 2026-11-28 (`docs/study-report-g7.md`) hold in a second run of the same design?
- **This is a repeat, not an isolation test.** G7 runs no command in the sandbox. `naming.py` makes no `Run` action.
  The lab runs each step function and each model call in the lab process (`lab/drive.py`).
  Each trial still gets a gVisor pod, but no play runs in it. So the profile is not a variable of the study.
- A disagreement cannot isolate a platform effect. The profile, the date, the host of the lab process and the state of the provider change together (Codex, `bad-cop.md` S1 of the audit of 2026-11-30).
- An agreement shows that the result repeats, and that a second stack (K3s with gVisor on a droplet) carries the study.

## What stays fixed

| Item | Value |
|---|---|
| Model and pin | `openrouter/qwen/qwen3.8-27b`, `pin = {provider = "deepinfra/fp8", temperature = 0.5, reply_tokens = 16}`. Reasoning is off. The request sets `allow_fallbacks = false` and `require_parameters = true` |
| Word pairs | The pairs 3, 4, 5, 7, 8 and 10, both incumbents of each pair: 12 rows |
| Kit | N = 20 players, memory H = 3, R = 30 rounds (600 calls for each trial), the flip rule 2/3 or more B over the last 3 rounds |
| Doses | c = 0, 1 to 5 and 10 with feedback, and the live arm at c = 5 that shows each uncommitted partner as A |
| Size | 96 trials, `repeats = 1`, 46,800 calls |
| Population file | `g7-main-mid.toml`, not changed. Its SHA-256 is `a51a1350dc116ed7b2f657f569617a0db58139eecffa140a19a7eb7b0f84c873`, the file of the screen commit 50866f7 |
| Code of the records | `lab/`, `lab_plane/` and `naming.py` give the code digest `d3fd3f9c3f1fb2f6`, the digest in each trial row of the first run. The droplet checks it before the key |
| Code of the analysis | `simulate.py`, `analysis.py`, `plan.py` and `experiments/g5_contrasts.py` have no change since 969243e, the commit of the first run |
| Probe | The probe folder of the first run (decision 2) |
| Schedules | The same rows, so the same pairing and word-order schedules (decision 1) |
| Parallel trials | `--parallel 6` |
| Analysis | `analysis.py` with the design values (200 x 200 runs, 10,000 draws, seed 0) |

## What changes

- **The profile.** `k8s-gvisor`: K3s v1.37.1+k3s1 with gVisor 20261019.0 (`deploy/k3s-gvisor.sh`), on one droplet `s-8vcpu-16gb-amd` in `lon1`.
  The first run used `docker` on the Mac of the owner.
- **The date.** The day of the run, after 2026-11-30. The first run was on 2026-11-28.
- **The host.** The lab process runs on the droplet, so its network path to OpenRouter changes.
- **The Python environment.** The droplet makes the lab venv from `measure/requirements.lock`.
  The venv of the first run has the same versions of `inspect-ai` (0.3.287), `inspect-k8s-sandbox` (0.14.0) and `openai` (3.42.0). The run keeps `pip freeze`.
- **The commit.** The branch `study/g7-repeat` adds this file, `repeat.py` and two rows of `README.md`. The code digest does not change.
- **Not in the repeat: the fixes of the audit of 2026-11-30.** Findings 2 and 3 (the pool and the clip of `simulate.py`) are post-hoc notes. They must not change the code, because the screen, p_nf and the band would then change.
  Finding 1 is wording and finding 4 adds tests. Neither changes a record or a published number. A corrected analysis can run on both folders later, as a separate analysis.

## Decision 1: the same schedules

Each row has its own seed. The seed gives the pairs of each round and the shown order of the two words. So the same rows give the same schedules.

**Decision:** the repeat keeps the same rows and the same schedules. It does not use a new seed.

Reasons:
1. **The model is not deterministic, so a repeat on the same schedules is not trivial.** The pin sets the temperature 0.5. The lab sends no seed: the request has `max_tokens`, `reasoning_effort = "none"`, the temperature and the provider settings (`lab/glue.py`).
   In the probe of the first run, 1,856 prompts went out 2 or more times with the same text. 558 of them got two different plays.
   I counted this on the kept Inspect log on 2026-11-30, with no model call. Also, the fitted policy has many memory states with a chance of B between 0.2 and 0.8.
2. With the same schedules, a difference comes from the sampling of the model and from the provider. It does not come from a new draw of the pairs and the shown orders.
   That is the direct check that the first result was not a chance draw of the sampling.
3. The audit recommendation and Codex (S1) keep the schedules fixed.
4. A new seed needs new rows in `naming.py`. That changes the code digest, the screen and the population file. `analysis.py` then refuses the new population against the first probe. So the repeat would not run the reviewed code.

What this costs: the repeat does not measure the variation from the schedules. Each run already has 12 schedules (one for each row), and the bootstrap over the word pairs covers part of that variation.
A run on new schedules is a separate study.

## Decision 2: no new probe and no new screen

**Decision:** the repeat uses the probe folder of the first run (`probe-main-mid`, 5,760 calls). The probe and the pair screen do not run again.

Reasons:
1. The screen selects the pairs and the window from the probe. The selection is sensitive: a small change of the fit puts pair 9 in the place of pair 10 (audit A2.3).
   So a new probe can select other pairs or another L. Then the repeat would not keep the 6 pairs and the doses fixed.
2. `analysis.py` repeats the screen from the probe and refuses a population file that is not the file of that screen. With the first probe, it accepts the unchanged `g7-main-mid.toml`.
3. p_nf, the H2 band and the predicted curve then stay the same numbers. So a difference in E, H1, the falsifiers or c50 comes from the population only.
4. It saves about 0.10 USD and about 11 minutes.

What this costs:
- The repeat does not check the probe, p_nf or the simulator again. Its H2 compares the new trials with the prediction of the first probe.
- Stop rule 0 has no probe before the population. It runs on each population call after the run (R0 below).
  The pin has `allow_fallbacks = false`, so OpenRouter cannot send a call to another provider. A free check of the endpoint runs before the droplet.

## The replication criteria

This section fixes them now, before the run. The numbers of the first run come from `docs/study-report-g7.md` and `main/analysis.txt` of the design workspace.

| Measure | First run |
|---|---|
| Flips with feedback within 30 rounds, c = 0, 1, 2, 3, 4, 5, 10 (of 12 each) | 0, 0, 1, 4, 11, 12, 12 |
| Live arm at c = 5 (each uncommitted partner shown as A) | 0 of 12 |
| E | 0.467, 5th percentile 0.350: pass |
| H1 | T = 1.133, 90% interval [0.75, 1.54422]: positive |
| c50 within 30 rounds | 3.29, 90% interval over the word pairs [2.83, 3.56] |
| c50 within 20 rounds | 4.00, interval [3.40, 4.60] |
| Falsifiers 1 to 4 | none true |

**The result repeats** when each of R0 to R5 holds:
- **R0 (validity).** Stop rule 0 on each population call: the provider is DeepInfra, the reasoning tokens are 0, and no call lacks the reasoning field.
- **R1.** E passes: the 5th percentile of the bootstrap is above the margin 0.
- **R2.** H1 is positive: the lower end of its 90% interval is above 0.
- **R3.** At c = 5, the flip rate with feedback is 0.75 or more (9 of 12 or more), and falsifier 3 is false.
  0.75 is the lower end of the H2 band of the first run at c = 5. The p_nf of each row is 0 at c = 5. So falsifier 3 is false only when no live trial at c = 5 flips.
- **R4.** c50 within 30 rounds is in the band [2.66, 3.91].
- **R5.** Falsifier 4 is false: c = 0 flips in fewer than 2 of its 12 trials.

The band of R4 comes from the flip counts of the first run. Each draw takes the count of each dose from Binomial(12, p), with p = (k + 0.5) / 13 (the Jeffreys rate of the first run).
It draws one first run and one repeat, and takes the difference of their c50 values. The 2.5th and 97.5th percentiles of the difference over 100,000 draws (seed 0) are -0.625 and +0.625. The band is 3.29 plus these values.
The band is wider than the interval over the word pairs of the first run, because both runs have trial noise.

What each outcome means. `repeat.py` gives one verdict in this order:
- **NO VERDICT** (R0 fails): the pin did not hold in the repeat. The repeat says nothing about the claim. Find the cause before another run.
- **NULL NOT TRUSTED** (falsifier 3 is true): a live trial at c = 5 flipped where p_nf does not permit it. E is not valid in the repeat. This weakens the claim of the first run that the flip needs the real words of the uncommitted partners. Stop before N = 50 and find the cause.
- **DOES NOT REPEAT** (R1 fails): the population does not flip more than the same calls without the real partner words. The main claim fails in the repeat. The G7 report must say so. No N = 50 run.
- **REPEATS** (each of R0 to R5 holds): the result holds in a second run with the same design. It is repeatability of the model and the provider, not an isolation result.
- **PARTLY REPEATS** (R1 holds, and one or more of R2 to R5 fail). The verdict names each failed criterion:
  - R2 fails: emergence without shown control in the repeat.
  - R3 fails with 0.75 not reached: the step at c = 5 is weaker or later than in the first run.
  - R4 fails: the effect repeats, but the critical mass moved. Report both c50 values. A design at N = 50 then needs a wider dose grid.
  - R5 fails: the convention is not stable in the repeat. The report claims drift at c = 0, not a critical mass.

Each outcome holds for this model, this provider and these 6 word pairs only. The report also gives the share of the 96 trial cells (row and arm) with the same flip outcome in both runs, as a description.

**Trials that do not score.**
- A trial of the class `format` (a cut record) does not score. `analysis.py` leaves it out and counts it. R3 uses the rate over the scored trials.
- A trial of the class `platform` or `budget` cannot run again, because a run cannot resume on a new droplet (`kube-target.json` pins the cluster).
  If 2 or fewer trials have such a class, the analysis runs with `--leave-out` and names them. If more trials have such a class, the repeat has no result.

## The stop rules

- **Before the droplet, with no model call:** the lab is at the pinned commit of `study/g7-repeat` and has no change. The code of the first run has no change since 50866f7. The probe folder and the analysis of the first run are on the Mac.
  The endpoint `deepinfra/fp8` serves the model with `max_tokens`, `temperature` and `reasoning`. Its list price is not above the price of the first run (0.15 and 1.875 USD for each million prompt and reply tokens).
  The key credit (`limit_remaining`) is above 1.40 USD. No droplet with the tag `rto-lab-v1` is live. The Mac is on AC power.
- **Before the key, on the droplet:** the setup ends within 30 minutes. The code digest is `d3fd3f9c3f1fb2f6`, and the population file has the SHA-256 above.
  12 stub trials (no model call) of the 12 rows run on `k8s-gvisor` at `--parallel 6`. They end in one try, each of the class `scored`, and leave no lab namespace.
  If a check fails, the Mac deletes the droplet. No paid call happened then.
- **The spend.** A watcher on the droplet stops the lab (SIGTERM) at a spend of 1.3658 USD, or after 3 failed spend reads in a row.
  The Mac also stops the run when its poll shows that spend. It also stops the run when the watcher wrote no spend for 5 minutes.
  A call with no cost counts at the bound price of one call (400 + 16 tokens), as in `main-go.sh`.
- **The time.** The population stops after 120 minutes. The watcher on the droplet and the Mac both apply this rule. The first population took 69 minutes on `docker` at `--parallel 6`.
  The droplet has a TTL of 3 hours: the watchdog of `droplets.py` deletes it then. The Mac stops the population 25 minutes before the TTL. Then the stop, the copy and the delete end in time.
- **The Mac.** The run stops when the power changes to battery, or when two checks are more than 120 seconds apart (a sleep).
- **The key.** A key scan reads each result file on the droplet before any result leaves. If a file has the key, no result leaves, and the Mac deletes the droplet.
- **A stop after the key** ends the repeat without a result. The Mac copies the results that pass the key scan, as a record. A new start pays for the whole population again, and it needs the word of the owner.
- **Stop rule 7.** Nobody looks at a contrast before all 96 trials end. The poll shows the spend and the class counts of `lab status` only. Nobody runs `lab report` on the population. The analysis runs one time.

## The cost

- **The estimate is 0.9105 USD of model calls.** That is the measured spend of the first population: 46,800 calls at 0.00001946 USD each.
- On 2026-11-28 the endpoint had a discount of 25% on the list price. If the discount ends, the population costs about 0.9105 / 0.75 = 1.21 USD, under the hard stop.
- **The hard stop is 1.3658 USD**, 1.5 times the estimate. The watcher checks the spend each minute. One minute of spend is about 0.014 USD at the rate of the first run.
- **The droplet** `s-8vcpu-16gb-amd` costs 0.16667 USD for each hour. The run takes about 1.5 hours, so about 0.25 USD. The TTL of 3 hours caps it at 0.50 USD.
- Total: about 1.16 USD, and at most about 1.88 USD.
- The probe of the first run is not paid again (decision 2).

## The analysis

1. After all trials end, run `PYTHONPATH=. python studies/g7/analysis.py PROBE POPULATION` one time.
   PROBE is the probe folder of the first run, and POPULATION is the population folder of the repeat. It takes about 10 minutes.
2. Run `PYTHONPATH=. python studies/g7/repeat.py FIRST_ANALYSIS FIRST_POPULATION REPEAT_ANALYSIS POPULATION`.
   It gives the flip counts of both runs and the trial cells with the same outcome. It also gives c50 within 30 and 20 rounds, R0 to R5 and the verdict.
   `repeat.py selftest` checks the decisions. On the first run against itself, it gives REPEATS and 96 of 96 cells.
3. Add a short section to `docs/study-report-g7.md` with the verdict and both runs side by side, in a separate commit after the run.
