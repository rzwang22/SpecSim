#!/usr/bin/env bash
# Run from a full Git checkout or the extracted E009-A0 archive.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
base=c22f2046b8fa4763435da8fc63ea9234723090dc
red=a0a8373278418656a0716a394bba2620a83cf87e
export PYTHONNOUSERSITE=1
unset PYTHONPATH
tmp=$(mktemp -d)
baseline="$root/history-e009-a0/$base/results"
if [[ -e .git ]]; then
    git merge-base --is-ancestor "$base" "$red"
    git merge-base --is-ancestor "$red" HEAD
    git diff --exit-code "$base" "$red" -- specsim tests ':!tests/test_e009_a0.py' \
        experiments ':!experiments/E009-A0'
    git diff --exit-code "$red" HEAD -- tests/test_e009_a0.py experiments/E009-A0/{siblings.py,normal.json,gap.json}
    git diff --exit-code "$base" HEAD -- tests ':!tests/test_e009_a0.py' specsim ':!specsim/batch_stats.py' \
        results ':!results/E009-A0' requirements.lock pyproject.toml 'experiments/*/*.json' ':!experiments/E009-A0/*.json'
    git archive "$base" results | tar -xf - -C "$tmp"
    baseline="$tmp/results"
fi
bash experiments/E008-R1/reproduce.sh | tee "$tmp/history.log"
out=$(sed -n 's/^Reproduction directory //p' "$tmp/history.log")
test -d "$out/51503/source" && test -d "$out/92761/source"

collect() (
    local phase="$1" expected="$2" rc=0
    python experiments/E009-A0/siblings.py --output-dir "$dir/$phase" > "$dir/$phase.cli"
    cp "$dir/$phase/decisions.jsonl" "$data/$phase.jsonl"
    python -m pytest -q -W error -rA --tb=no tests/test_e009_a0.py > "$dir/$phase.tests" || rc=$?
    tail -1 "$dir/$phase.tests"
    test "$rc" = "$expected"
    sed -En '/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}' "$dir/$phase.tests" > "$data/$phase.txt"
)

run_seed() (
    export PYTHONHASHSEED="$1" COLUMNS=240
    local dir="$out/$1" data="$out/$1/e009-a0"
    mkdir "$data"
    source "$dir/env/bin/activate"
    cd "$dir/source"
    # Compare all three earlier stable sets to the actual reviewed commit.
    python -S experiments/E008-R1/compare.py "$baseline" "$dir"
    local r1="$baseline/E008-R1"
    test "$(wc -l < "$r1/stable.sha256")" -eq 33
    (cd "$r1" && shasum -a 256 -c stable.sha256 > "$dir/r1-objects")
    while read -r digest name; do cmp "$r1/$name" "$dir/r1/$name"; done < "$r1/stable.sha256"
    python -S experiments/E009-A0/diagnostics.py "$r1" "$dir" > "$data/r1-diagnostics.jsonl"

    # R1 has already extracted the unmodified reviewed code. Only add the
    # frozen probe, synthetic inputs and test file from the failing commit.
    cp -R "$dir/$base" "$dir/old-a0"
    mkdir "$dir/old-a0/experiments/E009-A0"
    cp experiments/E009-A0/{siblings.py,normal.json,gap.json} "$dir/old-a0/experiments/E009-A0/"
    cp tests/test_e009_a0.py "$dir/old-a0/tests/"
    echo "Historical E009-A0 on $base with tests from $red"
    (cd "$dir/old-a0" && collect before 1)
    grep '^FAILED ' "$data/before.txt" > "$data/failed.txt"
    echo "Current E009-A0 with PYTHONHASHSEED=$1"
    collect after 0
    for file in normal gap; do
        cmp "$dir/before/$file.jsonl" "$dir/after/$file.jsonl"
        cp "$dir/after/$file.jsonl" "$data/"
    done
    local saved="$root/results/E009-A0"
    (cd "$data" && shasum -a 256 -c "$saved/stable.sha256")
    for f in "$data"/*; do cmp "$f" "$saved/$(basename "$f")"; done
)
run_seed 51503
run_seed 92761
diff -qr "$out/51503/e009-a0" "$out/92761/e009-a0"
echo "E009-A0 matched both environments, 88 + 112 + 33 historical files and all current probes"
