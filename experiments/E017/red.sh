#!/usr/bin/env bash
# Recreate the historical failure sets outside the worktree, with the locked pytest.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
out=$(mktemp -d)
export PYTHONNOUSERSITE=1 PYTHONHASHSEED=51503 COLUMNS=220
unset PYTHONPATH PYTHONOPTIMIZE
uv venv --offline --python 3.12.13 "$out/env"
source "$out/env/bin/activate"
uv pip install --offline --require-hashes -r requirements.lock
while read -r stage sha;do
    git merge-base --is-ancestor "$sha" HEAD
    mkdir "$out/$stage"
    git archive "$sha" specsim experiments results tests | tar -xf - -C "$out/$stage"
    (
        cd "$out/$stage"
        test="tests/test_e017_$stage.py"
        pattern='/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}'
        rc=0
        python -m pytest -q -rA -W error --tb=no "$test" >red.log || rc=$?
        test "$rc" = 1
        sed -En "$pattern" red.log | cmp - "$root/results/E017/$stage-before.txt"
        echo "$stage $sha $(tail -1 red.log)"
    )
done <<'VERSIONS'
a0 74ca724d2493d266adf6cad5907212e7dcba7256
a 5b69e56795a1b7c1aae5c664825ca5a953f83fc4
cold 18a93e0daf62c83ac032c25f5444f2e98e8d5a19
b 1b8bb7053e06ed494351d7d9a136c352598a8170
c 923890d61a8b235971e39f98aba03ab305275329
d 1aecd952ba7a8253099dd77dfb50cd58b5207036
VERSIONS
