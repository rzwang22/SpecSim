"""Check numeric Markdown cells against checked machine tables without policy imports."""

import re, gzip, json
from statistics import mean, median
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "results/E017"


def lines(name):
    with gzip.open(DATA / name, "rt") as f:
        return list(map(json.loads, f))


def run():
    from experiments.E018.legacy import validate

    validate(DATA / "cpu.gz")
    document = (ROOT / "reports/E017.md").read_text().replace("−", "-")
    cases = dict(lines("cases.gz"))
    count = 0

    def row(label, *expected):
        nonlocal count
        values = [
            list(map(float, re.findall(r"-?\d+\.?\d*", s[len(label) + 2 :])))
            for s in document.splitlines()
            if s.startswith("|" + label + "|")
        ]
        candidates = [v for v in values if len(v) == len(expected)]
        if candidates != [list(expected)]:
            raise ValueError((label, expected, candidates))
        count += 1

    def flows(rule="IT", p="4902", a="orig", t=0, g="equal", ids="12345678"):
        return [cases[f"{a}-{p}-{t}-S0{i}-{g}-{rule}"] for i in ids]

    def people(*args, **kw):
        return [m for x in flows(*args, **kw) for m in x["people"].values()]

    def passes(*args, **kw):
        return sum(m["state"] == "pass" for m in people(*args, **kw))

    def drain(*args, **kw):
        return mean(x["ticks"] for x in flows(*args, **kw))

    def tt(*args, **kw):
        return mean(m["ttft"] for m in people(*args, **kw))

    def switches(**kw):
        return sum(x["switches"] for x in flows(**kw))

    def dist(r, k):
        x = sorted(m[k] for m in people(r))
        return mean(x), x[(95 * len(x) - 1) // 100], x[-1]

    def signs(v):
        return sum(x < 0 for x in v), v.count(0), sum(x > 0 for x in v)

    for r in ("A", "L", "I", "T", "IT", "C", "CT"):
        row(
            r,
            drain(r),
            *dist(r, "ttft"),
            *dist(r, "response"),
            passes(r),
            passes(r, g="tiered"),
            switches(rule=r),
            *[sum(x["jobs"][k] for x in flows(r)) for k in ("D1", "V")],
        )
    for i in "12345678":
        q = {r: drain(r, ids=i) for r in ["L", "IT", "I", "C", "CT", "T"]}
        d = q["IT"] - q["L"]
        n = switches(ids=i)
        dt = tt(ids=i) - tt("L", ids=i)
        row(
            "S0" + i,
            q["L"],
            q["IT"],
            d,
            dt,
            n,
            -d / n,
            *[q[k + "T"] - q[k] - q["T"] + q["L"] for k in "IC"],
        )
        line = next(x for x in document.splitlines() if x.startswith("|S0" + i + "|"))
        if ("是" in line) != (d < 0 and dt < 0):
            raise ValueError(line)
    for r in ("A", "L", "IT", "CT"):
        row(r, *[mean(v[k] for v in people(r) if v["admit"]) for k in ["wait", "service", "ttft"]])
    for p in ("shape", "13013", "23013", "33013"):
        kw = dict(ids="2378", p=p)
        row(
            p if p != "shape" else "shape 合并训练块",
            *[drain(r, **kw) for r in ("L", "IT", "CT")],
            *[f(r, **kw) for f in (tt, passes) for r in ("L", "IT")],
        )
    for p in ("4902", "2000", "shape"):
        grid = [0, 125, 500, 1250]
        row(
            p,
            *[f(t=t, p=p) - f("L", t=t, p=p) for f in (drain, tt) for t in grid],
            *[passes(p=p, t=t, g="tiered") for t in grid],
        )
    for t in (652, 653, 654, 962, 963):
        row(
            str(t),
            *[(drain(ids=s, t=t) - drain("L", ids=s, t=t)) * len(s) for s in ("12345678", "2378")],
            tt(t=t) - tt("L", t=t),
        )
    for a in ("burst", "spread", "gap"):
        for t in (0, 500):
            label = f"{a} {t}"
            kw = dict(a=a, t=t)
            d = [x["ticks"] - y["ticks"] for x, y in zip(flows(**kw), flows("L", **kw), strict=True)]

            def delta(k, kw=kw):
                return [x[k] - y[k] for x, y in zip(people(**kw), people("L", **kw), strict=True)]

            v = delta("ttft")
            row(label, *d, *signs(d), sum(d), mean(v), *signs(v), mean(delta("response")))
            row(
                label,
                *[
                    round(mean(x[k] for x in people(r, **kw) if x["admit"]), 4)
                    for k in ["wait", "service"]
                    for r in ["L", "IT"]
                ],
                *[sum(x["triggers"][k] for x in flows(**kw)) for k in "ICT"],
                switches(**kw),
                *[passes(r, g=g, **kw) for g in ["equal", "tiered"] for r in ["L", "IT"]],
            )
    manifest = lines("manifest.gz")
    for key, tag in zip(
        ("main", "block", "edge", "jitter", "reverse", None),
        ("主网格", "单块重拟", "交点", "到达扰动", "单轮反转", "合计"),
        strict=True,
    ):
        s = [z for z in manifest if key is None or z[1] == key]
        row(
            tag,
            len(s),
            sum(z[3] for z in s),
            sum(z[4] for z in s),
            sum(cases[z[0]]["switches"] for z in s),
            sum(cases[z[0]]["jobs"]["W"] for z in s),
        )
    env, samples, _, errors, *timing = lines("cpu.gz")
    if errors:
        raise ValueError(errors[:1])
    for block in env["plan"]["blocks"]:

        def med(k, a, h="total", b=block):
            return median(x[h] for s, j, i, z, x in timing if (s, i, z) == (b, k, a))

        den = median(med(k, "V") for k in env["refs"])
        times = []
        wape = []
        forward = []
        for a in ("D1", "V"):
            group = [k for k, v in samples.items() if a in v["pred"]]
            ns = [med(k, a) for k in group]
            times.append(round(5000 * median(ns) / den, 2))
            wape.append(
                round(
                    100
                    * sum(abs(med(k, a) - samples[k]["pred"][a] * den / 5000) for k in group)
                    / sum(ns),
                    2,
                )
            )
            forward.append(round(median(med(k, a, "forward") for k in group)))
        row(
            str(block),
            den,
            *times,
            *wape,
            *forward,
            *[
                round(median(med(k, "D1", h) for k, v in samples.items() if v["mode"] == "L"))
                for h in ["build", "select"]
            ],
        )
    print("report numeric rows", count)


if __name__ == "__main__":
    run()
