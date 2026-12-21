#!/usr/bin/env bash
# Run using the active locked interpreter. Regenerate with the current code and audit the original index in a detached checkout.
set -euo pipefail
cd "$(dirname "$0")/../.."
base=8e012d1d400889e60c473e2e97892a833aa1bdcc
dir=$1
mkdir "$dir"
dir=$(cd "$dir" && pwd)
dest="$dir/formal"
mkdir "$dest"
git clone -q --local --no-checkout . "$dir/base"
git -C "$dir/base" switch -q --detach "$base"
if [[ $# -eq 2 ]];then previous=$2;else
    previous="$dir/previous"
    python -m experiments.E014.matrix "$previous"
fi
python -S -m experiments.E015.authorities "$dest"
python -m experiments.E015.bounds "$dest" | cmp - results/E015/b-run.txt
python -m experiments.E015.training "$dest"
python -m experiments.E015.matrix "$dest" "$previous" |cmp - results/E015/c-run.txt
{ python -S -m experiments.E015.audit "$dest";python -S -m experiments.E015.event_check "$dest"; } |tee "$dir/check"
cmp "$dir/check" results/E015/d-run.txt
(cd "$dir/base" && python -S -m experiments.E015.release "$dest")
