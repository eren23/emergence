# Plane spike

Run this harness as root on one fresh Ubuntu 24.04 amd64 droplet. Put the
kernel checkout at `/root/src` or set `SRC`. Check out the lab commit next
to it. Use the same kernel commit for the SDK, the images and the operator.

```sh
bash measure/plane-spike/run.sh
```

1. `run.sh` sets up the host and fetches the pinned kernel inputs.
   It installs the system Python package for `psutil`.
2. It builds the control and runner images and the host orchestrator. A kernel that still has the S3 store also gets the cleanup image.
3. `build.sh` builds the lab image from the committed sources and the verified
   Go inputs. It writes `/bounded-output/app-lab-step.tar`.
4. `node.sh 1.37` starts K3s with gVisor and imports the four images.
5. `input.py` checks the node image references and writes `mission.json`.
   The input adds one v2 lab pool with a 15-second step deadline. The operator file
   can change its CPU and add a pool for the hub (`docs/kernel-driver.md`).
6. `plane.sh up` applies the mission. Then `spike.py` runs Q3, Q2, Q4 and Q5.

The harness writes logs, verdict JSON files and controller journals under
`/root/results/spike`. The `done` file contains the process exit code. An
exit code of zero means all four verdicts passed.

## Measurements

- **Q2** measures nomination and evidence-ready for each of two releases. The
  evidence-ready step also consumes the release. It reports committed decisions and compares the trial with the
  live step and duration limits. Timings use host cursor polls at 200 ms.
  Evidence-ready starts at submission. Internal steps start at the previous
  cursor observation. If two steps share a poll, their individual interval
  is below the observation resolution. Trial time ends at the first finished
  observation and excludes retention cleanup.
- **Q3** checks that the stub returns `42` with two model replies and zero
  gateway actions or attempts.
- **Q4** cancels one trial after it submits start. A second trial has a
  one-step limit. It records actor status, command events, submitted agent
  events, recent decisions and artifact delivery metadata.
- **Q5** kills the controller after the plane answers the first release
  event. The journal still has only the request for that event.
  The replacement process uses the same run and journal. It compares the
  outgoing bytes with the saved request and checks that the release and the
  trial complete.

To repeat one question after bring-up, set `PYTHONPATH` to the lab root and
`$SRC/sdk/python`. Export `PLANE_API` and `SSL_CERT_FILE`. Run
`python3 -B measure/plane-spike/spike.py q4 --mission /root/results/spike/mission.json`,
using the question you need.
