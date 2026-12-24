#!/usr/bin/env bash
# Run from a full Git checkout. Offline for frozen evidence after prepare.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
rev=$(git rev-parse HEAD)
out=$(mktemp -d)
echo "E023 directory $out"
unset PYTHONPATH PYTHONOPTIMIZE VIRTUAL_ENV
export PYTHONUTF8=1 COLUMNS=220 PYTHONNOUSERSITE=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
env_for() {
    uv venv --python 3.12.13 "$1/env"
    source "$1/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip install --no-build-isolation --no-deps -e .
    uv pip check
    python -c 'import platform;assert platform.python_version()=="3.12.13"'
}
mode=${1:-case}
case "$mode" in
 prepare) env_for "$out";exit ;;
 bench)
    test -z "$(git status --porcelain)"
    env_for "$out"
    uv pip install --require-hashes -r experiments/E012/collect.lock
    uv pip check
    python -S -c 'from experiments.E023.audit import verify_objects;verify_objects()'
    export PYTHONHASHSEED=51503
    for s in 1 2 3 4 5 6 7 8;do python -m experiments.E023.collect "$out/cpu" "$s";done
    python -m experiments.E023.release post "$out/cpu" "$out/post"
    exit ;;
 post) env_for "$out";python -m experiments.E023.release post "$2" "$out/post";exit ;;
 case|red|current|history) export UV_OFFLINE=1 PIP_NO_INDEX=1 ;;
 *) exit 2 ;;
esac
if [[ "$mode" != current ]];then
    env_for "$out"
    case "$mode" in
    red) python -m experiments.E023.red ;;
    case)
        python -m pytest -q -W error tests/test_e023_*.py
        python -m experiments.E023.release case
        python -W error -m experiments.E023.check_stream
        if test -f results/E023/delivery.json;then python -S -m experiments.E023.receipt;fi ;;
    history)
        git clone -q --no-checkout --local . "$out/old"
        (cd "$out/old";git switch -q --detach 7df88cf03f880a0f76cb15b05609aa303ee8063c
        python -m experiments.E022.compat
        python -m experiments.E022.release "$out/E022")
        python -m experiments.E023.legacy "$out/E022"
        python -S -m experiments.E023.probe "$out/E022/post"
        python -S -m experiments.E023.probe "$out/E022/post" --strict ;;
    esac
    exit
fi
run_seed() (
    export PYTHONHASHSEED="$1"
    dir="$out/$1"
    mkdir -p "$dir/scratch"
    git clone --local -q --no-checkout "$root" "$dir/source"
    cd "$dir/source"
    git switch -q --detach "$rev"
    test -z "$(git status --porcelain)"
    export TMPDIR="$dir/scratch"
    env_for "$dir"
    python -u -m experiments.E023.release "$dir/data" >"$dir/rebuild.log" 2>&1 & pid=$!
    python -m pytest -q -W error -rA -o tmp_path_retention_policy=failed >"$dir/tests.log" 2>&1 || { tail -22 "$dir/tests.log";wait "$pid";exit 1; }
    tail -1 "$dir/tests.log"
    python -S -m experiments.E023.history "$dir/tests.log"
    wait "$pid" || { tail -18 "$dir/rebuild.log";exit 1; }
    cat "$dir/rebuild.log"
    python -W error -m experiments.E023.check_stream
    if test -f results/E023/delivery.json;then python -S -m experiments.E023.receipt;fi
    test -z "$(git status --porcelain)"
    echo "Complete $1"
)
run_seed 51503
run_seed 92761
diff -qr "$out/51503/data" "$out/92761/data"
echo "Verified $rev 51503 92761 identical"
