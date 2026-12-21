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
        test="tests/test_e018_$stage.py"
        pattern='/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}'
        rc=0
        python -m pytest -q -rA -W error --tb=no "$test" >red.log || rc=$?
        test "$rc" = 1
        sed -En "$pattern" red.log | cmp - "$root/results/E018/$stage-before.txt"
        echo "$stage $sha $(tail -1 red.log)"
    )
done <<'VERSIONS'
a0 24eff6ef857be7d976bf0a5040c08f8515b045f9
a a718d0cfe754d932bec338972c4f86bac53e7618
b 61736586b5c35003200270e1581f61141b931561
c 907bc754e294e6786dcdfa79a990d8cf323466b5
d a37ceb852d7bc1bdc295106276f89accbd80167b
VERSIONS
