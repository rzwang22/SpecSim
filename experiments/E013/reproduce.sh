#!/usr/bin/env bash
# Every run writes to a new directory. Only explicit model modes can fetch weights.
set -euo pipefail
cd "$(dirname "$0")/../.."
root="$PWD"
out=$(mktemp -d)
echo "E013 directory $out"
mode=${1:-current}
unset PYTHONPATH PYTHONOPTIMIZE
export PYTHONNOUSERSITE=1 COLUMNS=220 PYTHONUTF8=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
env_for() {
    uv venv --python 3.12.13 "$1/env"
    source "$1/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip check
}
case "$mode" in
    prepare) env_for "$out"; exit ;;
    model-check|bench)
        env_for "$out"
        uv pip install --require-hashes -r experiments/E012/collect.lock
        uv pip check
        export SPECSIM_FETCH=1
        if [[ "$mode" == bench ]]; then
            python -m experiments.E013.bench "$out/timing"
        else
            python -m experiments.E013.model "$out/model"
            python -m experiments.E013.precision "$out/model"
            python -m experiments.E013.row_check "$out/model" "$out/independent.json"
        fi
        exit ;;
    current|case) export UV_OFFLINE=1 PIP_NO_INDEX=1 ;;
    *) exit 2 ;;
esac
if [[ "$mode" == case ]]; then
    shift
    env_for "$out"
    python -m experiments.E013.case "$out/case" "$@"
    exit
fi
base=0687daee814ada199672927965d6434a7d6d0a3d
head=$(git rev-parse HEAD)
echo "Revision $head"
git merge-base --is-ancestor "$base" "$head"
test "$(git rev-parse "$base^{tree}")" = 6e9a7cdc4e1d5e1b464ec235ce681ba40d6c3539
git diff --exit-code "$base" "$head" -- specsim tests ':!tests/test_e013_*.py' results ':!results/E013' requirements.lock pyproject.toml experiments/E012/collect.lock

red() (
    rev=$2
    git merge-base --is-ancestor "$rev" "$head"
    dest="$dir/red-$1"
    mkdir "$dest"
    git archive "$rev" specsim experiments tests results/E012 results/E013 | tar -xf - -C "$dest"
    cd "$dest"
    code=0
    PYTHONPATH="$lib" python -S -m pytest -q -W error -rA --tb=no "tests/test_e013_$1.py" >"$dir/red-$1.log" || code=$?
    test "$code" = 1
    tail -1 "$dir/red-$1.log"
    sed -En '/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}' "$dir/red-$1.log" | cmp - "$dir/source/results/E013/$1-before.txt"
)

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
    lib=$(python -c 'import sysconfig;print(sysconfig.get_path("purelib"))')
    shasum -a 256 -c results/E013/b-freeze.sha256
    python -S experiments/E010/history.py results
    (cd results/E010 && shasum -a 256 -c stable.sha256) > "$dir/history.log"
    while read -r stage rev; do red "$stage" "$rev"; done <experiments/E013/stages.txt
    python -m pytest -q -W error -rA >"$dir/tests.log" || { tail -32 "$dir/tests.log"; exit 1; }
    tail -1 "$dir/tests.log"
    python -m experiments.E013.boundary |cmp - results/E013/a0-new.txt
    python -u -m experiments.E012.matrix "$dir/matrix"
    python -S -m experiments.E013.history "$dir/matrix"
    python -S -m experiments.E012.integer "$dir/matrix" |cmp - results/E012/published/integer.json
    python -S -m experiments.E012.measure "$dir/matrix" "$dir/pub12"
    python -S -m experiments.E012.snippets "$dir/matrix" "$dir/pub12"
    diff -qr -x integer.json "$dir/pub12" results/E012/published
    python -c 'from experiments.E013.work import extract,read,DATA;assert list(extract())==read(DATA/"work.jsonl.gz")'
    python -u -m experiments.E013.online "$dir/pre"
    python -u -m experiments.E013.fit "$dir/offline" "$dir/priced"
    python -S -m experiments.E013.audit "$dir"
    mkdir "$dir/replay"
    for raw in "$dir"/{pre,priced}/*/raw; do
        parent=$(dirname "$raw")
        run="$dir/replay/$(basename "$(dirname "$parent")")-$(basename "$parent")"
        python -S experiments/E011/check.py "$raw" --config "$parent/input.json"
        python -S -m specsim.e011 --events "$raw/events.jsonl" --output-dir "$run"
        test "$(find "$run" -name '*.csv' | wc -l)" -eq 19
        for f in "$run/"*.csv; do cmp "$f" "$raw/$(basename "$f")"; done
    done
    if [[ -f results/E013/index.json ]]; then python -S -m experiments.E013.release "$dir"; fi
    test -z "$(git status --porcelain)"
    echo "Complete $1"
)
pids=()
for s in 51503 92761; do one "$s" >"$out/$s.log" 2>&1 & pids+=("$!"); done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
for log in "$out"/*.log; do tail -5 "$log";done
test "$rc" = 0
for name in matrix pub12 offline pre priced replay; do diff -qr -x manifest.json "$out/51503/$name" "$out/92761/$name"; done
echo "E013 identical stable outputs, both seeds. See results/E013/model/suspended.json for model alerts."
