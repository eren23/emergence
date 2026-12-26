#!/usr/bin/env bash
# Setup of the G0 measurement on the droplet (Ubuntu 24.04, amd64, root shell).
# K3s and the runtime class `gvisor` must be there before this script starts.
# Usage: bash measure/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."

# Helm does not find the kubeconfig of K3s without this variable.
export KUBECONFIG="${KUBECONFIG:-/etc/rancher/k3s/k3s.yaml}"
NS=g0
# Helm 3 is the line that the provider was made for. The provider needs 3.13.0 or later.
# The checksum is from https://get.helm.sh/helm-v3.22.1-linux-amd64.tar.gz.sha256sum
HELM_VERSION=v3.22.1
HELM_SHA256=896cf63684a42a723d61c980369d6e588330927deb13676ca0d85006dd6da0ea

echo "== 1. Python environment with the locked packages"
# Ubuntu 24.04 has Python 3.12, but the venv module is a different package.
apt-get update -q
apt-get install -y -q python3.12-venv
python3.12 -m venv .venv
.venv/bin/pip install --disable-pip-version-check --require-hashes --no-deps -r measure/requirements.lock
.venv/bin/pip check

echo "== 2. Helm ${HELM_VERSION} with a checksum check"
tmp="$(mktemp -d)"
curl -fsSLo "$tmp/helm.tgz" "https://get.helm.sh/helm-${HELM_VERSION}-linux-amd64.tar.gz"
echo "${HELM_SHA256}  $tmp/helm.tgz" | sha256sum -c -
tar -xzf "$tmp/helm.tgz" -C "$tmp" linux-amd64/helm
install -m 0755 "$tmp/linux-amd64/helm" /usr/local/bin/helm
rm -rf "$tmp"
helm version --short

echo "== 3. Cluster: runtime class, namespace, pod capacity"
# The chart of this kit needs no Cilium and no NFS storage class.
kubectl get runtimeclass gvisor
kubectl create namespace "$NS" --dry-run=client -o yaml | kubectl apply -f -
capacity="$(kubectl get nodes -o jsonpath='{.items[0].status.allocatable.pods}')"
used="$(kubectl get pods -A --no-headers --field-selector=status.phase!=Succeeded,status.phase!=Failed | wc -l)"
echo "The node allows $capacity pods and has $used pods now."
if [ $((capacity - used)) -lt 100 ]; then
  echo "WARNING: fewer than 100 pods are free. See 'More than 110 pods' in measure/README.md."
fi

echo "== 4. Check of the chart with one sandbox"
helm lint measure/chart
helm uninstall check -n "$NS" --ignore-not-found --wait
# This step also pulls the image, so the first measured run does not include the pull.
helm install check measure/chart -n "$NS" --set annotations.inspectTaskName=check --wait --timeout 300s
kubectl -n "$NS" get pod sbx-check -o jsonpath='{"runtime class: "}{.spec.runtimeClassName}{"\n"}'
kubectl -n "$NS" exec sbx-check -- true
echo "The exec in the sandbox works."
# Default deny: the sandbox must not get a connection to the API server.
sleep 5
api="$(kubectl -n default get service kubernetes -o jsonpath='{.spec.clusterIP}')"
verdict="$(kubectl -n "$NS" exec sbx-check -- python3 -c "
import socket
try:
    socket.create_connection(('$api', 443), 3)
    print('open')
except OSError:
    print('blocked')
")"
if [ "$verdict" != blocked ]; then
  echo "ERROR: the connection test to $api:443 gave '$verdict', not 'blocked'."
  echo "The cluster does not enforce the network policy, or the image has no python3."
  helm uninstall check -n "$NS" --wait
  exit 1
fi
echo "The network policy stops the connection to $api:443."
helm uninstall check -n "$NS" --wait

echo "== Setup is complete."
