#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
out=$(mktemp -d)
echo "E016 directory $out"
base=8e012d1d400889e60c473e2e97892a833aa1bdcc
compat=3cea8551574782d11d818cd1f0075a33331790de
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
        python -m experiments.E016.micro run "$out/measured.gz"
        exit ;;
    case|current) export UV_OFFLINE=1 PIP_NO_INDEX=1 ;;
    *) exit 2 ;;
esac
if [[ "${1:-current}" == case ]]; then
    env_for "$out"
    python -m pytest -q -W error tests/test_e016_a0.py::test_pending tests/test_e016_a.py::test_hand tests/test_e016_a.py::test_trace tests/test_e016_b.py::test_upper
    python -m experiments.E016.case
    exit
fi
head=$(git rev-parse HEAD)
git merge-base --is-ancestor "$base" "$compat"
git merge-base --is-ancestor "$compat" "$head"
test "$(git rev-parse "$base^{tree}")" = 73a0ab7416906019cfb4ee47858535a4a7ca878b
git diff --exit-code "$base" "$head" -- requirements.lock pyproject.toml tests ':!tests/test_e016_*.py' results ':!results/E016' specsim/engine.py
git diff --exit-code "$compat" "$head" -- specsim experiments ':!specsim/staged*.py' ':!experiments/E016'
echo "E015 compatibility code unchanged since $compat"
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
PY
    python -m pytest -q -W error -rA >"$dir/tests.log" || { tail -20 "$dir/tests.log"; exit 1; }
    tail -1 "$dir/tests.log"
    grep -q '^2977 passed in ' "$dir/tests.log"
    test "$(grep '^PASSED ' "$dir/tests.log" | grep -vc '^PASSED tests/test_e016_')" = 2687
    for s in a0 a b c d;do
        sed -n "/^PASSED tests\/test_e016_$s.py::/p" "$dir/tests.log" | cmp - "results/E016/$s-after.txt"
    done
    python -m experiments.E016.probe |cmp - results/E016/new.txt
    python -m experiments.E016.cross |cmp - results/E016/cross.txt
    python -m experiments.E016.bounds |cmp - results/E016/witness.txt
    python -m experiments.E016.release "$dir/formal"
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
echo "Verified $head 51503 92761, identical E016"
