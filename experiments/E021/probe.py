"""Baseline-only mutations on disposable copies. No model access."""

import gzip, json, shutil, tempfile
from pathlib import Path
from experiments.E020.actual import FLOW, snapshot
from experiments.E020.analysis import report, score
from experiments.E013.work import read


def change(z, tag):
    x = next(r for r in z["runs"] if (r["flow"], r["arm"], r["rep"]) == ("N01", "IT", 0))
    if tag == "output":
        o = x["rounds"][16]
        assert o["v"]["pred"] == o["out"] == [[873]] and x["tokens"]["N01C"][-1] == 873
        o["v"]["pred"][0][0] = o["out"][0][0] = x["tokens"]["N01C"][-1] = 874
    if tag == "zero":
        d = z["runs"][1]["rounds"][-1]["d"]
        assert d["edges"] == [[[15, 309666], [13, 150356]]]
        d["edges"] = [[[15, 0], [13, 0]]]
    if tag == "rep":
        x["rep"] = 1
    if tag == "flow":
        x["flow"] = "N02"
    if tag == "time":
        x["origin"] = x["end"]
    if tag == "bool":
        x["rounds"][0]["v"]["ns"]["calls"] = True
    if tag == "extra":
        x["unpriced"] = 1


def copy(folder, tag):
    root = folder / "cpu"
    shutil.copytree(FLOW / "cpu", root)
    p = root / "20001.gz"
    if tag == "missing":
        p.unlink()
        return root
    z = read(p)[0]
    change(z, tag)
    text = json.dumps(z, separators=(",", ":"))
    if tag in ("first", "last", "same", "nan", "infinite"):
        pos = text.index('"total":')
        n = text[pos:].split(",", 1)[0].split("}")[0]
        item = {
            "first": '"total":0,' + n,
            "last": n + ',"total":0',
            "same": n + "," + n,
            "nan": '"total":NaN',
            "infinite": '"total":1e999',
        }[tag]
        text = text.replace(n, item, 1)
    if tag == "top":
        text = '{"seed":20001,' + text[1:]
    if tag == "line":
        text += "\n" + text
    p.write_bytes(gzip.compress((text + "\n").encode(), mtime=0))
    return root


if __name__ == "__main__":
    for tag in ("ok", "output", "first", "same", "zero"):
        with tempfile.TemporaryDirectory() as d:
            root = copy(Path(d), tag)
            try:
                records = list(snapshot(root, False))
                errors = [t for z, recs in records for rec in recs for t in rec["bad"] if t[2] != "ppm"]
                print(
                    tag,
                    "internal",
                    errors[:2],
                    "bench deltas",
                    [str(u["deploy"]["P0/2/all"]["delta"]) for u in report(root, Path(d))],
                )
            except ValueError as e:
                print(tag, "rejected", str(e)[:120])
    for t in [[9, 4, 3], [1, 3, 4]]:
        obj = score([[1, 4, 3]], [t], ["A", "L", "IT"])
        print(t, "hits", obj["hits"], "local", obj["local"], "arm_hits", obj.get("arm_hits"))
