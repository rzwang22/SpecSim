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
        test="tests/test_e019_$stage.py"
        pattern='/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}'
        rc=0
        python -m pytest -q -rA -W error --tb=no "$test" >red.log || rc=$?
        test "$rc" = 1
        sed -En "$pattern" red.log | cmp - "$root/results/E019/$stage-before.txt"
        echo "$stage $sha $(tail -1 red.log)"
    )
done <<'VERSIONS'
a0 019dcf55ca43c8d21a13db2daa61fc8ed8c01378
a 7290a8b71e666e1ceb4ecd532457e0610e25c44f
b 87f57c1a62997924040bba14c73b06b63d13ac8a
c 0f09e0506aca1dab328aee5e76af7d74e5285a1b
d ba292a93b16dfc32181e5ec0da589efdda70a8be
VERSIONS
