#!/usr/bin/env bash
# Run from a locked E018 environment. Neither historical index is regenerated in place.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=$(mktemp -d)
export PYTHONHASHSEED=51503 COLUMNS=220
git diff --exit-code e4c101e7083d3b9b628c81cbe4a88873988646dc HEAD -- results ':!results/E018' tests ':!tests/test_e018_*.py' specsim/engine.py
python -m experiments.E016.release "$out/prior16"
python -m experiments.E017.release "$out/prior17"
python -m experiments.E017.case
python -S -m experiments.E017.report_check
python -S -m experiments.E018.legacy
python -m experiments.E017.micro report results/E017/cpu.gz | cmp - results/E017/cpu.txt
python -m experiments.E017.ledger results/E017 | cmp - results/E017/people.md
python -m experiments.E017.summary "$out/prior17" | cmp - results/E017/summary.txt
python -m experiments.E018.probe | cmp - results/E018/new.txt
echo "A0 verified $out"
