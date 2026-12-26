# The kernel driver (profile `plane`)

This file is the specification of the package `lab_plane/`. The package runs one arrangement of the lab on the kernel [`runtime-orchestrator`](https://github.com/eren23/runtime-orchestrator) through its Python SDK.
This file keeps the decisions. Times and numbers have the date of their run, because the lab and the kernel changed after some of them.

## Limits

- At most 1,500 code lines in `lab_plane/`. The tests are in `tests_plane/`. As for the tests of the lab, they have no line limit.
- The plane profile and the offline capacity check import `lab_plane`. Only the plane driver needs the kernel SDK.
- The lab step function (`lab/arrangements.py`) does not change for the kernel. The adapter wraps it.

## Parts

| File | Runs in | Content |
|---|---|---|
| `wire.py` | pod and host | Event kinds, the bodies of messages, evidence, payloads and traces. Canonical JSON, digest, size checks, input paths. |
| `adapter.py` | pod | Kernel step input to lab event, the state envelope, the loop in the pod, lab action to kernel action, faults, trace rows. |
| `runbox.py` | pod | One `Run`: a new directory, the task files, a 10 s limit, a kill of each process of the run, a bounded output. |
| `entry.py` | pod | `sys.path`, `PR_SET_DUMPABLE 0`, then the adapter. |
| `journal.py` | host | The journal of the controller: each mutation is written to disk before it is sent, as one appended line. The lean create of a run. |
| `controller.py` | host | Upload, grant, register, policy, start, release, stall, cancel, close. |
| `verify.py` | host | The checks of a model reply, a peer message and a publication. The stub model. |
| `trial.py` | host | The watch loop, the end rules, the answers. |
| `record.py` | host | The lab rows from kernel actions, releases and traces. Tokens and cost from the settled use. |
| `profile.py` | host | The binding file that `LAB_PLANE` names and the experiment file to pool and gateway entries, the client, the hook in `lab/glue.py`. The binding belongs to the plane, as a kubeconfig belongs to a cluster, so one experiment file runs on each profile. |
| `deploy/plane/Dockerfile` | build | The role image. |

## Decisions

**D1. One trial is one kernel run.** Each lab agent is one kernel agent with the program `oci-step/v2` on one lab pool. The pool has `step_version` 2, `progress_version` 1, `deadline_seconds` 15, `cpu_millis` 1000. An operator can change the CPU and the start of the pods, and give the hub its own pool ([Set the CPU of the step pods](#set-the-cpu-of-the-step-pods)).

**D2. The controller is the only writer of the run.** It runs on the lab host. Each mutation goes into the journal before the call. A restart sends the same bytes with the same identity.

**D3. A model reply reaches the step function only through the controller. A peer message can go to it directly, because the kernel names the sender.**

The path through the controller:
- The kernel event (`gateway_result` or `message`) only nominates.
- The controller verifies it and sends `evidence-ready` with the payload and the evidence in the event. The evidence names the payload by its SHA-256 and size.
- The step of that event checks the digest and the bindings, and gives the lab event to the step function.
- A release uses two steps. The first step nominates the message. The second step checks and delivers it.
- An agent cannot send `evidence-ready`. The kernel gives each message of an agent the kind `message`, and only the holder of the API token can send an event.

The short path of a peer message (2026-12-26). It is the default. The binding key `message_sender = false` stops it ([Use a peer message at once](#use-a-peer-message-at-once)).
- The controller registers each agent with `message_sender`. The kernel then gives the name of the sender in the step input. The name comes from the dispatch of the message, so the text of a message, an agent and the API cannot set it.
- The step function gets the message in the step of its event if five conditions are true. The kernel names the sender. The sender is a peer. The body has the same sender, run and recipient. No earlier event waits in the queue. The step consumes no release in files.
- Each other message uses the path through the controller. So the order of the events of an agent does not change.
- The controller checks each message also on the short path, with the same checks. It compares the message with the action of the sender. This check comes after the use, when the controller reads the decision.
- If this check fails, the trial stops and gives no answer. The controller reads all decisions before a trial ends, so no answer counts before the checks of all its messages.
- This changes one rule: an agent can use a message before the check of the controller. The kernel is then the only guard at the time of the use. The rule for a model reply does not change.

Two releases use files and a third step: a release that is larger than the event limit of 8,192 bytes, and each release for an older image.
- The controller uploads the payload and the evidence as input artifacts, grants them to the agent and sends `evidence-ready` with their references.
- The adapter adds the two files to the next input manifest and sends one message to itself. The step of that message reads and checks the files.
- The adapter sets `k.inline` at its start event. The controller sends the short form only to an agent with this mark.

This is a change of 2026-12-24. Before it, each release used files, and thus three steps, two uploads and two grants.
In the last G7 trials on a plane, the largest group event would have 5,576 bytes.

With `message_sender = false`, the G7 hub can group peer messages in stub trials for `naming:n20h3c0` and `naming:n20h3c5`. The short path has no releases to group.
The adapter advertises support in its state after the start event. Older images keep single releases.
The host takes up to seven queued messages from distinct senders. It never waits for a group to fill.

Each message keeps its own nomination, payload and evidence. One group shares a release event.
The adapter checks every pair before delivery. It delivers the messages in queue order.
A group that does not fit in one event uses files for all its messages. The manifest then has one task file and two files per message.
A group of seven uses 15 of 16 file slots.

The journal keeps the form of each release, so a resume sends the same bytes.
A new controller can resume an older journal. An older controller cannot resume a journal with a release in its event.
It stops with `journal operation changed`, and then it cancels and closes the run. Thus resume a trial only with the same or a newer version of the lab.

**D4. The checks of a model reply**: the action is delivered, its kind is gateway, its recipient is the owner, the digest of the arguments is the digest of the job, the target and the revision are those of the run, the attempt has a result, the settled use is typed, the held exposure is zero, the accounting is terminal, the use is inside the maximum exposure, and the event of the consuming decision is the action. A reply above 8,192 bytes (`observation_too_large`) is released as a size payload, and the step function gets `Limit("size")`.

**D5. The stub model runs in the controller.** In stub mode the adapter emits no gateway action. It publishes a `call` artifact with the job and the prompt (`wire.call`). The receipt of that artifact is the nomination. The controller reads the artifact, computes the stub reply with the rules of `lab.local.stub` and releases it with the source `{"stub": artifact_id}`. The mode is in the initial state that the controller registers, so a gateway trial never accepts a stub source. This mode runs C10, C11 and G3 with no key. One trial with a real model checks the gateway path and the ledger.

**D6. A `Run` runs in the step pod.** The pod is the sandbox.
- `runbox.py` makes a new directory under `/work/output` with the task files and the files of the action. It runs the command with a 10 s limit and kills each process of the run after it.
- The result goes to the step function in the same pod.
- A pod runs at most one `Run`. A second `Run` waits in the envelope, and the adapter sends one message to itself, so a step stays inside 15 s.
- The command and the adapter have the same user (65532). `entry.py` sets `PR_SET_DUMPABLE 0`, so the command cannot open the descriptors of the adapter. The spike checked this under gVisor (2026-11-20). Without it, a command of the same user wrote into the stdout of the parent and read its environment. With it, both were refused. A signal is still possible, so a command can stop its own trial, and the trial ends with the class `platform`. A run of 10 s took 10.04 s, and the start of a child took 0.2 s.

**D7. Limits.** The kernel sends no limit event.
- The adapter applies the call and token limits with `admit` and `settle` of `lab/contract.py`, which `lab/drive.py` also uses. The token count grows only by the verified settled use.
- The controller makes `Limit("size")` (D4) and `Limit("stalled")`. Stalled means: each agent that is not finished is idle and has no pending event. The controller then sends the event `lab.stalled` one time to each.
- Each kernel barrier (`gateway_uses`, the run budget, the catalog limits) is above the lab limit, so the lab limit comes first. If a barrier fires, the agent is blocked with no event. The controller then cancels the run, and the trial ends with the class `platform`.

**D8. The record.** The controller writes the rows of the lab record (`lab/drive.py`) for each agent, in step order.
- From kernel actions: `CallModel` (the gateway arguments), `Send` (the message), `Submit` (the artifact).
- From its own releases: `ModelReply`, `Message`, `Limit`.
- From a trace artifact: the rows that only the pod sees (`Run`, `RunResult`, a limit of the adapter, `Fault`). A step with such a row publishes one trace artifact with each row of the step in order. The controller then uses the trace for that step.
- Tokens and cost of a `ModelReply` come from the settled use. In stub mode each reply has 1 token and no cost, as in `lab.local.stub`.
- A settled reply that meets the size or the token limit also gets its `ModelReply` row with the use. The `Limit` row comes next and has no use, as in `lab/drive.py`.

**D9. Submit** becomes an `answer` artifact (`wire.answer`) and a finish action in the same output. The controller reads the artifact with a digest check. Each artifact body of the driver is JSON with a `kind`: `call`, `answer` or `trace`. `lab_plane/wire.py` has each body.

**D10. The adapter never raises.** An error becomes a `Fault` row in a trace and a finish action. A blocked agent has no record, so an exception is not permitted.

**D11. Close.** At the end the controller sends the cancel command, waits for the fence and the cleanup, and closes the run. A trial with a blocked agent ends at once in the same way.

**D12. Scoring stays in the lab.** The profile `plane` uses the Inspect task of the profile `k8s-gvisor` for the scorer sandbox on the same cluster. Only the agents run on the kernel.

**D13. Task modules and `MODULE:FUNCTION` arrangements (2026-12-03).** Study G7 runs on `plane` with the stub model at small N. At N = 20 it did not run on one node with 8 vCPU when each round started up to 20 new pods (the live check of 2026-12-03, at the end of this section). It runs there with new pods and a limit of 6 or 8 active pods since 2026-12-21, and with warm pods since 2026-12-23.
- The file reader accepts `task_modules` and `MODULE:FUNCTION` arrangements on `plane`. The controller uploads the prompt and the files of a task as one input file (`lab/task.json`). So the file reader refuses a task of more than 65,536 bytes as JSON.
- The host makes the arrangement with `lab.glue.arrangement`. For a `MODULE:FUNCTION` arrangement the controller adds two fields to `k`: `budget` (the `calls`, `tokens` and `messages` of the experiment) and `module` (the SHA-256 of the module file on the host).
- The step pod has the module in `/app/modules`, the last entry of `sys.path`, so it cannot replace a module of the lab. The adapter compares the SHA-256 of the module file with `k.module` before the import. A different digest gives a `Fault`. Then it makes the arrangement with `budget` and uses its step function. The check covers this one file, not the lab files that the module imports. Those come from the same lab commit as the image (`build.sh` archives `HEAD`).
- The image copies one module: `studies/g7/naming.py` (`deploy/plane/Dockerfile`, `measure/plane-spike/build.sh`). `lab_plane/wire.py` `MODULES` names the top-level modules of the image. On `plane` the file reader refuses each other module, a dotted name and a package before the import. Another module needs a new image and an entry in `MODULES`.
- Each `Run` of each `plane` trial can read `/app/modules`. So a module there must hold no hidden data (C12). `naming.py` has only public rows and a public scorer.
- A `MODULE:FUNCTION` arrangement gets `per_agent_steps` 10,000, the kernel maximum. With u uncommitted players and R rounds, the G7 hub needs at most 1 + 3 x R x u steps: 1,801 at N = 20, c = 0 and R = 30. That is for releases with files. A release in its event needs 2 steps, so the most is then 1,201. With the short path of D3, it is 601.
- The binding key `trial_seconds` sets the run limit `duration_seconds` and the deadline of the host for each trial. It is an integer from 1 to 86,400 (the kernel maximum). The default is 600. The journal keeps the limits of the run. So if `trial_seconds` changes between a stop and `lab resume`, each started trial fails with "journal operation changed: create" (it fails closed).
- The model: the tests use the stub model only. `pin` stays refused: the kernel gateway makes the request, and it sends no temperature. So G7 with its model does not run on `plane`. No test covers a real model with a module arrangement on `plane`, and such a run is not a G7 result.
- The hub sends one message to each uncommitted player in one step. A step has at most 32 actions (the kernel maximum). N = 20 fits. N = 50 and N = 100 do not fit.
- The time of one G7 trial at N = 20, measured on `s-8vcpu-16gb-amd` with recorded replies. On 23 December 2026, c = 0 took 1 h 53 min with warm pods, and 3 h 40 min (limit of 8 active pods) or 4 h 13 min (limit of 6) with new pods. c = 5 took 1 h 28 min, 2 h 46 min and 3 h 13 min. On 26 December, c = 5 took about 10 minutes with warm pods and the later changes ("The time of one trial"). No c = 0 trial and no trial with new pods ran with those changes. A real model adds the time of its replies.
- Set `trial_seconds` above the time that you expect. For a trial with new pods, use 18,000 (5 hours) or more.
- The live check (2026-12-03): 3 runs on one droplet `s-8vcpu-16gb-amd` (8 vCPU) with the stub model, 0.17 USD. The first run stopped at a check of the kit before the plane started (a fault of the kit, fixed).
  - The spike questions q2 to q5 passed. A G7 trial with 4 players (`naming:n4h3c0`) ran in 2 runs (5.8 and 5.9 minutes). It gave the same record and the same prompts on `plane` and on `local`.
  - The replay of a recorded G7 trial at N = 20 did not end. Two trials at the same time (37 agents) stopped at 66 s. One trial (c = 5, 16 agents) stopped at 66 s, also with the execution gate at 96 (24 places for each tenant). In each run the kernel blocked an agent (`progression_failed`) before its first step ended.
  - The cause: each step starts a new gVisor pod. The pod must be ready within `provisioning_seconds` of the dispatch. The lab pool sets 60, the kernel maximum. After that time the kernel refuses the step (`internal/postgres/runtime_progress.go`), and the agent is blocked. The hub sends a message to each uncommitted player in one step, so each round starts up to 20 new pods at the same time. On 8 vCPU the slowest pod of the first round was not ready in 60 s. No pod failed to schedule, and the pod quota was not reached.
  - The kernel double does not model the time to start a pod. So the dry check on the double gave the same records for both trials at N = 20.
  - Closed on 2026-12-23. Recorded trials at N = 20 (c = 0 and c = 5) ran to their end on the same type of droplet, with the same records. New pods need a limit of 6 or 8 active pods. Warm pods (`start = "warm"`) ran with a limit of 22, and a warm pod stays with its agent between the steps.
    New pods also ran to the end there, with a limit of 6 or 8 active pods. They took about two times as long.

## Check capacity before you provision a plane

Run the check on the host. Use the same task modules and experiment file as the run.

```sh
lab preflight experiment.toml
lab preflight experiment.toml --limits limits.toml
```

The check loads the task and arrangement modules. Use trusted modules.
It needs no cluster, credential or kernel SDK.
A refusal returns exit code 1. Stop before you reserve a machine.

The command uses the kernel defaults unless you set `LAB_PLANE_LIMITS` or specify `--limits`.
The command line takes precedence.

The check assumes one tenant on an empty plane. Each trial has a separate kernel run.
The largest trial must fit the run limits. All tasks, arrangements and repeats must fit together.
Close keeps the artifacts until retention removes them.

Include all the arrangements that share the plane in one plan.
Account for other runs separately.

The estimate counts a full schedule. It includes a shared task, stub calls, final answers and planned tool traces.
A release that is too large for its event adds two objects and two grants. The estimate does not include them,
so leave space if the messages or the replies are long. A run can have at most 4,096 grants.
An older image uses files for each release (D3), and the check does not know the version of the image.
With such an image, `naming:n20h3c0` needs 4,222 objects at 600 calls and not 622. Use an image of the same lab commit.

The byte estimate uses the actual task bodies and minimum sizes for other bodies.
Replies, fault traces and concurrent pending writes can require more capacity.
The kernel checks each write. The check reserves no space.

For example, the two G7 stub trials give these counts.

| Arrangement | Objects per run at 600 calls | Objects per run at 1,200 calls |
|---|---:|---:|
| `naming:n20h3c0` | 622 | 1,222 |
| `naming:n20h3c5` | 467 | 917 |

At 600 calls both trials fit the default limit of 1,000 objects per run. At 1,200 calls the first trial does not fit.
This example gives each run up to 5,000 objects on a disposable lab plane.

```toml
[artifact_limits]
RunObjects = 5000
TenantObjects = 10000
Objects = 1000000
RunBytes = 67108864
TenantBytes = 1073741824
Bytes = 1099511627776
Pending = 64
```

Keep these settings in an operator file. The experiment cannot set them.
For the plane spike, set `LAB_PLANE_LIMITS` to the path of that file on the deployment host.
Use the same file for the check and deployment. The spike copies the limits to the mission.

The binding script compares them with the kernel catalog and writes them to the plane binding.
For a manual deployment, copy the same table to the end of the binding file.
`lab run --profile plane` checks the binding before it creates the run folder.

If the kernel refuses a write with HTTP 429 and code `exhausted`, the journal records the
error class, status and code at that operation. A cleanup timeout keeps the original refusal.
Each release still has a separate payload and proof. The proof identifies the payload.
Recovery must be able to replay the release event, or the uploads of a large release, with the same bytes.

## Set the CPU of the step pods

Each step pod has 1 CPU by default. A G7 trial at N = 20 can have 22 pods at the same time, and they do not fit on one node with 8 vCPU.
Small pods fit, but then the hub is slow, because it runs its steps one at a time.
Two optional tables in the operator file solve this.

```toml
[pool]
cpu_millis = 250
cpu_limit_millis = 500
start = "warm"
pool_size = 1

[hub_pool]
cpu_millis = 750
cpu_limit_millis = 1000
```

- `pool` changes the pool `lab-step-v1`. All agents use it.
- `hub_pool` adds the pool `lab-hub-v1` for the agent `hub` only. It needs `cpu_millis` and accepts `cpu_limit_millis`. All its other values are the values of `pool`.
- `pool` accepts only `cpu_millis`, `cpu_limit_millis`, `start` and `pool_size`. The kernel checks the values.
- `cpu_millis` is the CPU that the node reserves for a pod. With `cpu_limit_millis`, the pod can also use idle CPU up to that limit. The limit must not be less than `cpu_millis`.
- `cpu_limit_millis` needs a kernel that knows the field. An older kernel refuses the catalog when it starts. Omit the field to keep the limit at `cpu_millis`.
- If `hub_pool` omits `cpu_limit_millis`, the hub has the limit of `pool`. To give the hub no more than its own CPU, set the limit to its `cpu_millis`. If the limit of `pool` is less than the CPU of the hub, the kernel refuses the catalog.
- With the limits of this example, the trial `naming:n20h3c5` took 952 s, against 1,144 s without `cpu_limit_millis` (25 December 2026, one run of each). A limit of 1,000 for `pool` took 931 s, so it gave almost nothing more.
- The database and the kernel roles have small CPU requests, so a high limit can make them slow on a full node.
- Omit `start` and `pool_size` to start a new pod for each step.
- Without the tables, the lab uses one pool with 1 CPU, and each step starts a new pod.

The spike copies both tables to the mission. The binding script writes them to the plane binding.
For a manual deployment, copy the same tables to the end of the binding file.
If the kernel catalog does not have a pool of the binding with the same values, each trial stops with `execution pool mismatch`.
If the binding omits `hub_pool`, the hub uses `lab-step-v1` without an error, even if the kernel has a hub pool.

`start = "warm"` keeps the pod of an agent for its later steps. The hub pool then keeps its own idle pod, so include that pod in the CPU of the node.
Two trials of `naming:n20h3c5` with recorded replies ran on 24 December 2026 on one host `s-8vcpu-16gb-amd`.
With only the small pods, the trial took 51 minutes. With the hub pool also, it took 30 minutes. Each trial ran one time.
A test launcher set the same pools before the lab had these tables. It also set a limit of 22 active pods.
The spike sets a limit of 450 and has no option for a lower one.

## Use a peer message at once

The kernel names the sender of a peer message. So the agent uses the message in its first step, and the controller checks it after that (D3).
This is the default. To use the path through the controller, add this key to the binding file, before the first table:

```toml
message_sender = false
```

With `false`, a message needs two steps of the agent that receives it, and a check of the controller between them.

- Each kernel role needs a version with the program field `message_sender`. An older kernel refuses the registration of the agents, and the trial stops at its start with `orchestrator HTTP 400: invalid`. Set the key to `false` for such a kernel.
- The image needs the runner of that kernel version or a later one. An older runner refuses each step, and the kernel blocks the agent with `progression_failed`. Build the image from the source of the deployed kernel (`measure/plane-spike/build.sh`), or set the key to `false`.
- The adapter of an older lab image ignores the name. Each message then uses the path through the controller.
- The registrations are in the journal. If the value changes between a stop and `lab resume`, each started trial fails with `journal operation changed`.
- For `naming:n20h3c5` the hub takes 451 steps in 30 rounds, one for each message. A player takes three steps in a round and not four.
- That trial took 592 s with the short path, against 763 s and 780 s without it. All records were the same.
  It ran on 26 December 2026 on one host `s-8vcpu-16gb-amd`, with recorded replies and the pool tables of this page. A test launcher set a limit of 22 active pods.

## The state envelope

`{"lab": <state of the step function>, "k": {...}}`. The field `k` has: `v`, `owner`, `run`, `peers`, `mode` (`stub` or `gateway`), `target`, `revision`, `max_micros`, `calls`, `used_calls`, `tokens`, `used_tokens`, `limited`, `phase`, `queue` (nominations: event id, kind, sender), `job` (identity and request digest of the pending call or message), `pending_run`, `seq`, `inline` (the adapter can read a release in its event), `arrangement` (the name of the step function), and for a `MODULE:FUNCTION` arrangement `budget` and `module` (D13).
The adapter checks the size of the whole envelope against 32,768 bytes, with the compact separators of the kernel.

## Events and actions

| Kernel event | Lab event | Note |
|---|---|---|
| `start` | `Start(task)` | The adapter reads `lab/task.json` from the inputs with a digest check. The file has the prompt and the task files. |
| `gateway_result` | none | A nomination (D3). |
| `message` from a peer | none or `Message` | A nomination. If the kernel names the sender, the message (D3). |
| `evidence-ready` | `ModelReply`, `Message`, `Limit` | The release in the event, after the checks (D3). With references to files: none, but the next manifest and one message to self. |
| `message` from self | `ModelReply`, `Message`, `Limit` | The files of a large release, after the checks. Or the next waiting `Run` (D6). |
| `artifact.published` | none | A receipt. The receipt of a `call` artifact is a nomination (D5). No step function call. |
| `lab.stalled` | `Limit("stalled")` | D7. |

| Lab action | Kernel action |
|---|---|
| `CallModel(prompt)` | `gateway(target, revision, {"input": prompt}, owner, ...)`. At most 16,384 bytes of arguments. In stub mode a `call` artifact (D5). |
| `Run(command, files)` | none. It runs in the pod (D6). |
| `Send(receiver, text)` | `message(receiver, body)`. Refused if the receiver is no declared peer. |
| `Submit(answer)` | `artifact(answer)` and `finish()` (D9). |

## The adapter, step by step

The initial state comes from the controller at the registration: `{"lab": <state of the agent>, "k": {"v": 1, "owner", "run", "peers", "mode", "target", "revision", "max_micros", "calls", "tokens", "used_calls": 0, "used_tokens": 0, "limited": false, "phase": "start", "queue": [], "job": null, "release": null, "pending_run": null, "seq": 0, "arrangement": <name>}}`.

For each step input:

1. Decode the input with `StepInput.decode`. Read the event kind from `input["Event"]["Kind"]` and the event id from `input["Event"]["ID"]`.
2. If the event is `evidence-ready` with a payload, or if `k.release` is set and the manifest has `lab/evidence.json` and `lab/response.json`, consume the release first. For files, check the digest and size of each file against its ref. Then check the evidence: `run`, `owner`, `job` and `request_digest` equal those of `k.job`, `kind` is the kind of the job, `payload_ref` equals `k.release.payload_ref` (for a payload in the event: its SHA-256 and size), and the source matches `k.mode` (`stub` or `action`). Then the payload gives one lab event:
   - kind `model`: add `tokens` to `used_tokens`. If `limit` is `"size"`, the event is `Limit("size")`. Else if `used_tokens` is above `tokens`, the event is `Limit("tokens")` and the text is not given. Else the event is `ModelReply(text)`.
   - kind `peer`: the sender must be in `peers`. The event is `Message(sender, text)`.
   Then set `k.job` and `k.release` to null. After files, set the next manifest to the task file only.
3. If `k.pending_run` is set, the first action of this step is that `Run`.
4. Then handle the event of this step:
   - `start`: read `lab/task.json`. The event is `Start(prompt)`.
   - `gateway_result` (mode `gateway`): append `{"event": id, "kind": "model"}` to `k.queue`. No lab event.
   - `artifact.published`: parse it with `publication_receipt`. If it is the `call` artifact of `k.job` (mode `stub`), append `{"event": id, "kind": "model"}` to `k.queue`. Else no lab event.
   - `message`: if the body is `{"wake": ...}`, no lab event (it only starts this step). If the input has `MessageSender`, the body agrees with it, `k.queue` is empty and the step consumed no release, the event is `Message(sender, text)` (D3). Else append `{"event": id, "kind": "peer"}` to `k.queue`. The step function does not get the text of such a message.
   - `evidence-ready`: the data is `{"evidence", "payload"}`, and item 2 consumed it. For a large release or an older image, the data is `{"evidence_ref", "payload_ref"}`. Each ref is an `input-` ref of at most 8,192 bytes. Set `k.release` to the data, emit the next manifest with the task file and the two files, and emit `message(owner, {"wake": job})`.
   - `lab.stalled`: the event is `Limit("stalled")`.
   - each other kind: a `Fault` row, then finish.
5. The loop in the pod. Give each lab event to the step function, check its result with `lab.contract.fault`, then map each action:
   - `Run`: if no `Run` ran in this pod yet, run it with `runbox` and give `RunResult` to the step function again. Else save it in `k.pending_run` and emit `message(owner, {"wake": "run"})`.
   - `CallModel`: after a lab limit, this is a `Fault`. If `used_calls` equals `calls`, give `Limit("calls")` to the step function. If the rest of the tokens is less than `2048 + len(prompt) // 4`, give `Limit("tokens")`. Else add 1 to `used_calls`, set `k.job` to `{"id": "call-N", "kind": "model", "request_digest": digest(arguments)}` and emit the gateway action, or the `call` artifact in mode `stub`.
   - `Send`: the receiver must be in `peers`, else a `Fault` row. Emit `message(receiver, wire.peer(...))`.
   - `Submit`: emit the `answer` artifact and `finish`.
6. Collect each lab event and each lab action of the step as a row. If the step has a row that only the pod sees (`Run`, `RunResult`, a limit of the adapter, `Fault`), emit one `trace` artifact with each row of the step.
7. Encode the output with `encode_output`. If the envelope is above 32,768 bytes, or if anything raises, emit a `trace` artifact with a `Fault` row and `finish` instead.

## The controller, step by step

1. Create the run with the journal (one create only). Upload `lab/task.json` and check its ref.
2. For each agent: register it with the initial state, grant the task file, set the policy (recipients: itself and its peers, the gateway target, `gateway_uses` at least `calls`), and send `start`.
3. Loop until each agent is finished or blocked:
   - Read each agent: its state, its status and its queue head.
   - For the first nomination in `k.queue` with no release in flight: verify it (D4 for a model reply, the peer checks for a message, the stub rule in mode `stub`), and send `evidence-ready` with the payload and the evidence. If they do not fit in the event, or if the agent has no mark `k.inline`, upload and grant both files first. The job of a peer release is `peer-<event id>`.
   - If each unfinished agent is idle with no nomination and no release, send `lab.stalled` one time to each. Read each agent two times for this. Both reads must show no decision that the controller did not read.
   - For each decision that used a peer message at once, make the peer checks (D3). A failed check stops the trial.
   - Write each new row of the record.
4. Read each `answer` artifact with a digest check. A blocked agent has no answer.
5. Cancel and close the run (D11). Each step of the controller goes through the journal.

## Tests

- **Without a plane:** a kernel double in process (`tests_plane/double.py`). It keeps runs, inboxes, decisions, actions and artifacts. It runs `adapter.step` on encoded step inputs. Its gateway is the stub. Unit tests for each row of the two tables, the limits, the faults, `runbox`, `verify`, the journal and the allowlist of the image. Conformance on the double: C1, C7, C10, C11 (single and independent against `local`, cooperative for each agent), L1 to L4.
- **On a live plane** (`tests_plane/test_live.py`): C1, C2, C3 inside view (A10), C4, C6, C7 as a check of the kernel decisions, C8, C9, C11 for each agent, C12, L1, L3, L4, L6 and L7.
- **Not run on a live plane:** C5, C7 in the driver form, the two C10 scenarios, L2 and L5. These scenarios replace the step function or the Inspect model in the driver, but on a plane the step function of the image runs in the step pod. C1, C7, C10 and C11 run on the double.

## The spike

Before the full package, one spike on a development plane answered five questions. The answers of 2026-11-20 are for releases with files (D3). The spike now measures a release in its event:

1. Does `PR_SET_DUMPABLE 0` protect the adapter from a command of the same user under gVisor? Does a 10 s run fit into one step of 15 s with 1 CPU? Answered: yes and yes (D6).
2. How long do the three steps of one release take? How many steps does one trial of `single` need, and does it fit `per_agent_steps` and `duration_seconds`? Answered (2026-11-20): one release takes 13.6 to 16.1 s. One step takes 3.3 to 7.6 s, seen from the host. A trial with 2 calls takes 8 steps and 34 s. The limits are 128 steps and 600 s. The step time is above the C2 limit of 3 s for `plane`. So the C2 limits of `plane` are 4.5 s for the median and 13.5 s for the 95th percentile.
3. Does the stub release of the controller work with no gateway action? Answered: yes. The answer is 42, with 2 replies, 0 gateway actions and 0 gateway attempts.
4. What does an agent see when a kernel barrier fires? Answered: nothing. The kernel blocks the agent, and the step function gets no event. The controller writes one Fault row with `platform: true` (`kernel agent blocked: cancelled` or `kernel agent blocked: no steps remain`). The run then closes.
5. Does a restart of the controller during a release send the same bytes, and does the trial complete? Answered: yes. After SIGKILL between the payload upload and the wake, the resume sent the same 542 bytes (same SHA-256), and the trial completed with 42.

The harness is `measure/plane-spike/`. The run of 2026-11-20 used one droplet `s-8vcpu-16gb-amd`.

## The time of one trial

All times are for one replay of the G7 trial `naming:n20h3c5` (N = 20, c = 5) with recorded replies and warm pods, on a droplet `s-8vcpu-16gb-amd`.
Each trial gave the record of its source. The limit was 22 active pods. The scripts of `measure/plane-spike` cannot set this limit.

| Date | Change | Time |
|---|---|---:|
| 2026-12-23 | Warm pods, with a reset of the used workspace on gVisor | 5,285 s |
| 2026-12-24 | Compiled Python files in the step image | 3,082 s |
| 2026-12-24 | A hub pool with 0.75 CPU | 1,802 s |
| 2026-12-24 | A faster close, a lighter start and one event for each release | 1,119 s and 1,109 s |
| 2026-12-25 | CPU limits above the request | 952 s |
| 2026-12-25 | 2 CPU for the busy control roles of the kernel | 828 s |
| 2026-12-26 | A step uses a peer message at once (`message_sender`) | 592 s |

- Most rows ran on different hosts. On the host of the last row, the settings of the row before took 763 s and 780 s. So compare the last change with those times: 23 percent less.
- Most settings ran one time. The percentages have no confidence interval.
- The replies are recorded, so these numbers contain no model time. No G7 trial with a real model ran on the kernel.
