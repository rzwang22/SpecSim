#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
here=$PWD
where=$(mktemp -d)
echo "Pre-fix records $where"
uv venv --offline --python 3.12.13 "$where/env"
source "$where/env/bin/activate"
uv pip install --offline --require-hashes -r requirements.lock
unset PYTHONPATH PYTHONOPTIMIZE
export PYTHONHASHSEED=51503 COLUMNS=220
while read -r stage rev; do
    git merge-base --is-ancestor "$rev" HEAD
    dir="$where/$stage"
    mkdir "$dir"
    git archive "$rev" specsim experiments tests results |tar -xf - -C "$dir"
    (
        cd "$dir"
        part=$stage
        filter=()
        if [[ "$stage" == permit ]]; then part=a0;filter=(-k test_permit); fi
        rc=0
        python -m pytest -q -W error -rA --tb=no "tests/test_e015_$part.py" ${filter[@]+"${filter[@]}"} >"$dir/red.log" || rc=$?
        test "$rc" = 1
        pattern='/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}'
        sed -En "$pattern" "$dir/red.log" |cmp - <(sed -En "$pattern" "$here/results/E015/$stage-before.txt")
        echo "$stage $rev $(tail -1 "$dir/red.log")"
    )
done < experiments/E015/stages.txt
