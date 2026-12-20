#!/usr/bin/env bash
# Invoke from a full checkout or an extracted E008-R1 review archive.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
base=12ceba39c1bae96532a5fb2b198b6cd2938c2584
export PYTHONNOUSERSITE=1
unset PYTHONPATH
tmp=$(mktemp -d)
baseline="$root/history-e008-r1/$base/results"
if [[ -e .git ]]; then
    git merge-base --is-ancestor "$base" HEAD
    git diff --exit-code "$base" HEAD -- results ':!results/E008-R1' ':!results/E009-A0' \
        tests ':!tests/test_e008_r1_*.py' ':!tests/test_e009_a0.py' requirements.lock pyproject.toml \
        'experiments/*/*.json' ':!experiments/E009-A0/*.json' specsim ':!specsim/flow_replay.py' ':!specsim/batch_stats.py'
    git archive "$base" results | tar -xf - -C "$tmp"
    baseline="$tmp/results"
fi
bash experiments/E008/reproduce.sh | tee "$tmp/e008.log"
out=$(sed -n 's/^Reproduction directory //p' "$tmp/e008.log")
test -d "$out/51503/source" && test -d "$out/92761/source"

snapshot() {
    local rev="$1"
    local snapshot="$dir/$rev"
    mkdir "$snapshot"
    if [[ -e "$root/.git" ]]; then
        git -C "$root" archive "$rev" specsim tests experiments | tar -xf - -C "$snapshot"
    else
        cp -R "$root/history-e008-r1/$rev/." "$snapshot/"
    fi
}

old() (
    local rev="$1" stage="$2" testname="$3" probe="$4" rc=0
    snapshot "$rev"
    cd "$dir/$rev"
    mkdir -p results/E008-R1
    export PYTHONPATH="$purelib" COLUMNS=240
    case "$stage" in
        a)
            python -S experiments/E008-R1/publications.py --freeze > "$data/a-before.jsonl"
            for name in A1 A2 A3 control; do
                cp "results/E008-R1/$name-legacy.jsonl" "$data/"
            done ;;
        b|c|c2|c3)
            if [[ "$stage" == b || "$stage" == c ]]; then
                python -S "experiments/E008-R1/$probe.py" --sample > "$data/$stage-source.jsonl"
            fi
            if [[ "$stage" == c ]]; then
                # C's first test snapshot is still running the B implementation.
                python -S experiments/E008-R1/mutations.py > "$data/b-after.jsonl"
                cp "$data/c-source.jsonl" results/E008-R1/
            elif [[ "$stage" == c3 ]]; then
                # Preserve the original pre-barrier diagnostic for early_step.
                python -S experiments/E008-R1/orders.py > "$data/c-after.jsonl"
            fi
            python -S "experiments/E008-R1/$probe.py" > "$data/$stage-before.jsonl" ;;
    esac
    python -S -m pytest -q -W error -rA --tb=no "tests/test_e008_r1_$testname.py" \
        > "$dir/$stage.log" || rc=$?
    echo "Historical E008-R1 $stage at $rev"
    tail -1 "$dir/$stage.log"
    test "$rc" = 1
    sed -En '/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}' "$dir/$stage.log" > "$data/$stage-before.txt"
    grep '^FAILED ' "$data/$stage-before.txt" > "$data/$stage-failed.txt"
    cmp "$data/$stage-before.txt" "$root/results/E008-R1/$stage-before.txt"
)

run_seed() (
    export PYTHONHASHSEED="$1" COLUMNS=240
    local dir="$out/$1" data="$out/$1/r1" purelib
    mkdir "$data"
    source "$dir/env/bin/activate"
    cd "$dir/source"
    purelib=$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    python -S experiments/E008-R1/compare.py "$baseline" "$dir"
    old a26fae4e10d34c05bb87f4437c9c0a80e217a6a6 a publication publications
    old 1fd556e60384eb5e5b3987d677548b9af2064442 b causality mutations
    old dca45d08c30565ec9a007eea7b6acdaf9ead66a8 c order orders
    old ac4a477aca799ef46454835aa820ac95539c221a c2 terminal terminal
    old 74bb07d7a3f2b18babecee2a4c5d5cfb3b40f0cf c3 crossings crossings
    for pair in a:publication b:causality c:order c2:terminal c3:crossings; do
        python -m pytest -q -W error -rA --tb=no "tests/test_e008_r1_${pair#*:}.py" > "$dir/$pair.log"
        sed -En '/^(PASSED) /p' "$dir/$pair.log" > "$data/${pair%:*}-after.txt"
    done
    python experiments/E008-R1/publications.py > "$data/a-after.jsonl"
    python experiments/E008-R1/orders.py > "$data/c-final.jsonl"
    python experiments/E008-R1/terminal.py > "$data/c2-after.jsonl"
    # These two files contain the exact pre-E009 wording for node conflicts.
    # Keep running both probes on today's code alongside the historical evidence.
    local reviewed=c22f2046b8fa4763435da8fc63ea9234723090dc
    snapshot "$reviewed"
    for pair in mutations:b-final crossings:c3-after; do
        python "experiments/E008-R1/${pair%:*}.py" > "$dir/${pair#*:}.jsonl"
        (cd "$dir/$reviewed" && PYTHONPATH="$purelib" python -S "experiments/E008-R1/${pair%:*}.py") \
            > "$data/${pair#*:}.jsonl"
    done
    (cd "$data" && shasum -a 256 -c "$root/results/E008-R1/stable.sha256" > "$dir/r1-hashes")
    for f in "$data"/*; do cmp "$f" "$root/results/E008-R1/$(basename "$f")"; done
)

run_seed 51503
run_seed 92761
diff -qr "$out/51503/r1" "$out/92761/r1"
echo "E008-R1 matched both clean environments, 88 + 112 baseline files and all revision evidence"
