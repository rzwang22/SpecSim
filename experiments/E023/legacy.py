"""E022 adapter. Never change the E022 SHA contract or the inherited validators."""

from pathlib import Path
import sys, subprocess
from .integrity import BASE, check, same, sha, decode, exact, one, publish, identity, bound
from experiments.E022.independent import independent
from experiments.E022.format import ROOT as OLD
from experiments.E022.audit import audit


def records(folder):
    seq = []
    for sess in independent():
        s = sess["session"]
        for p in sess["blocks"]:
            z = one(folder / f"s{s}" / (str(p["seed"]) + ".gz"))
            same([z["session"], z["seed"]], [s, p["seed"]], "block")
            for j, r in enumerate(z["runs"]):
                x = identity("E022", s, p, j, r["category"], r["arm"], r["body"]["rep"])
                same(
                    [r["uid"], r["table"], r["chosen"]],
                    [[s, p["seed"], z["attempt"], j], x["mapping"], x["rule"]],
                    "source",
                )
                seq.append(dict(x, price=r["window"][-1] - r["window"][0]))
    return seq


def verdict(data):
    from experiments.E022.analysis import contrasts
    from fractions import Fraction

    bound(data, independent(), "E022")
    entries = []
    cursor = iter(data)
    for sess in independent():
        for p in sess["blocks"]:
            c = {}
            for _ in p["order"]:
                x = next(cursor)
                row = c.setdefault(x["flow"], {})
                a = x["role"]
                row[a] = row.get(a, 0) + Fraction(x["price"], 2)
            entries.append(dict(contrasts(c, p["tables"]), b=p["seed"], session=sess["session"]))
    return blocks(entries, True)


def blocks(items, comparable):
    from experiments.E022.analysis import verdict as compute

    same(
        [[x["session"], x["b"]] for x in items],
        [[s["session"], b["seed"]] for s in independent() for b in s["blocks"]],
        "ordered block identity",
    )
    return compute(items, comparable)


def verify(out, folder=OLD / "cpu", formal=True):
    for key, n in (("matched", 896), ("work", 116830), ("mirror", 116830)):
        for row in exact(out / (key + ".gz"), n, list):
            check(bool(row), key)
    audit(folder, out, formal)


def post(folder, out):
    from experiments.E022.post import status

    def run(tmp):
        for s in independent():
            base = folder / ("s" + str(s["session"]))
            for name in ["launch", "env", "end", "warm"] + [str(p["seed"]) for p in s["blocks"]]:
                for _ in exact(base / (name + ".gz"), 8 if name == "warm" else 1):
                    pass
        status(folder, tmp / "result")
        scratch = tmp / "result"
        for p in scratch.iterdir():
            p.rename(tmp / p.name)
        scratch.rmdir()
        r = decode((tmp / "summary.json").read_bytes())
        check(r["status"] in ("complete", "incomparable"), r.get("error"))
        if r["status"] == "complete":
            q = verdict(records(folder))
            same([r["J"], r["G"]], list(map(str, [q["J"], q["G"]])), "paired")
        return r

    return publish(out, run, lambda tmp: verify(tmp, folder, False))


def gate(out):
    from experiments.E022.release import products

    manifest = decode(subprocess.check_output(["git", "show", BASE + ":results/E022/delivery.json"]))
    check(
        (OLD / "delivery.json").read_bytes()
        == subprocess.check_output(["git", "show", BASE + ":results/E022/delivery.json"]),
        "receipt",
    )
    files = set(
        subprocess.check_output(
            ["git", "diff", "--name-only", "81b5e85bd1000fc51bb75b0d865bb22401a355cf", BASE], text=True
        ).splitlines()
    ) - {"results/E022/delivery.json"}
    check(files == set(manifest["sha256"]) and len(files) == manifest["files"] == 170, "coverage")
    for k, h in manifest["sha256"].items():
        check(sha(Path(k)) == h, k)
    same(products(out), decode((OLD / "business.json").read_bytes()), "stable")
    verify(out / "post")
    runs = records(OLD / "cpu")
    v = verdict(runs)
    calls = list(exact(out / "simulation.gz", 472, list))
    print(
        "receipt",
        len(files),
        "cpu",
        len(list((OLD / "cpu").glob("*/*.gz"))),
        "runs",
        len(runs),
        "pairs",
        len((out / "post/paired.tsv").read_text().splitlines()) - 1,
        "summaries",
        len(decode((out / "post/harm.json").read_bytes())["occurrences"]),
    )
    print(
        "simulation",
        len(calls),
        sum(x[1][2] for x in calls),
        sum(x[1][3] for x in calls),
        "J",
        v["J"],
        "G",
        v["G"],
    )


if __name__ == "__main__":
    if len(sys.argv) == 2:
        gate(Path(sys.argv[1]))
    else:
        q = post(Path(sys.argv[1]), Path(sys.argv[2]))
        print(q["status"])
        sys.exit(0 if q["status"] == "complete" else 2)
