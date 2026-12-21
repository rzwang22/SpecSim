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
        test="tests/test_e016_$stage.py"
        pattern='/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}'
        if [[ "$stage" = diag ]];then
            test=tests/test_e016_a0.py::test_diagnostic
            stage=diag-commit
            pattern='/^FAILED /{s/ - .*//;p;}'
        fi
        rc=0
        python -m pytest -q -rA -W error --tb=no "$test" >red.log || rc=$?
        test "$rc" = 1
        sed -En "$pattern" red.log | cmp - "$root/results/E016/$stage-before.txt"
        echo "$stage $sha $(tail -1 red.log)"
    )
done <<'VERSIONS'
a0 ee86924b441cc9258775307d176aae64064e2e12
diag 7df76b7e52a5d2aa974708c824e41668dc8a8f09
a d5826ebbac79ba741bbc73433275d26b528a3704
b 41d4f1e2aea33d09a7f0d444ec381099f93ebe11
c 36b04c8c632509fc4410259cca46f77fb9e8b6bf
d e8414d4ae83c679ced94592bad4cac31e5a62e13
VERSIONS
