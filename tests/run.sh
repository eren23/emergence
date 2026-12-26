#!/bin/bash
# Run the lean-cut gate, then each test with the standard library runner.
set -e
count_tests() {
    count=$(cat tests/*.py tests/run.sh | wc -l)
    echo "Test lines: $count (no limit since 2026-11-22: one fault, one witness and one verdict for each test)"
    exit "$1"
}
cd "$(dirname "$0")/.."
common=$(git rev-parse --git-common-dir)
root=$(cd "$common/.." && pwd)
python="$root/.venv/bin/python"
if [ ! -x "$python" ]; then
    python=$(command -v python3.12)
fi
set +e
# The lean-cut gate first: the meter, ruff and mypy against .lean-cut.json. Its totals can only go down (see tools/gate.py).
"$python" -B tools/gate.py
gate=$?
"$python" -B -m unittest discover -s tests "$@"
status=$?
if [ "$gate" -ne 0 ]; then
    echo "The lean-cut gate FAILED. Its lines are at the start of this output."
    status=1
fi
count_tests "$status"
