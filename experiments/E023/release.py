"""Regeneration from Git and compressed raw CPU data. Never calls a model."""

from pathlib import Path
import sys, subprocess
from .integrity import ROOT, sha, same, check, decode, digest, one
from .audit import verify_objects, verify_measures, estimates
from . import route, population, examples, plan, post, acceptance
from .protocol import checked
from .integrity import exact
from .analysis import primary


def independent(module, *args):
    subprocess.run([sys.executable, "-S", "-m", "experiments.E023." + module, *args], check=True)


def inventory(sets):
    index = {
        label + "/" + str(p.relative_to(d)): sha(p)
        for label, d in sets.items()
        for p in sorted(d.rglob("*"))
        if p.is_file()
    }
    return dict(files=len(index), collection=digest(index), sha256=index)


def finish(cpu, out, formal=False):
    def validate(d):
        independent("audit", cpu, d, *(["--formal"] if formal else []))

    r = post.post(cpu, out, validate, formal)
    if r["status"] == "incomparable":
        validate(out)
    check(r["status"] == "complete", f"{out}/summary.json {str(r)[:210]}")
    # publish() stores the receipt compactly. Restore E013.dump's archival layout
    # only on success, after checking the immutable field projection.
    from experiments.E013.work import dump

    path = out / "summary.json"
    same(decode(path.read_bytes()), r, "transaction")
    tmp = out / "verified.tmp"
    dump(tmp, r)
    tmp.replace(path)
    return r


def quick():
    verify_objects()
    checked()
    acceptance.population(ROOT)
    for name in sorted((ROOT / "events").glob("*.gz")):
        f, rule = name.stem.split("-")
        raw = one(name)
        same(population.run(f, rule, name.stem)[0], raw, name.stem)
    rows = list(exact(ROOT / "prices.gz", 5888))
    m = decode((ROOT / "summary.json").read_bytes())["performance"]
    verify_measures(m, estimates(rows))
    same(str(primary(rows)["G"]), m["main"]["G"], "primary")
    print("checked 92, mirrored 5888, G", m["main"]["G"])


def release(out):
    verify_objects()
    e = out / "enumerated"
    population.generate(e)
    acceptance.population(e)
    independent("reference", e)
    examples.examples(e)
    plan.write(e)
    route.matrix(out / "sim")
    independent("order", out / "sim")
    finish(ROOT / "cpu", out / "measured", True)
    from .views import charts

    for key, body in charts(out / "measured")[1].items():
        same((ROOT / key).read_text(), body, key)
    inv = inventory({k: out / k for k in ("enumerated", "sim", "measured")})
    for name, h in inv["sha256"].items():
        p = ROOT / Path(name).name
        if p.is_file():
            same(sha(p), h, name)
    for sample in (ROOT / "events").glob("*.gz"):
        same(sha(sample), inv["sha256"]["enumerated/raw/" + sample.name], sample.name)
    same(inv, decode((ROOT / "business.json").read_bytes()), "business")
    print("stable", inv["files"], inv["collection"])


if __name__ == "__main__":
    if sys.argv[1] == "case":
        quick()
    elif sys.argv[1] == "post":
        finish(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        release(Path(sys.argv[1]))
