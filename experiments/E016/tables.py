"""Human and machine views. Positive deltas = longer latency."""

from pathlib import Path
import sys, json
from statistics import mean
from collections import Counter
from itertools import product
from experiments.E012.codec import unpack
from experiments.E013.work import read, save
from .matrix import PLAN, FLOWS


def export(out):
    folder = out / "tables"
    rows = dict(read(folder / "cases.gz"))
    index = read(out / "manifest.gz")
    cases = {i: n for i, key, g, n, *_ in index}

    def log(case):
        return read(out / "raw" / cases[case])[0]["events"]

    def take(family, f, g, r):
        return rows[f"{family}-{f}-{g}-{r}"]

    lines = [
        "# E016 自动统计",
        "",
        "刻度越少越快。对照差为前者减后者。通过数按人，其他计数按实际轮。",
        "",
    ]

    def table(cols, body):
        lines.extend(["| " + " | ".join(cols.split()) + " |", "|" + "---|" * len(cols.split())])
        for row in body:
            lines.append("| " + " | ".join(map(str, row)) + " |")
        lines.append("")

    lines += [
        "## 主价逐流",
        "",
        "物理列为调用数/忙时，深层列为调用、实际率严格升、选择、交付。两类时限同一执行。",
        "",
    ]

    def main(f, r):
        x = take(4902, f, "equal", r)
        a = []
        for cell in x["physical_jobs"].values():
            a.append(f"{cell['count']}/{cell['busy']}")
        return [
            f,
            r,
            x["ticks"],
            *a,
            "/".join(str(x[k]) for k in ["expanded", "improved", "deep", "used"]),
            *[passed(take(4902, f, g, r)) for g in PLAN["terms"]],
        ]

    def passed(x):
        return sum(p["state"] == "pass" for p in x["people"].values())

    table("流 策略 排空 D1 D2 V 深层 同一 分层", [main(f, r) for f, r in product(FLOWS, "ALFU")])
    pairs = []
    group = []
    counts = []
    cross = []
    forks = {
        (case, step): (started, better, w)
        for case, step, started, better, w in read(folder / "forks.gz")
    }
    for family in ["4902", "4000", "3000", "2000", "shape", *map(str, PLAN["blocks"])]:
        blocks = family in map(str, PLAN["blocks"])
        for group_name, fs in [("全部", FLOWS), ("训练", PLAN["train"]), ("保留", PLAN["hold"])]:
            if blocks and group_name != "保留":
                continue
            for r in "ALFU":
                x = [take(family, f, "equal", r) for f in fs]
                people = [p for row in x for p in row["people"].values()]
                group.append(
                    [
                        family,
                        group_name,
                        r,
                        len(fs),
                        mean(z["ticks"] for z in x),
                        *[
                            sum(z[k] for z in x)
                            for k in ("rounds", "expanded", "improved", "deep", "used")
                        ],
                        *[sum(passed(take(family, f, g, r)) for f in fs) for g in PLAN["terms"]],
                        *[mean(p[k] for p in people) for k in ("ttft", "response")],
                        max(p["response"] for p in people),
                    ]
                )
            for r, s in ("UL", "LA", "FL", "UF"):
                d = [
                    take(family, f, "equal", r)["ticks"] - take(family, f, "equal", s)["ticks"]
                    for f in fs
                ]
                counts.append(
                    [
                        family,
                        group_name,
                        r + "−" + s,
                        mean(d),
                        sum(n < 0 for n in d),
                        d.count(0),
                        sum(n > 0 for n in d),
                        ",".join(map(str, d)),
                    ]
                )
                for f, g in product(fs, PLAN["terms"]):
                    if group_name == "全部":
                        continue
                    a, b = [take(family, f, g, p)["people"] for p in (r, s)]
                    for i in a:
                        change = (a[i]["state"] == "pass") - (b[i]["state"] == "pass")
                        pairs.append(
                            [
                                family,
                                group_name,
                                f,
                                g,
                                r,
                                s,
                                i,
                                a[i]["ttft"] - b[i]["ttft"],
                                a[i]["response"] - b[i]["response"],
                                change,
                            ]
                        )
        c = Counter()
        for f in PLAN["hold"] if blocks else FLOWS:
            for e in log(f"{family}-{f}-equal-U"):
                k = e["event"]
                if k == "begin":
                    sel = used = False
                if k == "start" and e["stage"] == "V":
                    sel = any(len(p) - len(x["prefix"]) == 2 for x in e["inputs"] for p in x["paths"])
                if k == "accept" and len(e["path"]) - len(e["branch_id"]) == 2:
                    used = True
                if k == "sync":
                    step = e["step"]
                if k == "release" and e["stage"] == "V":
                    continue
                if k == "commit" and e["request_id"] == e["members"][-1]:
                    a, z, w = forks[e["case_id"], step]
                    c[int(a), "NA" if z is None else int(z), int(sel), int(used)] += 1
        cross.extend([family, *k, v] for k, v in c.items())
    save(folder / "pairs.gz", pairs)
    lines += ["## 时限与成本", "", "TTFT 和响应为请求均值，尾为最大响应。升仅计实际调用后严格升。", ""]
    table("价格 集合 协议 流数 排空 轮 D2 升 深选 深交 同一 分层 TTFT 响应 尾", group)
    lines += ["## 逐流配对", "", "流顺序为编号升序，训练 01/04/05/06，保留 02/03/07/08。", ""]
    table("价格 集合 配对 均差 胜 平 负 逐流差", counts)
    lines += [
        "## U 交叉表",
        "",
        "第二列起为是否调用、离线真实完整率严格升、真实深选、真实深交。无资格记 NA。每流只计一次。",
        "",
    ]
    table("价格 调用 离线升 深选 深交 轮数", cross)
    lines += ["## 诊断排空", ""]
    table(
        "场 排空 轮数 D2",
        [
            [k, v["ticks"], v["rounds"], v["expanded"]]
            for k, v in rows.items()
            if k.startswith(("total", "oracle", "flip", "scan"))
        ],
    )
    lines += [
        "## 时限个体变化",
        "",
        "列出所有主价、低价与合并形状的达标变化。其余及连续时延差见 pairs.gz。",
        "",
    ]
    ids = []
    for family, g, pair in product(["4902", "2000", "shape"], PLAN["terms"], ["UL", "LA", "FL", "UF"]):
        ids.append(
            [
                family,
                g,
                pair,
                *[
                    ",".join(
                        i
                        for a, _, f, t, r, s, i, _, _, z in pairs
                        if (a, t, r + s, z) == (family, g, pair, n)
                    )
                    or "∅"
                    for n in (1, -1)
                ],
            ]
        )
    table("价格 时限 对照 救回 新增违约", ids)
    picked = []
    neg = json.loads((folder / "diagnostic.json").read_bytes())["negative"]
    for case in [
        "4902-S05-equal-U",
        "4902-S05-equal-L",
        neg[1].split("/")[1].rsplit("-", 1)[0],
        neg[1],
    ]:
        for e in log(case):
            if (
                case.startswith("4902")
                and e["step"] >= 14
                or case.startswith(("flip", "2000"))
                and e["step"] == int(neg[1].split("-")[-1])
            ):
                picked.append(e)
    save(folder / "examples.gz", picked)
    with (folder / "tables.md").open("x") as handle:
        handle.write("\n".join(lines))


if __name__ == "__main__":
    export(Path(sys.argv[1]))
