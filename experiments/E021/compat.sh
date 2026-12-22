#!/usr/bin/env bash
# Run at the repo root with CPython 3.12.13 and requirements.lock.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=$(mktemp -d)
echo "Historical output $out"
export PYTHONHASHSEED=51503
python -S -m experiments.E021.history
python -m experiments.E020.release "$out/E020"
python -m experiments.E019.release "$out/E019"
python -m pytest -q -W error -rA -o tmp_path_retention_policy=failed --ignore-glob='tests/test_e021_*.py' >"$out/original.log"
tail -1 "$out/original.log"
python -S -m experiments.E020.test_ids "$out/original.log" all
