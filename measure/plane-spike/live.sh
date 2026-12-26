#!/bin/bash
# live.sh: run it after run.sh on the same droplet, as root. It adds the lab profile k8s-gvisor to the cluster of the plane
# (the scorer sandbox, spec D12), writes the plane binding file, and runs the lab on the profile plane.
# Usage: bash measure/plane-spike/live.sh [smoke|tests ARGS...]
set -euo pipefail
HERE=$(cd "$(dirname "$0")" && pwd)
LAB=$(cd "$HERE/../.." && pwd)
SRC=$(cd "${SRC:-/root/src}" && pwd)
RESULTS=/root/results/live
mkdir -p "$RESULTS"
cd "$LAB"
export KUBECONFIG=/etc/rancher/k3s/k3s.yaml
if [ ! -x .venv/bin/python ]; then
  bash measure/setup.sh > "$RESULTS/setup.log" 2>&1
fi
# The binding of the plane, as a kubeconfig of a cluster: the image of the lab pool, the API, the token command and the provider binding.
# replane changes the provider binding, so it writes the file again after the plane is up.
binding() {
PYTHONPATH="$LAB" /usr/bin/python3 -B - "$SRC" > /root/plane.toml <<'PY'
import json, sys
from lab_plane.quotas import CPU_KEYS, POOL_KEYS, limits
src = sys.argv[1]
mission = json.load(open('/root/results/spike/mission.json'))
catalog = json.load(open(src + '/.work/plane/operator/api/runtime.json'))
if mission.get('artifact_limits') != catalog.get('ArtifactLimits'):
    raise ValueError('The artifact limits differ between the mission and the kernel.')
if 'artifact_limits' in mission:
    print('artifact_limits = { ' + ', '.join(f'{key} = {n}' for key, n in limits(mission).items()) + ' }')
first, *hub = mission['pools']
for name, row, keys in [('pool', first, POOL_KEYS), *(('hub_pool', row, CPU_KEYS) for row in hub)]:
    print(name + ' = { ' + ', '.join(f'{key} = {json.dumps(row[key])}' for key in sorted(keys & row.keys())) + ' }')
pool = next(row['Pool'] for row in catalog['Pools'] if row['Pool']['pool_id'] == 'lab-step-v1')
print(f'image = {json.dumps(mission["pools"][0]["image"])}')
print('api = "https://10.43.0.43"')
print(f'token_command = ["bash", "-c", {json.dumps("cd " + src + " && bash campaign/plane.sh token org-a")}]')
print(f'provider_binding = {json.dumps(pool["provider_binding"])}')
PY
}
binding
export LAB_PLANE=/root/plane.toml PYTHONPATH="$SRC/sdk/python" SSL_CERT_FILE="$SRC/.work/plane/ca.crt" LAB_PLANE_DECOY="$(cat /root/decoy 2>/dev/null)"
case "${1:-smoke}" in
  replane)  # Bring the plane up again with a decoy credential in its gateway (C3 inside view). A remedy of k9: restart CoreDNS first.
    if grep -q '^artifact_limits =' "$LAB_PLANE"; then export LAB_PLANE_LIMITS="$LAB_PLANE"; fi
    [ -s /root/decoy ] || echo "sk-or-v1-decoy$(openssl rand -hex 24)" > /root/decoy
    cd "$SRC"; export PATH=/usr/local/go/bin:/usr/local/bin:$PATH LAB_PLANE_DECOY="$(cat /root/decoy)"
    OUT=/root/results/spike/plane bash campaign/plane.sh down > "$RESULTS/plane-down.log" 2>&1 || true
    kubectl -n kube-system rollout restart deployment coredns > /dev/null; kubectl -n kube-system rollout status deployment coredns --timeout=120s
    PYTHONPATH="$LAB:$SRC/sdk/python" /usr/bin/python3 -B "$HERE/input.py" --refs /root/results/spike/node/image-refs.txt \
      --app-refs /root/results/spike/node/app-refs.txt --out /root/results/spike/mission.json
    OUT=/root/results/spike/plane REFS=/root/results/spike/node/image-refs.txt MISSION=/root/results/spike/mission.json \
      bash campaign/plane.sh up > "$RESULTS/plane-up.log" 2>&1; tail -3 "$RESULTS/plane-up.log"; binding ;;
  smoke) .venv/bin/python -B -m lab run experiments/smoke.toml --profile plane --out "$RESULTS/${SMOKE:-smoke}" --parallel "${PARALLEL:-3}" ;;
  tests) shift; RTO_SDK="$SRC/sdk/python" bash tests_plane/run.sh "$@" ;;
esac
