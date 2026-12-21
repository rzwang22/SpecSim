#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
out=$(mktemp -d)
echo "E017 directory $out"
base=897877f1bcf41e85145eff08d9d1da2ddc82558d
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
        python -m experiments.E017.micro export "$out/inputs.gz"
        python -m experiments.E017.micro run "$out/measured.gz"
        exit ;;
    case|current) export UV_OFFLINE=1 PIP_NO_INDEX=1 ;;
    *) exit 2 ;;
esac
if [[ "${1:-current}" == case ]]; then
    env_for "$out"
    python -m pytest -q -W error tests/test_e017_{a0,a,cold,b,c,d}.py
    python -m experiments.E017.hand | cmp - results/E017/hand.txt
    python -m experiments.E017.isolation | cmp - results/E017/isolation.txt
    python -m experiments.E017.micro report results/E017/cpu.gz | cmp - results/E017/cpu.txt
    python -m experiments.E017.case
    exit
fi
head=$(git rev-parse HEAD)
git merge-base --is-ancestor "$base" "$head"
test "$(git rev-parse "$base^{tree}")" = e9e638c53356c2e280f5403532919dd145996d30
git diff --exit-code "$base" "$head" -- requirements.lock pyproject.toml tests ':!tests/test_e017_*.py' results ':!results/E017' specsim/engine.py
mkdir "$out/old"
git archive "$base" specsim experiments results | tar -xf - -C "$out/old"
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
    grep -q '^3182 passed in ' "$dir/tests.log"
    test "$(grep '^PASSED ' "$dir/tests.log" | grep -vc '^PASSED tests/test_e017_')" = 2977
    for s in a0 a cold b c d;do
        sed -n "/^PASSED tests\/test_e017_$s.py::/p" "$dir/tests.log" | cmp - "results/E017/$s-after.txt"
    done
    python -m experiments.E017.hand | cmp - results/E017/hand.txt
    python -m experiments.E017.isolation | cmp - results/E017/isolation.txt
    python -m experiments.E017.micro report results/E017/cpu.gz | cmp - results/E017/cpu.txt
    python -m experiments.E016.release "$dir/prior"
    python -m experiments.E017.release "$dir/formal"
    python -m experiments.E017.summary "$dir/formal" > "$dir/summary"
    here=$PWD
    (cd "$out/old"; python - "$dir/formal" < "$here/experiments/E017/compat.py") | cmp - results/E017/baseline.txt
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
cmp "$out/51503/summary" "$out/92761/summary"
echo "Verified $head 51503 92761, identical E017"
