#!/usr/bin/env bash
# Run from a full checkout or the extracted review archive. Keep both runs.
set -euo pipefail
base=44b9ea3e759e770afb8fad6ef22ae7840e1e7553
a0=e67fcf727075eadf5a12f6304af6ff2014478092
pool=7c889e6b15faedddb63042b9cc991eefd40c100f
root="$PWD"
out=$(mktemp -d)
echo "Reproduction directory $out"
unset PYTHONPATH
export PYTHONNOUSERSITE=1
if [[ -e .git ]]; then
    head=$(git rev-parse HEAD)
    git merge-base --is-ancestor "$base" "$head"
    git diff --exit-code "$base" "$head" -- results ':!results/E004-R1'
    for rev in "$base" "$a0" "$pool"; do
        mkdir "$out/$rev"
        git archive "$rev" specsim | tar -xf - -C "$out/$rev"
    done
    git archive "$base" results | tar -xf - -C "$out"
    reference="$out/results"
    old="$out/$base"
    before_a0="$out/$a0"
    before_pool="$out/$pool"
else
    reference="$root/results"
    old="$root/baseline-r1"
    before_a0="$root/baseline-e004"
    before_pool="$root/baseline"
fi
for src in "$old" "$before_a0" "$before_pool"; do
    test -f "$src/specsim/engine.py"
done

run_seed() (
    export PYTHONHASHSEED="$1"
    local dir="$out/$1"
    mkdir "$dir"
    if [[ -e .git ]]; then
        git clone -q --no-local --no-checkout . "$dir/source"
        git -C "$dir/source" switch --quiet --detach "$head"
        test -z "$(git -C "$dir/source" status --porcelain)"
    else
        mkdir "$dir/source"
        cp -R specsim tests experiments results pyproject.toml requirements.lock "$dir/source/"
    fi
    cd "$dir/source"
    uv venv --python 3.12.13 "$dir/env"
    source "$dir/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip install --no-deps --no-build-isolation -e .
    uv pip check
    python -m pytest -q -W error

    mkdir -p runs/E004-R1 "$dir/red/tests"
    cp -R "$old/specsim" "$dir/red/"
    cp tests/{e004_r1_probe,test_e004_r1_[abcd]}.py "$dir/red/tests/"
    # Only the new regression files run on the unmodified base. Verify each failure ID.
    (
        cd "$dir/red"
        PYTHONPATH=. python tests/e004_r1_probe.py > "$dir/source/runs/E004-R1/before.jsonl"
        rc=0
        COLUMNS=160 python -m pytest -q -W error --tb=no tests > "$dir/baseline.txt" || rc=$?
        tail -1 "$dir/baseline.txt"
        test "$rc" = 1
        sed -n '/^FAILED /{s/^FAILED //;s/ - .*//;p;}' "$dir/baseline.txt" > "$dir/source/runs/E004-R1/failed-tests.txt"
    )
    PYTHONPATH=. python tests/e004_r1_probe.py > runs/E004-R1/after.jsonl

    for n in 001 002 003 035 004; do
        name="E$n"
        if [[ "$n" = 035 ]]; then name=E003.5; fi
        python -m "specsim.e$n" --config "experiments/$name/cases.json" --output-dir "runs/$name"
    done
    mkdir runs/E001-R1 runs/E003-R1
    PYTHONPATH=. python tests/r1_cases.py > runs/E001-R1/after.jsonl
    PYTHONPATH=. python tests/e003_probe.py > runs/E003/after.jsonl
    PYTHONPATH=. python tests/e003_r1_cases.py > runs/E003-R1/after.jsonl
    PYTHONPATH="$before_pool" python tests/e035_probe.py > runs/E003.5/before.jsonl
    PYTHONPATH=. python tests/e035_probe.py > runs/E003.5/after.jsonl
    PYTHONPATH="$before_a0" python tests/e004_probe.py > runs/E004/a0-before.jsonl
    PYTHONPATH=. python tests/e004_probe.py > runs/E004/a0-after.jsonl
    python experiments/E004-R1/check.py runs/E004

    cd runs
    set -- E001/{events.jsonl,summary.csv} E001-R1/after.jsonl \
        E002/{events.jsonl,requests.csv,rounds.csv} E003/{after.jsonl,events.jsonl,requests.csv,windows.csv} \
        E003-R1/after.jsonl E003.5/{before.jsonl,after.jsonl,events.jsonl,works.csv,nodes.csv,rounds.csv,requests.csv} \
        E004/{a0-before.jsonl,a0-after.jsonl,events.jsonl,registrations.jsonl,works.csv,steps.csv,requests.csv,summary.csv}
    test "$#" = 26
    for file in "$@"; do cmp "$reference/$file" "$file"; done
    for file in E004-R1/{before.jsonl,after.jsonl,failed-tests.txt}; do cmp "../results/$file" "$file"; done
    shasum -a 256 "$@" E004-R1/{before.jsonl,after.jsonl,failed-tests.txt} > "$dir/stable.sha256"
    echo "Seed $PYTHONHASHSEED matched 26 historical files and 3 revision records"
)
run_seed 46109
run_seed 87211
cmp "$out/46109/stable.sha256" "$out/87211/stable.sha256"
echo "Stable files match across both clean environments."
