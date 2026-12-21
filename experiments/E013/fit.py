"""Training-only stage estimates and replay of fixed work references, in ns."""

from collections import defaultdict, Counter
from fractions import Fraction
from statistics import median
from pathlib import Path
import json, sys
from .work import DATA, read, save, dump, sha
from .bench import PLAN, quartiles

CLOCKS = ["pooled", *map(str, PLAN["blocks"])]
MODELS = ("M0", "M1", "M2")


def middle(a):
    if not a:
        raise ValueError("missing training group")
    return median(list(map(Fraction, a)))


def price(d, v):
    if min(d, v) <= 0:
        raise ValueError("nonpositive price")
    return max(1, int(5000 * Fraction(d) / Fraction(v) + Fraction(1, 2)))


def bucket(n):
    return sum(n > x for x in PLAN["bins"])


def load(path=DATA / "timing"):
    meta = json.loads((path / "meta.json").read_bytes())
    if not all(sha(path / f) == h for f, h in meta["sha256"].items()):
        raise ValueError("raw digest")
    records = dict(read(path / "keys.gz"))
    refs = defaultdict(list)
    for cid, j, stage, key in read(path / "links.gz"):
        refs[key].append([cid, j])
    measurements = defaultdict(lambda: defaultdict(list))
    for seed in PLAN["blocks"]:
        for k, *vals in read(path / f"{seed}.gz"):
            measurements[k][str(seed)].append(vals)
            measurements[k]["pooled"].append(vals)
    for k, r in records.items():
        stage = k.split("/")[1]
        groups = measurements[k]
        assert len(groups["pooled"]) == 15
        r.update(
            stage=stage,
            refs=refs[k],
            n=len(refs[k]),
            values={
                block: dict(zip(meta["columns"][stage], map(median, zip(*values)), strict=True))
                for block, values in groups.items()
            },
            quantiles=quartiles([v[0] for v in groups["pooled"]]),
        )
    return records


def prices(frame):
    out = {}
    for block in CLOCKS:
        groups = defaultdict(list)
        for k, r in frame.items():
            s = r["shape"]
            if not k.startswith("train/") or s["m"] != 2:
                continue
            if r["stage"] == "D" and len(s["branch_lengths"]) == 4:
                groups["D"].append(r["values"][block]["total"])
            if r["stage"] == "V" and any("-ar_single#" in cid for cid, _ in r["refs"]):
                groups["V"].append(r["values"][block]["total"])
        d, v = middle(groups["D"]), middle(groups["V"])
        out[block] = dict(
            D_ns=str(d),
            V_ns=str(v),
            D_tick=price(d, v),
            V_tick=5000,
            D_n=len(groups["D"]),
            V_n=len(groups["V"]),
        )
    return out


def segments(r):
    s = r["shape"]
    if r["stage"] == "V":
        yield ("V", s["m"], s["S"], "total")
    else:
        yield ("D1", s["m"], s["S"], "d1_total")
        b = s["branch_lengths"]
        if b:
            yield ("D2", len(b), max(b), "d2_total")


def fit(frame, weighted=False):
    cells = defaultdict(list)
    for k, r in frame.items():
        if not k.startswith("train/"):
            continue
        n = r["n"] if weighted else 1
        z = r["values"]["pooled"]
        if r["stage"] == "V":
            cells["L/" + str(r["shape"]["L"])].extend([z["total"]] * n)
        else:
            cells["D"].extend([z["total"]] * n)
        for role, m, x, idx in segments(r):
            for label in (role, f"{role}/{m}", f"{role}/{m}/{bucket(x)}"):
                cells[label].extend([z[idx]] * n)
    return {k: float(middle(v)) for k, v in cells.items()}


def predict(r, model, params):
    role = r["stage"]
    if model == "M0" or (model == "M1" and role == "D"):
        return params[role], False
    if model == "M1":
        key = "L/" + str(r["shape"]["L"])
        return params.get(key, params["V"]), key not in params
    value = 0
    missing = False
    for tag, m, x, _ in segments(r):
        key = f"{tag}/{m}/{bucket(x)}"
        if key not in params:
            missing = True
        value += params.get(key, params.get(f"{tag}/{m}", params[tag]))
    return value, missing


def errors(samples):
    total = 0
    abs_err = 0
    fallback = 0
    rates = []
    worst = []
    for k, y, guess, f, n in samples:
        err = abs(y - guess)
        worst.append((err, k))
        abs_err += err * n
        total += y * n
        rates.extend([err / y] * n)
        fallback += n * int(f)
    return dict(
        n=len(rates),
        mae=abs_err / len(rates),
        medape=median(rates),
        wape=abs_err / total,
        fallback=fallback / len(rates),
        worst=max(worst)[1],
        max_error=max(worst)[0],
    )


def estimate(frame, weighted):
    params = fit(frame, weighted)
    metrics = {}
    totals = defaultdict(lambda: Counter())
    details = {}
    for alg in MODELS:
        for stage in ("D", "V"):
            rows = []
            for k, r in sorted(frame.items()):
                if r["stage"] != stage or k.startswith("probe/"):
                    continue
                pred, miss = predict(r, alg, params)
                details.setdefault(k, {})[alg] = [pred, miss]
                if k.startswith("hold/"):
                    rows.append(
                        (k, r["values"]["pooled"]["total"], pred, miss, r["n"] if weighted else 1)
                    )
                for cid, _ in r["refs"]:
                    totals[cid][alg] += pred
                    if alg == "M0":
                        for period in CLOCKS:
                            totals[cid][period] += r["values"][period]["total"]
            metrics[alg + stage] = errors(rows)
    return dict(parameters=params, metrics=metrics, totals=totals), details


def summarize(out, path=DATA / "timing"):
    out.mkdir()
    frame = load(path)
    save(out / "summary.gz", [[k, r["quantiles"], r["values"]] for k, r in sorted(frame.items())])
    result = {}
    for mode in ["unique", "frequency"]:
        result[mode], details = estimate(frame, mode == "frequency")
        save(out / (mode + ".gz"), sorted(details.items()))
    by_run = result["unique"]["totals"]
    seq = defaultdict(list)
    for seed in PLAN["blocks"]:
        for k, t in json.loads((path / f"seq-{seed}.json").read_bytes()):
            seq[k].append(t)
    result["sequence"] = {}
    for k, a in sorted(seq.items()):
        cid = next(
            cid for cid in by_run if k == cid.split("-")[0] + "-" + cid.split("-")[2].split("#")[0]
        )
        y = by_run[cid]["pooled"]
        result["sequence"][k] = dict(
            sum=y,
            quartiles=quartiles(a),
            delta=median(a) - y,
            block=[median(a[i : i + 5]) for i in (0, 5, 10)],
        )
    samples = defaultdict(list)
    for seed, cid, call in read(path / "selection.gz"):
        samples[cid.split("-")[2]].extend(call)
    result["selection"] = {k: dict(n=len(a), quartiles=quartiles(a)) for k, a in samples.items()}
    result["prices"] = prices(frame)
    dump(out / "metrics.json", result)
    print(result["prices"])
    print(result["unique"]["metrics"])


def c3(src, out, flows=None):
    from .online import execute, FLOWS

    prices = json.loads((src / "metrics.json").read_bytes())["prices"]
    return execute(
        out,
        {key: (q["D_tick"], 5000, 1000, 7, ["equal", "tiered"]) for key, q in prices.items()},
        flows or FLOWS,
    )


if __name__ == "__main__":
    src, out = map(Path, sys.argv[1:])
    summarize(src)
    c3(src, out)
