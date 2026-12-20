#!/usr/bin/env bash
# Full checkout or unpacked review archive. All generated files stay outside the source.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
base=addd7ede186cd5b9743d73c0b498c9605be9e7c4
unset PYTHONPATH
export PYTHONNOUSERSITE=1
out=$(mktemp -d)
echo "E009 directory $out"
if [[ -e .git ]]; then
    frozen=$(git rev-parse HEAD)
    git merge-base --is-ancestor "$base" HEAD
    git diff --exit-code "$base" HEAD -- results ':!results/E009' tests ':!tests/test_e009_a.py' \
        ':!tests/test_e009_b.py' ':!tests/test_e009_guard.py' ':!tests/test_e009_c.py' \
        ':!tests/test_e009_d.py' ':!tests/test_e009_proof.py' requirements.lock pyproject.toml \
        'experiments/*/*.json' ':!experiments/E009/*.json' 'experiments/*/reproduce.sh' \
        ':!experiments/E009/reproduce.sh' specsim/engine.py specsim/batches.py
    fixtures="$out/history"
    python3 -S experiments/E009/history.py "$fixtures"
    mkdir "$out/current"
    git archive HEAD specsim experiments tests requirements.lock pyproject.toml results | tar -xf - -C "$out/current"
    git clone -q --local --no-checkout . "$out/reviewed"
    git -C "$out/reviewed" switch -q --detach "$base"
else
    fixtures=$root
    mkdir "$out/current"
    cp -R specsim experiments tests requirements.lock pyproject.toml results "$out/current/"
    cp -R "$fixtures/history-e009/$base" "$out/reviewed"
fi

# The original guard runs in the reviewed checkout. Both versions also support
# portable trees with the exact old snapshots. No historical script is edited.
for version in current reviewed; do
    if [[ ! -e "$out/$version/.git" ]]; then
        for folder in "$fixtures"/baseline* "$fixtures"/history-e00*; do
            ln -s "$folder" "$out/$version/"
        done
    fi
done
for name in E004-R1 E005 E006 E007 E007-R1 E008 E008-R1 E009-A0; do
    cmp "$out/current/results/$name/stable.sha256" "$out/reviewed/results/$name/stable.sha256"
done
diff -qr -x E009 "$out/reviewed/results" "$out/current/results"
python3 -S experiments/E009/history.py --stages > "$out/stages"

historical() (
    cd "$out/$1"
    bash experiments/E009-A0/reproduce.sh > "$out/$1.log" 2>&1 || { tail -20 "$out/$1.log"; exit 1; }
    grep -E '^[0-9]{4} passed in |^E009-A0 matched' "$out/$1.log"
    home=$(sed -n 's/^Reproduction directory //p' "$out/$1.log")
    for seed in 51503 92761; do
        dir="$home/$seed"
        ref="$out/reviewed/results"
        python3 -S experiments/E008-R1/compare.py "$ref" "$dir"
        for group in E008-R1:r1 E009-A0:e009-a0; do
            while read -r digest f; do
                cmp "$ref/${group%:*}/$f" "$dir/${group#*:}/$f"
            done < "$ref/${group%:*}/stable.sha256"
        done
        echo "$1 $seed matched 241 stable files"
    done
)

evidence() (
    local tag=$1 rev=$2 rc=0
    mkdir "$dir/$tag"
    cp -R "$fixtures/history-e009/$rev/." "$dir/$tag/"
    cd "$dir/$tag"
    PYTHONPATH="$purelib" COLUMNS=240 python -S -m pytest -q -W error -rA --tb=no \
        "tests/test_e009_$tag.py" > "$dir/$tag.log" || rc=$?
    echo "E009 $tag historical only: $rev"
    tail -1 "$dir/$tag.log"
    test "$rc" = 1
    sed -En '/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}' "$dir/$tag.log" > "$dir/$tag-before.txt"
    cmp "$dir/$tag-before.txt" "$out/current/results/E009/$tag-before.txt"
)

run_seed() (
    export PYTHONHASHSEED=$1
    dir="$out/$1"
    mkdir "$dir"
    if [[ -e "$root/.git" ]]; then
        git clone -q --local --no-checkout "$root" "$dir/source"
        git -C "$dir/source" switch -q --detach "$frozen"
        test -z "$(git -C "$dir/source" status --porcelain)"
    else
        mkdir "$dir/source"
        cp -R specsim tests experiments results requirements.lock pyproject.toml "$dir/source/"
    fi
    cd "$dir/source"
    uv venv --python 3.12.13 "$dir/env"
    source "$dir/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip install --no-deps --no-build-isolation -e .
    uv pip check
    python -c 'import sys,simpy; assert sys.version_info[:3]==(3,12,13) and simpy.__version__=="4.1.2"'
    purelib=$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    while read -r stage rev; do evidence "$stage" "$rev"; done < "$out/stages"
    COLUMNS=240 python -m pytest -q -W error -rA > "$dir/suite.txt" || { tail -30 "$dir/suite.txt"; exit 1; }
    tail -1 "$dir/suite.txt"
    while read -r stage rev; do
        grep "^PASSED tests/test_e009_$stage.py::" "$dir/suite.txt" > "$dir/$stage-after.txt"
        cmp "$dir/$stage-after.txt" "results/E009/$stage-after.txt"
    done < "$out/stages"
    raw="$dir/raw"
    mkdir "$raw" "$dir/generated"
    python -S experiments/E009/generate.py "$dir/generated"
    python -m experiments.E009.matrix "$raw/proof"
    for g in c1 c2 c3 c4 c5; do
        cfg="experiments/E009/$g.json"
        cmp "$cfg" "$dir/generated/$g.json"
        python -m specsim.e009 --config "$cfg" --output-dir "$raw/$g"
        python -S experiments/E009/check.py "$raw/$g" --config "$cfg"
        python -S -m specsim.e009 --events "$raw/$g/events.jsonl" --output-dir "$dir/replay-$g"
        for name in works steps requests allocations candidates summary quotes tokens intervals \
                    decisions admission_quotes admission_requests; do
            cmp "$dir/replay-$g/$name.csv" "$raw/$g/$name.csv"
        done
    done
    python -S experiments/E009/bounds.py "$raw" "$raw/proof"
    python -S experiments/E009/archive.py "$raw" "$dir/compact"
    if [[ -f results/E009/stable.sha256 ]]; then
        (cd results/E009 && shasum -a 256 -c stable.sha256 > "$dir/stored")
        for file in "$dir/compact/"*; do diff -qr "$file" "results/E009/$(basename "$file")"; done
    fi
)

historical reviewed & reviewed=$!
historical current & current=$!
run_seed 51503 > "$out/51503.log" 2>&1 & first=$!
run_seed 92761 > "$out/92761.log" 2>&1 & second=$!
failed=0
for pid in "$reviewed" "$current" "$first" "$second"; do
    wait "$pid" || failed=1
done
for seed in 51503 92761; do
    tail -19 "$out/$seed.log"
done
test "$failed" = 0
diff -qr "$out/51503/compact" "$out/92761/compact"
for g in c1 c2 c3 c4 c5; do
    for f in "$out/51503/raw/$g/"*; do
        if [[ "$f" != */manifest.json ]]; then cmp "$f" "$out/92761/raw/$g/$(basename "$f")"; fi
    done
done
echo "E009 matched both seeds, 241 historical files, real paths, 17 input-checked and 12 event-only tables"
