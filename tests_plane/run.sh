#!/bin/bash
set -e
: "${RTO_SDK:?Set RTO_SDK to the kernel SDK python directory}"
cd "$(dirname "$0")/.."
python=${PYTHON:-$PWD/.venv/bin/python}
if [ ! -x "$python" ]; then
    python=python3.12
fi
PYTHONPATH="$RTO_SDK:$PWD" "$python" -B -m unittest discover -s tests_plane "$@"
