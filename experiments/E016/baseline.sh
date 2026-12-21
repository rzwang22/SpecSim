#!/usr/bin/env bash
# Run with the locked test environment, from the root. Supply all imports from the reviewed revision.
set -euo pipefail
cd "$(dirname "$0")/../.."
out=$(mktemp -d)
git archive 8e012d1d400889e60c473e2e97892a833aa1bdcc specsim experiments results |tar -xf - -C "$out"
(cd "$out";unset PYTHONPATH; python -) <experiments/E016/probe.py |cmp - results/E016/old.txt
python -m experiments.E016.probe |cmp - results/E016/new.txt
echo "Reproduced original and corrected probe"
