#!/usr/bin/env bash
# From a checkout or the unzipped review package. Leave every run available.
set -euo pipefail
base=e67fcf727075eadf5a12f6304af6ff2014478092
prior=7c889e6b15faedddb63042b9cc991eefd40c100f
out=$(mktemp -d)
echo "Reproduction directory $out"
if [ -e .git ] && git cat-file -e "$base^{commit}" 2>/dev/null && git cat-file -e "$prior^{commit}" 2>/dev/null; then
  git diff --exit-code "$base" HEAD -- results/E001 results/E001-R1 results/E002 results/E003 results/E003-R1 results/E003.5
  git archive "$base" specsim results | tar -xf - -C "$out"
  reference="$out/results"
  old="$out"
  legacy="$out/prior"
  mkdir "$legacy"
  git archive "$prior" specsim | tar -xf - -C "$legacy"
else
  reference=results
  old=baseline-e004
  legacy=baseline
fi
if [ ! -f "$old/specsim/engine.py" ] || [ ! -f "$legacy/specsim/engine.py" ]; then
  echo "Use a full clone or the review package to rerun both pre-fix probes" >&2
  exit 1
fi

for seed in 41953 83591; do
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
    PYTHONPATH="$legacy" python tests/e035_probe.py | cmp - "$reference/E003.5/before.jsonl"
    PYTHONPATH=. python tests/e035_probe.py | cmp - "$reference/E003.5/after.jsonl"
    python -m specsim.e035 --config experiments/E003.5/cases.json --output-dir "$dest/E003.5"
    for file in events.jsonl works.csv nodes.csv rounds.csv requests.csv; do
      cmp "$reference/E003.5/$file" "$dest/E003.5/$file"
    done
    PYTHONPATH="$old" python tests/e004_probe.py | cmp - results/E004/a0-before.jsonl
    PYTHONPATH=. python tests/e004_probe.py | cmp - results/E004/a0-after.jsonl
    python -m specsim.e004 --config experiments/E004/cases.json --output-dir "$dest/E004"
    for file in events.jsonl registrations.jsonl works.csv steps.csv requests.csv summary.csv; do
      cmp "results/E004/$file" "$dest/E004/$file"
      cmp "$out/41953/E004/$file" "$dest/E004/$file"
    done
    echo "Seed $seed matched all 18 historical files, both A0 probes and 6 new stable files"
  )
done
