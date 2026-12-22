#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
out=$(mktemp -d)
echo "E019 directory $out"
base=0f4d4c12c7820f2e4c1f008c2ed6f8da656e573a
unset PYTHONPATH PYTHONOPTIMIZE
export PYTHONNOUSERSITE=1 COLUMNS=220 PYTHONUTF8=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
env_for() {
    uv venv --python 3.12.13 "$1/env"
    source "$1/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip check
    python -c 'import platform; assert platform.python_version()=="3.12.13"'
}
case "${1:-current}" in
 prepare) env_for "$out";exit ;;
 collect|bench)
    env_for "$out"
    uv pip install --require-hashes -r experiments/E012/collect.lock
    uv pip check
    if [[ $1 = collect ]]; then
        python -m experiments.E019.collect "$out/trace.gz"
        python -S -c 'import sys;from pathlib import Path;from experiments.E019.cpu import trace,rows;trace(rows(Path(sys.argv[1])))' "$out/trace.gz"
        cmp "$out/trace.gz" results/E019/trace.gz || echo "Model drift. Keep both traces for diagnosis"
    else
        python -c 'from experiments.E019.release import short;short()'
        python -m experiments.E019.bench "$out/raw.gz"
        python -m experiments.E019.snapshot "$out/raw.gz" "$out/cpu.gz"
        python -S - "$out/cpu.gz" <<'PY'
from pathlib import Path
import sys
from experiments.E019.cpu import validate,DATA,rows
from experiments.E019.snapshot import expand
q,d,_=validate(rows(DATA/"work.gz")[0],rows(DATA/"prediction.gz"),expand(Path(sys.argv[1])))
print("new calibration",[v["den"] for v in q.values()],d["path_closed"],d["mismatch"][:1])
PY
    fi
    exit ;;
 case|current) export UV_OFFLINE=1 PIP_NO_INDEX=1 ;;
 *) exit 2 ;;
esac
if [[ "${1:-current}" == case ]]; then
    env_for "$out"
    python -m experiments.E019.probe | cmp - results/E019/new.txt
    python -m pytest -q -W error tests/test_e019_*.py
    python -m experiments.E019.case
    exit
fi
head=$(git rev-parse HEAD)
git merge-base --is-ancestor "$base" "$head"
test "$(git rev-parse "$base^{tree}")" = 62b819b392c499899256a5319f4893fbbe0c6672
git diff --exit-code "$base" "$head" -- requirements.lock pyproject.toml tests ':!tests/test_e019_*.py' results ':!results/E019' specsim/engine.py
git diff --exit-code 0f09e0506aca1dab328aee5e76af7d74e5285a1b "$head" -- experiments/E019/plan.json
git diff --exit-code 5fd15d98480d189a8cc2592758679947de66d834 "$head" -- results/E019/{trace,work,prediction}.gz
one() (
    export PYTHONHASHSEED=$1
    dir="$out/$1"
    mkdir "$dir"
    git clone -q --local --no-checkout "$root" "$dir/source"
    cd "$dir/source"
    git switch -q --detach "$head"
    test -z "$(git status --porcelain)"
    env_for "$dir"
    uv pip install --no-build-isolation --no-deps -e .
    python -S -c 'from hashlib import sha256;assert sha256(open("docs/tasks/SpecSim-E019.md","rb").read()).hexdigest()=="2188052ec5dfefd69f86d6b00b102b257f52bb274424e57d79e35a6f82e35a0a"'
    python -m experiments.E019.release "$dir/formal" > "$dir/rebuild.log" 2>&1 & rebuild=$!
    python -m pytest -q -W error -rA >"$dir/tests.log" || { tail -25 "$dir/tests.log"; exit 1; }
    tail -1 "$dir/tests.log"
    test "$(grep '^PASSED ' "$dir/tests.log" | grep -vc '^PASSED tests/test_e019_')" = 3366
    for s in a0 a b c d;do
        sed -n "/^PASSED tests\/test_e019_$s.py::/p" "$dir/tests.log" | cmp - "results/E019/$s-after.txt"
    done
    python -m experiments.E019.probe | cmp - results/E019/new.txt
    wait "$rebuild" || { tail -25 "$dir/rebuild.log";exit 1; }
    tail -7 "$dir/rebuild.log"
    test -z "$(git status --porcelain)"
    echo "Complete $1"
)
pids=()
for seed in 51503 92761;do (time one "$seed") >"$out/$seed.log" 2>&1 & pids+=("$!");done
rc=0
for pid in "${pids[@]}";do wait "$pid" || rc=1;done
for seed in 51503 92761; do tail -14 "$out/$seed.log"; done
test "$rc" = 0
diff -qr "$out/51503/formal" "$out/92761/formal"
echo "Verified $head 51503 92761, identical E019"
