#!/usr/bin/env bash
# Use the path to this script in a full checkout or unpacked review ZIP.
set -euo pipefail
cd "$(dirname "$0")/../.."
root="$PWD"
base=0fddc7c6275f3491bb6615c597b8dbc8ef6e48bc
export PYTHONNOUSERSITE=1
unset PYTHONPATH
tmp=$(mktemp -d)
driver="$root"
baseline="$root/history-e008/$base/results"
if [[ -e .git ]]; then
    git merge-base --is-ancestor "$base" HEAD
    git diff --exit-code "$base" HEAD -- results ':!results/E008' ':!results/E008-R1' ':!results/E009-A0' \
        tests ':!tests/*e008*.py' ':!tests/test_e009_a0.py' \
        requirements.lock pyproject.toml experiments/E007/cases.json
    git archive "$base" results | tar -xf - -C "$tmp"
    baseline="$tmp/results"
    # Adapt only the old runners' revision guards in a disposable driver.
    # The nested test/experiment sources are clean clones of the unedited commit.
    driver="$tmp/driver"
    git clone --no-local -q --no-checkout . "$driver"
    git -C "$driver" switch --quiet --detach "$(git rev-parse HEAD)"
    python3 -S - "$driver" <<'PY'
import sys
from pathlib import Path
driver=Path(sys.argv[1])
for name in ("E007-R1","E007"):
    p=driver/"experiments"/name/"reproduce.sh"
    s=p.read_text(encoding="utf-8")
    assert s.count(" -- results ")==s.count(" tests '")==1
    s=s.replace(" -- results "," -- results ':!results/E008' ':!results/E008-R1' ':!results/E009-A0' ")
    s=s.replace(" tests '"," tests ':!tests/*e008*.py' ':!tests/test_e009_a0.py' '")
    if name=="E007-R1":
        s=s.replace("specsim experiments/E007/{cases.json,check.py,hindsight.py}","experiments/E007/{cases.json,check.py}")
    else:
        s=s.replace('("006", "007", "007-R1")','("006", "007", "007-R1", "008", "008-R1", "009-A0")')
    p.write_text(s, encoding="utf-8")
PY
fi
bash "$driver/experiments/E007-R1/reproduce.sh" | tee "$tmp/history.log"
out=$(sed -n 's/^Reproduction directory //p' "$tmp/history.log")
test -d "$out/51503/source" && test -d "$out/92761/source"

red() (
    local rev="$1" name="$2" module="$3" rc=0 dst="$stage/$1"
    mkdir "$dst"
    if [[ -e "$root/.git" ]]; then
        git -C "$root" archive "$rev" specsim tests experiments results/E007 results/E008/a0-legacy.jsonl \
            | tar -xf - -C "$dst"
    else
        cp -R "$root/history-e008/$rev/." "$dst/"
        mkdir -p "$dst/results/E008"
        cp -R "$baseline/E007" "$dst/results/"
        cp "$root/results/E008/a0-legacy.jsonl" "$dst/results/E008/"
    fi
    cd "$dst"
    export PYTHONPATH="$purelib" COLUMNS=240
    python -S -m pytest -q -W error --tb=no "tests/test_e008_$module.py" > "$stage/$name.log" || rc=$?
    echo "Historical E008 $name at $rev"
    tail -1 "$stage/$name.log"
    test "$rc" = 1
    sed -En '/^(FAILED|ERROR) /{s/ - .*//;p;}' "$stage/$name.log" > "$stage/$name-failed.txt"
    cmp "$stage/$name-failed.txt" "$root/results/E008/$name-failed.txt"
    case "$name" in
        a0)
            python -S experiments/E007/hindsight.py --config experiments/E008/a0.json | tee "$stage/a0-legacy.jsonl" | cmp - results/E008/a0-legacy.jsonl
            python -S experiments/E008/a0.py | tee "$stage/a0-before.jsonl" | cmp - "$root/results/E008/a0-before.jsonl"
            python -S "$root/experiments/E008/strict_capacity.py" | tee "$stage/a0-strict-before.jsonl" | cmp - "$root/results/E008/a0-strict-before.jsonl"
            # The late, stricter control is additionally run against the original A0 code.
            cp "$root/experiments/E008/strict_capacity.py" experiments/E008/
            cp "$root/tests/test_e008_capacity.py" tests/
            rc=0
            python -S -m pytest -q -W error --tb=no tests/test_e008_capacity.py -k strictly_outside \
                > "$stage/strict.log" || rc=$?
            test "$rc" = 1
            sed -En '/^FAILED /{s/ - .*//;p;}' "$stage/strict.log" | tee "$stage/a0-strict-failed.txt" | cmp - "$root/results/E008/a0-strict-failed.txt" ;;
        a|b|c)
            python -S experiments/E008/probe.py "$name" | tee "$stage/$name-before.jsonl" | cmp - "$root/results/E008/$name-before.jsonl" ;;
    esac
)

groups=(cases budgets edges mixed zero)
run_seed() (
    export PYTHONHASHSEED="$1"
    local stage="$out/$1/e008" purelib
    mkdir "$stage"
    source "$out/$1/env/bin/activate"
    cd "$out/$1/source"
    purelib=$(python -c 'import sysconfig; print(sysconfig.get_path("purelib"))')
    python -c 'import simpy,sys; assert sys.version_info[:3]==(3,12,13) and simpy.__version__=="4.1.2"'
    # Compare each recomputed historical file to the actual E007-R1 Git object bytes.
    python -S - "$baseline" <<'PY'
from pathlib import Path
import sys
from hashlib import sha256
base=Path(sys.argv[1])
for name,expected in [("E004-R1",29),("E005",11),("E006",17),("E007",18),("E007-R1",13)]:
    folder="" if name=="E004-R1" else name
    lines=(base/name/"stable.sha256").read_text().splitlines()
    assert len(lines)==expected
    for line in lines:
        digest,f=line.split()
        original=(base/folder/f).read_bytes()
        if sha256(original).hexdigest()!=digest or (Path("runs")/folder/f).read_bytes()!=original:
            raise ValueError(f"{name} {f}")
print("Baseline object comparison passed for all 88 stable files")
PY
    red bb3f4dc600a9c93a7d576722a1e8490117df947e a0 capacity
    red eb2d468836195b0e5e16a6b94af0109c10b53daa a arrivals
    red e79cc2a643b8a5bf2c2777128ab5de69205efc0f b barrier
    red afb0abb91251cceaec72eadd920883f35974b67d c matrix
    red 67438d66880e53a2d6c7e9f423801003e7abe502 c2 matrix
    red d5ac63ea08b2825d1b4533f1093652a3ef40085c d delivery
    red 63d7afc6acd4ecdbaa36861a31d81facd43c99b1 d2 integrity
    python experiments/E008/a0.py | tee "$stage/a0-after.jsonl" | cmp - results/E008/a0-after.jsonl
    python -S experiments/E008/strict_capacity.py | tee "$stage/a0-strict-after.jsonl" | cmp - results/E008/a0-strict-after.jsonl
    python experiments/E008/a0.py paths | tee "$stage/a0-paths.jsonl" | cmp - results/E008/a0-paths.jsonl
    for probe in a b c; do python experiments/E008/probe.py "$probe" | tee "$stage/$probe-after.jsonl" | cmp - "results/E008/$probe-after.jsonl"; done
    python -S experiments/E008/generate.py "$stage/inputs"
    mkdir runs/E008
    for n in "${groups[@]}"; do
        cfg="experiments/E008/$n.json"
        cmp "$cfg" "$stage/inputs/$n.json"
        dest="runs/E008/$n"
        python -m specsim.e008 --config "$cfg" --output-dir "$dest"
        python -m specsim.e008 --events "$dest/events.jsonl" --output-dir "$stage/replay-$n"
        for f in works steps requests allocations candidates summary quotes tokens intervals; do
            cmp "$dest/$f.csv" "$stage/replay-$n/$f.csv"
        done
        python -S experiments/E008/check.py "$dest" --config "$cfg"
    done
    python -S experiments/E008/compat.py runs/E008/zero > runs/E008/compatibility.json
    python -S experiments/E008/archive.py runs/E008 "$stage/compact"
    if [[ -f "$root/results/E008/stable.sha256" ]]; then
        (cd "$root/results/E008" && shasum -a 256 -c stable.sha256 > "$stage/verified")
        python -S experiments/E008/archive.py --expand "$root/results/E008" "$stage/restored"
        for n in "${groups[@]}"; do
            for f in "$stage/restored/$n/"*; do
                if [[ "$f" == */manifest.json ]]; then
                    cmp "$f" "$stage/compact/$n/manifest.json"
                else
                    cmp "$f" "runs/E008/$n/$(basename "$f")"
                fi
            done
        done
        for f in main-events.jsonl compatibility.json; do cmp "$stage/compact/$f" "$root/results/E008/$f"; done
    else
        for n in "${groups[@]}"; do test ! -e "$root/results/E008/$n"; done
    fi
)
run_seed 51503
run_seed 92761
diff -qr "$out/51503/e008/compact" "$out/92761/e008/compact"
for n in "${groups[@]}"; do
    for f in "$out/51503/source/runs/E008/$n/"*; do
        if [[ "$f" != */manifest.json ]]; then cmp "$f" "$out/92761/source/runs/E008/$n/$(basename "$f")"; fi
    done
done
echo "E008 matched both environments, 88 prior files, 20 forced paths, 5 workloads and all replay tables"
