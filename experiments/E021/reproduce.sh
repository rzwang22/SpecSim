#!/usr/bin/env bash
# Run in an unshallow clone. current / case / red / post never load networks.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
head=$(git rev-parse HEAD)
base=6b8832a2b476ffe6a00eeae5cf50d608e88bec5b
out=$(mktemp -d)
echo "E021 directory $out"
unset PYTHONPATH PYTHONOPTIMIZE VIRTUAL_ENV
export PYTHONNOUSERSITE=1 COLUMNS=220 PYTHONUTF8=1 HF_HUB_OFFLINE=1 TOKENIZERS_PARALLELISM=false OMP_NUM_THREADS=1 MKL_NUM_THREADS=1
env_for() {
    uv venv --python 3.12.13 "$1/env"
    source "$1/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip install --no-build-isolation --no-deps -e .
    uv pip check
    python -c 'import platform;assert platform.python_version()=="3.12.13"'
}
mode=${1:-current}
case "$mode" in
 prepare) env_for "$out";exit ;;
 bench)
    test -z "$(git status --porcelain)"
    env_for "$out"
    uv pip install --require-hashes -r experiments/E012/collect.lock
    uv pip check
    export PYTHONHASHSEED=51503
    for i in 1 2;do python -m experiments.E021.collect "$out/cpu" "$i";done
    python -m experiments.E021.post E021 "$out/cpu" "$out/analysis"
    exit ;;
 post)
    env_for "$out"
    python -m experiments.E021.post E021 "$2" "$out/analysis"
    exit ;;
 case|current|red) export UV_OFFLINE=1 PIP_NO_INDEX=1 ;;
 *) exit 2 ;;
esac
git merge-base --is-ancestor "$base" "$head"
test "$(git rev-parse "$base^{tree}")" = 229b768dcffb9843036212ea25759bb150d5a5fa
git diff --exit-code b60a3e736226912a69e281081c9e9aa47ebd4c51 HEAD -- experiments/E021/{plan.json,collect.py,protocol.py,metrics.py,live.py,publish.py,reader.py,schedule.py,route.py,mapping.py} docs/tasks/SpecSim-E021.md
git diff --exit-code 65d7e847d059ab3228121ec1ba3dfa95b3f84fa6 HEAD -- results/E021/{cpu,acquisition.json}
if [[ "$mode" != current ]];then
    env_for "$out"
    if [[ "$mode" = red ]];then python -m experiments.E021.red;exit;fi
    python -m pytest -q -W error tests/test_e021_*.py
    python -m experiments.E021.case
    python -m experiments.E021.release "$out/data"
    exit
fi
one() (
    export PYTHONHASHSEED=$1
    dir="$out/$1"
    mkdir -p "$dir/scratch"
    git clone --local -q --no-checkout "$root" "$dir/source"
    cd "$dir/source"
    git switch -q --detach "$head"
    test -z "$(git status --porcelain)"
    export TMPDIR="$dir/scratch"
    env_for "$dir"
    (python -m experiments.E021.case && python -m experiments.E021.release "$dir/data" && python -m experiments.E020.release "$dir/E020") >"$dir/rebuild.log" 2>&1 & pid=$!
    python -m pytest -q -W error -rA -o tmp_path_retention_policy=failed >"$dir/tests.log" || { tail -30 "$dir/tests.log";wait "$pid";exit 1; }
    tail -1 "$dir/tests.log"
    python -S -m experiments.E021.history "$dir/tests.log"
    wait "$pid" || { tail -25 "$dir/rebuild.log";exit 1; }
    cat "$dir/rebuild.log"
    test -z "$(git status --porcelain)"
    echo "Complete $1"
)
for seed in 51503 92761;do
    echo "Start $seed"
    one "$seed"
    # Only generated, clean scratch clones. Keep logs and both result sets.
    python_tmp="$out/$seed/env/bin/python"
    "$python_tmp" - "$out/$seed" <<'PY'
import sys,shutil
from pathlib import Path
here=Path(sys.argv[1])
assert (here/"source/.git").is_dir() and (here/"tests.log").is_file()
for k in ("source","scratch","env"):shutil.rmtree(here/k)
PY
done
for sub in data E020;do diff -qr "$out/51503/$sub" "$out/92761/$sub";done
echo "Verified $head 51503 92761 identical E020 E021"
