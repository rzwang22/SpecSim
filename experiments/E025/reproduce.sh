#!/usr/bin/env bash
# Immutable outer entry. Exit codes survive failed rebuilds and comparison failures.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$(pwd -P)
cd "$root"
rev=$(git rev-parse HEAD)
out=$(mktemp -d)
out=$(cd "$out" && pwd -P)
echo "directory $out"
unset PYTHONPATH PYTHONOPTIMIZE VIRTUAL_ENV
export PYTHONUTF8=1 COLUMNS=220 PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
base=7a18fef7e6269128d651f4f094733f217de07449
entry=experiments/E025/reproduce.sh
identity=$(shasum -a 256 "$entry"|cut -d' ' -f1)
env_for() {
    uv venv --python 3.12.13 "$1/env"
    source "$1/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip install --no-build-isolation --no-deps -e .
    uv pip check
    python -c 'import platform;assert platform.python_version()=="3.12.13"'
}
mode=${1:-case}
if [[ "$mode" != current ]];then
    env_for "$out"
    mkdir "$out/scratch"
    export TMPDIR="$out/scratch"
    case "$mode" in
        prepare) echo "locked $out/env" ;;
        case)
            python -m pytest -q -W error tests/test_e025_a.py tests/test_e025_c.py
            python -m experiments.E025.release case ;;
        red)
            python -m experiments.E025.red
            git clone -q --local --no-hardlinks --no-checkout . "$out/past"
            cd "$out/past"
            git switch -q --detach "$base"
            python -m experiments.E024.red ;;
        history)
            git clone -q --local --no-hardlinks --no-checkout . "$out/past"
            (cd "$out/past"
            git switch -q --detach "$base"
            python -m experiments.E024.release "$out/old")
            python - "$out/strict" <<'PYTH'
from pathlib import Path
import sys
from experiments.E025.legacy import post
result=post(Path("results/E024/cpu"),Path(sys.argv[1]),True)
print("strict E024",result["status"],result["primary"])
if result["status"]!="complete":raise SystemExit(1)
PYTH
            cmp "$out/strict/summary.json" "$out/old/measured/summary.json" ;;
        post)
            test "$#" -eq 2
            python -m experiments.E025.post "$2" "$out/post" ;;
        bench)
            test "$#" -eq 2
            test ! -e "$2"
            uv pip install --require-hashes -r experiments/E012/collect.lock
            uv pip check
            bash experiments/E025/bench.sh "$2" "$out/env/bin/python" "$rev"
            python -m experiments.E025.post "$2" "$out/post" ;;
        *) echo 'prepare|case|current|history|red|post DIR|bench NEW_DIR' >&2;exit 2 ;;
    esac
    exit 0
fi
test -z "$(git status --porcelain)"
echo "start $rev"
echo "entry $identity"
run_seed() (
    set -eu
    export PYTHONHASHSEED=$1
    dir="$out/$1"
    mkdir -p "$dir/scratch"
    git clone -q --local --no-hardlinks --no-checkout "$root" "$dir/source"
    cd "$dir/source"
    git switch -q --detach "$rev"
    test -z "$(git status --porcelain)"
    export TMPDIR="$dir/scratch"
    env_for "$dir"
    python -u -m experiments.E025.release "$dir/data" >"$dir/rebuild.log" 2>&1 & pid=$!
    test_rc=0
    python -m pytest -q -W error -rA -o tmp_path_retention_policy=failed >"$dir/tests.log" 2>&1 || test_rc=$?
    echo "tests $1 $test_rc"
    tail -1 "$dir/tests.log"
    build_rc=0
    wait "$pid" || build_rc=$?
    echo "rebuild $1 $build_rc"
    tail -15 "$dir/rebuild.log"
    test "$test_rc" -eq 0
    test "$build_rc" -eq 0
    python -S -m experiments.E025.release ids "$dir/tests.log"
    test "$(git rev-parse HEAD)" = "$rev"
    test -z "$(git status --porcelain)"
)
# Separate clean checkouts and locked installations. No inference.
run_seed 51503 >"$out/51503.log" 2>&1 & p1=$!
run_seed 92761 >"$out/92761.log" 2>&1 & p2=$!
a=0;b=0
wait "$p1" || a=$?
wait "$p2" || b=$?
for n in 51503 92761;do
  grep -E '^(tests |rebuild |regenerated |old |[0-9]+ passed|post |standard library |Engine.run |independent |business |delivery |E025 |integer reference |paired CPU |historical )' "$out/$n.log" || :
done
echo "exit 51503 $a"
echo "exit 92761 $b"
d=0
diff -qr "$out/51503/data" "$out/92761/data" >"$out/diff.txt" || d=$?
echo "diff $d $(wc -l < "$out/diff.txt"|tr -d ' ')"
echo "end $(git rev-parse HEAD)"
echo "entry_end $(shasum -a 256 "$entry"|cut -d' ' -f1)"
test "$a$b$d" = 000
test "$identity" = "$(shasum -a 256 "$entry"|cut -d' ' -f1)"
test "$(git rev-parse HEAD)" = "$rev"
echo identical
