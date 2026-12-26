# Study G7-SB: each play in the sandbox (pre-registration)

This file fixes the study before its first run. I wrote it on 2026-12-01, after one independent review.
The run scripts pin the commit that makes this file final, and they refuse to start if GitHub does not have that commit as the head of `study/g7-sandbox`.
Nobody changes this file after the first `replay.py run` on the source folder. A change after that run makes a new study.
The run makes no model call. The only spend is one droplet for `k8s-gvisor`.

## The question

The G7 report says that the profile is not a variable of G7 (`docs/study-report-g7.md`, "Limits").
The hub and the players run in the lab process, and `naming.py` makes no `Run`. So no play goes through the sandbox.

The option `sb` changes this. With `naming:n20h3cCsb`, each player sends each model reply to the sandbox of its trial as the file `reply.txt`.
One `Run` of `python3 tool.py` gives the play. `tool.py` is the `parse` function of `naming.py`. The step reads the play from the output of the run.
An output that is not one of the two words is an invalid play `x`, as an invalid reply is. So a fault, a time limit or a change of the output in the sandbox changes the play.
The default arms do not change. The published files do not name `sb`, so no published number changes.

**The question:** with each play in the sandbox of `docker` or of `k8s-gvisor`, do the replies of the first run give the published records?

## What the study can show

- **The play is a deterministic function of the reply.** For the same reply, the sandbox and the lab process give the same play, unless the sandbox has a fault.
  One exception does not change a record. `re.I` matches `kıb` to `kib`, so `parse` can return a text that is not one of the words.
  In the lab process the memory of the player then keeps that text. With `sb` the step refuses it, and the memory keeps A, which is the documented rule. The hub codes x in both cases.
  None of the 239,400 replies below does this.
- **Each reply of G7 is one bare word.** Each of the 46,800 replies of the first run is one of the two words of its row, with nothing else. All replies have 12 different texts, the 12 words of the 6 pairs.
  The repeat (46,800 replies) and the run at N = 50 (145,800 replies) have the same property.
  I counted this on the kept records on 2026-12-01, with no model call: `.work/lab-v1/g7-sandbox/bare-words.py` and its output `bare-words.txt` in the lab workspace.
  So the model did not give the sandbox an unusual input, in 239,400 replies. Only a fault of the sandbox can change a play: a time limit, an error of the exec, an unclean sweep or a changed output.
- **So a replay isolates the sandbox.** `replay.py run` gives each player the replies of the same player in the same trial of the first run, in order.
  The rows, the schedules and the replies stay the same. The model, the date and the provider are not in the loop. So the comparison is exact. It needs no statistical band.
- **The expected result is SAME on both profiles.** The 96 records come back unchanged, and no play changes.
- **A finding** is a changed play or a lost trial on a profile. The report then gives the profile, the host, the load and the cause.
- **The limit of the study.** It tests the sandbox path of the lab in the loop of G7. It cannot show an effect of the isolation strength on emergence, because the play program is lab code and has no other way to change a play.
  The most that a profile can do to G7 is to fail.

### Why no live run

A live run with `sb` calls the model again. The model has the temperature 0.5, so the flips of two live runs differ by the noise of the model.
A comparison of flip rates is then one more repeat. Its band (for example plus or minus 0.625 agents for c50, as in `repeat.md`) cannot see a small effect of the sandbox.
The replay sees each play. A live run also gave bare words (above), so it adds no new input for the sandbox.
A live run of the 3 doses at the transition (c = 2, 3 and 4) on both profiles costs 36,720 calls (about 0.71 USD). The full grid on both profiles costs 93,600 calls (about 1.82 USD).
This study does not run them.

## What stays fixed

| Item | Value |
|---|---|
| Source | The population folder of the first run: `main/main-mid` of the design workspace (`emergence-design/main/main-mid`), run ID `2e84e68dd8344c5cb75a62a775e68734`, profile `docker`, code digest `d3fd3f9c3f1fb2f6` |
| Source check | 96 trials, each of the class `scored`. 46,800 `ModelReply` rows. `find trials -name '*.jsonl' \| LC_ALL=C sort \| xargs cat \| shasum -a 256` in the folder gives `f985d358e936bf3df737bbc73c0c0457a73733d54605de7c9a87397232e6e9ee` |
| Rows and schedules | The 12 rows of `g7-main-mid.toml` (pairs 3, 4, 5, 7, 8 and 10, both incumbents). Each row has its seed, so the pairs and the shown orders do not change |
| Kit | N = 20, H = 3, R = 30, the flip rule 2/3 or more B over the last 3 rounds |
| Arms | The 8 arms of the main study with `sb`: c = 0, 1, 2, 3, 4, 5 and 10, and the live no-feedback arm at c = 5. A test checks that `g7-sandbox-main-mid.toml` has the values of `g7-main-mid.toml` with `sb` |
| Size | 96 trials, 46,800 plays, so 46,800 runs on each profile |
| Experiment file | `g7-sandbox-main-mid.toml`: the model `stub`, no `pin`, repeats 1. `replay.py run` refuses another model or repeat count, and puts the replies of the source in place of the stub |
| Fallback file | `g7-sandbox-main-mid-c234.toml`: the 36 trials at c = 2, 3 and 4 (18,360 plays), with no other change. A test checks this. Only the time gate can select it (see "The gates") |
| Code | The code commit `b299a5cc7248` of `study/g7-sandbox`. The code digest is `bab167190349dc75` for the full file and `1b02a2a951598512` for the fallback file (the digest counts the module once for each arrangement). `replay.py` is outside the digest. Its SHA-256 is `f0101ac403b35e6dafcf4b0c748bb91e91359090e2d2d9000ace953735d03443`. The run checks both and writes them in its log |
| Time limit of a run | The lab default, 10 s (`lab/contract.py`). The file has no `run_seconds` |
| Image | The default image `python:3.12-slim-bookworm`. The file has no `image` |
| Parallel trials | `--parallel 6`, as in the first run and the repeat |

## What changes

- **The option `sb`.** Each play is the output of one `Run`. So each trial adds one `Run` row and one `RunResult` row for each play.
- **The model.** No model call. `replay.py run` gives each player the recorded replies in order. Each `ModelReply` row has 1 token and no cost.
- **The code.** `naming.py` has the option `sb`, and `replay.py` is new. So the records have the new code digests above.
- **The profile and its host.** `docker` on the Mac of the owner, and `k8s-gvisor` on one droplet.

## The two profiles

| Profile | Host | Isolation | Exec path |
|---|---|---|---|
| `docker` | The Mac of the owner, Docker Desktop | One container with `runc` and no network for each trial | `docker exec` through Inspect |
| `k8s-gvisor` | One droplet `s-8vcpu-16gb-amd` in `lon1`, K3s with gVisor (`deploy/k3s-gvisor.sh`), as in the repeat | One pod with the runtime class `gvisor` and no network for each trial | The Kubernetes exec API through `inspect-k8s-sandbox` |

A fault names the profile and its host together. The study does not separate them.

## The measures

`replay.py compare SOURCE FOLDER` prints these measures for one profile:

1. The trial classes of the trials that ended.
2. The plays in the sandbox and the changed plays. A play changed if the output of its run is not the word of `parse` for its reply, or if the run timed out or exited with another code than 0. The output names each changed play.
3. The records equal to the source, of the trials of the class `scored`, and the count of flip outcomes that changed.
4. The time of a play in the sandbox: the median and the 95th percentile of the time from the `Run` row to its `RunResult` row.

## The comparison

The comparison is exact, so the band of equivalence is zero.
- **On each profile:** 0 changed plays, 0 lost trials, and 96 of 96 records equal to the source.
- **The bound of a clean result.** With 0 faults in n plays, the 95% upper bound of the fault rate of a play is 3 / n (the rule of three). For n = 46,800 this is 0.000064.
  So a trial of 600 plays has a fault with a chance of at most 3.8%.
- The time of a play is a description. It is not a criterion.

## The verdicts

`replay.py compare` gives one verdict for each profile:

- **NO VERDICT: CAUSE.** The run says nothing about the sandbox. There are four causes.
  1. A trial of the folder has no `sb` or has no trial in the source.
  2. A record differs with no changed play. So the replay did not give the recorded replies.
  3. A scored trial does not have one `Run` for each `ModelReply`. So a play did not go through the sandbox.
  4. A lost trial has `StopIteration` or `KeyError` in its End row. So the replay ran out of replies or had no replies for a player.
- **LOST: k trials did not end as scored.** The sandbox failed in k trials, for example with an error of the exec or an unclean sweep. The lab ends such a trial with the class `platform`.
- **CHANGED: k plays.** The sandbox changed k plays. The output names each play and gives the count of flip outcomes that changed.
- **LOST and CHANGED:** both of the above.
- **SAME:** each play of the folder went through the sandbox and gave the published play. Each record is the published record.
- **PARTIAL (k of n trials ended):** a stop ended the run. The verdict after it holds for the k trials that ended.
- **SUBSET (n of 96 trials of the source):** the folder has fewer trials than the source, for example the fallback file. The verdict after it holds for those n trials.

## The result

The result of each profile is the verdict of `compare-1.txt`, the first compare after the first pass (see "The stop rules").
On `k8s-gvisor` after a stop that is not final, the result is the verdict of `compare-stopped.txt`, with the prefix PARTIAL.
- **SAME (with no prefix):** the 46,800 plays on this profile gave the published plays. E, H1, c50 and the falsifiers of the first run hold also with each play in the sandbox of this profile.
  The replay found no fault in 46,800 runs (95% upper bound 0.000064 for each play).
- **PARTIAL or SUBSET with SAME:** the same claim for the plays that ended. The bound is 3 / (the plays that ended). The report gives k of 96 trials and names the trials that did not run. PARTIAL (0 of n trials ended) shows nothing: the result is NO VERDICT.
- **CHANGED or LOST, also with a prefix:** a finding. The report names each changed play and each lost trial, with the profile, the host, the load and the cause.
- **NO VERDICT:** no claim about the profile. The report gives the cause.

The result of the study comes from the pair of results:
- **Both SAME:** on `docker` and on `k8s-gvisor`, the sandbox changed no play of the published result. A live run with `sb` thus differs from a live run without `sb` only by the noise of the model, as far as this bound shows.
  The report changes the limit "No platform variable": the option `sb` makes the profile a variable, and the replay found no change on two profiles.
- **One SAME, one PARTIAL or SUBSET with SAME, or both PARTIAL or SUBSET with SAME:** the same as both SAME, with the bound of each profile and the trials that did not run.
- **One SAME, one CHANGED or LOST:** the profile and its host change plays of G7 through the faults of its sandbox. The report names the plays or the trials, and the profile and host that did not change a play.
- **Both CHANGED or LOST:** the report names the plays or the trials of each profile. It compares the two counts, but it does not rank the profiles: one run of each cannot separate the profile from its host and its load.
- **A NO VERDICT on a profile:** the study has no result for that profile. The report gives the cause and the result of the other profile alone.

## The gates

- **On the Mac, before the first start of each profile, with no model call:** the lab is at the pinned commit of `study/g7-sandbox`, and GitHub has that commit (`git ls-remote`). The worktree has no change.
  For `docker`, `bash tests/run.sh -p test_g7.py` passes through `heavy.sh`.
- **The check (on the Mac for `docker`, on the droplet for `k8s-gvisor`):** no key variable and no key file. The source passes the source check, and `replay.py` has its SHA-256.
- **The gate, right after the check:** a source run on `local` with a majority stub of 6 rows at c = 10 (1,800 replies), and its replay with `sb` on the profile at `--parallel 6`.
  `replay.py compare` must give SAME, and the gate must leave no sandbox. Its trials are not part of the study.
- **The time gate.** The gate measures the wall time G of its replay. The projection of a file is G × (the plays of the file) / 1,800: 26 × G for the full file and 10.2 × G for the fallback file.
  The projection counts 26 pod starts for each lane, but the full file has 16, so it is high. It also multiplies the fixed time of the gate (the start of Inspect, the sweep) by 26.
  So on `k8s-gvisor` the fallback file is a real possibility: at 1.0 s for each play and lane, G is about 5.5 to 6.5 minutes, at the limit of 6.2 minutes. The time stop T is 120 minutes on `docker`.
  On `k8s-gvisor` T is 180 minutes or the time to 25 minutes before the TTL, whichever comes first.
  - The projection of the full file is at most T − 20 minutes: the replay runs the full file.
  - Else, the projection of the fallback file is at most T − 20 minutes: the replay runs the fallback file. Its result is SUBSET (36 of 96 trials of the source).
  - Else, stop. On `k8s-gvisor` the Mac deletes the droplet after the gate (about 0.05 USD). The owner decides.
  On `k8s-gvisor` at T = 180 minutes, the full file needs G of at most 6.2 minutes (about 1.2 s for each play and lane), and the fallback file needs G of at most 15.7 minutes (about 3.1 s).
- **On the droplet, before the check:** the setup ends within 30 minutes. The lab has the pinned commit. The check and the gate end within 20 minutes.
- **No key.** No step makes a model call. No key file goes to the droplet. The check and the run refuse to start when an `OPENROUTER*`, `*_API_KEY` or `DIGITALOCEAN*` variable is in their environment, or when a file with `openrouter`, `digitalocean` or `.env` in its name is in the top two levels of `/root` on the droplet (the lab checkout is not searched).
  On the Mac, the run gets no environment except `PATH`, `HOME` and `TMPDIR`. The DigitalOcean token stays on the Mac.

## The stop rules

- **The time stop.** The run time counts from the first Trial row of each start of the replay. The time of a sleep of the Mac (a gap of more than 120 s) and the time between a stop and its resume do not count.
  At T minutes of run time (see "The gates"), the run stops the replay with `lab cancel`. This stop is final. Then the verdict is PARTIAL.
- **The TTL.** The droplet has a TTL of 4 hours: the watchdog on the Mac deletes it then. The Mac stops the replay 25 minutes before the TTL. Then the copy and the delete end in time. This stop is final.
- **The Mac.** Connect the power adapter and keep the lid open. Start the scripts in a plain Terminal. They run under `caffeinate -s`.
  The Mac stops the replay when the power changes to battery, when two checks are more than 120 seconds apart, on a Ctrl-C, or when the Terminal closes. On `k8s-gvisor` it also stops after 10 failed polls.
- **How a stop works.** Each stop uses `lab cancel` on the replay folder: SIGINT to the lab process of `run.json`, then the sweep of the sandboxes. A signal to `heavy.sh` can end at `lockf` and not reach the lab.
  A cancel leaves the trials in flight without an End row, so they are not LOST. They run at the resume.
- **A stop that is not final** (the power, a sleep, a crash, a Ctrl-C, failed polls): the replay has no verdict yet. `compare-stopped.txt` keeps the state at the stop.
  On `docker`, start the same script again. It resumes, and the trials that ended do not run again. The replay is free and has no model noise, so a resume adds no bias.
  On `k8s-gvisor` the Mac deletes the droplet, and the replay cannot resume on a new droplet (`kube-target.json` pins the cluster).
  Then the verdict of `compare-stopped.txt` is the result of `k8s-gvisor`. It has the prefix PARTIAL, because the trials in flight have no End row. If the copy has no `compare-stopped.txt`, `replay.py compare` on the last copy of the results gives it.
  A new droplet needs the word of the owner. It is a second run from zero. The report gives its result next to the result of the first run, and it does not replace it.
  A stop before the first Trial row of the replay (in the setup, the check or the gate) gives no result. Then a new droplet is the first run.
- **Trials that did not start.** When the lab reports trials that did not start (a setup error of a sandbox), the run resumes at most two times, as in the repeat. The report gives the count.
- **A lost trial.** `replay.py compare` runs one time after the first pass of a profile and writes `compare-1.txt`. Its verdict is the result.
  If it is LOST (with no NO VERDICT and no PARTIAL), each trial of the class `platform` runs again one time: move `TRIAL.jsonl` to the first free `TRIAL.N.jsonl` with `mv -n`, then resume. On `k8s-gvisor` this occurs on the same droplet, before the TTL.
  Then `replay.py compare` runs again and writes `compare-2.txt`, only to compare the records. The verdict stays the verdict of `compare-1.txt`.
- **One run.** Each profile runs one time. After `compare-1.txt` exists, the scripts refuse a new start. Nobody runs a profile again to get another verdict.

## The cost

| Item | Estimate | At most |
|---|---|---|
| Model calls | 0 calls, 0 USD | 0 USD |
| `docker` on the Mac | About 30 minutes: the G7 tests 3 minutes, the check and the gate 2 minutes, the replay about 25 minutes. The dry run of 2026-12-01 gave a gate of 57 s for 1,800 plays at `--parallel 6` (26 × 57 s is 25 minutes) and a median of 0.16 to 0.19 s for each play. No spend | The time stop of 120 minutes |
| `k8s-gvisor` replay | About 130 to 160 minutes at 1.0 to 1.2 s for each play and lane (estimate below). The fallback file: about 50 to 75 minutes | The time stop of 180 minutes |
| Droplet `s-8vcpu-16gb-amd` at 0.16667 USD for each hour | About 2.7 hours (setup 5 to 30 minutes, check and gate 10 minutes, replay 130 to 160 minutes, copy and delete 5 minutes): about 0.45 USD. With the fallback file: about 1.5 hours, 0.25 USD | The TTL of 4 hours: 0.67 USD |
| Total | About 0.45 USD | 0.67 USD while the Mac is awake |

The cap holds only while the Mac is awake, because the watchdog of the droplet runs on the Mac. A droplet of the lab once ended 7.2 hours after its deadline when its watchdog did not run.
The setup was fast in the repeat: the setup and the stub check took 2 minutes and 47 seconds. The 30-minute limit is a cap, not an estimate.
The time of a play on gVisor is an estimate. The test C2 of the lab gave a median of 0.61 to 0.64 s for one run of `true` on `k8s-gvisor` on a droplet (2026-11-20).
A play also starts Python in the sandbox, and the run is CPU bound on gVisor (1.9 s at 500m, 0.68 s at 2000m in `lab/deploy/k8s/values.yaml`). With 6 pods of 2 CPU on 8 vCPU together with K3s, I estimate 1.0 to 1.4 s for each play.
The gate measures this before the replay, and the time gate decides.

## The analysis

1. After the replay of a profile, keep `compare-1.txt` (and `compare-2.txt` after a LOST) with the run log, the code digest and the SHA-256 of `replay.py`.
2. Add a short section to `docs/study-report-g7.md` with the result of each profile and of the study, in a separate commit after both runs.

## The commands

The run scripts are in `.work/lab-v1/g7-sandbox/` of the lab workspace. Each one pins the commit of this file.
Do not push to `study/g7-sandbox` between the two runs. Both scripts refuse to start when the GitHub head of the branch is not the pinned commit.
- `bash .work/lab-v1/g7-sandbox/g7s-docker.sh`: the checks, the G7 tests, the gate and the replay on `docker` through `heavy.sh` (exit 75: it did not start, so start it again later).
- `bash .work/lab-v1/g7-sandbox/g7s-go.sh`: the droplet, the check, the gate and the replay on `k8s-gvisor`, the copy and the delete. `g7s-run.sh` is its part on the droplet.
- `bash .work/lab-v1/g7-sandbox/test.sh` (stub tests, no droplet) and `bash .work/lab-v1/g7-sandbox/dry.sh` (a dry run on `docker` with a source of 8 stub trials) test the scripts.

The scripts run these commands from the root of the repository, with `.venv/bin/python`:
- `.venv/bin/python studies/g7/replay.py run SOURCE FILE --profile PROFILE --out FOLDER --parallel 6`
- `.venv/bin/python studies/g7/replay.py compare SOURCE FOLDER`

SOURCE is the folder `emergence-design/main/main-mid` of the lab workspace.
