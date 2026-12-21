#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
out=$(mktemp -d)
echo "E018 directory $out"
base=e4c101e7083d3b9b628c81cbe4a88873988646dc
unset PYTHONPATH PYTHONOPTIMIZE
export PYTHONNOUSERSITE=1 COLUMNS=220 PYTHONUTF8=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
env_for() {
    uv venv --python 3.12.13 "$1/env"
    source "$1/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip check
}
case "${1:-current}" in
    prepare) env_for "$out"; exit ;;
    bench)
        env_for "$out"
        uv pip install --require-hashes -r experiments/E012/collect.lock
        uv pip check
        python -m experiments.E018.freeze "$out/work.gz"
        cmp "$out/work.gz" results/E018/work.gz
        python -m experiments.E018.bench run "$out/raw.gz"
        python -m experiments.E018.snapshot "$out/raw.gz" "$out/cpu.gz"
        python -m experiments.E018.matrix "$out/pilot"
        python -m experiments.E018.cost "$out/raw.gz" "$out/pilot" > "$out/cost.txt"
        cat "$out/cost.txt"
        exit ;;
    case|current) export UV_OFFLINE=1 PIP_NO_INDEX=1 ;;
    *) exit 2 ;;
esac
short_checks() {
    python -m experiments.E018.probe | cmp - results/E018/new.txt
    python -S -m experiments.E018.legacy | cmp - results/E018/legacy.txt
    python -m experiments.E018.projection | cmp - results/E018/projection.txt
    python -m experiments.E018.case
}
if [[ "${1:-current}" == case ]]; then
    env_for "$out"
    python -m pytest -q -W error tests/test_e018_*.py
    short_checks
    exit
fi
head=$(git rev-parse HEAD)
git merge-base --is-ancestor "$base" "$head"
test "$(git rev-parse "$base^{tree}")" = 69535b41d44ec8f532959adae28c00f8e81e32eb
git diff --exit-code "$base" "$head" -- requirements.lock pyproject.toml tests ':!tests/test_e018_*.py' results ':!results/E018' specsim/engine.py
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
    python -S - <<'PY'
from hashlib import sha256
from pathlib import Path
for line in Path("results/E016/inputs.sha256").read_text().splitlines():
    h,name=line.split()
    assert sha256(Path(name).read_bytes()).hexdigest()==h,name
assert sha256(Path("docs/tasks/SpecSim-E018.md").read_bytes()).hexdigest()=="a65a33070467ed2870ee1d048faca7c212dff719446d51bd39bf8e1cbe7eca21"
PY
    python -m pytest -q -W error -rA >"$dir/tests.log" || { tail -20 "$dir/tests.log"; exit 1; }
    tail -1 "$dir/tests.log"
    grep -q '^3366 passed in ' "$dir/tests.log"
    test "$(grep '^PASSED ' "$dir/tests.log" | grep -vc '^PASSED tests/test_e018_')" = 3182
    for s in a0 a b c d;do
        sed -n "/^PASSED tests\/test_e018_$s.py::/p" "$dir/tests.log" | cmp - "results/E018/$s-after.txt"
    done
    short_checks
    python -m experiments.E018.freeze "$dir/work.gz" | cmp - results/E018/work.txt
    cmp "$dir/work.gz" results/E018/work.gz
    python -S -m experiments.E018.segments | cmp - results/E018/segments.txt
    python -m experiments.E018.release "$dir/formal"
    test -z "$(git status --porcelain)"
    echo "Complete $1"
)
pids=()
for seed in 51503 92761;do (time one "$seed") >"$out/$seed.log" 2>&1 & pids+=("$!");done
rc=0
for pid in "${pids[@]}";do wait "$pid" || rc=1;done
for seed in 51503 92761; do tail -15 "$out/$seed.log"; done
test "$rc" = 0
diff -qr "$out/51503/formal" "$out/92761/formal"
echo "Verified $head 51503 92761, identical E018"
