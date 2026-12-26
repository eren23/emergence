# Measurement and setup kit

This kit prepares a droplet for the profiles `k8s-gvisor` and `k8s-kata`. K3s and the runtime class `gvisor` must be there first (`deploy/k3s-gvisor.sh`).
It also has the lock of the Python packages and the plane spike (`plane-spike/README.md`).

## Files

| File | Content |
|---|---|
| `requirements.in`, `requirements.lock` | The top-level packages and the full lock with hashes |
| `check_lock.py` | Checks the upload date of each locked file against the PyPI JSON API |
| `setup.sh` | Prepares the droplet |
| `chart/` | The Helm chart for one sandbox. `setup.sh` checks the cluster with it. |
| `plane-spike/` | The live checks of the profile `plane` |

## The locked packages

| Package | Version | Upload to PyPI |
|---|---|---|
| `inspect-ai` | 0.3.287 | 2026-10-31 |
| `inspect-k8s-sandbox` | 0.14.0 | 2026-10-09 |
| `openai` | 3.42.0 | 2026-10-31 |
| `mypy` | 1.19.1 | 2025-12-15 |
| `ruff` | 0.15.22 | 2026-07-16 |

`inspect-k8s-sandbox` 0.14.0 needs `inspect-ai` 0.3.236 or later.
The OpenRouter provider of Inspect needs the `openai` package, so the lock includes it.
`mypy` and `ruff` are the pinned tools of the lean-cut gate (`tools/gate.py`). The lint preset of `pyproject.toml` is for these versions.
The lock has 98 packages. No locked file is newer than 2026-10-31 (UTC).

This command made the lock with `uv` 0.10.7:

```
uv pip compile requirements.in --universal --python-version 3.12 \
  --exclude-newer 2026-11-01T00:00:00Z --generate-hashes -o requirements.lock
```

This command checks the dates again. It needs only Python and the network:

```
python3 measure/check_lock.py measure/requirements.lock
```

## The sandbox chart

The kit uses its own chart in `chart/`, not the built-in chart of the provider.
The chart makes one pod and one network policy for each sample.

- The pod has the runtime class `gvisor` and one container that sleeps.
- The pod requests 10m CPU and 32Mi memory. Change these values in `chart/values.yaml`.
- The pod does not mount a service account token.
- The network policy is a standard `NetworkPolicy` that denies all ingress and all egress.

The provider itself needs these items:

- Helm 3.13.0 or later on the `PATH` (`k8s_sandbox/_prereqs.py`, line 10).
- A kubeconfig that the Kubernetes client for Python can read.
- A pod with the labels `app.kubernetes.io/instance` and `inspect/service`.
- An image that has `/bin/sh`, `sync` and `echo`.

The built-in chart of version 0.14.0 needs more:

- It makes `CiliumNetworkPolicy` objects for each release, so the cluster must have Cilium.
- The value `networkPolicy.enabled: false` removes them, but then no network policy stays.
- It adds a CoreDNS container to each pod. This container requests 128Mi memory and 100m CPU.
- It requests 2Gi memory and 500m CPU for the sandbox container by default.
- It needs the storage class `nfs-csi` only when a task declares `volumes`.
- It uses the runtime class `gvisor` by default.

The kit does not use the built-in chart for three reasons.
K3s does not include Cilium.
The CoreDNS container alone requests 128Mi of memory, four times the request of the sandbox.
100 pods with the default requests need 212 GiB of memory.

## Steps on the droplet

Do all steps in a root shell in the root folder of the repository.

1. Prepare the droplet. The script stops at the first error.

   ```
   bash measure/setup.sh
   ```

2. Make sure that the last line of the output is `== Setup is complete.`

`setup.sh` does these things:

- It makes the folder `.venv` and installs the locked packages with a hash check.
- It installs Helm v3.22.1 and checks the SHA-256 checksum of the download.
- It makes the namespace `g0`.
- It starts one sandbox from the chart and runs `true` in it.
- It makes sure that the sandbox cannot connect to the API server.

## The profiles microvm and k8s-kata (2026-11-22)

These are the results of the tests of the two profiles. Their logs are not in this repository. C2, C3, C4 and C8 are conformance tests in `tests/`: the step time, the secrets, the reach of a command and its privileges.

**microvm (E2B).** The tests ran on the free Hobby plan. With this profile, task files, agent code and hidden scoring inputs go to E2B.
- The template `lab-microvm` has the image `python:3.12-slim-bookworm`. The SDK is `e2b` 2.63.0.
- `LAB_MICROVM=1 bash tests/run.sh -v -k MicrovmSandboxTests -k MicrovmConformanceTests -k test_C4_microvm_paths_are_denied` on a Mac.
- 29 tests, OK, in 675 s. C2 gave a median of 0.69 s and a 95th percentile of 0.83 s. The limits are 1 s and 3 s.
- In five runs of C2 the median was between 0.61 s and 0.92 s. The margin to the limit is small.

These facts of E2B set the adapter (`lab/microvm.py`):
1. With the network off, a proxy of E2B still accepts a TCP connection, but no data comes back. Each run thus starts in a new network namespace with no interface up.
2. As root in the VM, the metadata service of Firecracker, the agent of E2B (port 49983) and sshd answer. The new C4 test shows that a run reaches none of them.
3. The image has setuid programs (sudo) and directories that each user can write. Each run has the flag "no new privileges". Only /work, /tmp, /dev/shm and /dev/mqueue stay open to the user of a command.
4. E2B loads the disk at the first read. A scan of each file takes about 14 s cold and 1 s warm.
   The test thus reads each file one time before the C3 probe.
5. Inspect reads a configuration of type str as a file path. The run ID is thus a frozen pydantic model.
6. E2B lists a killed sandbox for a short time. The cleanup asks again for up to 10 s.

**k8s-kata.** One droplet (s-4vcpu-8gb-intel, Ubuntu 24.04, nested KVM), K3s v1.37.1, Kata 4.3.1 with the Rust runtime and QEMU.
- `deploy/k3s-gvisor.sh`, then `deploy/k3s-kata.sh`. A pod of the class `kata` runs the guest kernel 6.18.56. The host has 6.8.0.
- `LAB_KATA=1 bash tests/run.sh -v -k KataSandboxTests -k KataConformanceTests -k test_P06`: 28 tests, OK, in 1,174 s. An earlier run on the same host ended with 1 error, and no log keeps its cause.
- C2 gave a median of 1.29 s and a 95th percentile of 1.44 s. The limits of this profile are 2 s and 6 s. A run with a limit of 1 s failed, with a median of 1.36 s.
- The cause of the slower run is nested virtualization. In the guest, the short processes of the run script take about 2.7 times longer than in gVisor.
  Stdin through the agent of Kata adds about 0.5 s. Cloud Hypervisor was slower than QEMU.
- The first run found an error. Kata puts QEMU in the cgroup of the pod, so the limit of the pod (256 MiB) also limited the VM. The C3 scan filled the memory of the guest, and the OOM killer of the host stopped QEMU. The runtime class now has a fixed overhead of 700 MiB and 250m CPU.

**k8s-gvisor.** 16 tests, OK, with a C2 median of 0.67 s.

**Limits.**
- C3 for microvm looks for the name `E2B_API_KEY` in each environment that the command can read, not for the value of the key in files.
- In a run of `microvm` the loopback interface is down. In the profile `docker` it is up.
- k8s-kata ran on one droplet with nested virtualization only. It did not run on bare metal or at scale.
- The image name is in `lab/microvm.py` and in `lab/deploy/k8s/values.yaml`. A change must touch both.

## More than 110 pods

The kubelet allows 110 pods on one node by default.
100 sandboxes and the system pods of K3s are below this limit, but not by much.
For more pods, set the kubelet argument `max-pods`. Add these lines to `/etc/rancher/k3s/config.yaml`:

```
kubelet-arg:
  - "max-pods=250"
```

Then restart K3s with `systemctl restart k3s`.
