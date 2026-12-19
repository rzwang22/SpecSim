#!/usr/bin/env bash
# Run from a full checkout or the unpacked E006 review bundle.
set -euo pipefail
root="$PWD"
base=fe9ca9b3822638e2067e441b9e0bcd184aa7927e
unset PYTHONPATH
export PYTHONNOUSERSITE=1
if [[ -e .git ]]; then
    git merge-base --is-ancestor "$base" HEAD
    git diff --exit-code "$base" HEAD -- results ':!results/E006'
fi

# E005 creates two clean clones and locked environments, runs the entire suite
# and reproduces the historical probes. Exempt only E006 from its two nested
# results guards, leaving the historical scripts and their checks intact.
log=$(mktemp)
sed -e "s|':!results/E005'|& ':!results/E006'|" \
    -e "s|':!results\\\\/E005'|& ':!results\\\\/E006'|" \
    experiments/E005/reproduce.sh | bash | tee "$log"
out=$(sed -n 's/^Reproduction directory //p' "$log")
test -d "$out/51503/source"
test -d "$out/92761/source"

snapshot() {
    local rev="$1" dst="$2"
    mkdir -p "$dst"
    if [[ -e "$root/.git" ]]; then
        git -C "$root" archive "$rev" specsim tests experiments | tar -xf - -C "$dst"
    else
        cp -R "$root/history-e006/$rev/." "$dst/"
    fi
}

red() (
    local rev="$1" stage="$2" rc=0
    shift 2
    snapshot "$rev" "$dir/$rev"
    cd "$dir/$rev"
    # Do not let editable-install hooks fill missing modules from the new tree.
    PYTHONPATH="$purelib" COLUMNS=240 python -S -m pytest -q -W error --tb=no "$@" \
        > "$dir/$stage.log" || rc=$?
    echo "Historical E006 $stage at $rev"
    tail -1 "$dir/$stage.log"
    test "$rc" = 1
    # C records both fixture errors and ordinary failures, including their type.
    sed -En '/^(FAILED|ERROR) /{s/ - .*//;p;}' "$dir/$stage.log" > "$dir/$stage.ids"
    if [[ "$stage" == c ]]; then
        cp "$dir/$stage.ids" "$dir/$stage-failed.txt"
    else
        sed 's/^FAILED //' "$dir/$stage.ids" > "$dir/$stage-failed.txt"
    fi
    cmp "$root/results/E006/$stage-failed.txt" "$dir/$stage-failed.txt"
)

tables=(works.csv steps.csv requests.csv summary.csv candidates.csv allocations.csv)
primary=(events.jsonl registrations.jsonl effective.json comparisons.jsonl "${tables[@]}")
evidence=(a0-before.jsonl a0-after.jsonl a0-failed.txt a-failed.txt b-failed.txt c-failed.txt d-failed.txt)
stable=("${primary[@]}" "${evidence[@]}")
run_seed() (
    export PYTHONHASHSEED="$1"
    local dir="$out/$1/e006"
    mkdir "$dir"
    source "$out/$1/env/bin/activate"
    cd "$out/$1/source"
    local purelib
    purelib=$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    (cd runs && shasum -a 256 -c ../results/E004-R1/stable.sha256)
    (cd runs/E005 && shasum -a 256 -c ../../results/E005/stable.sha256)

    snapshot "$base" "$dir/$base"
    cp tests/e006_probe.py "$dir/$base/tests/"
    (cd "$dir/$base" && PYTHONPATH=".:$purelib" python -S tests/e006_probe.py) > "$dir/a0-before.jsonl"
    PYTHONPATH=".:$purelib" python -S tests/e006_probe.py > "$dir/a0-after.jsonl"
    for f in a0-before.jsonl a0-after.jsonl; do cmp "$root/results/E006/$f" "$dir/$f"; done
    red 9b1bd4221413bc289bbf1fc1820a5ad6bfe59600 a0 tests/test_e006_config.py
    red 4147ff1136470b14bddbe2e64469909a6ed3e428 a tests/test_e006_ar.py
    red bab4b2bcf76b64cab05e83ca6a45e4ee88a6ff15 b tests/test_e006_shape.py
    red 381f859879f3b6bb05916abb16e07c2013bfd909 c tests/test_e006_matrix.py
    red dfb699174ae068ab3a3526d225ca057bc12887d6 d tests/test_e006_{mutation,oracle,delivery}.py

    python -m specsim.e006 --config experiments/E006/cases.json --output-dir runs/E006
    python -m specsim.e006 --events runs/E006/events.jsonl --output-dir runs/rebuilt006
    for f in "${tables[@]}"; do cmp "runs/rebuilt006/$f" "runs/E006/$f"; done
    python -S experiments/E006/check.py runs/E006
    for f in "${evidence[@]}"; do cp "$dir/$f" runs/E006/; done
    (cd runs/E006 && shasum -a 256 "${stable[@]}" > stable.sha256)
    if [[ -f "$root/results/E006/stable.sha256" ]]; then
        for f in "${stable[@]}" stable.sha256; do cmp "$root/results/E006/$f" "runs/E006/$f"; done
        python -S experiments/E006/check.py results/E006 --manifest "manifest-$PYTHONHASHSEED.json"
    else
        # First publication only. Reject an incomplete archive missing its list.
        for f in "${primary[@]}"; do test ! -e "$root/results/E006/$f"; done
    fi
)
run_seed 51503
run_seed 92761
for f in "${stable[@]}" stable.sha256; do
    cmp "$out/51503/source/runs/E006/$f" "$out/92761/source/runs/E006/$f"
done
echo "Both clean environments matched 29 historical files, 11 E005 files and 17 E006 files."
