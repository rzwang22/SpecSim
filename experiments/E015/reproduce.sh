#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
base=7cd2893cc475d66850965657a113f7ba7d8f9717
head=$(git rev-parse HEAD)
out=$(mktemp -d)
echo "E015 directory $out"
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
    diagnose)
        env_for "$out"
        uv pip install --require-hashes -r experiments/E012/collect.lock
        uv pip check
        python -m experiments.E015.diagnostic "$out"
        exit ;;
    case|current) export UV_OFFLINE=1 PIP_NO_INDEX=1 ;;
    *) exit 2 ;;
esac
if [[ "${1:-current}" == case ]]; then
    env_for "$out"
    python -m pytest -q -W error tests/test_e015_a.py::test_three tests/test_e015_a0.py::test_cut tests/test_e015_b.py::test_anchor tests/test_e015_c.py::test_deploy
    python -m experiments.E015.case "$out"
    exit
fi
git merge-base --is-ancestor "$base" "$head"
test "$(git rev-parse "$base^{tree}")" = c306a8add95c22615707fb5ee2991e78104dccfd
git diff --exit-code "$base" "$head" -- tests ':!tests/test_e015_*.py' results ':!results/E015' requirements.lock pyproject.toml specsim/engine.py experiments/E012 reports/E014.md reports/E014-tables.md
echo "Revision $head"
history() (
    mkdir "$1/old"
    python -m experiments.E014.bounds "$1/old/bounds.gz" |cmp - results/E014/a-run.txt
    cmp "$1/old/bounds.gz" results/E014/bounds.gz
    python -m experiments.E014.matrix "$1/old/run"
    python -m experiments.E014.effects "$1/old/run"
    python -S -m experiments.E014.event_check "$1/old/run"
    python -S -m experiments.E014.reference "$1/old/run"
    diff -qr results/E014/tables "$1/old/run/tables"
    python -S - "$1/old" <<'PY'
import sys,json
from pathlib import Path
from experiments.E014.release import outputs,same
same(outputs(Path(sys.argv[1])),json.loads(Path("results/E014/index.json").read_bytes())["reproduction"]["51503"]["outputs"],"historical digests")
PY
)
baseline() (
    git clone -q --local --no-checkout "$root" "$out/base"
    cd "$out/base"
    git switch -q --detach "$base"
    env_for "$out"
    python -S - <<'PY'
import json,hashlib
from pathlib import Path
idx=json.loads(Path("results/E014/index.json").read_bytes())
assert len(idx["files"])==94
for p,v in idx["files"].items():
    data=Path(p).read_bytes()
    assert v==dict(bytes=len(data),sha256=hashlib.sha256(data).hexdigest()),p
PY
    git show e00936e1f164a80d7e0bb9a58c02320dc8172ec4:experiments/E015/gaps.py | python - | cmp - "$root/results/E015/a0-old.txt"
    history "$out"
    test -z "$(git status --porcelain)"
    echo "Original E014 verified"
)
one() (
    export PYTHONHASHSEED=$1
    dir="$out/$1"
    mkdir "$dir" "$dir/formal"
    git clone -q --local --no-checkout "$root" "$dir/source"
    cd "$dir/source"
    git switch -q --detach "$head"
    test -z "$(git status --porcelain)"
    env_for "$dir"
    uv pip install --no-build-isolation --no-deps -e .
    python -m pytest -q -W error -rA >"$dir/tests.log" || { tail -24 "$dir/tests.log"; exit 1; }
    tail -1 "$dir/tests.log"
    test "$(grep -c '^PASSED ' "$dir/tests.log")" = 2687
    grep -q '^2687 passed in ' "$dir/tests.log"
    for s in a0 a b c d; do
        sed -n "/^PASSED tests\/test_e015_$s.py::/p" "$dir/tests.log" | cmp - "results/E015/$s-after.txt"
    done
    python -m experiments.E015.gaps |cmp - results/E015/a0-new.txt
    history "$dir"
    dest="$dir/formal"
    python -S -m experiments.E015.authorities "$dest"
    python -m experiments.E015.bounds "$dest" | cmp - results/E015/b-run.txt
    python -m experiments.E015.training "$dest"
    cmp "$dest/masks.json" results/E015/masks.json
    python -m experiments.E015.matrix "$dest" "$dir/old/run" | cmp - results/E015/c-run.txt
    { python -S -m experiments.E015.audit "$dest"; python -S -m experiments.E015.event_check "$dest"; } | tee "$dir/verify.txt"
    cmp "$dir/verify.txt" results/E015/d-run.txt
    for f in bounds.gz authorities.gz masks.json training.gz isolation.json online.gz extra.gz conflicts.json groups.gz projection.json;do
        cmp "$dest/$f" "results/E015/$f"
    done
    if [[ -f results/E015/index.json ]]; then python -S -m experiments.E015.release "$dest"; fi
    test -z "$(git status --porcelain)"
    echo "Complete $1"
)
pids=()
(time baseline) > "$out/base.log" 2>&1 & pids+=("$!")
for seed in 51503 92761; do (time one "$seed") >"$out/$seed.log" 2>&1 & pids+=("$!"); done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
for seed in base 51503 92761; do tail -12 "$out/$seed.log"; done
test "$rc" = 0
for seed in 51503 92761;do
    grep -q "^Complete $seed$" "$out/$seed.log"
    diff -qr "$out/old" "$out/$seed/old"
done
diff -qr "$out/51503/formal" "$out/92761/formal"
echo "Verified $head 51503 92761, identical E014 and E015"
