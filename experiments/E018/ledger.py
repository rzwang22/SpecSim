"""Readable views of independently checked business rows. No simulator imports."""

from math import ceil
from .audit import (
    BLOCKS,
    FLOWS,
    GROUPS,
    case,
    name,
    rows,
    unique,
    vector,
    diff,
    check,
    comparisons,
    effects,
)


def p95(xs):
    return sorted(xs)[ceil(95 * len(xs) / 100) - 1]


def direction(ds):
    check(len(ds) == 3, "missing block")
    if None in ds:
        return "未覆盖"
    if min(ds) > 0:
        return "L"
    if max(ds) < 0:
        return "IT"
    if min(ds) == max(ds) == 0:
        return "平"
    return "不确定"


def table(folder):
    runs = unique(rows(folder / "cases.gz"))
    profiles = unique((b, d) for b, a, d in rows(folder / "analysis.gz"))

    def get(f, r, m="P"):
        return runs[name(case(f, r, m=m))]

    def line(*cells):
        return "|" + "|".join(str(x) for x in cells) + "|"

    out = []

    def add(*cells):
        out.append(line(*cells))

    def title(*labels):
        add(*labels)
        add(*["---"] * len(labels))

    def s(v):
        return " ".join(map(str, v))

    def contrast(f, m):
        return diff(*[vector(get(f, r, m)) for r in ["IT", "L"]])

    def total(group, m):
        return list(map(sum, zip(*(contrast(f, m) for f in group))))

    title("流", "P", "R1", "R2", "R3", "排空排名", "抵消对数", "净剩 D1/V", "最坏部署损失")
    for f in [*FLOWS, "全部"]:
        group = [f] if f in FLOWS else FLOWS
        p = total(group, "P")[0]
        ds = [total(group, f"{b}_R")[0] for b in BLOCKS]
        z = [profiles[BLOCKS[0]][k] for k in group]
        sums = [sum(abs(x[1]) for v in z for x in v["residual"] if x[2] == a) for a in ("D1", "V")]
        add(
            f,
            p,
            *ds,
            direction(ds),
            sum(v["shared"] for v in z),
            s(sums),
            max([0] + [d if p < 0 else -d for d in ds]),
        )
    out.append("")
    title("快照", "组", "排空和差", "TTFT 和差", "响应和差", "同一达标差", "分层达标差", "排空胜/平/负")
    for m in ["P", *[f"{b}_R" for b in BLOCKS]]:
        for g, group in zip(("原训练", "原保留", "全部"), [*GROUPS, FLOWS]):
            ds = [contrast(f, m)[0] for f in group]
            add(
                m, g, *total(group, m), s([sum(x < 0 for x in ds), ds.count(0), sum(x > 0 for x in ds)])
            )
    out.append("")
    title(
        "快照",
        "策略",
        "排空和",
        "等待和",
        "入批至首位和",
        "TTFT 和",
        "响应和",
        "TTFT P95",
        "响应 P95",
        "同一/分层达标",
    )
    for m in ["P", *[f"{b}_R" for b in BLOCKS]]:
        for r in ("L", "IT"):
            states = [get(f, r, m) for f in FLOWS]
            people = [p for x in states for p in x["people"].values()]
            totals = list(map(sum, zip(*(vector(x) for x in states))))
            add(
                m,
                r,
                totals[0],
                sum(p["wait"] for p in people),
                sum(p["service"] for p in people),
                *totals[1:3],
                *[p95([p[k] for p in people]) for k in ("ttft", "response")],
                s(totals[3:]),
            )
    out.append("")
    title("快照", "指标", "改善/平/恶化", "恶化 ID", "最大恶化与 ID")
    for m in ["P", *[f"{b}_R" for b in BLOCKS]]:
        for metric in ("wait", "service", "ttft", "response", "equal", "tiered"):

            def item(p):
                if metric in ("equal", "tiered"):
                    return int((p if metric == "equal" else p["tiered"])["max_late"] > 0)
                return p[metric]

            delta = {
                i: item(p) - item(get(f, "L", m)["people"][i])
                for f in FLOWS
                for i, p in get(f, "IT", m)["people"].items()
            }
            losses = [i for i, v in delta.items() if v > 0]
            add(
                m,
                metric,
                s(
                    [
                        sum(x < 0 for x in delta.values()),
                        sum(x == 0 for x in delta.values()),
                        len(losses),
                    ]
                ),
                s(losses) or "无",
                s(max((delta[i], i) for i in losses)) if losses else "无",
            )
    return "\n".join(out) + "\n"


def people(folder):
    cases = unique(rows(folder / "cases.gz"))
    yield "mode id wait service ttft response equal tiered first_bad_L_IT_equal first_bad_L_IT_tiered worst_late_L_IT_equal worst_late_L_IT_tiered"
    for x, y, delta, persons in rows(folder / "pairs.gz"):
        if not x.endswith(("-0-P", "_R")) or "-IT-1994-1994-0-" not in x or not x.startswith("orig-0-"):
            continue
        if "-L-" not in y:
            continue
        for i, z in persons.items():
            u, v = [cases[k]["people"][i] for k in (y, x)]

            def both(a, b, k):
                return "/".join(str(x[k] or 0) for x in (a, b))

            yield " ".join(
                map(
                    str,
                    [
                        x.split("-")[-1],
                        i,
                        *z,
                        *[
                            both(a, b, k)
                            for k in ("first_late", "max_late")
                            for a, b in [(u, v), (u["tiered"], v["tiered"])]
                        ],
                    ],
                )
            )


def box_rows(folder):
    cases = unique(rows(folder / "cases.gz"))
    paired = {}
    for (f, r, q, e), links in comparisons():
        arms = [cases[k] for k in links]
        vals = [vector(x) for x in arms]
        for i in arms[0]["people"]:

            def measure(x):
                p = x["people"][i]
                return [
                    p["wait"],
                    p["service"],
                    p["ttft"],
                    p["response"],
                    int(p["state"] == "pass"),
                    int(not p["tiered"]["max_late"]),
                ]

            yield [f, r, q, e, i, effects(list(map(measure, arms)))]
        if r == "L":
            paired[f, q, e] = vals
        else:
            yield [f, "IT-L", q, e, "sum", effects([diff(x, y) for x, y in zip(vals, paired[f, q, e])])]
