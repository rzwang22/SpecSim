#!/usr/bin/env bash
# Run at a complete Git checkout or in the unpacked, versioned review bundle.
set -euo pipefail
root="$PWD"
base=58369f278f0608114570ddd5417cee543ccffdfb
unset PYTHONPATH
export PYTHONNOUSERSITE=1
if [[ -e .git ]]; then
    git merge-base --is-ancestor "$base" HEAD
    git diff --exit-code "$base" HEAD -- results ':!results/E005'
fi
# Keep the historical runner intact. Exempt only the new results subtree from
# its older baseline guard, and choose fresh seeds. Retain all historical probes.
log=$(mktemp)
sed -e "s/':!results\/E004-R1'/':!results\/E004-R1' ':!results\/E005'/" \
    -e 's/46109/51503/g;s/87211/92761/g' experiments/E004-R1/reproduce.sh | bash | tee "$log"
out=$(sed -n 's/^Reproduction directory //p' "$log")
test -d "$out/51503/source"

# Each snapshot contains just its version of specsim and the relevant public tests.
snapshot() {
    local rev="$1" dst="$2"
    mkdir -p "$dst"
    if [[ -e "$root/.git" ]]; then
        git -C "$root" ls-tree -r --name-only "$rev" | \
           grep -E '^(specsim/.*\.py|tests/([^/]*e005[^/]*|e004_r1_probe)\.py|experiments/E005/cases.json)$' \
           > "$dst/files"
        git -C "$root" archive "$rev" $(cat "$dst/files") | tar -xf - -C "$dst"
    else
        cp -R "$root/history-e005/$rev/." "$dst/"
    fi
}
red() (
    local rev="$1" expected="$2" rc=0
    shift 2
    snapshot "$rev" "$dir/$rev"
    cd "$dir/$rev"
    # Ignore editable-install .pth hooks: absent historical submodules must stay absent.
    PYTHONPATH="$purelib" COLUMNS=200 python -S -m pytest -q -W error --tb=no "$@" > "$dir/$rev.txt" || rc=$?
    tail -1 "$dir/$rev.txt"
    test "$rc" = 1
    sed -n '/^FAILED /{s/^FAILED //;s/ - .*//;p;}' "$dir/$rev.txt" > "$dir/$rev.ids"
    test "$(wc -l < "$dir/$rev.ids")" -eq "$expected"
    sed "s/^/$rev /" "$dir/$rev.ids" >> "$dir/failed-tests.txt"
)
run_seed() (
    export PYTHONHASHSEED="$1"
    dir="$out/$1"
    source "$dir/env/bin/activate"
    cd "$dir/source"
    purelib=$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    cmp "$dir/stable.sha256" results/E004-R1/stable.sha256
    snapshot "$base" "$dir/$base"
    PYTHONPATH="$dir/$base:$purelib" python -S tests/e005_probe.py > "$dir/a0-before.jsonl"
    PYTHONPATH=. python tests/e005_probe.py > "$dir/a0-after.jsonl"
    for f in a0-before.jsonl a0-after.jsonl; do cmp "$dir/$f" "results/E005/$f"; done
    red 36875d30258a8136f434d14161b7476ecb8bdb75 24 tests/test_e005_{a0,gaps}.py
    red 71f4009dc1b3337dc6e13906255caf42ae8c07af 3 tests/test_e005_gaps.py
    red de5ee9352e37d4cc35a4d4b55e5843c012a99739 36 tests/test_e005_{contract,invalid}.py
    red 06566c61e2952bb4bb0fb4cc5f0304945bfc34d3 34 tests/test_e005_{counterfactual,boundaries}.py
    red af0384de7d5cd0c83ec6204b742915b4818bf506 11 tests/test_e005_{counterfactual,boundaries}.py
    red 0478a349f2bab2bd0b2e34a15aa7bf86d6e8c8d2 7 tests/test_e005_{reference,tamper,export}.py
    red 8e996754944480786c3655940c6e2ba8079f9cce 6 tests/test_e005_{delivery,tamper,invalid}.py

    python -m specsim.e005 --config experiments/E005/cases.json --output-dir runs/E005
    python -m specsim.e005 --events runs/E005/events.jsonl --output-dir runs/rebuilt
    python experiments/E005/check.py runs/E005
    for table in runs/rebuilt/*.csv; do cmp "$table" "runs/E005/$(basename "$table")"; done
    cp "$dir"/{failed-tests.txt,a0-before.jsonl,a0-after.jsonl} runs/E005/
    cd runs/E005
    set -- events.jsonl registrations.jsonl works.csv steps.csv requests.csv summary.csv \
        allocations.csv candidates.csv a0-before.jsonl a0-after.jsonl failed-tests.txt
    shasum -a 256 "$@" > stable.sha256
    if [[ -f "$root/results/E005/stable.sha256" ]]; then
        for f in "$@" stable.sha256; do cmp "$root/results/E005/$f" "$f"; done
        cd "$dir/source"
        python experiments/E005/check.py results/E005 --manifest "manifest-$PYTHONHASHSEED.json"
    fi
)
run_seed 51503
run_seed 92761
for f in "$out/51503/source/runs/E005/"*; do
    name=$(basename "$f")
    if [[ "$name" != manifest.json ]]; then cmp "$f" "$out/92761/source/runs/E005/$name"; fi
done
echo "Both clean environments matched all 29 historical files and 11 E005 files."
