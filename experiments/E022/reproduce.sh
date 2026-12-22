#!/usr/bin/env bash
# Run from an unshallow checkout. Only bench loads model weights.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
head=$(git rev-parse HEAD)
out=$(mktemp -d)
echo "E022 directory $out"
unset PYTHONPATH PYTHONOPTIMIZE VIRTUAL_ENV
export PYTHONNOUSERSITE=1 COLUMNS=220 PYTHONUTF8=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
env_for() {
    uv venv --python 3.12.13 "$1/env"
    source "$1/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip install --no-build-isolation --no-deps -e .
    uv pip check
    python -c 'import platform;assert platform.python_version()=="3.12.13"'
}
new_check() {
    python -m experiments.E022.post "$1" "$out/post"
    python -S -m experiments.E022.audit "$1" "$out/post" --new
}
mode=${1:-current}
case "$mode" in
 prepare) env_for "$out";exit ;;
 bench)
    test -z "$(git status --porcelain)"
    env_for "$out"
    python -c 'from experiments.E022.release import identity;identity()'
    uv pip install --require-hashes -r experiments/E012/collect.lock
    uv pip check
    export PYTHONHASHSEED=51503
    for s in 1 2 3 4 5 6 7;do python -m experiments.E022.collect "$out/cpu" "$s";done
    new_check "$out/cpu"
    exit ;;
 post) env_for "$out";new_check "$2";exit ;;
 case|current|red) export UV_OFFLINE=1 PIP_NO_INDEX=1 ;;
 *) exit 2 ;;
esac
if [[ "$mode" != current ]];then
    env_for "$out"
    if [[ "$mode" = red ]];then
        python -m experiments.E022.red
        python -m experiments.E022.probe >"$out/old.txt"
        diff results/E022/old.txt "$out/old.txt"
        exit
    fi
    python -m pytest -q -W error tests/test_e022_*.py
    python -m experiments.E022.compat
    python -m experiments.E022.release "$out/data"
    exit
fi
one() (
    export PYTHONHASHSEED=$1
    dir="$out/$1"
    mkdir -p "$dir/scratch"
    git clone --local -q --no-checkout "$root" "$dir/source"
    cd "$dir/source"
    git switch -q --detach "$head"
    test -z "$(git status --porcelain)"
    export TMPDIR="$dir/scratch"
    env_for "$dir"
    (python -m experiments.E022.compat && python -m experiments.E022.release "$dir/data" && python -m experiments.E021.release "$dir/E021") >"$dir/rebuild.log" 2>&1 & pid=$!
    python -m pytest -q -W error -rA -o tmp_path_retention_policy=failed >"$dir/tests.log" || { tail -30 "$dir/tests.log";wait "$pid";exit 1; }
    tail -1 "$dir/tests.log"
    python -S -m experiments.E022.history "$dir/tests.log"
    wait "$pid" || { tail -25 "$dir/rebuild.log";exit 1; }
    cat "$dir/rebuild.log"
    test -z "$(git status --porcelain)"
    echo "Complete $1"
)
for seed in 51503 92761;do
    echo "Start $seed"
    one "$seed"
done
for folder in data E021;do diff -qr "$out/51503/$folder" "$out/92761/$folder";done
echo "Verified $head 51503 92761 identical E021 E022"
