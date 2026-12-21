"""Final release check from a fresh offline reconstruction. Standard library only."""

import csv
import gzip
import json
import re
import subprocess
import sys
from collections import defaultdict
from hashlib import sha256
from pathlib import Path

ARCHIVE = Path("results/E012")


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def listing(root):
    return {p.relative_to(root) for p in root.rglob("*") if p.is_file()}


def check_delivery(raw,truth,limit):
    def require(cond):
        if not cond:
            raise ValueError("invalid delivery")
    def key(r):return r["case_id"],r["request_id"]
    def rows(name):
        with (raw/(name+".csv")).open()as f:yield from csv.DictReader(f)
    tokens=defaultdict(list)
    for r in rows("tokens"):
        seq=tokens[key(r)]
        require(len(seq)==int(r["position"]) and len(r["token"])==1)
        seq.append((r["token"],int(r["t_us"])))
    positions=defaultdict(list)
    for r in rows("slo_tokens"):
        times=positions[key(r)]
        require(len(times)+1==int(r["j"]))
        times.append(int(r["delivered_us"]))
    seen=set()
    for r in rows("requests"):
        k=key(r)
        require(k not in seen and k in tokens and k in positions)
        seen.add(k)
        ids=truth[k[1]]
        n=ids.index(0)+1 if 0 in ids else limit
        require(n==len(ids)<=limit and int(r["limit"])==limit)
        expected="".join(chr(983040+i) if i else "␃" for i in ids)
        require(expected==r["output"]=="".join(v for v,_ in tokens[k]))
        require(r["stop_reason"]==("eos" if ids[-1]==0 else "limit"))
        times=positions[k]
        require(times==[t for _,t in tokens[k]]==sorted(times))
        require(int(r["arrival_us"])<=times[0]==int(r["first_commit_us"]) and times[-1]==int(r["stop_us"]))
    require(seen==tokens.keys()==positions.keys() and seen)


def people(matrix, published, *, truth=None, full=True):
    """Rebuild service sets directly from timestamped positions, retaining ties."""
    delivered = defaultdict(lambda: defaultdict(list))
    plan = json.loads(Path("experiments/E012/plan.json").read_bytes())
    if truth is None:
        with gzip.open(ARCHIVE/"trace/targets.jsonl.gz","rt")as f:
            truth={t["id"]:t["tokens"] for t in map(json.loads,f)}
    for trace in sorted(matrix.glob("*/*/raw/tokens.csv")):
        check_delivery(trace.parent,truth,plan["limit"])
        variant = trace.parents[2].name
        with trace.open(newline="") as f:
            for r in csv.DictReader(f):
                times = delivered[variant, r["case_id"]][r["request_id"]]
                assert int(r["position"]) == len(times)
                times.append(int(r["t_us"]))

    def records(name):
        with gzip.open(published / (name + ".csv.gz"), "rt", newline="") as f:
            yield from csv.DictReader(f)

    counts = {}
    for r in records("runs"):
        k = r["study"], r["case_id"]
        assert k not in counts and k in delivered
        group = delivered[k]
        assert sorted(group) == [r["flow"] + ch for ch in "ABCD"]
        ok = set()
        for i, who in enumerate(sorted(group)):
            times = group[who]
            first, period = plan["objectives"][r["objective"]][i]
            arrival = plan["arrival_us"][i]
            assert len(times) == len(truth[who])
            if all(t <= arrival + first + j * period for j, t in enumerate(times)):
                ok.add(who)
        assert sorted(ok) == json.loads(r["ok"]) and len(ok) == int(r["passed"])
        counts[k] = ok
    if not full:
        assert counts.keys()==delivered.keys()
        return
    assert len(counts) == 960 and len(delivered) == 1024
    for variant, case in delivered.keys() - counts.keys():
        assert "ar_single" in case and variant in ("rank", "positive")
        assert delivered[variant, case] == delivered["prob", case]
    for name, n in (("contrasts", 960), ("scores", 288)):
        rows = list(records(name))
        assert len(rows) == n
        for r in rows:
            a = counts[r["variant"], r["case_id"]]
            b = counts[r["ref_variant"], r["reference"]]
            assert sorted(a - b) == json.loads(r["rescued"]) and sorted(b - a) == json.loads(r["lost"])
            assert len(a) - len(b) == int(r["delta"])


def verify(run):
    if not __debug__:
        raise RuntimeError("run without optimization")
    index = json.loads((ARCHIVE / "index.json").read_bytes())
    generated = index["code_sha"]
    commit = git("-C", str(run / "source"), "rev-parse", "HEAD")
    for rev in (commit, "HEAD"):
        git("merge-base", "--is-ancestor", generated, rev)
        git(
            "diff",
            "--exit-code",
            generated,
            rev,
            "--",
            "specsim",
            "tests",
            "experiments",
            ":!experiments/E012/verify.py",
            ":!experiments/E012/report.py",
            "requirements.lock",
            "pyproject.toml",
        )
    for path, rec in index["files"].items():
        file = Path(path)
        assert file.stat().st_size == rec["bytes"] and digest(file) == rec["sha256"], path
    pub = run / "published"
    assert listing(pub) == listing(ARCHIVE / "published")
    for f in listing(pub):
        assert (pub / f).read_bytes() == (ARCHIVE / "published" / f).read_bytes(), f
    assert (run / "integer.json").read_bytes() == (pub / "integer.json").read_bytes()
    tables = subprocess.check_output([sys.executable, "-S", "experiments/E012/report.py", str(pub)])
    assert tables == Path("reports/E012-tables.md").read_bytes()
    expected = index["verification"]
    log = (run / "tests.log").read_text().splitlines()[-1]
    assert re.match(str(expected["passed"]) + r" passed in ", log), log
    assert run.name in expected["seeds"]
    ledger = json.loads((pub / "ledger.json").read_bytes())
    matrix = run / "matrix"
    assert len(ledger) == 24 and set(ledger) == {str(p.relative_to(matrix)) for p in matrix.glob("*/*")}
    for name, rec in ledger.items():
        raw = matrix / name / "raw"
        m = json.loads((raw / "manifest.json").read_bytes())
        assert m["code_sha"] == commit and m["dirty"] is False and m["pythonhashseed"] == run.name
        assert m["dependencies"] == expected["dependencies"] and m["python"] == expected["python"]
        assert {k: m[k] for k in rec} == rec and digest(raw.parent / "input.json") == rec["input_sha256"]
        assert len(rec["sha256"]) == 28 and listing(raw) == {
            Path(p) for p in [*rec["sha256"], "manifest.json"]
        }
        for file, sha in rec["sha256"].items():
            assert digest(raw / file) == sha, (name, file)
    people(matrix, pub)
    print("Release verified", run.name, commit, "24 inputs, 672 business files, 960 trials + 64 audit AR")


if __name__ == "__main__":
    verify(Path(sys.argv[1]).resolve())
