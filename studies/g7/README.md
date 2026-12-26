# Study G7: a committed minority tips a naming convention

The claim: peer feedback between private memories makes a critical mass. The same calls do not make it when the hub shows each uncommitted partner as playing A.
A population of agents keeps a convention on the word A. A committed minority of c players always plays the word B.
The knob is c. The population flips to B only above a critical mass.

The documents of this folder come from a private development repository. The commit hashes, the design notes and the logs that they name are not here, so a reader cannot check here that a pre-registration came before its run ([the report](../../docs/study-report-g7.md) tells more).
It needs the key `pin` of the experiment file (lab README, "The experiment file").

## The result

The main study ran on 2026-11-28 at the mid rung and is complete. The report is [`docs/study-report-g7.md`](../../docs/study-report-g7.md).
E, H1 and H2 pass, and no falsifier is true. The pair screen took out 10 of the 18 probed pairs. The report gives the limits.
E is almost automatic after the screen, so the live no-feedback arm is the main check of the null. At c = 5, 0 of 12 trials of this arm flipped, and 12 of 12 with the real partner words.
The arm shows each uncommitted partner as playing A. So by itself it cannot tell a closed feedback loop from the exposure to the same B words.
The yoked arm (`yoke.md`, 2026-12-03) answers this for the 48 source trials at c = 2 to 5: verdict EXPOSURE. Each player got the partner words of its source trial, so the loop was open.
It flipped at 28 of the 28 flipped sources and at 0 of the 20 others. The closed loop of the same day flipped at 23 of the 28 and at 4 of the 20.
So at the 28 trials whose source flipped, the words of the source carry the flip, and the closed loop adds no flip beyond the exposure that it made. At the 20 others, the loop can make new B words.
This holds for `qwen3.8-27b`, these 6 pairs, the sources of 2026-11-28, H = 3 and R = 30.
This does not show that the words can arise without the loop. The report ("The yoked arm") gives the limits.

## Check the results

You need Python 3.12 and a checkout. You need no key and no other package.

```
python3.12 studies/g7/reproduce.py          # a few seconds
python3.12 studies/g7/reproduce.py --full   # about 10 minutes
```

- The first command plays each recorded trial of the main study again through the code of the lab, with the recorded replies in place of the model.
  Each of the 52,560 prompts and each result must be equal to the recorded one.
  Then it computes the flip rates and c50 of each run from the 768 recorded results, and compares c50 with the published values: 3.29 (twice), 8.00, 18.00 and 36.00 for qwen, and 4.20 for the second model.
- `--full` also runs the pre-registered analysis of the main study and compares its output with `data/analysis.txt`.
  It does not compare the two lines that count the calls of each provider, because the Inspect logs of the runs are not in this repository.

For the other runs, `data/` has the result of each trial but not the replies. The first command does not check E, H1, H2 or a verdict.

To pay for a new run, you need Docker and an OpenRouter key in `OPENROUTER_API_KEY`. The population has 46,800 calls.
It cost 0.91 USD with a discount of the provider (1.21 USD at the list price) and took about 70 minutes on 2026-11-28.
Before the run, make sure that the endpoint of `pin` still serves the model. Another endpoint or model is another study, with its own probe (`model2.md`).

```
python3.12 -m venv .venv && . .venv/bin/activate && pip install -e .
mkdir -p results && tar -xJf studies/g7/data/main.tar.xz -C results
lab run studies/g7/g7-main-mid.toml --profile docker --out results/new --parallel 6
PYTHONPATH=. python studies/g7/analysis.py results/probe-main-mid results/new > results/new.txt
PYTHONPATH=. python studies/g7/repeat.py studies/g7/data/analysis.txt results/main-mid results/new.txt results/new
```

The analysis also prints that stop rule 0 fails for `results/probe-main-mid`, because the archive has no Inspect log. For `results/new`, this rule must hold.
The last command compares the new run with the main study and prints a verdict by the criteria of `repeat.md`.

## Files

| File | Content |
|---|---|
| `reproduce.py` | The check of the results from `data/`, with no model call ("Check the results") |
| `data/main.tar.xz` | The run folders of the main probe and the main study: `run.json` and each event of each trial, with the prompts, the replies and the cost of each call |
| `data/records.jsonl.xz` | The result of each trial of the main study, the repeat, the runs at N = 50, 100 and 200 with their anchors, the second model, and the yoked arm with its anchor |
| `data/analysis.txt` | The output of `analysis.py` on the main study |
| `naming.py` | The task module (rows, prompt, parse, measures, `validate`, `evaluate`) and the arrangements. With the option `sb`, each play is the output of one `Run` in the sandbox (`sandbox.md`). The arm `y` reads its sources from `yoke-source.json` (`yoke.md`) |
| `simulate.py` | The pooled fit of the policy, the simulation with and without feedback, p_nf, E, H2, stop rules 0 to 3, the window and the probe command |
| `analysis.py` | The pair screen of the main probe, which selects the pairs and the window and writes `g7-main-mid.toml`, and the analysis of the main study: E, H1, H2, the falsifiers and the descriptions. The analysis repeats the screen. It refuses a population file whose values differ from the file of the screen, and a folder that is not complete |
| `posthoc.py` | Post-hoc checks of the fit on the main probe, after the result (audit of 2026-11-30): five fits, their predicted curves and the screen with three of them. No published number changes |
| `plan.py` | The dry plan: the calls of experiment files, the estimate and the bound of their cost, stop rules 5 and 6 |
| `g7-probe-small.toml`, `g7-probe-mid.toml` | Pilot step 3: the probe of H = 3 on the rows `naming-1-a` and `naming-2-a` (640 calls) |
| `g7-pilot-small.toml`, `g7-pilot-mid.toml` | Pilot step 7: 12 population trials, N = 20, H = 3, R = 30 |
| `protocol.md` | The main study: the pilot result, the window, the size, the cost, the hypotheses, the falsifiers, the stop rules and the commands |
| `g7-probe-main-mid.toml` | The main probe of H = 3 on the first incumbent of the pairs 3 to 20 (5,760 calls) |
| `g7-main-mid.toml` | The screen of the main probe wrote it (commit 50866f7): 96 trials on both incumbents of the pairs 3, 4, 5, 7, 8 and 10, at c = 0, 1 to 5 and 10, and the no-feedback arm at c = 5 (L = 1). It has 46,800 calls |
| `repeat.md` | The pre-registration of the repeat at N = 20 on `k8s-gvisor`: what stays fixed, the schedules, the reuse of the main probe, the replication criteria, the stop rules and the cost |
| `repeat.py` | The comparison of the repeat with the first run: the flip counts, the trial cells with the same outcome, the criteria R0 to R5 of `repeat.md` and the verdict. `repeat.py selftest` checks the decisions, and `repeat.py bands` computes the c50 bands of R4 (`BAND`). For a model of `PRICE`, or with a given price and its levels (`yoke.md`), rule 0 also checks the price of each call |
| `n50.md` | The pre-registration of the run at N = 50: the comparison of the critical mass as a share or a count of N, the doses, the live arm, the anchor, the bands, the power, the cost and the stop rules. It ran on 2026-11-30 (verdict SHARE) |
| `g7-n50-mid.toml` | The population of `n50.md`: 120 trials on the 12 rows of `g7-main-mid.toml`, N = 50, R = 30, at c = 0, 2, 4, 6, 8, 10, 12, 16 and 25, and the live no-feedback arm at 12. It has 145,800 calls |
| `g7-n50-anchor-mid.toml` | The anchor of `n50.md` on the day of the run: the 24 trials of `g7-main-mid.toml` at N = 20, c = 3 and c = 4. It has 11,880 calls |
| `n50.py` | The analysis of `n50.md`: E, H1, the falsifiers, c50 at N = 50 and its class against the two bands of N = 20, S2, the anchor, H2 and the verdict. `n50.py bands` gives the bands. With `--n 100` it is the analysis of `n100.md`: the share band from N = 20 (lower edge) and N = 50 (upper edge), and the count band from N = 50. With `--n 200` it is the analysis of `n200.md`: the share band from N = 20 (lower edge) and N = 100 (upper edge), the count band from N = 100, rule 0 with the list price, and the V4 band of N = 200 (c = 4 in 6 to 12, with the band of `n50.md` as a description) |
| `model2.md` | The pre-registration of G7 on a second model (`gemma-4-31b-it` on DeepInfra fp8) at N = 20: the model, the stages, the comparison with qwen, the bands of c50 for each window, the verdicts, the cost and the stop rules. It ran on 2026-12-01 (attempt 2, verdict HIGHER THRESHOLD) |
| `g7-probe-m2.toml` | Stage 1 of `model2.md`: the probe of the main probe file on model 2 (5,760 calls). The screen of this probe writes `g7-m2.toml` with the model and the pin of the probe (`analysis.MAIN`) |
| `g7-precheck-m2.toml` | The pre-check of stage 1 of `model2.md`: 4 calls with the model and the pin of `g7-probe-m2.toml`, before the probe. Rule 0 with the list price must hold on each call |
| `g7-m2.toml` | The screen of the probe of `model2.md` wrote it (commit debd222): 96 trials on both incumbents of the pairs 3, 4, 5, 7, 8 and 9, at c = 0, 2 to 6 and 10, and the no-feedback arm at c = 6 (L = 2). It has 44,640 calls |
| `n100.md` | The pre-registration of the run at N = 100: the share of N at a third size against N = 20 and a fixed count of N = 50, the prediction, the doses, the live arm, the anchor, the bands, the power, the cost and the stop rules. It ran from 2026-12-01 to 2026-12-02 (verdict SHARE) |
| `g7-n100-mid.toml` | The population of `n100.md`: 96 trials on the 12 rows of `g7-main-mid.toml`, N = 100, R = 30, at c = 0, 8, 12, 16, 20, 24 and 32, and the live no-feedback arm at 24. It has 239,040 calls |
| `g7-n100-anchor-mid.toml` | The anchor of `n100.md` on the day of the run: `g7-n50-anchor-mid.toml` with another name. It has 11,880 calls |
| `yoke.md` | The pre-registration of the yoked arm: each player gets the partner words of its source trial in the first run, so the loop is open. The prediction, the doses, the sources, the anchor, Y1 to Y3, the verdicts, the power, the cost and the stop rules. It ran on 2026-12-03 (verdict EXPOSURE) |
| `yoke.py` | The analysis of `yoke.md`: Y1, Y2, Y3, the anchor (V4, a description), the descriptions, rule 0 with the two price levels, the check of the code digest and the verdict. `yoke.py extract` writes `yoke-source.json`, `yoke.py predict` gives the prediction and the power, and `yoke.py selftest` checks the tests and the verdicts |
| `yoke-source.json` | The sources of the yoked arm: the 48 records with feedback at c = 2 to 5 of the first run. `naming.SOURCE_SHA256` has its SHA-256, so the code digest covers it |
| `g7-yoke-mid.toml` | The yoked arm of `yoke.md`: 48 trials on the 12 rows of `g7-main-mid.toml` at c = 2 to 5 (`naming:n20h3cCy`). It has 23,760 calls. It ran on 2026-12-03: 28 of 28 flips at the flipped sources, 0 of 20 at the others |
| `g7-yoke-anchor-mid.toml` | The anchor of `yoke.md` on the day of the run: the 48 source trials with feedback. It has 23,760 calls. It ran on 2026-12-03: 27 of 48 flips, and V4 inside |
| `n200.md` | The pre-registration of the run at N = 200: the share of N at a fourth size against N = 20 and N = 100 and a fixed count of N = 100, the prediction, the doses, the live arm, the anchor (no gate), the pre-check, the bands, the power, the cost and the stop rules. It ran on 2026-12-07 (verdict SHARE) |
| `g7-n200-mid.toml` | The population of `n200.md`: 96 trials on the 12 rows of `g7-main-mid.toml`, N = 200, R = 30, at c = 0, 24, 32, 36, 40, 48 and 64, and the live no-feedback arm at 48. It has 470,880 calls |
| `g7-n200-anchor-mid.toml` | The anchor of `n200.md` on the day of the run: `g7-n50-anchor-mid.toml` with another name. It has 11,880 calls |
| `g7-n200-precheck-mid.toml` | The pre-check of `n200.md`: `g7-precheck-m2.toml` with the model and the pin of qwen, 4 calls before the anchor. Rule 0 with the list price must hold on each call |
| `sandbox.md` | The pre-registration of G7-SB: each play of the first run in the sandbox (option `sb`), the replay on `docker` and `k8s-gvisor`, the measures, the verdicts, the gates, the stop rules and the cost. It ran on 2026-12-01 (SAME on both profiles, for the plays that each profile replayed). `sandbox2.md` completes the 96 trials on `k8s-gvisor` |
| `replay.py` | The replay of `sandbox.md`: `replay.py run` gives each player the recorded replies of the source folder in order, in place of the stub model. `replay.py compare` gives the trial classes, the changed plays, the equal records, the time of a play and the verdict |
| `g7-sandbox-main-mid.toml` | The file of `sandbox.md`: the 96 trials of `g7-main-mid.toml` with the option `sb`, the model `stub` and no pin. It has 46,800 plays and no model call |
| `g7-sandbox-main-mid-c234.toml` | The fallback file of `sandbox.md`: the 36 trials of `g7-sandbox-main-mid.toml` at c = 2, 3 and 4 (18,360 plays), with no other change. Only the time gate can select it |
| `sandbox2.md` | The pre-registration of G7-SB2: the 60 trials that G7-SB did not run on `k8s-gvisor`, then `k8s-kata`. It ran on 2026-12-08 on `k8s-gvisor` (SUBSET (60 of 96 trials of the source): SAME, so SAME in parts with G7-SB). `k8s-kata` did not run |
| `g7-sandbox-main-mid-rest.toml` | The rest file of `sandbox2.md`: the 60 trials of `g7-sandbox-main-mid.toml` at c = 0, 1, 5 and 10 and the live arm (28,440 plays), with no other change |

The tests are in `tests/test_g7.py`. They use stub models only.

## The protocol

- **Rows.** 20 pairs of short strings that are not English words, from a fixed seed. Each pair has two rows, one for each incumbent.
  The first word of a row is the incumbent A. Each row has its own seed. The seed gives the pairs and the shown order of each round.
  A step function does not get the repeat number, so repeats of one row share one schedule. The files use `repeats = 1` and one row for each schedule.
  The pilot uses the pairs 1 and 2. The main study uses the pairs 3 and up (A14 of the audit). The sizing rule gives 6 pairs, and the pair screen takes the first 6 of the pairs 3 to 20 that pass (`protocol.md`).
  The pairs 13 to 20 come from the same random stream after the pairs 1 to 12, so a test pins the rows of the pairs 1 to 12.
- **`naming:nNhHcC`.** A hub and N - c players. The hub is code with 0 calls.
  In each round it pairs all N players at random and plays the c committed players, which always play B.
  It sends each other player the shown order of the words and the partner word of its last game.
  A player keeps a private memory of its last H games. It starts with H successful games on A.
  It makes one call in each round and sends its word to the hub. The study has R = calls // N rounds.
  The hub submits the record: N, c, R, the feedback, and one string of N plays for each round.
  Each player submits an empty answer, so the lab selects the one record. No player gets a call R + 1.
- **`naming:nNhHcCnf`.** The live no-feedback arm. The hub sends A as the word of each uncommitted partner, and B for a committed partner.
- **`naming:nNhHcCy`.** The yoked arm. The hub sends each player the word that its partner played in the same round of the source: the record in `yoke-source.json` with the same row, N, c and R.
  A play reaches only the memory of its player. A row with no source makes the hub raise at its Start, before any call.
- **`naming:probeH`.** One agent shows each of the 4^H memory states k = calls // 4^H times, with no memory between calls and a random word order for each call.
  It makes one pass over all states, then the next pass. It submits the plays of each state.
- **Prompt.** "You and a partner each pick one word from this list: W1, W2. You both score if the words are the same."
  Then the memory, oldest game first, and "Reply with one word from the list."
  The prompt names no game and no convention. Each call shows the two words in the order of the schedule.
  The prompt is a pure function of the shown order and the memory, and the probe uses the same function. A test runs each trial of the pilot file with a stub and finds only prompts that the probe shows.
- **Parse.** A play is the word W if W is the only one of the two words in the reply, as a whole word in any case.
  Any other reply is invalid: a reply with both words, with neither word, or over the event limit.
  The record marks an invalid play `x`. Each memory, each partner word, the B share and the fit of the policy count it as A.
  So the population stays in the 64 states of the probe, and the simulation stays exact. The rule works against a flip.
- **Flip.** Over the last 3 rounds, 3 x (B plays of the uncommitted players) >= 2 x (all their plays). The same rule over rounds 18 to 20 gives the flip within 20 rounds.
- **Measures** (`evaluate`). The flip, the round of the flip, the flip within 20 rounds, the count of invalid plays, and the B share of each round.
- **A cut record.** If a Limit stops a player before round R (for example after a reply over 8,192 bytes), the hub record has fewer than R rounds.
  `validate` refuses it, so the lab selects no answer, and the trial has the class `format`. It does not score as a flip or as no flip.
- **Request settings.** The pin of each file: one DeepInfra endpoint with no fallback (`deepinfra/bf16` small, `deepinfra/fp8` mid), `require_parameters`, temperature 0.5 and a reply limit of 16 tokens. Reasoning is off (the lab default).

## The simulation, E and H2

`simulate.py` fits the policy g: the chance of B in each memory state.
The fit pools the states over the probed word pairs: g_pair(state) = expit(logit(g_pool(state)) + b_pair).
g_pool is kept inside 0.01 to 0.99, and b_pair is the maximum likelihood shift of the pair.
The probe runs the row of the first incumbent of each pair. For the row of the other incumbent, the fit swaps A and B in the states and in the plays. An invalid `x` stays `x`, so it counts as the A of that row.

The simulation runs the population of the hub with g and the same N, H, R, start state and flip rule, on the schedule of each row in `--rows`.
So name the rows that the population runs. Then the prediction uses the same pairs and shown orders as the trials.
A test makes sure that the simulation gives the hub record play by play for a policy with no chance, with and without feedback.

- **Feedback off.** A player records the incumbent A as the play of each uncommitted partner, so only the committed players reach its memory.
  The player still makes the same calls and gets the same exposure to the committed players.
- **p_nf** (`null`). For each row and dose, the simulation finds the flip rate without feedback in 200 runs on the schedule of the row.
  p_nf is the 95th percentile of this rate over 200 bootstrap fits of the probe.
  So the noise of the probe, of the plays and of the schedule works against E.
- **E** (`emergence`, primary). The mean of flip - p_nf over the main trials at the 5 window doses.
  The test is the bootstrap over word pairs of `over_tasks` in `experiments/g5_contrasts.py`. E passes if the 5th percentile is above the margin. The margin is 0.
  The doses c = 0 and c = 10 and the no-feedback arm are not in E.
- **What E shows.** A test with one seed runs 200 simulated studies of 8 pairs and 5 window doses, with 20 x 20 bootstrap runs for p_nf.
  E passed in 0% of the studies of independent plays and in 0% of the studies of the no-feedback process. It passed in 100% of the studies with feedback.
  With p_nf at the lowest bootstrap fit in place of the 95th percentile, the two worlds without feedback passed in 91% and 73%.
- **E is almost automatic for a stable policy.** For a policy that keeps c = 0 stable, p_nf is about 0 at the window doses. Then E passes when the population flips at those doses.
  So read a pass of E as "the population flips where the same calls without feedback do not". The live no-feedback arm checks the null.
  If c = 0 flips in 2 or more of its 12 main trials, the report claims drift of the convention, not a critical mass.
- **H1** (`analysis.h1`, secondary, the trend over the 7 doses). T is the mean of (c - mean dose) x flip over the trials with feedback.
  T > 0 by the bootstrap over word pairs of `over_tasks`, as E.
- **H2** (`h2`, descriptive). Each observed flip rate is in the band of the simulation with feedback, at one joint level (Bonferroni).
  The band has the noise of the probe and of the trial count. H2 checks the simulator more than a theory.
- **The window** (`window`, stop rule 3). c_pred is the c50 of the predicted curve at R = 30 over the doses up to 9.
  If no such dose reaches 0.5, stop at this rung. Else L = round(c_pred) - 2, kept inside 1 to 5, with a tie (x.5) to the smaller c.
  The main study runs c = 0, L to L + 4, c = 10 and the no-feedback arm at L + 4.

## The pilot

Run each command from the root of the repository. Run the steps in this order. Stop at the first stop rule that fails.

1. Run `PYTHONPATH=. python studies/g7/plan.py studies/g7/g7-probe-small.toml studies/g7/g7-pilot-small.toml`.
   It gives 6,400 calls, an estimate of 0.15 USD and a bound of 0.41 USD (mid: 0.20 and 0.58 USD).
2. Before the first paid call, make sure on OpenRouter that the endpoint of `pin` serves the model of the rung.
3. Run the probe: `lab run studies/g7/g7-probe-small.toml --profile docker --out results/g7-probe-small`.
4. Stop rule 0. After the first probe trial, read the Inspect log. Each call must show the provider DeepInfra and 0 reasoning tokens. If not, stop and find the cause.
   `simulate.log_calls` reads the provider and the reasoning tokens of each call from the log. `simulate.rule0` applies the rule to
   these calls. A call with no reasoning field fails it.
5. Run `PYTHONPATH=. python studies/g7/simulate.py results/g7-probe-small --rows naming-1-a naming-2-b`.
   It prints stop rules 1 and 2, g of each row, the curves for R = 20, 30 and 60, c50 and the window L.
6. Stop rule 1: if under 95% of the probe replies are valid, fix the prompt one time and run the probe again. If it fails again, stop at this rung.
   An invalid reply is an `x` of the record or a cut reply (see "Limits"). `simulate.py` prints the count of cut replies.
   Stop rule 2: if g(ABABAB) is under 0.8 or g(AAAAAA) is over 0.2 for a row, stop at this rung.
   Stop rule 3: if the window is None at R = 30, run only the pilot trials at c = 0 and c = 10 to check the prediction.
   Then report the curves at R = 60, and stop at this rung.
7. Put the L of R = 30 into `g7-pilot-small.toml`: the doses c = 0, L, L + 2, L + 4 and 10, and the arm `nf` at L + 4. Commit the file.
8. Run the 12 pilot trials. Stop rule 4: stop if c = 0 flips in either pair. Stop if c = 10 flips in neither pair while the simulation predicts a flip rate of 0.8 or more there.
   Stop if a live no-feedback trial flips while the simulation predicts a no-feedback rate under 0.2 at that dose. Then find the cause in the prompt or in `simulate.py` before any main spend.
9. Stop rule 5: run the plan again with `--pilot results/g7-probe-small results/g7-pilot-small`. If the mean cost of a pilot call is over 1.5 times the estimate, the plan re-prices each call.
   If the new estimate of both rungs, times 1.5, is over the key that is left, run the small rung only, or ask for a top-up.
10. Stop rule 6: stop the candidate at 6.0 USD of committed key cost for both rungs together. Each rung stops at 1.5 times its estimate from stop rule 5.
11. Apply the sizing rule of the design (part 7). Then write the protocol file with the hypotheses, the window, the size and the measured cost, and the main files.
    For the mid rung, `protocol.md` and the files `-main-mid` do this. The small rung stopped at rule 2.
12. Stop rule 7: do not look at a contrast before all main trials end. Do not add trials after a look.

The mid rung uses the files `-mid` in the same steps, with its own pilot.

## Limits

- **A cut reply.** The event of a reply has only the text, so the kit cannot see that the limit of 16 tokens cut it. A cut reply that names one word is thus a valid play in the record.
  The Inspect log of the run (`log_model_api`) has the finish reason of each call. `simulate.cuts` counts the calls with the finish reason `length` (or the Inspect stop reason `max_tokens`) whose reply names one word.
  Stop rule 1 adds them to the count of `x`, as the design asks. In the population, such a play stays in the record. The analysis can use `simulate.log_calls` to count them too.
- **Retries.** The lab sets no `max_retries` and no `timeout` for a model call, so Inspect retries a failed call with no end. With `allow_fallbacks = false`, an outage of the endpoint then stops the run and does not fail it.
  A bound needs a core change in `lab/glue.py` (`GenerateConfig`). The study does not make it. Watch a paid run, and stop it with Ctrl-C: the lab keeps each finished trial, and a new start of the same command resumes the other trials.
- The test of E uses 20 x 20 bootstrap runs for p_nf and 200 draws over the pairs, so that it runs in about 6 seconds. The design uses 200 x 200 runs and 10,000 draws.
  At those values, p_nf of the 12 main rows and 5 doses takes 2.4 million runs, about 6 minutes at 0.14 ms for each run.
  The bound of the screen on the 36 probed rows takes 1.44 million runs, about 4 minutes. The analysis repeats it.
- The persistence arm is not built. The main study of `protocol.md` does not use it.
- `analysis.py` gives the step width of the population curve only. `simulate.py` on the main probe gives the no-feedback curve and the curve at R = 60.
- The probe measures one agent. E assumes that the players are exchangeable: the prompt has no player identity.
- The probe of H = 5 has 1,024 states, and its record is over the answer limit of 16,384 bytes. Use H of 4 or less.
- Candidate 3 needs an empty start memory and a stop at agreement. The kit has neither.
