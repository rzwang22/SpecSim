#!/usr/bin/env bash
# All generated files stay outside the checkout. No Lite bundle required.
set -euo pipefail
mode=${1:-current}
if [[ "$mode" == pack-lite ]]; then
    test "$#" = 2
    exec python3 -S "$(dirname "$0")/pack_lite.py" "$2"
fi
case "$mode" in current|full) ;; *) exit 2 ;; esac
cd "$(dirname "$0")/../.."
root=$PWD
base=c46496e76a6f8c7486b2d525b73edd7b07570b44
frozen=$(git rev-parse HEAD)
git merge-base --is-ancestor "$base" "$frozen"
test "$(git rev-parse "$base^{tree}")" = 18d3be2ea565d864464811eb1b60c2ed0d677f50
git diff --exit-code "$base" "$frozen" -- results ':!results/E011' tests ':!tests/test_e011_*.py' \
    requirements.lock pyproject.toml specsim/engine.py specsim/pricing.py specsim/shape.py \
    specsim/prefix.py specsim/admission.py specsim/budget.py 'experiments/*/*.json' ':!experiments/E011/*.json'
unset PYTHONPATH
export PYTHONNOUSERSITE=1 COLUMNS=220
out=$(mktemp -d)
echo "E011 directory $out"
echo "Revision $frozen"
python3 -S experiments/E010/history.py results
test "$(wc -l <results/E010/stable.sha256)" -eq 45
(cd results/E010 && shasum -a 256 -c stable.sha256) > "$out/historical"
echo "E010 45 frozen objects verified"

red() (
    tag=$1
    rev=$2
    git merge-base --is-ancestor "$rev" "$frozen"
    mkdir "$dir/red-$tag"
    git archive "$rev" specsim tests experiments | tar -xf - -C "$dir/red-$tag"
    cd "$dir/red-$tag"
    ln -s "$dir/source/results" results
    rc=0
    PYTHONPATH="$lib" python -S -m pytest -q -W error -rA --tb=no "tests/test_e011_$tag.py" > "$dir/$tag.log" || rc=$?
    echo "Before $tag $rev"
    tail -1 "$dir/$tag.log"
    test "$rc" = 1
    sed -En '/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}' "$dir/$tag.log" > "$dir/$tag-before.txt"
    cmp "$dir/$tag-before.txt" "$dir/source/results/E011/$tag-before.txt"
)

one() (
    export PYTHONHASHSEED=$1
    dir=$out/$1
    mkdir "$dir" "$dir/old-probe"
    git clone -q --local --no-checkout "$root" "$dir/source"
    cd "$dir/source"
    git switch -q --detach "$frozen"
    test -z "$(git status --porcelain)"
    uv venv --python 3.12.13 "$dir/env"
    source "$dir/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip install --no-build-isolation --no-deps -e .
    uv pip check
    python -c 'import sys,simpy; assert sys.version_info[:3]==(3,12,13) and simpy.__version__=="4.1.2"'
    lib=$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    while read -r tag rev; do red "$tag" "$rev"; done < experiments/E011/stages.txt
    python -m experiments.E011.probe "$dir/old-probe" | grep -v 'simulation wall' > "$dir/a0-original.txt"
    cmp "$dir/a0-original.txt" results/E011/a0-original.txt
    python -m pytest -q -W error -rA > "$dir/tests.log" || { tail -30 "$dir/tests.log"; exit 1; }
    tail -1 "$dir/tests.log"
    while read -r tag rev; do
        grep "^PASSED tests/test_e011_$tag.py::" "$dir/tests.log" > "$dir/$tag-after.txt"
        cmp "$dir/$tag-after.txt" "results/E011/$tag-after.txt"
    done < experiments/E011/stages.txt
    cfg=experiments/E011/cases.json
    python -S experiments/E011/generate.py "$dir/cases.json"
    cmp "$dir/cases.json" "$cfg"
    python -m experiments.E011.width > "$dir/width.json"
    python -m experiments.E011.single > "$dir/single.json"
    python -m experiments.E011.study "$dir/anchors.jsonl"
    (cd "$dir" && shasum -a 256 -c source/results/E011/anchors.sha256)
    python -m specsim.e011 --config "$cfg" --output-dir "$dir/raw"
    python -S experiments/E011/check.py "$dir/raw" --config "$cfg" --anchors "$dir/anchors.jsonl"
    python -S -m specsim.e011 --events "$dir/raw/events.jsonl" --output-dir "$dir/replay"
    test "$(find "$dir/replay" -name '*.csv' | wc -l)" -eq 19
    for f in "$dir/replay/"*.csv; do cmp "$f" "$dir/raw/$(basename "$f")"; done
    python -S experiments/E011/publish.py "$dir/raw" "$dir/published"
    python -S -c 'import json,sys; m=json.load(open(sys.argv[1])); assert (m["code_sha"],m["dirty"],m["pythonhashseed"])==(sys.argv[2],False,sys.argv[3])' "$dir/raw/manifest.json" "$frozen" "$1"
    if [[ -f results/E011/index.json ]]; then
        python -S experiments/E011/verify.py "$dir"
    fi
    test -z "$(git status --porcelain)"
    echo "$1 complete"
)

pids=()
for seed in 51503 92761; do one "$seed" > "$out/$seed.log" 2>&1 & pids+=("$!"); done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
for file in "$out/"*.log; do tail -21 "$file"; done
test "$rc" = 0
for file in "$out/51503/raw/"*; do
    if [[ "$file" != */manifest.json ]]; then cmp "$file" "$out/92761/raw/$(basename "$file")"; fi
done
diff -qr "$out/51503/published" "$out/92761/published"
cmp "$out/51503/anchors.jsonl" "$out/92761/anchors.jsonl"
cmp "$out/51503/single.json" "$out/92761/single.json"
echo "Both seeds identical, 19 event-only and 24 input-verified tables."
if [[ "$mode" == full ]]; then
    git clone -q --local --no-checkout "$root" "$out/previous"
    git -C "$out/previous" switch -q --detach "$base"
    (cd "$out/previous" && bash experiments/E010/reproduce.sh full)
fi
