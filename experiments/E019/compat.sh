#!/usr/bin/env bash
# Activated requirements.lock environment, no weights.
set -euo pipefail
cd "$(dirname "$0")/../.."
export COLUMNS=220 PYTHONHASHSEED=51503
base=0f4d4c12c7820f2e4c1f008c2ed6f8da656e573a
git diff --exit-code "$base" HEAD -- results ':!results/E019' tests ':!tests/test_e019_*.py' specsim/engine.py requirements.lock
out=$(mktemp -d)
python -m experiments.E019.probe | cmp - results/E019/new.txt
python -m experiments.E018.case
python -m experiments.E018.release "$out/old18"
python -m pytest -q -W error --ignore-glob='tests/test_e019_*.py' > "$out/old-tests.log"
tail -1 "$out/old-tests.log"
grep -q '^3366 passed in ' "$out/old-tests.log"
echo "E018 checked $out"
