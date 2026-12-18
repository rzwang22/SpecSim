#!/usr/bin/env bash
# From a checkout or the unzipped review package. Leave every run available.
set -euo pipefail
base=7c889e6b15faedddb63042b9cc991eefd40c100f
out=$(mktemp -d)
echo "Reproduction directory $out"
if [ -e .git ] && git cat-file -e "$base^{commit}" 2>/dev/null; then
  git diff --exit-code "$base" HEAD -- results/E001 results/E001-R1 results/E002 results/E003 results/E003-R1
  git archive "$base" specsim results | tar -xf - -C "$out"
  reference="$out/results"
  legacy="$out"
else
  reference=results
  legacy=baseline
fi

for seed in 13579 24680; do
  (
    export PYTHONHASHSEED=$seed
    dest="$out/$seed"
    uv venv --python 3.12.13 "$dest/env"
    source "$dest/env/bin/activate"
    uv pip install --require-hashes -r requirements.lock
    uv pip install --no-deps --no-build-isolation -e .
    uv pip check
    python -m pytest -q -W error
    for n in 001 002 003; do
      python -m "specsim.e$n" --config "experiments/E$n/cases.json" --output-dir "$dest/E$n"
      case "$n" in
        001) set -- events.jsonl summary.csv ;;
        002) set -- events.jsonl rounds.csv requests.csv ;;
        003) set -- events.jsonl windows.csv requests.csv ;;
      esac
      for file in "$@"; do
        cmp "$reference/E$n/$file" "$dest/E$n/$file"
      done
    done
    PYTHONPATH=. python tests/r1_cases.py | cmp - "$reference/E001-R1/after.jsonl"
    PYTHONPATH=. python tests/e003_probe.py | cmp - "$reference/E003/after.jsonl"
    PYTHONPATH=. python tests/e003_r1_cases.py | cmp - "$reference/E003-R1/after.jsonl"
    if [ -f "$legacy/specsim/engine.py" ]; then
      PYTHONPATH="$legacy" python tests/e035_probe.py | cmp - results/E003.5/before.jsonl
    else
      echo "Baseline source unavailable, skipping only the pre-fix probe" >&2
    fi
    PYTHONPATH=. python tests/e035_probe.py | cmp - results/E003.5/after.jsonl
    python -m specsim.e035 --config experiments/E003.5/cases.json --output-dir "$dest/E003.5"
    for file in events.jsonl works.csv nodes.csv rounds.csv requests.csv; do
      cmp "results/E003.5/$file" "$dest/E003.5/$file"
      cmp "$out/13579/E003.5/$file" "$dest/E003.5/$file"
    done
    echo "Seed $seed matched the stable archives"
  )
done
