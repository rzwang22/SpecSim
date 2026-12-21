"""Counterfactual pricing audit against every frozen C3 event and physical start."""

from copy import deepcopy
from hashlib import sha256
from .fit import load, fit, prices
from .online import design
from .work import DATA, canonical
from specsim.batch_stats import encode
from specsim.forest_plan import normalize, plans
from specsim.online import simulate
import json


def audit():
    data = load()
    other = deepcopy(data)
    for k, r in other.items():
        if k.startswith("hold/"):
            for times in r["values"].values():
                for col in times:
                    if not col.endswith(("calls", "head")):
                        times[col] *= 101
    assert prices(data) == prices(other)
    for weight in (False, True):
        assert fit(data, weight) == fit(other, weight)
    expected = json.loads((DATA / "priced/ledgers.json").read_bytes())
    for label, quote in prices(other).items():
        doc = design(quote["D_tick"], quote["V_tick"], 1000, 7, ["equal", "tiered"])
        h = sha256()
        g = sha256()
        count = 0
        for tag, spec in plans(normalize(canonical(doc))):
            calls = []
            events = simulate(**spec, registrations=calls)
            for event in events:
                h.update((encode(event) + "\n").encode())
            for n, job in enumerate(calls, 1):
                g.update((encode(dict(job, case_id=tag["case_id"], seq=n)) + "\n").encode())
            count += 1
        assert h.hexdigest() == expected[label]["sha256"]["events.jsonl"]
        assert g.hexdigest() == expected[label]["sha256"]["registrations.jsonl"]
        print(label, count, quote["D_tick"], h.hexdigest(), g.hexdigest())


if __name__ == "__main__":
    audit()
