#!/usr/bin/env bash
# Callable from an empty directory using the path to this script in a checkout or review ZIP.
set -euo pipefail
cd "$(dirname "$0")/../.."
root="$PWD"
base=dd1b948ef0e7f1c448a328679160f32d7caddcf1
export PYTHONNOUSERSITE=1
unset PYTHONPATH
if [[ -e .git ]]; then
    git merge-base --is-ancestor "$base" HEAD
    git diff --exit-code "$base" HEAD -- results ':!results/E007-R1' tests ':!tests/*e007_r1*.py' \
        specsim experiments/E007/{cases.json,check.py,hindsight.py} requirements.lock pyproject.toml
fi
log=$(mktemp)
bash experiments/E007/reproduce.sh | tee "$log"
out=$(sed -n 's/^Reproduction directory //p' "$log")
test -d "$out/51503/source"
test -d "$out/92761/source"

snapshot() {
    local rev="$1" dst="$2"
    mkdir "$dst"
    if [[ -e "$root/.git" ]]; then
        git -C "$root" archive "$rev" specsim tests experiments | tar -xf - -C "$dst"
    else
        cp -R "$root/history-e007-r1/$rev/." "$dst/"
    fi
}

red() (
    local rev="$1" stage="$2" module="$3" rc=0
    snapshot "$rev" "$dir/$rev"
    cd "$dir/$rev"
    PYTHONPATH="$purelib" COLUMNS=240 python -S -m pytest -q -W error --tb=no "tests/test_e007_r1_$module.py" \
        > "$dir/$stage.log" || rc=$?
    echo "Historical E007-R1 $stage at $rev"
    tail -1 "$dir/$stage.log"
    test "$rc" = 1
    sed -En '/^(FAILED|ERROR) /{s/ - .*//;p;}' "$dir/$stage.log" > "$data/$stage-failed.txt"
    cmp "$root/results/E007-R1/$stage-failed.txt" "$data/$stage-failed.txt"
)

stable=(a-{before.jsonl,failed.txt,after.jsonl} b-{before.jsonl,failed.txt,after.jsonl}
        c-{before.jsonl,failed.txt,after.jsonl} members.csv pairs.csv counts.csv overlap.json)
run_seed() (
    export PYTHONHASHSEED="$1"
    local dir="$out/$1/e007-r1" purelib data="$out/$1/source/runs/E007-R1"
    mkdir "$dir" "$data"
    source "$out/$1/env/bin/activate"
    cd "$out/$1/source"
    purelib=$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    red bb1ec61ec00a9a03f3d2a4ff175dad4983bf43b0 a pairs
    red 2c531c62b1249b752163fda7d4ab693c28367eca b export
    red 1563fbfeaa310aab69dccb8010ddd4ad643ccc8b c audit
    snapshot "$base" "$dir/$base"
    script="$PWD/experiments/E007-R1/probe.py"
    for stage in a b c; do
        (cd "$dir/$base" && PYTHONPATH="$purelib" python -S "$script" "$stage") > "$data/$stage-before.jsonl"
        python "$script" "$stage" > "$data/$stage-after.jsonl"
        for f in "$stage"-{before,after}.jsonl; do cmp "$data/$f" "$root/results/E007-R1/$f"; done
    done
    cp runs/E007/{members,pairs,counts}.csv "$data/"
    python -S experiments/E007-R1/overlap.py results/E007 runs/E007 > "$data/overlap.json"
    python -S experiments/E007/check_analysis.py results/E007 --manifest "manifest-$1.json" \
        --supplement "$data" --hindsight-plan experiments/E007-R1/hindsight.json
    (cd "$data" && shasum -a 256 "${stable[@]}" > stable.sha256)
    if [[ -f "$root/results/E007-R1/stable.sha256" ]]; then
        for f in "${stable[@]}" stable.sha256; do cmp "$root/results/E007-R1/$f" "$data/$f"; done
    else
        # Initial archival run at the implementation commit.
        for f in members.csv pairs.csv counts.csv overlap.json; do test ! -e "$root/results/E007-R1/$f"; done
    fi
)
run_seed 51503
run_seed 92761
for f in "${stable[@]}" stable.sha256; do
    cmp "$out/51503/source/runs/E007-R1/$f" "$out/92761/source/runs/E007-R1/$f"
done
echo "Both clean environments matched ${#stable[@]} E007-R1 files and the reviewed E007 archive."
