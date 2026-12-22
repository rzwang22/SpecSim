"""Weightless quick handoff across the audited boundaries."""

from experiments.E013.work import read, sha
from experiments.E018.event_check import inspect
from .release import ROOT, EXAMPLES, bridge
from .reference import verify
from .engine import old_prices, trial, NEW, label
from .bench import actual
from .cpu import validate
from .snapshot import expand


def run():
    fresh, diag, _ = validate(
        read(ROOT / "work.gz")[0], read(ROOT / "prediction.gz"), expand(ROOT / "cpu.gz")
    )
    assert fresh == actual() and [diag] == read(ROOT / "numeric.gz")
    assert bridge() == [192, 192, 9, 183, 5, 103]
    ledger = {}
    prices = {**old_prices(), **{b: z["ticks"] for b, z in fresh.items()}}
    import json

    idx = json.loads((ROOT / "index.json").read_bytes())
    for k, h in idx["inputs"].items():
        assert sha(ROOT / k) == h
    for k in EXAMPLES:
        assert sha(ROOT / k) == idx["examples"][k]
        x = read(ROOT / k)[0]
        q = x["events"][0]["case_id"]
        assert inspect(x, ledger) == verify(q, x, prices.get(int(q.split("-")[2])))
    for b in NEW:
        for a in ("A", "L", "IT"):
            x, z = trial("N01", a, b, 0, prices.get(b))
            assert inspect(x, ledger) == verify(label("N01", a, b, 0), x, prices.get(b)) == z
    for ids, t, goal in [
        ("12345674", 0, [-1625, 471, 1252, 1260]),
        ("12345678", 750, [-2340, 453, 1351, 1182]),
        ("8", 1700, [-588, 94, 438, 226]),
    ]:
        values = []
        for b in (0, 18001, 18002, 18003):
            total = 0
            for i in ids:
                for a in ("IT", "L"):
                    x, z = trial("S0" + i, a, b, t, prices.get(b))
                    assert inspect(x, ledger) == verify(label("S0" + i, a, b, t), x, prices.get(b)) == z
                    total += z["ticks"] * (1 if a == "IT" else -1)
            values.append(total)
        assert goal == values
        print(ids, t, values)
    print("8 examples, AR shortfall 103, CPU and N01 verified")


if __name__ == "__main__":
    run()
