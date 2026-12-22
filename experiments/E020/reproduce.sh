#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
head=$(git rev-parse HEAD)
base=157d687e249eed2493bf6a8efb239a1dab10ab56
out=$(mktemp -d)
echo "E020 directory $out"
unset PYTHONPATH PYTHONOPTIMIZE VIRTUAL_ENV
export PYTHONNOUSERSITE=1 COLUMNS=220 PYTHONUTF8=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
env_for() {
    uv venv --python 3.12.13 "$1/env"
    source "$1/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip install --no-build-isolation --no-deps -e .
    uv pip check
    python -c 'import platform; assert platform.python_version()=="3.12.13"'
}
case "${1:-current}" in
 prepare) env_for "$out";exit ;;
 bench)
    env_for "$out"
    uv pip install --require-hashes -r experiments/E012/collect.lock
    uv pip check
    export PYTHONHASHSEED=51503
    python -m experiments.E020.wall "$out/cpu"
    python - "$out" <<'PY'
import sys
from pathlib import Path
from experiments.E020.analysis import report
from experiments.E020.actual import snapshot
p=Path(sys.argv[1])
list(snapshot(p/"cpu",False))
for r in report(p/"cpu",p):print(r["block"],r["deploy"]["P0/2/all"]["delta"])
PY
    exit ;;
 case|current|red) export UV_OFFLINE=1 PIP_NO_INDEX=1 ;;
 *) exit 2 ;;
esac
git merge-base --is-ancestor "$base" "$head"
test "$(git rev-parse "$base^{tree}")" = 073cecede17e0fd1dd4ed3ec79fc67edaa039449
git diff --exit-code "$base" "$head" -- requirements.lock pyproject.toml tests ':!tests/test_e020_*.py' results ':!results/E020' specsim/engine.py
git diff --exit-code 6ebe4f9da91bb4140e06670b04a4a9d013527609 "$head" -- experiments/E020/{plan.py,plan.json,analysis.py,wall.py} results/E020/forecast.tsv
git diff --exit-code cc1fb65bac8214f5e104242745132719ae98380b "$head" -- results/E020/cpu
if [[ "${1:-current}" != current ]]; then
    env_for "$out"
    if [[ "$1" = red ]];then python -m experiments.E020.red;exit;fi
    python -m pytest -q -W error tests/test_e020_*.py
    python -m experiments.E020.case
    exit
fi
one() (
    export PYTHONHASHSEED=$1
    dir="$out/$1"
    mkdir "$dir"
    git clone -q --local --no-checkout "$root" "$dir/source"
    cd "$dir/source"
    git switch -q --detach "$head"
    test -z "$(git status --porcelain)"
    mkdir "$dir/scratch"
    export TMPDIR="$dir/scratch"
    env_for "$dir"
    python -S -c 'from hashlib import sha256;assert sha256(open("docs/tasks/SpecSim-E020.md","rb").read()).hexdigest()=="826c10e14c36127837adef8e93523e77cf4a2b5b7ea588701d67b4978cb7a575"'
    python -S -m experiments.E020.history
    ( python -m experiments.E020.release "$dir/formal" && python -m experiments.E019.release "$dir/old" ) >"$dir/rebuild.log" 2>&1 & rebuild=$!
    python -m pytest -q -W error -rA -o tmp_path_retention_policy=failed >"$dir/tests.log" || { tail -25 "$dir/tests.log"; exit 1; }
    tail -1 "$dir/tests.log"
    python -S -m experiments.E020.test_ids "$dir/tests.log" all
    wait "$rebuild" || { tail -25 "$dir/rebuild.log";exit 1; }
    tail -14 "$dir/rebuild.log"
    test -z "$(git status --porcelain)"
    echo "Complete $1"
)
pids=()
for seed in 51503 92761; do (time one "$seed") >"$out/$seed.log" 2>&1 & pids+=("$!");done
rc=0
for pid in "${pids[@]}";do wait "$pid" || rc=1;done
for seed in 51503 92761;do tail -21 "$out/$seed.log";done
test "$rc" = 0
for sub in formal old;do diff -qr "$out/51503/$sub" "$out/92761/$sub";done
echo "Verified $head 51503 92761 identical E019 E020"
