#!/usr/bin/env bash
# Run only in a verified checkout, with the prospective locked model environment.
set -euo pipefail
test "$#" -eq 3
out=$1
python=$2
commit=$3
test -x "$python"
test ! -e "$out"
test ! -L "$out"
test -z "$(git status --porcelain)"
test "$(git rev-parse HEAD)" = "$commit"
unset PYTHONPATH VIRTUAL_ENV PYTHONOPTIMIZE SPECSIM_FETCH
export PYTHONHASHSEED=51503 PYTHONNOUSERSITE=1 PYTHONUTF8=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
mkdir "$out"
for s in 1 2 3 4 5 6; do
    test "$(git rev-parse HEAD)" = "$commit"
    "$python" -m experiments.E024.collect "$out" "$s"
done
test -z "$(git status --porcelain)"
test "$(git rev-parse HEAD)" = "$commit"
