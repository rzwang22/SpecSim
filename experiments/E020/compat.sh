#!/usr/bin/env bash
# In an activated locked environment, at the project root.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PYTHONHASHSEED=51503 COLUMNS=220
base=157d687e249eed2493bf6a8efb239a1dab10ab56
git diff --exit-code "$base" HEAD -- requirements.lock tests ':!tests/test_e020_*.py' results ':!results/E020' specsim/engine.py
python -S -m experiments.E020.history
out=$(mktemp -d)
echo "E019 output $out"
python -m experiments.E019.release "$out/old"
python -m pytest -q -W error -rA --ignore-glob='tests/test_e020_*.py' > "$out/tests.log"
tail -1 "$out/tests.log"
python -S -m experiments.E020.test_ids "$out/tests.log" historical
