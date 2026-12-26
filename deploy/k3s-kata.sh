#!/bin/bash
# k3s-kata.sh: add the runtime class `kata` to the K3s server of k3s-gvisor.sh. Run it as root after that script.
# It makes the cluster of the profile k8s-kata: each pod of the class runs in its own QEMU microVM with its own kernel.
# The host must have /dev/kvm. A DigitalOcean droplet has nested KVM. The download has a pinned checksum.
set -euo pipefail
KATA=4.3.1
KATA_SHA256=1463a2b86845f4d3d8e87f2f764ec59856fc0fee3520967a79ade32762be2e97
TEMPLATE=/var/lib/rancher/k3s/agent/etc/containerd/config-v3.toml.tmpl
k() { /usr/local/bin/k3s kubectl "$@"; }
[ -c /dev/kvm ] || { echo "FAIL the host has no /dev/kvm"; exit 1; }
[ -f $TEMPLATE ] || { echo "FAIL run k3s-gvisor.sh first"; exit 1; }

if [ ! -x /opt/kata/runtime-rs/bin/containerd-shim-kata-v2 ]; then
  t=$(mktemp -d)
  curl -fsSL -o "$t/kata.tar.zst" "https://github.com/kata-containers/kata-containers/releases/download/$KATA/kata-static-$KATA-amd64.tar.zst"
  echo "$KATA_SHA256  $t/kata.tar.zst" | sha256sum -c - > /dev/null
  zstd -dc "$t/kata.tar.zst" | tar -x -C / --no-same-owner
  rm -rf "${t:?}"
fi

# The runtime is the Rust runtime of Kata 4 with QEMU. Each VM starts with 512 MiB, not 2 GiB, so more pods fit a node.
# The memory limit of the pod is added to the VM.
mkdir -p /etc/kata-containers/runtime-rs
sed 's/^default_memory = .*/default_memory = 512/' /opt/kata/share/defaults/kata-containers/runtime-rs/configuration-qemu-runtime-rs.toml \
  > /etc/kata-containers/runtime-rs/configuration.toml
grep -q "runtimes.kata]" $TEMPLATE || cat >> $TEMPLATE <<'TOML'
[plugins.'io.containerd.cri.v1.runtime'.containerd.runtimes.kata]
  runtime_type = "io.containerd.kata.v2"
  runtime_path = "/opt/kata/runtime-rs/bin/containerd-shim-kata-v2"
  privileged_without_host_devices = true
[plugins.'io.containerd.cri.v1.runtime'.containerd.runtimes.kata.options]
  ConfigPath = "/etc/kata-containers/runtime-rs/configuration.toml"
TOML
systemctl restart k3s
for _ in $(seq 60); do k get node 2> /dev/null | grep -q ' Ready ' && break; sleep 5; done
# Kata puts QEMU and virtiofsd in the cgroup of the pod, and the VM has 512 MiB and the limit of the pod.
# Without the overhead, the limit of the pod (256 MiB) also limits the VM, and the OOM killer of the host stops QEMU.
# The 700 MiB are the 512 MiB of the VM and about 190 MiB for QEMU and virtiofsd. The scheduler also counts them.
k delete runtimeclass kata --ignore-not-found > /dev/null  # The overhead of a runtime class does not change after its creation.
k apply -f - > /dev/null <<< '{"apiVersion": "node.k8s.io/v1", "kind": "RuntimeClass", "metadata": {"name": "kata"}, "handler": "kata",
  "overhead": {"podFixed": {"memory": "700Mi", "cpu": "250m"}}}'

# Check: a pod of the runtime class kata has a kernel that is not the kernel of the host.
k delete pod kata-check --ignore-not-found > /dev/null
k run kata-check --image=busybox:1.36 --restart=Never --overrides='{"spec": {"runtimeClassName": "kata"}}' -- uname -r > /dev/null
for _ in $(seq 60); do
  phase=$(k get pod kata-check -o jsonpath='{.status.phase}' 2> /dev/null || true)
  [ "$phase" = Succeeded ] || [ "$phase" = Failed ] && break; sleep 2
done
guest=$(k logs kata-check 2> /dev/null || true); k delete pod kata-check --wait=false > /dev/null
if [ -z "$guest" ] || [ "$guest" = "$(uname -r)" ]; then
  echo "FAIL the kernel of a kata pod is '$guest', the host has $(uname -r)"; exit 1
fi
echo "PASS a pod of the runtime class kata runs the guest kernel $guest, the host has $(uname -r)"
