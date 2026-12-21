#!/usr/bin/env bash
# Model access is opt-in. Offline paths use previously cached, hash-locked wheels.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
unset PYTHONPATH
export PYTHONNOUSERSITE=1 COLUMNS=220 PYTHONUTF8=1
mode=${1:-current}
if [[ "$mode" == pack-lite ]]; then exec python3 -S -m experiments.E012.lite "$2"; fi
out=$(mktemp -d)
echo "E012 directory $out"
if [[ "$mode" == collect ]]; then
    cache=${SPECSIM_MODEL_CACHE:-"$HOME/.cache/specsim-e012"}
    uv venv --python 3.12.13 "$out/env"
    source "$out/env/bin/activate"
    uv pip install --require-hashes -r experiments/E012/collect.lock
    uv pip check
    export HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
    python -m experiments.E012.collect "$out/trace" --cache "$cache" --download
    python -m experiments.E012.model_check "$out/trace" "$cache" results/E012/trace "$out/audit"
    exit
fi
case "$mode" in
    prepare) ;;
    case|current) export UV_OFFLINE=1 PIP_NO_INDEX=1 HF_HUB_OFFLINE=1 ;;
    *) exit 2 ;;
esac

env_for() {
    uv venv --python 3.12.13 "$1/env"
    source "$1/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip check
    python -c 'import sys,simpy;assert sys.version_info[:3]==(3,12,13) and simpy.__version__=="4.1.2"'
}
if [[ "$mode" == prepare ]]; then env_for "$out"; exit; fi
if [[ "$mode" == case ]]; then
    shift
    env_for "$out"
    python -m experiments.E012.single "$out" "$@"
    exit
fi
base=b2ad89c99631b6d3f7011756747565019f367eb3
frozen=$(git rev-parse HEAD)
echo "Revision $frozen"
git merge-base --is-ancestor "$base" "$frozen"
test "$(git rev-parse "$base^{tree}")" = d049ec166197eaffb68379283ab22a1936362f26
git diff --exit-code "$base" "$frozen" -- results ':!results/E012' tests ':!tests/test_e012_*.py' \
    experiments ':!experiments/E012' specsim ':!specsim/forest_analysis.py' requirements.lock pyproject.toml

red() (
    tag=$1
    rev=$2
    git merge-base --is-ancestor "$rev" "$frozen"
    mkdir "$dir/red-$tag"
    git archive "$rev" specsim tests experiments results/E012 docs/tasks/SpecSim-E012.md | tar -xf - -C "$dir/red-$tag"
    cd "$dir/red-$tag"
    rc=0
    PYTHONPATH="$lib" python -S -m pytest -q -W error -rA --tb=no "tests/test_e012_$tag.py" > "$dir/$tag.log" || rc=$?
    echo "Before $tag $rev"
    tail -1 "$dir/$tag.log"
    test "$rc" = 1
    sed -En '/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}' "$dir/$tag.log" > "$dir/$tag-before.txt"
    cmp "$dir/$tag-before.txt" "$dir/source/results/E012/$tag-before.txt"
)

one() (
    export PYTHONHASHSEED=$1
    dir=$out/$1
    mkdir "$dir"
    git clone -q --local --no-checkout "$root" "$dir/source"
    cd "$dir/source"
    git switch -q --detach "$frozen"
    test -z "$(git status --porcelain)"
    env_for "$dir"
    uv pip install --no-build-isolation --no-deps -e .
    lib=$(python -c 'import sysconfig;print(sysconfig.get_path("purelib"))')
    shasum -a 256 -c results/E012/{plan,codes,trace}.sha256
    python -S experiments/E010/history.py results
    test "$(wc -l <results/E010/stable.sha256)" -eq 45
    (cd results/E010 && shasum -a 256 -c stable.sha256) > "$dir/history.log"
    while read -r tag rev; do red "$tag" "$rev"; done <experiments/E012/stages.txt
    (cd "$dir/red-a0" && PYTHONPATH="$lib" python -S -m experiments.E012.boundary "$dir/old") | cmp - results/E012/a0-original.txt
    python -m experiments.E012.boundary "$dir/fixed" | cmp - results/E012/a0-fixed.txt
    python -m pytest -q -W error -rA > "$dir/tests.log" || { tail -30 "$dir/tests.log"; exit 1; }
    tail -1 "$dir/tests.log"
    while read -r tag rev; do
        grep "^PASSED tests/test_e012_$tag.py::" "$dir/tests.log" | cmp - "results/E012/$tag-after.txt"
    done <experiments/E012/stages.txt
    python -m specsim.e011 --config experiments/E011/cases.json --output-dir "$dir/raw11"
    python -S experiments/E011/publish.py "$dir/raw11" "$dir/small11"
    diff -qr "$dir/small11" results/E011/published
    python -S experiments/E012/history.py "$dir/raw11"
    python -u -m experiments.E012.matrix "$dir/matrix"
    python -S -m experiments.E012.integer "$dir/matrix" > "$dir/integer.json"
    mkdir "$dir/replay"
    for folder in "$dir"/matrix/*/*; do
        raw="$folder/raw"
        name=$(basename "$(dirname "$folder")")-$(basename "$folder")
        python -S experiments/E011/check.py "$raw" --config "$folder/input.json"
        python -S -m specsim.e011 --events "$raw/events.jsonl" --output-dir "$dir/replay/$name"
        test "$(find "$dir/replay/$name" -name '*.csv' | wc -l)" -eq 19
        for f in "$dir/replay/$name/"*.csv; do cmp "$f" "$raw/$(basename "$f")"; done
    done
    python -S -m experiments.E012.measure "$dir/matrix" "$dir/published"
    python -S -m experiments.E012.snippets "$dir/matrix" "$dir/published"
    cp "$dir/integer.json" "$dir/published/integer.json"
    if [[ -f results/E012/index.json ]]; then
        python -S -m experiments.E012.verify "$dir"
    fi
    test -z "$(git status --porcelain)"
    echo "Complete $1"
)

pids=()
for seed in 51503 92761; do one "$seed" >"$out/$seed.log" 2>&1 & pids+=("$!"); done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
for log in "$out"/*.log; do tail -6 "$log"; done
test "$rc" = 0
diff -qr "$out/51503/published" "$out/92761/published"
diff -qr -x manifest.json "$out/51503/matrix" "$out/92761/matrix"
echo "E012 both offline seeds identical. All 19 replay and 24 input tables per shard verified."
