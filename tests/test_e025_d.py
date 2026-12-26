from copy import deepcopy
from pathlib import Path
import pytest
from experiments.E025 import origin, post, audit
from experiments.E023.integrity import one, exact, decode

CPU = origin.ROOT / "cpu"


@pytest.mark.parametrize("side", [post, audit])
@pytest.mark.parametrize(
    "damage",
    [
        "next",
        "second",
        "layer",
        "parent",
        "position",
        "mask",
        "pmax",
        "retire",
        "initial",
        "producer",
        "arm",
        "clock",
        "duration",
        "prediction",
        "duplicate",
        "shift",
        "no_overwrite",
        "projection",
        "written",
        "version",
    ],
)
def test_observations(side, damage, monkeypatch):
    seen = []

    def inject(p, *args, **kwargs):
        def alter(x):
            rounds = x["rounds"]
            if damage == "initial":
                rounds.pop(0)
            if damage == "arm":
                x["arm"] = "U"
            if damage == "clock":
                rounds[1]["window"] = rounds[0]["window"]
            if damage == "duration":
                rounds[0]["fwd"][-1] += 10**11
            if damage == "producer":
                rounds[0]["signature"] = "f" * 64
            if damage == "version":
                rounds[9]["versions"].reverse()
            if damage == "prediction":
                rounds[0]["pred"][0][0] += 1
            if damage == "shift":
                rounds[2]["c"][0] -= 1
            if damage == "next":
                rounds[1]["proof"]["kv"][0]["rows"][1][0] = rounds[1]["proof"]["kv"][1]["rows"][1][0]
            if damage == "layer":
                rounds[1]["proof"]["kv"][0]["rows"][0].reverse()
            if damage == "pmax":
                rounds[1]["proof"]["pos"][0][0] = rounds[1]["p"]
            if damage == "duplicate":
                rounds.insert(1, deepcopy(rounds[0]))
            if damage == "retire":
                rounds[9]["members"][1] = rounds[8]["members"][1]
            if damage == "no_overwrite":
                rounds[1]["proof"]["kv"][1]["keep"].append(10)
            if damage == "written":
                rounds[0]["proof"]["kv"][1]["written"].pop()
            if damage == "projection":
                rounds[9]["proof"]["projection"][1] += 1
            if damage == "second":
                z = rounds[9]["proof"]["kv"][1]
                z["keep"][-1] -= 1
                z["written"][-1] = z["rows"][-2]
            if damage == "parent":
                rounds[9]["paths"][1][1].insert(0, 247)
            if damage == "position":
                rounds[9]["proof"]["pos"][1][-1] += 1
            if damage == "mask":
                rounds[9]["proof"]["see"][1][-1].insert(-1, 13)

        for x in exact(p, *args, **kwargs):
            if p == CPU / "s0/runs.gz" and [x["flow"], x["rule"], x["arm"]] == ["1111", "L", "K"]:
                seen.append(True)
                alter(x)
            yield x

    monkeypatch.setattr(side, "exact", inject)
    with pytest.raises(ValueError):
        post.read(CPU) if side == post else audit.rebuild(CPU, "new")
    assert seen == [True]


@pytest.mark.parametrize("side", [post, audit])
def test_mirror_duplicate(side, monkeypatch):
    seen = []

    def dup(p, *a, **kw):
        orig = None
        for j, x in enumerate(exact(p, *a, **kw)):
            if p == CPU / "s1/runs.gz":
                if j == 1:
                    orig = x
                if j == 2:
                    seen.append(True)
                    x["window"] = orig["window"]
                    x["rounds"] = orig["rounds"]
            yield x

    monkeypatch.setattr(side, "exact", dup)
    with pytest.raises(ValueError):
        post.read(CPU) if side == post else audit.rebuild(CPU, "new")
    assert seen


def test_full():
    from experiments.E025.release import inspect

    inspect()


@pytest.mark.parametrize("damage", ["whole", "net", "faster", "flow", "round", "s", "m", "arm", "none"])
def test_views(damage):
    from experiments.E025.views import render, validate

    x = render(origin.ROOT)
    row = x["L"]["worst"]
    if damage == "none":
        validate(origin.ROOT, x)
        return
    if damage == "arm":
        del x["IT"]
    elif damage == "faster":
        x["A"]["all"]["net_fast_total_slow"] += 1
    elif damage == "whole":
        x["L"]["all"]["wall_ns"] += 1
    elif damage == "net":
        x["IT"]["all"]["net_ns"] += 1
    else:
        row[damage] = None
    with pytest.raises(ValueError):
        validate(origin.ROOT, x)


@pytest.mark.parametrize("damage", ["total", "rate", "extra", "mirror", "receipt", "per_pair", "count"])
def test_from_raw(tmp_path, damage):
    # Derived-only damage with the actual immutable CPU inputs.
    import shutil
    from experiments.E023.integrity import wire
    from experiments.E013.work import save
    from experiments.E025.release import verify_tables

    for k in ("metrics.json", "pairs.gz", "summary.json"):
        shutil.copyfile(origin.ROOT / k, tmp_path / k)
    met = tmp_path / "metrics.json"
    z = decode(met.read_bytes())
    if damage == "total":
        z["primary"] = "0"
    if damage == "rate":
        z["arms"]["L"]["ratio"] = "1"
    if damage == "extra":
        z["extra"].append("0")
    if damage == "mirror":
        z["arms"]["A"]["mirror"].pop()
    if damage == "receipt":
        r = tmp_path / "summary.json"
        receipt = decode(r.read_bytes())
        receipt["primary"] = None
        r.write_bytes(wire(receipt))
    met.write_bytes(wire(z) + b"\n")
    if damage in ("per_pair", "count"):
        p = tmp_path / "pairs.gz"
        rows = list(exact(p, typ=list))
        if damage == "count":
            rows.pop()
        else:
            rows[0][-1] += 1
        p.unlink()
        save(p, rows)
    with pytest.raises(ValueError):
        verify_tables(CPU, tmp_path)


def test_target_lifetime():
    from experiments.E025.extra import sweep

    sweep()
