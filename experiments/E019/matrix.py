"""Re-execution at the frozen tariffs and within-block attribution."""

import sys
from itertools import product
from pathlib import Path
from collections import Counter
from experiments.E013.work import FLOWS, save, read
from .engine import Book, NEW, N, TAU, ROOT, label
from .bench import work, prices, load
from .answers import numeric
from .loss import panel, ORDER, objective, pair


def focus(book, flows, t, arms):
    def z(b):
        return {f: {a: book.cases[label(f, a, b, t)]["ticks"] for a in arms} for f in flows}

    predicted = z(0)
    results = []
    for b in NEW[1:]:
        actual = z(b)
        q = objective(predicted, actual, dict.fromkeys(flows, 1))
        chosen = q["choice"]
        for r in arms:
            if r != chosen:
                gap = q["R"][chosen] - q["R"][r]
                # Positive loss first. If all are correct, inspect nearest non-tie.
                f = max(flows, key=lambda f: actual[f][chosen] - actual[f][r])
                results.append([gap, b, chosen, r, f])
    return max((v for v in results if v[0]), key=lambda v: v[0], default=results[0])


def run(out):
    obj = load()
    data = prices(obj)
    values = numeric(work(), obj)
    print(
        "readouts", dict(values, mismatch=len(values["mismatch"])), values["mismatch"][:1], flush=True
    )
    book = Book(out, {b: z["ticks"] for b, z in data.items()})
    save(out / "prices.gz", sorted(data.items()))
    save(out / "numeric.gz", [values])
    for f, a, b, t in product(FLOWS + N, ORDER, NEW, TAU):
        book.add(f, a, b, t)
    tables = []
    for flows, t in product((N, FLOWS), TAU):
        totals, pairs, loss = panel(book, flows, ORDER, NEW, t)
        tables.append([flows[0][0], t, totals, pairs, loss])
        print(flows[0][0], t, [v["sums"][0] for b, t, a, v in totals], flush=True)
    save(out / "panel.gz", tables)
    attr = []
    for t, arms in product(TAU, [ORDER[1:], ORDER]):
        gap, b, x, y, f = focus(book, N, t, arms)
        details = []
        for sub in ("P", "D", "V", "R"):
            keys = []
            for a in (x, y):
                k = label(f, a, 0 if sub == "P" else b, t, part="R" if sub == "P" else sub)
                if k not in book.cases:
                    book.add(f, a, b, t, part=sub)
                keys.append(k)
            details.append(
                [sub, keys, pair(*(book.cases[k] for k in keys), *(book.jobs[k] for k in keys))]
            )
        print("focus", len(arms), t, gap, b, x, y, f, [v["delta"][0] for _, _, v in details])
        attr.append([t, len(arms), gap, b, x, y, f, details])
    save(out / "focus.gz", attr)
    book.finish()
    for g, t, rows, decisions in read(ROOT / "prediction.gz"):
        for name, _, x in rows:
            if book.cases[name] != x:
                raise ValueError(("forecast drift", name))
    widths = Counter()
    for k in book.cases:
        if "-0-0-R-base" not in k:
            continue
        for e in read(out / "raw" / (k + ".gz"))[0]["events"]:
            if e["event"] == "start" and e["stage"] == "V":
                z = e["execution"]
                widths[k[0], z["S"], z["source"], z["fallback"]] += 1
    save(out / "widths.gz", sorted(widths.items()))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
