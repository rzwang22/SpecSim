#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
base=5630e1b7b642a04a5020e61b55a43db82693bca4
head=$(git rev-parse HEAD)
out=$(mktemp -d)
echo "E014 directory $out"
unset PYTHONPATH PYTHONOPTIMIZE
export PYTHONNOUSERSITE=1 COLUMNS=220 PYTHONUTF8=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false
env_for() {
    uv venv --python 3.12.13 "$1/env"
    source "$1/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip check
}
case "${1:-current}" in
    prepare) env_for "$out"; exit ;;
    model-check)
        env_for "$out"
        uv pip install --require-hashes -r experiments/E012/collect.lock
        uv pip check
        export SPECSIM_FETCH=1
        python -m experiments.E014.probes "$out/probes"
        python -m experiments.E013.row_check results/E013/model "$out/probes/independent.json"
        diff -qr results/E014/probes "$out/probes" || { echo 'Numerical difference retained. Inspect before drawing conclusions.'; exit 1; }
        exit ;;
    case|current) export UV_OFFLINE=1 PIP_NO_INDEX=1 ;;
    *) exit 2 ;;
esac
if [[ "${1:-current}" == case ]]; then
    env_for "$out"
    python - "$out" <<'PY'
import sys
from pathlib import Path
from experiments.E013.work import save
from experiments.E014.matrix import pair_example,trial,T,summary
from experiments.E014.reference import verify
from specsim.context_replay import reconstruct
two,logs=pair_example()
print(two)
save(Path(sys.argv[1])/'S01.gz',logs)
for arm in 'XY':
    log,jobs=trial(4902,'tiered',arm,'S02',T)
    result=verify(f'0/4902/tiered/{arm}/S02/{T}',log,jobs)
    assert result==summary(log,jobs)==reconstruct(log)['summary']
    print(arm,result)
    save(Path(sys.argv[1])/f'S02-{arm}.gz',[dict(events=log,registrations=jobs)])
PY
    cmp "$out/S01.gz" results/E014/tables/S01.gz
    exit
fi

echo "Revision $head"
git merge-base --is-ancestor "$base" "$head"
test "$(git rev-parse "$base^{tree}")" = 7bf3d795feac924e8774a4df8081e4a56265f748
git diff --exit-code "$base" "$head" -- tests ':!tests/test_e014_*.py' results ':!results/E014' requirements.lock pyproject.toml specsim/engine.py experiments/E012 reports/E013.md reports/E013-tables.md
hist=${SPECSIM_E013_RUN:-}
if [[ -z "$hist" ]]; then
    git clone -q --local --no-checkout "$root" "$out/base"
    git -C "$out/base" switch -q --detach "$base"
    (cd "$out/base" && bash experiments/E013/reproduce.sh current) | tee "$out/base.log"
    hist=$(awk 'NR==1{print $3}' "$out/base.log")
fi
echo "History $hist"
red() (
    rev=$2
    git merge-base --is-ancestor "$rev" "$head"
    dest="$dir/red-$1"
    mkdir "$dest"
    git archive "$rev" specsim experiments tests results/E012 results/E013 results/E014 | tar -xf - -C "$dest"
    cd "$dest"
    rc=0
    PYTHONPATH="$lib" python -S -m pytest -q -W error -rA --tb=no "tests/test_e014_$1.py" >"$dir/red-$1.log" || rc=$?
    tail -1 "$dir/red-$1.log"
    test "$rc" = 1
    sed -En '/^(FAILED|ERROR|PASSED) /{s/ - .*//;p;}' "$dir/red-$1.log" | cmp - "$dir/source/results/E014/$1-before.txt"
)
one() (
    export PYTHONHASHSEED=$1
    dir="$out/$1"
    old="$hist/$1"
    mkdir "$dir"
    (cd "$old/source"
     test "$(git rev-parse HEAD)" = "$base"
     test -z "$(git status --porcelain)"
     source "$old/env/bin/activate"
     python -S -m experiments.E013.release "$old")
    git clone -q --local --no-checkout "$root" "$dir/source"
    cd "$dir/source"
    git switch -q --detach "$head"
    test -z "$(git status --porcelain)"
    env_for "$dir"
    uv pip install --no-build-isolation --no-deps -e .
    lib=$(python -c 'import sysconfig;print(sysconfig.get_path("purelib"))')
    while read -r stage rev; do red "$stage" "$rev"; done < experiments/E014/stages.txt
    python -m experiments.E014.gaps "$old" | cmp - <(head -11 results/E014/a0-new.txt)
    python -S -m experiments.E013.audit "$old"
    python -m pytest -q -W error -rA > "$dir/tests.log" || { tail -24 "$dir/tests.log"; exit 1; }
    tail -1 "$dir/tests.log"
    for s in a0 a b c d; do
        sed -n "/^PASSED tests\/test_e014_$s.py::/p" "$dir/tests.log" | cmp - "results/E014/$s-after.txt"
    done
    python -m experiments.E014.bounds "$dir/bounds.gz" |cmp - results/E014/a-run.txt
    cmp "$dir/bounds.gz" results/E014/bounds.gz
    python -m experiments.E014.fit |cmp - results/E014/rates.json
    python -u -m experiments.E014.matrix "$dir/run"
    python -u -m experiments.E014.effects "$dir/run" "$old"
    python -S -m experiments.E014.event_check "$dir/run"
    python -S -m experiments.E014.reference "$dir/run"
    diff -qr results/E014/tables "$dir/run/tables"
    if [[ -f results/E014/index.json ]]; then python -S -m experiments.E014.release "$dir"; fi
    test -z "$(git status --porcelain)"
    echo "Complete $1"
)
pids=()
for seed in 51503 92761; do one "$seed" >"$out/$seed.log" 2>&1 & pids+=("$!"); done
rc=0
for pid in "${pids[@]}"; do wait "$pid" || rc=1; done
for seed in 51503 92761; do tail -9 "$out/$seed.log";done
test "$rc" = 0
diff -qr "$out/51503/run" "$out/92761/run"
cmp "$out/51503/bounds.gz" "$out/92761/bounds.gz"
echo 'E014 identical raw, replay, input, bounds and published tables.'
