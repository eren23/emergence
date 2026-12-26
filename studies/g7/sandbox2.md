# Study G7-SB2: the rest of the plays in the sandbox (pre-registration)

This file fixes the study before its first run. I wrote it on 2026-12-07, after an audit of its draft. It becomes final after one independent review.
The commit of the review fixes is REV. The run scripts pin REV, and they refuse to start if GitHub does not have REV as the head of `study/g7-sandbox2`.
Nobody changes this file after the first `replay.py run` of this study. A change after that run makes a new study.
The run makes no model call. The only spend is one droplet for `k8s-gvisor`, then one droplet for `k8s-kata`, one at a time.

## The question

Study G7-SB (`sandbox.md`) replayed the first run of G7 with each play in the sandbox. On `docker` the verdict was SAME for 96 of 96 trials.
On `k8s-gvisor` the time gate selected the fallback file. The verdict was SUBSET (36 of 96 trials of the source): SAME. The 60 trials at c = 0, 1, 5 and 10 and the live arm did not run (`docs/study-report-g7.md`, "Limits").
This study closes that gap. It also adds one more profile: `k8s-kata`, Kata with QEMU and a guest kernel on this host.

**The question:** with each play in the sandbox, do the recorded replies of the first run give the published records
1. on `k8s-gvisor`, for the 60 trials that G7-SB did not run, and
2. on `k8s-kata`, for the 96 trials?

## What the study can show

The facts of `sandbox.md`, "What the study can show", hold without a change. In short:
- The play is a deterministic function of the reply. Each of the 239,400 replies of three G7 runs is one bare word of its row (`bare-words.txt` of G7-SB).
- So in a replay only a fault of the sandbox can change a play: a time limit, an error of the exec, an unclean sweep or a changed output.
- A replay gives each player the recorded replies of the same player in the same trial, in order. The replay ignores the prompt (`replay.py`, the `stub` in `drive`). So the comparison is exact, and it needs no statistical band.
- **The expected result is SAME on both profiles.**
- **The limits.** The study tests the sandbox path of the lab in the loop of G7, with the recorded replies, on these hosts. It cannot show an effect of the isolation on emergence, because the play program is lab code. The most that a profile can do to G7 is to fail.
  It says nothing about a live run with `sb`. A live run sends new prompts to the model, and the model can give other replies.

### Why no live run

The reasons of `sandbox.md`, "Why no live run", hold. A live run is one more repeat with the noise of the model and of the date, and its band cannot see a small effect of the sandbox.

## What stays fixed

| Item | Value |
|---|---|
| Source | The population folder of the first run: `main/main-mid` of the design workspace, run ID `2e84e68dd8344c5cb75a62a775e68734`, profile `docker`, code digest `d3fd3f9c3f1fb2f6`. The same source as G7-SB |
| Source check | 96 trials, each of the class `scored`. 46,800 `ModelReply` rows. `find trials -name '*.jsonl' \| LC_ALL=C sort \| xargs cat \| shasum -a 256` in the folder gives `f985d358e936bf3df737bbc73c0c0457a73733d54605de7c9a87397232e6e9ee` |
| Rows and schedules | The 12 rows of `g7-main-mid.toml` (pairs 3, 4, 5, 7, 8 and 10, both incumbents). Each row has its seed |
| Kit | N = 20, H = 3, R = 30, the flip rule 2/3 or more B over the last 3 rounds |
| Files | `g7-sandbox-main-mid.toml` (the full file, 96 trials), `g7-sandbox-main-mid-c234.toml` (36 trials) and the new `g7-sandbox-main-mid-rest.toml` (60 trials). See "The parts" |
| Code | The branch `study/g7-sandbox2` starts at `1d387a2`, the commit of G7-SB. It adds only the rest file, three assertions in `tests/test_g7.py` and this file. So `lab/`, `lab_plane/`, `naming.py` and `replay.py` are the bytes of G7-SB |
| Code digests | Full file `bab167190349dc75`, c234 file `1b02a2a951598512` (both as in `sandbox.md`), rest file `b6d6996d740b811d` (computed at the branch on 2026-12-07). The run checks the digest of its file and writes it in its log. The digest pins the code, not the bytes of the file: REV and the test of the files pin them |
| `replay.py` | Outside the digest. SHA-256 `f0101ac403b35e6dafcf4b0c748bb91e91359090e2d2d9000ace953735d03443`, as in `sandbox.md`. The check and the run refuse another value |
| Time limit of a run | The lab default, 10 s. The files have no `run_seconds` |
| Image | The default image `python:3.12-slim-bookworm`. The files have no `image` |
| Parallel trials | `--parallel 6`, as in the first run, the repeat and G7-SB |
| Gate | The gate of `sandbox.md`: a source of 6 stub trials at c = 10 on `local` (1,800 replies), and its replay with `sb` on the profile |

## What changes

- **The rest file.** The 60 trials of `g7-sandbox-main-mid.toml` at c = 0, 1, 5 and 10 and the live arm at c = 5, with no other change. A test checks this.
- **The profile `k8s-kata`.** It is new in the G7 studies. The lab has it since 2026-11-22 (gate G2, `measure/README.md`).
- **The hosts and the day.** Two new droplets on a new day. A fault names the profile and its host together, as in G7-SB.

## The parts

A part is one run of one file on one droplet, with its own `compare-1.txt`. The parts of one profile have no common trial.

| File | Arms (each with `sb`) | Trials | Plays | Factor of the projection (plays / 1,800) |
|---|---|---|---|---|
| Full | c = 0, 1, 2, 3, 4, 5, 10, live arm | 96 | 46,800 | 26 |
| Rest | c = 0, 1, 5, 10, live arm | 60 | 28,440 | 15.8 |
| c234 | c = 2, 3, 4 | 36 | 18,360 | 10.2 |

A test checks that the rest file and the c234 file have no common arrangement, and that together they have the 8 arrangements of the full file.

| Profile | Part 1 | Part 2 |
|---|---|---|
| `k8s-gvisor` | c234, G7-SB of 2026-12-01: SUBSET (36 of 96 trials of the source): SAME | Rest, this study |
| `k8s-kata` | The file of the time gate: full or rest | Only if part 1 is the rest file: c234, after a later word of the owner |

Part 1 of `k8s-gvisor` ran with the check of G7-SB, which read a failed `kubectl` query as 0. So part 1 has no proven sweep after the replay.

**Part 2 of `k8s-kata`** has fixed values now: the c234 file and its digest `1b02a2a951598512`, a new droplet `s-8vcpu-16gb-amd` in `ams3`, a TTL of 8 hours, MAX 420 minutes, the check limit of 35 minutes and the stop rules below.
The kit of this study does not run it. After a part 1 with the rest file, the kit writes that part 2 needs a later word of the owner, and it stops.
Before part 2, the kit gets the ladder c234 with its own tests and one review. The owner then decides on the droplet.

## The two profiles

| Profile | Host | Sandbox | Exec path |
|---|---|---|---|
| `k8s-gvisor` | One droplet `s-8vcpu-16gb-amd` in `lon1`, K3s v1.37.1+k3s1 with gVisor (`deploy/k3s-gvisor.sh`), as in G7-SB | One pod with the runtime class `gvisor` and no network for each trial | The Kubernetes exec API through `inspect-k8s-sandbox` |
| `k8s-kata` | One droplet `s-8vcpu-16gb-amd` in `ams3` with nested KVM, the same K3s, then Kata 4.3.1 with the Rust runtime and QEMU (`deploy/k3s-kata.sh`). Each VM has 512 MiB plus the pod limit. The runtime class has an overhead of 700 MiB and 250m | One pod with the runtime class `kata` for each trial: a QEMU VM with a guest kernel. The network policy of the chart applies, but the setup checks it with a `gvisor` pod only | The Kubernetes exec API through `inspect-k8s-sandbox`, then the agent of Kata in the VM |

The study does not rank the isolation of the profiles. It names the runtime and the host of each result.

## The measures

`replay.py compare SOURCE FOLDER` prints the measures of `sandbox.md`, "The measures", for one part:
1. The trial classes of the trials that ended.
2. The plays in the sandbox and the changed plays, each one named.
3. The records equal to the source, and the count of flip outcomes that changed.
4. The time of a play in the sandbox: the median and the 95th percentile.

The run log also keeps the wall time G of the gate. The time of a play and G are descriptions. They are not criteria.

## The comparison

The comparison is exact, so the band of equivalence is zero.
- **For a part:** 0 changed plays, 0 lost trials, and each record equal to the source.
- **The counts.** The report gives exact counts for each part and each profile: the plays in the sandbox, the trials that ended, the changed plays, the lost trials, and the trials of the 96 that did not run on the profile.
- **No fault rate.** The report gives no upper bound of a fault rate. The plays share trials, pods, one node and one time window, so they are not independent tries with one rate. A trial that ended is also not a random sample of the trials.

## The verdicts

`replay.py compare` gives one verdict for each part. The classes are the classes of `sandbox.md`, "The verdicts", with no change:
NO VERDICT: CAUSE, LOST: k trials, CHANGED: k plays, LOST and CHANGED, SAME, the prefix PARTIAL (k of n trials ended), and the prefix SUBSET (n of 96 trials of the source).
The rest part and the c234 part always have the prefix SUBSET.

## The result of a part

The result of a part is the verdict of its `compare-1.txt`, the first compare after the first pass.
After a stop that is not final, the result is the verdict of `compare-stopped.txt`, with the prefix PARTIAL. If the copy has no `compare-stopped.txt`, `replay.py compare` on the last copy of the results gives it.
After a final stop with no copied `compare-1.txt`, `replay.py compare` on the last copy of the results gives the result, with the prefix PARTIAL.
A PARTIAL (0 of n trials ended) shows nothing: the result of the part is NO VERDICT.
A namespace `lab-*` after the replay, or a failed query, does not change the verdict of `compare-1.txt`. The report gives it next to the verdict as a finding of the cleanup.

## The result of a profile

The result of a profile comes from the results of its parts.
- **SAME in parts (96 of 96):** each part has SAME with no prefix other than SUBSET, and the parts cover the 96 trials. The report gives the plays of each part (for `k8s-gvisor`: 18,360 and 28,440, together 46,800).
  The report says "in parts" and names the droplet and the day of each part. Two parts on two droplets cannot separate the profile from its hosts.
  For `k8s-gvisor` the report also says that part 1 has no proven sweep after the replay (see "The parts").
- **SAME:** one part with the full file and the verdict SAME: 46,800 plays on one droplet.
- **SUBSET (k of 96): SAME:** each part has SAME, but the parts together have only k < 96 trials that ended. The cause is a PARTIAL part, a part that did not run or a part with NO VERDICT.
  The report gives the plays that ended and names the trials that did not run.
- **CHANGED or LOST, also with a prefix:** a part has CHANGED or LOST. This is a finding. The report names each changed play and each lost trial, with the part, the profile, the host, the load and the cause. The other parts keep their results.
- **NO VERDICT:** no part of the profile has a result. The report gives each cause.

So the result of `k8s-gvisor` combines part 1 (G7-SB) and part 2 (this study). If part 2 gives SAME (SUBSET 60 of 96), the result of `k8s-gvisor` is SAME in parts (96 of 96).

## The result of the study

`docker` keeps its result of G7-SB: SAME (96 of 96, 46,800 plays).
- **SAME on each of the three profiles (SAME in parts counts as SAME):** on `docker`, `k8s-gvisor` and `k8s-kata`, the sandbox changed no play of the recorded replies of the first run.
  The report gives the counts of each profile. It removes the limit "The replay on `k8s-gvisor` is a subset".
  For `k8s-kata` the report adds one fact: on this host, the loop of G7 also runs with each play in Kata with QEMU and a guest kernel. It does not rank the isolation of the profiles, and it does not claim an effect of the isolation on emergence.
  The report does not say that a live run with `sb` equals a live run without `sb` (see "The limits").
- **SUBSET with SAME on a profile:** the same claim for the trials that ended on that profile. The report gives its counts and the trials that did not run on it.
- **CHANGED or LOST on a profile:** that profile and its host changed plays of G7 in this replay, at its load, through faults of its sandbox. The report names the plays or the trials, and the profiles that did not change a play.
- **CHANGED or LOST on two profiles:** the report names the plays or the trials of each profile. It compares the counts, but it does not rank the profiles. One run of each cannot separate the profile from its host and its load.
- **NO VERDICT on a profile:** the study has no result for that profile. The report gives the cause and the results of the other profiles.

## The gates

- **On the Mac, before the first start of each profile, with no model call:** the worktree `.worktrees/g7-sandbox2` is a clean checkout of REV. GitHub has REV as the head of `study/g7-sandbox2` (`git ls-remote`).
  Before the first droplet, `bash tests/run.sh -p test_g7.py` passes through `heavy.sh`, and `test.sh` of the kit passes.
- **The order (owner, 2026-12-07).** First `k8s-gvisor`. Then `k8s-kata`, after the delete of the gVisor droplet and a check of the ledger (see "The ledger"). The two profiles share one lock of the kit, so only one start runs at a time.
  The Kata start does not depend on the gVisor result. This is true for SAME, CHANGED, LOST, NO VERDICT, a PARTIAL and a fault of the setup.
  Kata starts after the gVisor delete when the ledger allows it. A second gVisor run (`G7S_AGAIN=1`) comes after the Kata run, and only with the word of the owner.
- **On the droplet, the setup:** it ends within 30 minutes.
  - Both profiles: `deploy/k3s-gvisor.sh` (the last line PASS), then `measure/setup.sh` (the lab venv from the lock, Helm and the chart check).
  - `k8s-kata` also: `deploy/k3s-kata.sh` after `k3s-gvisor.sh`. Its last line must be "PASS a pod of the runtime class kata runs the guest kernel ...". This line needs `/dev/kvm` and a guest kernel that is not the kernel of the host.
  - `host.txt` keeps the commit, the CPU count, the CPU model, the host kernel, the runsc version and, on `k8s-kata`, `/dev/kvm` and the version of the Kata shim.
- **The check, right after the setup:** no key variable and no key file. The source passes the source check, and `replay.py` has its SHA-256.
- **The gate, right after the check:** the gate of `sandbox.md` on the profile at `--parallel 6`. `replay.py compare` must give SAME, and the gate must leave no sandbox.
  "No sandbox" means that `kubectl get ns` succeeds and shows no namespace `lab-*`. A failed query is not a pass. The same check runs after the replay. Its trials are not part of the study.
  The check and the gate end within 20 minutes on `k8s-gvisor` and within 35 minutes on `k8s-kata`.
- **The time gate.** The gate measures the wall time G of its replay. The projection of a file is G × (its factor in "The parts").
  The time stop T is the smaller of MAX and the time from the end of the check to 25 minutes before the TTL. The replay runs the first file of the ladder whose projection is at most T − 20 minutes.

| Profile | TTL | MAX | Ladder | Limit of G at T = MAX |
|---|---|---|---|---|
| `k8s-gvisor` | 4 hours | 180 minutes | rest | Rest: G ≤ 607 s (about 1.95 s for each play and lane) |
| `k8s-kata` | 8 hours | 420 minutes | full, then rest | Full: G ≤ 923 s (about 3.0 s). Rest: G ≤ 1,518 s (about 5 s) |
| `k8s-kata`, part 2 | 8 hours | 420 minutes | c234 | c234: G ≤ 2,353 s, but the check limit of 35 minutes comes first |

  If no file of the ladder fits, stop. The Mac deletes the droplet after the gate. A stop after the setup and the gate costs at most about 0.2 USD (30 minutes of setup and 35 minutes of check at 0.16667 USD for each hour). The owner decides.
  T can be less than MAX when the setup and the check are slow. The rule above uses the real T.
  The G of G7-SB on `k8s-gvisor` was 390 s, so the rest file has a margin of 56 %. My estimate for `k8s-kata` is G = 600 to 780 s, so the full file is likely. The Kata speed on this host is not measured.
  The gate has 6 equal trials at c = 10. It does not measure the mix of trial lengths or the tail of the real file. If the projection is low, the time stop ends the replay, and the result has the prefix PARTIAL.
- **No key.** No step makes a model call. No key file goes to the droplet. The check and the run refuse to start when an `OPENROUTER*`, `*_API_KEY`, `DIGITALOCEAN*` or `DO_TOKEN` variable is in their environment.
  They also refuse when a file with `openrouter`, `digitalocean` or `.env` in its name is in the top two levels of `/root` on the droplet (the lab checkout is not searched). The DigitalOcean token stays on the Mac.

## The stop rules

The stop rules of `sandbox.md`, "The stop rules", hold for each part, with the TTL of its profile:
- **The time stop.** The run time counts on the droplet, from the first Trial row of each start of the replay. A sleep of the Mac does not stop it. A gap of more than 120 s between two ticks of the counter does not count. The time between a stop and its resume also does not count. At T minutes the run stops the replay with `lab cancel`. This stop is final. Then the verdict is PARTIAL.
- **The TTL.** The watchdog on the Mac deletes the droplet at the TTL: 4 hours for `k8s-gvisor`, 8 hours for `k8s-kata`. The Mac stops the replay 25 minutes before the TTL. This stop is final.
  The stop, the last copy and the delete usually take 1 to 3 minutes, but in the worst case more than 25 minutes. Then the watchdog deletes the droplet at the TTL, and the last part copy (each 15 minutes) is the copy of the result.
- **The Mac.** Connect the power adapter. Start the scripts in a plain Terminal. They run under `caffeinate -s`. On battery power the Mac stops before the setup and before the check. The Mac stops the replay on battery power, after a gap of more than 120 s between two checks, on a Ctrl-C, when the Terminal closes and after 10 failed polls.
- **A stop that is not final:** the Mac deletes the droplet, and the replay cannot resume on a new droplet (`kube-target.json` pins the cluster). The result of the part is the verdict of `compare-stopped.txt`, with the prefix PARTIAL.
  A new droplet for the same file needs the word of the owner (`G7S_AGAIN=1`). It is a second run from zero, and the report gives its result next to the first one. The script keeps the old copy next to the new one.
  A second run uses the ladder of its profile again, so on `k8s-kata` it can select another file than the first run. The report gives both runs.
  A stop before the first Trial row of the replay (in the setup, the check or the gate) gives no result. Then a new droplet is the first run. It also needs the word of the owner.
- **Trials that did not start.** The run resumes at most two times, as in G7-SB. The report gives the count.
- **A lost trial.** After a first-pass verdict LOST with no NO VERDICT and no PARTIAL, each trial of the class `platform` runs again one time. This occurs on the same droplet, before the TTL. `compare-2.txt` compares the records only. The verdict stays the verdict of `compare-1.txt`.
- **One run for each part.** After `compare-1.txt` of a part exists, the scripts refuse a new start of that part, also with `G7S_AGAIN=1`. Nobody runs a part again to get another verdict.
  The scripts also refuse `G7S_AGAIN=1` when the earlier start has no verified last copy, because then they cannot show that the part has no `compare-1.txt`. The owner then reads the log.
  Only when the log has no line "== phase running" (the replay did not start), the owner moves the old folder by hand. Else the old folder keeps the result of the part (see "The result of a part").
- **Part 2 of `k8s-kata`** runs only if part 1 ran the rest file and has a result. It needs a later word of the owner. It does not run after a part 1 with the full file.

## The cost

| Item | Estimate | At most |
|---|---|---|
| Model calls | 0 calls, 0 USD | 0 USD |
| `k8s-gvisor` (rest) | About 1.8 to 2.1 hours: setup 2 to 5 minutes, check and gate 7 minutes, replay 97 to 110 minutes. About 0.30 to 0.35 USD | The TTL of 4 hours: 0.67 USD |
| `k8s-kata` (full) | About 4.5 to 6.4 hours: setup 5 to 12 minutes, check and gate 11 to 15 minutes, replay 250 to 350 minutes at 1.9 to 2.5 s for each play. About 0.75 to 1.06 USD | The TTL of 8 hours: 1.33 USD |
| `k8s-kata` part 2 (c234), only after a part 1 with the rest file and a later word of the owner | About 3 to 5 hours, 0.5 to 0.8 USD | 1.33 USD |
| Total | About 1.05 to 1.41 USD | 2.00 USD while the Mac is awake (3.33 USD with part 2 of `k8s-kata`) |

Each droplet is `s-8vcpu-16gb-amd` at 0.16667 USD for each hour. One droplet is live at a time.
The cap holds only while the Mac is awake and the delete succeeds, because the watchdog of the droplet runs on the Mac.
The time of a play on Kata is an estimate. On `kt0` (4 vCPU Intel) a run of `true` took a median of 1.29 s (`measure/README.md`). A play on gVisor took 1.92 times its run of `true`. The gate measures the real value, and the time gate decides.

### The ledger

- On 2026-12-07 the tag `rto-lab-v1` has 18.158 USD committed and no live droplet. `droplets.py` refuses a start over 25 USD. Over 20 USD it only prints a warning.
- **The reservation at each start.** `dp up` reserves the full TTL: 0.667 USD for `k8s-gvisor` (4 hours) and 1.333 USD for `k8s-kata` (8 hours). After the delete, the row keeps the real hours.
- **The limit of the owner (2026-12-07).** The ledger can pass the warning at 20 USD, up to about 21 USD. So the go script refuses a start when the committed sum plus the reservation of the start is more than 21.00 USD. It reads the sum with `dp status` (the ledger, no API call) and writes it in its log.
- **The gVisor start:** 18.158 + 0.6667 = 18.82 USD (`droplets.py` reserves `round(0.16667 × 4, 4)` = 0.6667 USD).
- **After each delete** the go script reads the ledger again and writes the committed sum in its log. After the gVisor delete, the expected sum is 18.46 to 18.51 USD, and at most 18.82 USD if gVisor uses its full TTL.
- **The Kata start:** the sum after the gVisor delete plus 1.333 USD. Expected 19.79 to 19.84 USD. If gVisor uses its full TTL, about 20.16 USD: this passes the warning at 20 USD and stays under the limit of 21 USD.
  Each other spend between the two starts uses this margin. A start over 21.00 USD stops and needs the word of the owner.
- **After the Kata delete,** the expected sum is about 19.2 to 19.6 USD, at most about 20.16 USD.
- **Part 2 of `k8s-kata`** reserves 1.333 USD more. Over a sum of 19.67 USD it passes 21 USD. It needs a later word of the owner.

## The analysis

1. After each part, keep `compare-1.txt` (and `compare-2.txt` after a LOST) with the run log, `host.txt`, the code digest, the SHA-256 of `replay.py` and the ledger lines of the go log.
   Also keep the line "kit:" of the go log: the SHA-256 of `g7s-go.sh` and `g7s-run.sh`. The report gives them. It says if they differ from the values after review 1 (`.work/lab-v1/next-studies/sandbox2/STATUS.md` of the lab workspace).
2. After all parts, add the results to `docs/study-report-g7.md` in a separate commit on main. Change the summary line of the plays in the sandbox, and add a part 2 under `k8s-gvisor`.
   Add a subsection `k8s-kata`. Change the limit "The replay on `k8s-gvisor` is a subset" and the table of the files. Give exact counts, not a fault rate.
   Remove the fault-rate bounds of G7-SB from the report: the bounds in the result paragraph, the two bullets "The bound" of `docker` and `k8s-gvisor`, and the bounds in the limits.
   Give the counts in their place. Say why the bound is gone: the reason of "The comparison" (no fault rate) holds for G7-SB too.

## The commands

The run scripts are in `.work/lab-v1/g7-sandbox2/` of the lab workspace. Each one pins REV.
Do not push to `study/g7-sandbox2` between the runs. The scripts refuse to start when the GitHub head of the branch is not REV.
- `bash .work/lab-v1/g7-sandbox2/g7s-go.sh k8s-gvisor`: the droplet, the setup, the check, the gate and the replay of the rest file, the copy and the delete.
- `bash .work/lab-v1/g7-sandbox2/g7s-go.sh k8s-kata`: the same on `k8s-kata`, with the ladder full, then rest. Only after the gVisor delete.
- `bash .work/lab-v1/g7-sandbox2/test.sh`: the stub tests of the scripts (no droplet).

The scripts run these commands from the root of the repository, with `.venv/bin/python`:
- `.venv/bin/python studies/g7/replay.py run SOURCE FILE --profile PROFILE --out FOLDER --parallel 6`
- `.venv/bin/python studies/g7/replay.py compare SOURCE FOLDER`

SOURCE is the folder `emergence-design/main/main-mid` of the lab workspace.
