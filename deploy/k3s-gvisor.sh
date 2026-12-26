#!/bin/bash
# k3s-gvisor.sh [MAX_PODS]: one K3s server with gVisor on a new Ubuntu 24.04 amd64 host. Run it as root.
# It makes the cluster of the profile k8s-gvisor: the runtime class `gvisor`, and network policies that K3s enforces.
# Each download has a pinned checksum. A second run changes nothing and runs the checks again.
# With K3S_URL and K3S_TOKEN in the environment, it makes an agent node that joins that server. The server does the checks.
# NODE_IP sets the address of the node.
set -euo pipefail
K3S=v1.37.1+k3s1
K3S_SHA256=92b94582eb7b34a8cf532e6006842b9ed215a6783cf56a3dd6271fd35243b2c0
GVISOR=20261019.0
GVISOR_SHA512=bcbf431b2f9a039f6ab23bfe23986031130c0f149294978cedfd46910901deba0737d8642c848f597ed4b5c72324885db4d75ee86a1f6a90915fbe1f2f2eb915
MAX_PODS=${1:-250}   # The default of K3s is 110. One node has 254 pod addresses.
BIN=/usr/local/bin
k() { $BIN/k3s kubectl "$@"; }

if [ ! -x $BIN/k3s ] || [ ! -x $BIN/runsc ]; then
  export DEBIAN_FRONTEND=noninteractive
  command -v zstd > /dev/null || { apt-get update -q > /dev/null && apt-get install -y -q zstd > /dev/null; }
  t=$(mktemp -d)
  curl -fsSL -o "$t/k3s" "https://github.com/k3s-io/k3s/releases/download/${K3S/+/%2B}/k3s"
  echo "$K3S_SHA256  $t/k3s" | sha256sum -c - > /dev/null
  curl -fsSL -o "$t/gvisor.tar.zstd" "https://storage.googleapis.com/gvisor/releases/release/$GVISOR/x86_64/gvisor.tar.zstd"
  echo "$GVISOR_SHA512  $t/gvisor.tar.zstd" | sha512sum -c - > /dev/null
  mkdir "$t/g"; zstd -dc "$t/gvisor.tar.zstd" | tar -x -C "$t/g" --no-same-owner
  d=$(dirname "$(find "$t/g" -type f -name runsc | head -n 1)")
  [ -f "$d/containerd-shim-runsc-v1" ] || { echo "FAIL the gVisor archive has no shim next to runsc"; exit 1; }
  # runsc starts its sentry from the folder next to the runsc binary. Keep the folders.
  (cd "$d" && find . -type f | while read -r f; do install -D -m 0755 "$f" "$BIN/$f"; done)
  install -m 0755 "$t/k3s" $BIN/k3s; rm -rf "${t:?}"
fi

install -D -m 0644 /dev/stdin /etc/containerd/runsc.toml <<'TOML'
binary_name = "/usr/local/bin/runsc"
[runsc_config]
  platform = "systrap"
TOML
install -D -m 0644 /dev/stdin /var/lib/rancher/k3s/agent/etc/containerd/config-v3.toml.tmpl <<'TOML'
{{ template "base" . }}
[plugins.'io.containerd.cri.v1.runtime'.containerd.runtimes.runsc]
  runtime_type = "io.containerd.runsc.v1"
[plugins.'io.containerd.cri.v1.runtime'.containerd.runtimes.runsc.options]
  TypeUrl = "io.containerd.runsc.v1.options"
  ConfigPath = "/etc/containerd/runsc.toml"
TOML
ROLE=server
if [ -n "${K3S_URL:-}" ]; then
  ROLE=agent
  install -D -m 0600 /dev/stdin /etc/rancher/k3s/config.yaml <<YAML
server: "$K3S_URL"
token: "${K3S_TOKEN:?K3S_TOKEN is necessary with K3S_URL}"
kubelet-arg: ["max-pods=$MAX_PODS"]
YAML
else
  install -D -m 0644 /dev/stdin /etc/rancher/k3s/config.yaml <<YAML
disable: [traefik, servicelb]
write-kubeconfig-mode: "0600"
kubelet-arg: ["max-pods=$MAX_PODS"]
YAML
fi
if [ -n "${NODE_IP:-}" ]; then  # The address of the node, for example on a private network. Flannel uses the interface of that address.
  IFACE=$(ip -o -4 addr show | awk -v a="$NODE_IP" '$4 ~ "^"a"/" {print $2; exit}')
  [ -n "$IFACE" ] || { echo "FAIL no interface has the address $NODE_IP"; exit 1; }
  printf 'node-ip: "%s"\nflannel-iface: "%s"\n' "$NODE_IP" "$IFACE" >> /etc/rancher/k3s/config.yaml
fi
# KillMode=process keeps the pods when K3s starts again.
printf '%s\n' '[Unit]' "Description=K3s $ROLE" 'Wants=network-online.target' 'After=network-online.target' \
  '[Service]' 'Type=notify' 'KillMode=process' 'Delegate=yes' 'LimitNOFILE=1048576' 'LimitNPROC=infinity' 'TasksMax=infinity' \
  'TimeoutStartSec=0' 'Restart=always' 'RestartSec=5s' 'ExecStartPre=-/sbin/modprobe br_netfilter' 'ExecStartPre=-/sbin/modprobe overlay' \
  "ExecStart=$BIN/k3s $ROLE" '[Install]' 'WantedBy=multi-user.target' > /etc/systemd/system/k3s.service
systemctl daemon-reload; systemctl enable k3s > /dev/null 2>&1
systemctl is-active -q k3s || systemctl start k3s
if [ $ROLE = agent ]; then echo "PASS the agent of $K3S_URL started, K3s $K3S, pod limit $MAX_PODS"; exit 0; fi
ln -sf $BIN/k3s $BIN/kubectl; mkdir -p /root/.kube; ln -sf /etc/rancher/k3s/k3s.yaml /root/.kube/config

for _ in $(seq 60); do k get node 2> /dev/null | grep -q ' Ready ' && break; sleep 5; done
k apply -f - > /dev/null <<< '{"apiVersion": "node.k8s.io/v1", "kind": "RuntimeClass", "metadata": {"name": "gvisor"}, "handler": "runsc"}'

# Check: a pod of the runtime class gvisor sees the kernel log of gVisor, not that of the host.
k delete pod gvisor-check --ignore-not-found > /dev/null
k run gvisor-check --image=busybox:1.36 --restart=Never --overrides='{"spec": {"runtimeClassName": "gvisor"}}' -- dmesg > /dev/null
for _ in $(seq 60); do [ "$(k get pod gvisor-check -o jsonpath='{.status.phase}')" = Succeeded ] && break; sleep 2; done
if k logs gvisor-check | grep -q 'Starting gVisor'; then echo "PASS a pod of the runtime class gvisor runs in gVisor"; else echo "FAIL the check pod did not show gVisor"; exit 1; fi
k delete pod gvisor-check > /dev/null
echo "PASS $(k get node --no-headers | wc -l) node, $($BIN/runsc --version | head -n 1), K3s $K3S, pod limit $(k get node -o jsonpath='{.items[0].status.capacity.pods}')"
