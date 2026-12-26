#!/bin/bash
# Run the spike on a fresh Ubuntu 24.04 amd64 droplet as root.
set -euo pipefail
umask 077

HERE=$(cd "$(dirname "$0")" && pwd)
LAB=$(cd "$HERE/../.." && pwd)
export SRC=$(cd "${SRC:-/root/src}" && pwd)
export IMG=${IMG:-/bounded-output}
RESULTS=/root/results/spike
export ACQ="$RESULTS/acq"
mkdir -p "$RESULTS"
rm -f "$RESULTS/done"
trap 'rc=$?; printf "%s\n" "$rc" > "$RESULTS/done"' EXIT
exec > >(tee -a "$RESULTS/run.log") 2>&1

cd "$SRC"
export PATH=/usr/local/go/bin:/usr/local/bin:$PATH DEBIAN_FRONTEND=noninteractive

stage() {
  local name=$1
  shift
  printf '== %s %s\n' "$name" "$(date -u +%FT%TZ)"
  "$@" > "$RESULTS/$name.log" 2>&1
}

stage setup env OUT="$RESULTS/setup" bash campaign/linux_suite.sh setup
stage lab-deps apt-get install -y -q python3-psutil
stage acquire python3 campaign/acquire.py fetch deploy/ha-alpha/acquisitions.json "$ACQ" 8
# The kernel builds the image cleanup only while it has the S3 artifact store (cmd/cleanup-artifacts).
images="control runner"
[ -d cmd/cleanup-artifacts ] && images="$images cleanup"
stage kernel-build env OUT="$RESULTS/build" bash campaign/build.sh "$ACQ" $images
for image in $images; do
  read -r rc seconds < "$RESULTS/build/$image.rc"
  if [[ $rc != 0 || ! -s "$IMG/$image.tar" ]]; then
    echo "Build failed for $image after $seconds seconds. Read build/$image.log."
    exit 1
  fi
done
mkdir -p bin
stage orchestrator env GOMAXPROCS=4 GOTOOLCHAIN=local GOFLAGS=-mod=readonly \
  GOCACHE="$SRC/.work/go-cache" GOMODCACHE="$SRC/.work/go-mod" \
  go build -o bin/orchestrator ./cmd/orchestrator
stage lab-build env OUT="$RESULTS/build" bash "$HERE/build.sh"
stage node-setup env OUT="$RESULTS/node" APPS=lab-step bash campaign/node.sh 1.37

export PYTHONPATH="$LAB:$SRC/sdk/python"
refs="$RESULTS/node/image-refs.txt"
mission="$RESULTS/mission.json"
stage input /usr/bin/python3 -B "$HERE/input.py" --refs "$refs" --app-refs "$RESULTS/node/app-refs.txt" --out "$mission"
stage plane-up env OUT="$RESULTS/plane" REFS="$refs" MISSION="$mission" bash campaign/plane.sh up
export PLANE_API=${PLANE_API:-https://10.43.0.43}
export SSL_CERT_FILE=${SSL_CERT_FILE:-$SRC/.work/plane/ca.crt}

rc=0
for question in q3 q2 q4 q5; do
  if /usr/bin/python3 -B "$HERE/spike.py" "$question" --mission "$mission" --out "$RESULTS" 2> "$RESULTS/$question.log"; then
    continue
  fi
  rc=1
done
exit "$rc"
