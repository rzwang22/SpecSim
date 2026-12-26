"""Exercise the unmodified E024 checkout with disposable inputs."""

import os, shutil, tempfile
from unittest.mock import patch
from pathlib import Path
from copy import deepcopy
from experiments.E013.work import save
from experiments.E023.integrity import exact, one
from experiments.E024 import post, protocol, reader, oracle


def main(root):
    raw = root / "incoming"
    shutil.copytree(protocol.ROOT / "cpu", raw)
    path = raw / "s1/end.gz"
    x = one(path)
    print(
        "end1 start2 end2", x["end"], one(raw / "s2/launch.gz")["start"], one(raw / "s2/end.gz")["end"]
    )
    x["end"] = one(raw / "s2/end.gz")["end"] + 1
    path.unlink()
    save(path, [x])
    for label in ["sealed", "new"]:
        r = post.post(raw, root / label, label == "sealed")
        print(label, r["status"], r.get("primary"), r.get("error"))
    z = one(raw / "s1/24001.gz")
    p = next(exact(protocol.ROOT / "schedule.gz"))["blocks"][0]
    for k in (-1, 2):
        item = deepcopy(z["runs"][0])
        b = item["body"]
        at = b["rounds"][k]["end"] + int(k < 0)
        b["idle"] = [[at, at + 1]]
        for side in (reader, oracle):
            try:
                side.inspect_run(item, p["order"][0], p, item["uid"], [0] * 3, z["den"], False)
            except ValueError as e:
                print(side.__name__, str(e))

    def write(d):
        for j in range(4):
            (d / str(j)).write_text("ok")
        return dict(status="complete", primary=7)

    def verify(d):
        assert len(list(d.iterdir())) == 4

    move = os.replace
    n = 0

    def fail(a, b):
        nonlocal n
        n += 1
        if n == 2:
            raise OSError("injected")
        move(a, b)

    out = root / "broken"
    with patch("os.replace", fail):
        try:
            post.transact(out, write, verify)
        except OSError as e:
            print(
                type(e).__name__,
                len(list(out.iterdir())),
                "files; summary",
                (out / "summary.json").exists(),
            )
    try:
        post.transact(out, write, verify)
    except OSError as e:
        print("retry", type(e).__name__)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        main(Path(d).resolve())
