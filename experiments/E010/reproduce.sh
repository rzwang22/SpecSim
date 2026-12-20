#!/usr/bin/env bash
# Single entry point for Git and the exported tree. No generated file is written to the source.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
base=2dfe9162d0963d90fae38f272d81b6a9b9e83ac5
out=$(mktemp -d)
echo "E010 directory $out"
unset PYTHONPATH
export PYTHONNOUSERSITE=1 COLUMNS=220
mode=${1:-full}
case "$mode" in full|current|history) ;; *) exit 2 ;; esac
if [[ -e .git ]]; then
    frozen=$(git rev-parse HEAD)
    git merge-base --is-ancestor "$base" HEAD
    test "$(git rev-parse "$base^{tree}")" = 7e0828f9b6cff5ca025da56bfc8e96fdabab8757
    git diff --exit-code "$base" HEAD -- results ':!results/E010' tests ':!tests/test_e010_*.py' \
        requirements.lock pyproject.toml specsim/engine.py specsim/batches.py specsim/pricing.py \
        specsim/shape.py specsim/prefix.py 'experiments/*/*.json' ':!experiments/E010/*.json' \
        'experiments/*/reproduce.sh' ':!experiments/E010/reproduce.sh'
    git clone -q --local --no-checkout . "$out/previous"
    git -C "$out/previous" switch -q --detach "$base"
else
    mkdir "$out/previous"
    cp -R "$root/history-e010/$base/." "$out/previous/"
    for path in "$root"/baseline* "$root"/history-e00*; do ln -s "$path" "$out/previous/"; done
fi
diff -qr -x E010 "$out/previous/results" "$root/results"
python3 -S experiments/E010/history.py results
python3 -S experiments/E010/history.py --stages > "$out/stages"

legacy() (
    cd "$out/previous"
    # Run the old Git guard at its own immutable commit. No recursive call on E010.
    bash experiments/E009/reproduce.sh
)

red() (
    tag=$1
    rev=$2
    mkdir "$dir/$tag"
    if [[ -e "$root/.git" ]]; then
        git -C "$root" archive "$rev" specsim tests experiments | tar -xf - -C "$dir/$tag"
    else
        cp -R "$root/history-e010/$rev/." "$dir/$tag/"
    fi
    cd "$dir/$tag"
    ln -s "$out/previous/results" results
    rc=0
    PYTHONPATH="$lib" python -S -m pytest -q -W error -rA --tb=no "tests/test_e010_$tag.py" > "$dir/$tag.log" || rc=$?
    echo "Historical $tag only $rev"
    tail -1 "$dir/$tag.log"
    test "$rc" = 1
    sed -En '/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}' "$dir/$tag.log" > "$dir/$tag-before.txt"
    cmp "$dir/$tag-before.txt" "$root/results/E010/$tag-before.txt"
)

one() (
    export PYTHONHASHSEED=$1
    dir=$out/$1
    mkdir "$dir" "$dir/proof" "$dir/raw9" "$dir/old-probe"
    if [[ -e "$root/.git" ]]; then
        git clone -q --local --no-checkout "$root" "$dir/source"
        git -C "$dir/source" switch -q --detach "$frozen"
        test -z "$(git -C "$dir/source" status --porcelain)"
    else
        mkdir "$dir/source"
        cp -R "$root"/{specsim,tests,experiments,requirements.lock,pyproject.toml,results} "$dir/source/"
    fi
    cd "$dir/source"
    uv venv --python 3.12.13 "$dir/env"
    source "$dir/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip install --no-build-isolation --no-deps -e .
    uv pip check
    python -c 'import sys,simpy; assert sys.version_info[:3]==(3,12,13) and simpy.__version__=="4.1.2"'
    lib=$(python -c 'import sysconfig;print(sysconfig.get_path("purelib"))')
    while read -r tag rev; do red "$tag" "$rev"; done < "$out/stages"
    (cd "$out/previous"; PYTHONPATH=. python -S "$root/experiments/E010/a0.py" "$dir/old-probe") > "$dir/old.txt"
    cmp "$dir/old.txt" results/E010/a0-original.txt
    python -m pytest -q -W error -rA > "$dir/tests.log" || { tail -35 "$dir/tests.log"; exit 1; }
    tail -1 "$dir/tests.log"
    while read -r tag rev; do
        grep "^PASSED tests/test_e010_$tag.py::" "$dir/tests.log" > "$dir/$tag-after.txt"
        cmp "$dir/$tag-after.txt" "results/E010/$tag-after.txt"
    done < "$out/stages"

    # Also run the former entry points with the new code, including reverse registrations,
    # real forced paths and the 598 old flow projections.
    python -m experiments.E009.matrix "$dir/raw9/proof"
    for group in c1 c2 c3 c4 c5; do
        python -m specsim.e009 --config "experiments/E009/$group.json" --output-dir "$dir/raw9/$group"
    done
    python -S experiments/E009/bounds.py "$dir/raw9" "$dir/raw9/proof" > "$dir/links.txt"
    cmp "$dir/links.txt" results/E010/a0-links.txt
    python -S experiments/E009/archive.py "$dir/raw9" "$dir/packed9"
    for file in "$dir/packed9/"*; do diff -qr "$file" "$out/previous/results/E009/$(basename "$file")"; done
    echo "E009 new code matched all 116 compact outputs, original 129 digests preserved"
    python -m experiments.E010.passive "$dir/passive.jsonl.gz" > "$dir/passive.txt"
    for f in passive.txt passive.jsonl.gz; do cmp "results/E010/$f" "$dir/$f"; done
    cfg=experiments/E010/cases.json
    python -S experiments/E010/generate.py "$dir/cases.json"
    cmp "$cfg" "$dir/cases.json"
    python -m experiments.E010.study "$dir/proof"
    for f in anchors probes; do cmp "results/E010/$f.jsonl" "$dir/proof/$f.jsonl"; done
    python -m specsim.e010 --config "$cfg" --output-dir "$dir/raw"
    python -S experiments/E010/evidence.py "$cfg" "$dir/raw" "$dir/proof/anchors.jsonl"
    python -S -m specsim.e010 --events "$dir/raw/events.jsonl" --output-dir "$dir/replay"
    test "$(find "$dir/replay" -name '*.csv' | wc -l)" -eq 16
    for f in "$dir/replay/"*.csv; do cmp "$f" "$dir/raw/$(basename "$f")"; done
    python -S experiments/E010/archive.py "$dir/raw" "$dir/data"
    if [[ -e results/E010/stable.sha256 ]]; then
        (cd results/E010 && shasum -a 256 -c stable.sha256) > "$dir/stored"
        diff -qr "$dir/data" results/E010/data
        python -S experiments/E010/report.py "$dir/data" | cmp - "$root/reports/E010-tables.md"
    fi
    echo "$1 complete"
)

pids=()
if [[ "$mode" != current ]]; then
    legacy > "$out/history.log" 2>&1 & pids+=("$!")
fi
if [[ "$mode" != history ]]; then
    for seed in 51503 92761; do one "$seed" > "$out/$seed.log" 2>&1 & pids+=("$!"); done
fi
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
for file in "$out/"*.log; do tail -19 "$file"; done
test "$rc" = 0
if [[ "$mode" != history ]]; then
    diff -qr "$out/51503/data" "$out/92761/data"
    for file in "$out/51503/raw/"*; do
        if [[ "$file" != */manifest.json ]]; then cmp "$file" "$out/92761/raw/$(basename "$file")"; fi
    done
    echo "E010 both seeds identical. 16 event-only tables and 20 input-verified tables."
fi
