#!/bin/bash
# Build the lab-step archive after campaign/build.sh builds the kernel images.
set -euo pipefail

LAB=$(cd "$(dirname "$0")/../.." && pwd)
SRC=$(cd "${SRC:-/root/src}" && pwd)
OUT=${OUT:-/root/results/spike/build}
IMG=${IMG:-/bounded-output}
APPROVED=/approved/source
BK=/opt/runtime-buildkit/bin/buildctl
SOCK=unix:///run/runtime-buildkit/buildkitd.sock

mkdir -p "$OUT" "$IMG"
revision=$(git -C "$SRC" rev-parse HEAD)
[ "$(git -C "$APPROVED" rev-parse HEAD)" = "$revision" ]
context=$(mktemp -d /approved/lab-step.XXXXXX)
trap 'rm -rf "$context"' EXIT
mkdir -p "$context/.acquired" "$context/lab-ctx"
cp -al "$APPROVED/.acquired/goproxy" "$context/.acquired/goproxy"
git -C "$SRC" archive "$revision" go.mod go.sum cmd/runner internal sdk/python |
  tar -xf - -C "$context"
git -C "$LAB" archive HEAD deploy/plane/Dockerfile \
  lab/__init__.py lab/contract.py lab/arrangements.py \
  lab_plane/__init__.py lab_plane/wire.py lab_plane/adapter.py lab_plane/runbox.py lab_plane/entry.py \
  studies/g7/naming.py |
  tar -xf - -C "$context/lab-ctx"

epoch=$(git -C "$LAB" log -1 --format=%ct)
timeout --kill-after=60 3600 "$BK" --addr "$SOCK" build --frontend dockerfile.v0 \
  --local "context=$context" --local "dockerfile=$context/lab-ctx/deploy/plane" \
  --opt filename=Dockerfile --opt target=lab-step --opt platform=linux/amd64 \
  --opt "build-arg:SOURCE_DATE_EPOCH=$epoch" \
  --output "type=oci,name=runtime.local/lab-step:reviewed,dest=$context/app-lab-step.tar,rewrite-timestamp=true" \
  > "$OUT/lab-step.log" 2>&1
tar -xOf "$context/app-lab-step.tar" index.json |
  python3 -c 'import json, sys; print(json.load(sys.stdin)["manifests"][0]["digest"])' > "$OUT/lab-step.digest"
mv -f "$context/app-lab-step.tar" "$IMG/app-lab-step.tar"
