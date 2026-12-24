"""Reproduce the four boundary failures using the old public API and disposable copies."""

import gzip, json, shutil, subprocess, sys, tempfile
from fractions import Fraction
from pathlib import Path
from experiments.E022 import audit
from experiments.E022.format import sha, ROOT
from experiments.E022.independent import independent

BAD = bytes.fromhex("1f8b08000000000002ff07" + "00" * 10)


def hide(other):
    def pick(f, read):
        rule = read(f)
        try:
            read(other)
        except ValueError:
            pass
        return rule

    return pick


def damage(path):
    path.mkdir()
    for p in (ROOT / "cpu").glob("*/*"):
        target = path / p.relative_to(ROOT / "cpu")
        target.parent.mkdir(exist_ok=True)
        if target.relative_to(path).as_posix() == "s1/launch.gz":
            target.write_bytes(BAD)
        else:
            target.symlink_to(p.resolve())


def old():
    from experiments.E022 import analysis, entry

    table = entry.Table(independent()[0]["blocks"][0]["tables"]["H"])
    for other in ("N01", "N02"):
        print("caught second", other, entry.bind("N01", table, lambda: 0, hide(other)), flush=True)
    panels = []
    rows = (ROOT / "paired.tsv").read_text().splitlines()[1:]
    for sess in independent():
        for spec in sess["blocks"]:
            c = {}
            for _ in range(8):
                line = rows.pop(0).split("\t")
                c[line[3]] = dict(zip("ILHQ", map(Fraction, line[6:10])))
            panels.append(analysis.contrasts(c, spec["tables"]))
    for label in ("original", "missing 22001"):
        r = analysis.verdict(panels, True)
        print(label, r["status"], r["J"])
        panels[0] = panels[1]
    with tempfile.TemporaryDirectory() as d:
        d = Path(d)
        damage(d / "bad")
        cmd = [sys.executable, "-m", "experiments.E022.post", str(d / "bad"), str(d / "out")]
        z = subprocess.run(cmd, capture_output=True, text=True)
        print(
            "bad gzip",
            z.returncode,
            "summary:",
            (d / "out/summary.json").exists(),
            z.stderr.splitlines()[-1],
        )


def tails(path, strict=False):
    gold = json.loads((ROOT / "business.json").read_bytes())["sha256"]
    names = ["work", "mirror", "matched"]
    for ks in [[n] for n in names] + [names]:
        with tempfile.TemporaryDirectory() as t:
            copied = Path(t) / "post"
            shutil.copytree(path, copied)
            for n in ks:
                with gzip.open(copied / (n + ".gz"), "ab") as fp:
                    fp.write(b'null\n{"bogus":1}\n')
            check = all(sha(p) == gold["post/" + p.name] for p in copied.iterdir())
            if strict:
                from .legacy import verify

                try:
                    verify(copied)
                except ValueError as err:
                    print("+".join(ks), "new rejected", str(err)[:100], flush=True)
                else:
                    raise ValueError("tail accepted")
            else:
                audit.audit(ROOT / "cpu", copied)
                print("+".join(ks), "old accepted", "published hashes", check, flush=True)


if __name__ == "__main__":
    if len(sys.argv) == 1:
        old()
    else:
        tails(Path(sys.argv[1]), "--strict" in sys.argv)
