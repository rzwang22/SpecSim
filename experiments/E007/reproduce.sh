#!/usr/bin/env bash
# Use a full checkout or the extracted review package, from its root.
set -euo pipefail
root="$PWD"
base=fe1c1a4ce9d9d7c24a6c0592602637585577e06c
export PYTHONNOUSERSITE=1
unset PYTHONPATH
if [[ -e .git ]]; then
    git merge-base --is-ancestor "$base" HEAD
    git diff --exit-code "$base" HEAD -- results ':!results/E007' ':!results/E007-R1' tests ':!tests/*e007*.py'
fi

# Extend only the results exclusions in the three nested historical guards.
# Their archives, command files, and digest checks stay unmodified.
log=$(mktemp)
python3 -S - <<'PY' | bash | tee "$log"
from pathlib import Path
import re
script = Path("experiments/E006/reproduce.sh").read_text(encoding="utf-8")
updated, n = re.subn(r"':!results\\*/E006'",
                    lambda m: " ".join(m[0].replace("006", x) for x in ("006", "007", "007-R1")), script)
if n != 3:
    raise RuntimeError("unexpected number of historical guards")
print(updated)
PY
out=$(sed -n 's/^Reproduction directory //p' "$log")
test -d "$out/51503/source"
test -d "$out/92761/source"

replay_failure() (
    local rev="$1" stage="$2" rc=0 dst="$dir/$1"
    shift 2
    mkdir "$dst"
    if [[ -e "$root/.git" ]]; then
        git -C "$root" archive "$rev" specsim tests experiments | tar -xf - -C "$dst"
    else
        cp -R "$root/history-e007/$rev/." "$dst/"
    fi
    cd "$dst"
    PYTHONPATH="$purelib" COLUMNS=240 python -S -m pytest -q -W error --tb=no "$@" > "$dir/$stage.log" || rc=$?
    echo "Historical E007 $stage at $rev"
    tail -1 "$dir/$stage.log"
    test "$rc" = 1
    sed -En '/^(FAILED|ERROR) /{s/ - .*//;p;}' "$dir/$stage.log" > "$dir/$stage-failed.txt"
    cmp "$root/results/E007/$stage-failed.txt" "$dir/$stage-failed.txt"
)

tables=(works.csv steps.csv requests.csv summary.csv candidates.csv allocations.csv)
primary=(events.jsonl registrations.jsonl effective.json comparisons.jsonl "${tables[@]}")
extra=(contrasts.csv quotes.csv hindsight.jsonl)
evidence=(a0-failed.txt a-failed.txt b-failed.txt c-failed.txt c2-failed.txt)
stable=("${primary[@]}" "${extra[@]}" "${evidence[@]}")
run_seed() (
    local dir="$out/$1/e007" purelib
    export PYTHONHASHSEED="$1"
    mkdir "$dir"
    source "$out/$1/env/bin/activate"
    cd "$out/$1/source"
    purelib=$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    (cd runs && shasum -a 256 -c ../results/E004-R1/stable.sha256)
    (cd runs/E005 && shasum -a 256 -c ../../results/E005/stable.sha256)
    (cd runs/E006 && shasum -a 256 -c ../../results/E006/stable.sha256)

    replay_failure 63131798795fbbe8eebccb79058f22abccde545e a0 tests/test_e007_{csv,identity,scale,tables}.py
    replay_failure 4ce5dc480f402509f65335b1da8c5f2226c90991 a tests/test_e007_trim.py
    replay_failure 547df2b6b7a3a805d7992fd185e021a22fd1468a b tests/test_e007_rule.py
    replay_failure 601e573b990c49d85e69024e65d5a259614dd230 c tests/test_e007_{hindsight,oracle,process,replay}.py

    replay_failure de5b026a6322e199c30fb355b16fcff18da4a078 c2 tests/test_e007_export.py

    python -m specsim.e007 --config experiments/E007/cases.json --output-dir runs/E007
    python -m specsim.e007 --events runs/E007/events.jsonl --output-dir runs/rebuilt007
    for f in "${tables[@]}"; do cmp "runs/rebuilt007/$f" "runs/E007/$f"; done
    python -S experiments/E007/check.py runs/E007
    python -S experiments/E007/contrast.py runs/E007
    python -S experiments/E007/hindsight.py --config experiments/E007/cases.json > runs/E007/hindsight.jsonl
    python -S experiments/E007/check_analysis.py runs/E007 --hindsight-plan experiments/E007-R1/hindsight.json
    for f in "${evidence[@]}"; do cp "$dir/$f" runs/E007/; done
    (cd runs/E007 && shasum -a 256 "${stable[@]}" > stable.sha256)
    if [[ -f "$root/results/E007/stable.sha256" ]]; then
        for f in "${stable[@]}" stable.sha256; do cmp "$root/results/E007/$f" "runs/E007/$f"; done
        python -S experiments/E007/check.py results/E007 --manifest "manifest-$PYTHONHASHSEED.json"
    else
        for f in "${primary[@]}" "${extra[@]}"; do test ! -e "$root/results/E007/$f"; done
    fi
)
run_seed 51503
run_seed 92761
for f in "${stable[@]}" stable.sha256; do
    cmp "$out/51503/source/runs/E007/$f" "$out/92761/source/runs/E007/$f"
done
echo "Both clean environments matched 29+11+17 historical files and 18 E007 files."
