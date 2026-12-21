"""Publish per-request tables from a verified run, cross-check frozen costs from raw ns."""

from collections import Counter, defaultdict
from itertools import combinations, product
from statistics import mean, median
import json, sys
from pathlib import Path
from .reference import (
    rows,
    unique,
    relations,
    domain,
    T,
    TIMING,
    CFG,
    RESULT,
    POLICIES,
    check,
    canon,
    same,
    band,
)


def validate_costs(h):
    """Independent held-out medians and signs, without simulator or estimator imports."""
    data = unique(rows(TIMING / "keys.gz"))
    spans = {}
    for seed in CFG["blocks"]:
        raw = defaultdict(list)
        for key, v, *_ in rows(TIMING / f"{seed}.gz"):
            raw[key].append(v)
        check(raw.keys() == data.keys() and all(len(x) == 5 for x in raw.values()), seed)
        for k, s in raw.items():
            record = spans.setdefault(k, {"pool": []})
            record["pool"] += s
            record[str(seed)] = median(s)
    for v in spans.values():
        v["pool"] = median(v["pool"])

    def signature(r):
        return canon(r), (r["m"], r["S"]), (r["m"], band(r["S"]))

    train = {k: r["shape"] for k, r in data.items() if k.startswith("train/V/")}
    features = list(map(set, zip(*map(signature, train.values()))))
    hold = {k: r["shape"] for k, r in data.items() if k.startswith("hold/V/")}
    seen = {k: tuple(x in domain for x, domain in zip(signature(s), features)) for k, s in hold.items()}
    same([len(hold), *map(sum, zip(*seen.values()))], h["coverage"], "coverage")
    d = median(spans[k]["pool"] for k in data if k.startswith("train/D/"))

    def price(keys):
        return median(spans[k]["pool"] for k in keys)

    preds = {k: [d] * 3 for k in data if k.startswith("hold/D/")}
    for k, x in hold.items():
        eq = [i for i, z in train.items() if z["L"] == x["L"]]
        coarse = [i for i, z in train.items() if signature(z)[2] == signature(x)[2]]
        preds[k] = [price(train), price(eq or train), price(coarse)]
    groups = {"all": list(hold)}
    for j, what in enumerate(["fine", "exact", "bin"]):
        for flag in {s[j] for s in seen.values()}:
            groups[what + ("_seen" if flag else "_new")] = [k for k, x in seen.items() if x[j] == flag]
    for label, keys in groups.items():
        for j in range(3):
            item = h[label][f"M{j}"]
            err = {k: abs(preds[k][j] - spans[k]["pool"]) for k in keys}
            check(
                item["n"] == len(keys)
                and item["mae"] == mean(err.values())
                and item["wape"] == sum(err.values()) / sum(spans[k]["pool"] for k in keys)
                and item["max_ns"] == max(err.values()) == err[item["worst"]],
                (label, j),
            )
    same(h["unknown"], h["exact_new"], "unseen keys")
    totals = defaultdict(Counter)
    for (case, _, _), k in unique(
        ((c, j, st), key) for c, j, st, key in rows(TIMING / "links.gz")
    ).items():
        if k not in preds or "ar_single" in case:
            continue
        v = totals[case[:3], case.split("-")[2]]
        v.update(spans[k])
        for j, cost in enumerate(preds[k]):
            v[f"M{j}"] += cost

    def sign(x):
        return (x > 0) - (x < 0)

    keys = set()
    for f in CFG["hold"]:
        for a, b in combinations(["root_only", "efficiency", "tree_guard", T], 2):
            key = f + "/" + a + "/" + b
            keys.add(key)
            r = h["pairs"][key]
            delta = {n: v - totals[f, b][n] for n, v in totals[f, a].items()}
            truth = delta.pop("pool")
            flags = {
                n: (
                    "tie"
                    if not delta[n] and truth
                    else "same"
                    if sign(delta[n]) == sign(truth)
                    else "reverse"
                )
                for n in ["M0", "M1", "M2"]
            }
            unstable = len(set(sign(delta[str(s)]) for s in CFG["blocks"])) > 1
            check(dict(delta, order=flags, observed=truth, unstable=unstable) == r, key)
    check(keys == h["pairs"].keys(), "pair keys")


def table(title, headers, items):
    def line(r):
        v = [f"{x:.3f}".rstrip("0").rstrip(".") if type(x) is float else str(x) for x in r]
        print("|" + "|".join(v) + "|")

    print("\n### " + title + "\n")
    line(headers.split())
    line(["---"] * len(headers.split()))
    for item in items:
        check(len(item) == len(headers.split()), title)
        line(item)


def listed(seq):
    return " ".join(seq) or "—"


def report(pub):
    records = rows(pub / "cells.gz")
    pairs = relations(records, rows(pub / "comparisons.gz"))
    checks = json.loads((pub / "checks.json").read_bytes())
    h = checks["holdout"]
    validate_costs(h)
    print("""# E014　按流、按请求核对

[实验报告](E014.md) · [固定计划](../experiments/E014/plan.json) · [原始证据索引](../results/E014/index.json)

时间列均为归一化刻度。相同提示跨条件重复使用。主格每组 8 流 32 人，按块重拟每组 4 条保留流 16 人。排空是各流排空的算术平均。响应、TTFT 等权按人，P95 是组内全部请求最近秩。D/V、行、位置、填充、命中与费用为合计。命中率用接受节点数除以所选非根数，空分母标为 —。fill 同时代表 cap2。""")

    def summary(block):
        for d, g, a, p in product(CFG["D"], CFG["terms"], "FXY", POLICIES):
            subset = [
                r for k, r in records if domain()[k][:4] == (block, d, g, a) and domain()[k][5] == p
            ]
            if not subset:
                continue
            times = sorted(t for x in subset for t in x["latency"].values())
            totals = Counter(
                {
                    k: sum(x[k] for x in subset)
                    for k in ["D", "V", "hits", "D_cost", "V_cost", "L", "mS", "pad", "fallback"]
                }
            )
            nonroots = totals["L"] + totals["hits"] - len(times) * 12
            yield [
                block or "合并",
                d,
                g,
                a,
                p,
                sum(len(x["ok"]) for x in subset),
                mean(x["drain"] for x in subset),
                mean(times),
                times[(95 * len(times) - 1) // 100],
                mean(v for x in subset for v in x["ttft"].values()),
                *totals.values(),
                f"{100 * totals['hits'] / nonroots:.2f}%" if nonroots else "—",
            ]

    table(
        "三臂主格与保留流重拟",
        "块 D价 时限 臂 策略 达标 排空 响应 P95 TTFT D V 命中 D费 V费 L mS pad 回退 命中率",
        (r for b in [0, *CFG["blocks"]] for r in summary(b)),
    )
    print("\n以下差值取左减右。交换流指既救回又新增违约的流。逐请求差集由同一流同一请求做集合差。")

    def primary():
        group = defaultdict(list)
        for r in pairs:
            b, d, g, a, f, p = domain()[r["id"]]
            if p == T:
                group[b, d, g, r["comparison"]].append(r)
        for k, v in sorted(group.items()):
            yield [
                *k,
                sum(r["n"] for r in v),
                *[listed(i for r in v for i in r[t]) for t in ["saved", "lost"]],
                sum(bool(r["saved"] and r["lost"]) for r in v),
                *[mean(r[t] for r in v) for t in ["drain", "mean", "p95"]],
            ]

    table(
        "deadline_tree 配对，块 0 为合并价",
        "块 D价 时限 比较 人数 救回 新违约 交换流 Δ排空 Δ响应 Δ流内P95均值",
        primary(),
    )
    print("\n以下比例为离线冻结费用样本的 WAPE。最大误差保留纳秒。无新增空桶的保留键。")
    table(
        "保留 V 细键",
        "集合 n M0 M1 M2 最大0 最大1 最大2",
        (
            [
                name,
                v["M2"]["n"],
                *[f"{100 * a['wape']:.4f}%" for a in v.values()],
                *[a["max_ns"] for a in v.values()],
            ]
            for name, v in h.items()
            if type(v) == dict and "M2" in v and name != "unknown"
        ),
    )
    table(
        "保留路径费用之差，单位 ns",
        "流/左/右 实际中位数和差 13013 23013 33013 M0 M1 M2 M0方向 M1方向 M2方向 块间变号",
        (
            [
                k,
                *[v[n] for n in ["observed", "13013", "23013", "33013", "M0", "M1", "M2"]],
                *v["order"].values(),
                int(v["unstable"]),
            ]
            for k, v in h["pairs"].items()
        ),
    )

    def pairs_text(g):
        return listed(f"{a}×{b}" for a, b in g)

    table(
        "新执行在全部归档 V 键上的支持，键记作 m×S",
        "块/D价/臂/分区 V 完整匹配 去重 匹配去重 精确匹配 新精确键 回退 回退键",
        (
            [
                k,
                v["calls"],
                v["fine"],
                v["unique"],
                v["unique_fine"],
                v["coarse"],
                pairs_text(v["novel"]),
                v["fallback"],
                pairs_text(v["fallback_keys"]),
            ]
            for k, v in checks["support"].items()
        ),
    )
    print(
        "\n下表按 C₀、g、候选 V 顺序编码，0 取 X，1 取 Y。行向量按公开到达序。保护与紧急按胜出者记，紧急用节点序号，从 0 开始。"
    )

    def changes():
        for key, r in rows(pub / "effects.gz"):
            if not r["step"]:
                yield [key, "相同"] + ["—"] * 7
                continue

            def vec(w):
                return ",".join(map(str, w)) or "∅"

            def entry(v):
                z = v["winner"]
                return f"{vec(z['r'])} {v['reason']} {z['M']}/{z['W']} {vec(z['protected'])} {vec(z['urgent'])}"

            v = r["variants"]
            yield [
                key,
                r["step"],
                r["t0"],
                vec(r["H"]),
                entry(v["000"]),
                entry(v["111"]),
                r["X"]["actual"]["ticks"],
                r["Y"]["actual"]["ticks"],
                listed(b for b in v if v[b]["winner"]["ids"] == v["111"]["winner"]["ids"]),
            ]

    table(
        "第一次动作分歧及同状态替换",
        "D价/时限/流 轮 起点 H X行/原因/M/W/保护/紧急 Y行/原因/M/W/保护/紧急 X实付 Y实付 选择Y的组合",
        changes(),
    )
    print(
        "\n## 逐流清单\n\n键依次为块、D 价、时限、臂、流、策略。首迟、TTFT、响应内的 A 至 D 均按流 ID 补前缀。首迟列的 0 表示全程按时。每行 4 人，流内 P95 等于最大值。"
    )

    def individual(b, d, g):
        for k, r in records:
            if domain()[k][:3] != (b, d, g):
                continue
            f = domain()[k][4]

            def seq(n):
                return ",".join(str(r[n].get(f + i, 0)) for i in "ABCD")

            yield [
                k,
                len(r["ok"]),
                seq("late"),
                r["drain"],
                r["mean"],
                r["p95"],
                seq("ttft"),
                seq("latency"),
                *[r[v] for v in ["D", "V", "D_cost", "V_cost", "L", "mS", "pad", "fallback", "hits"]],
            ]

    for b in [0, *CFG["blocks"]]:
        for d, g in product(([4902] if b else CFG["D"]), CFG["terms"]):
            table(
                f"{b} · {d} · {g}",
                "键 达标 首迟 排空 响应均值 P95 TTFT 响应 D V D费 V费 L mS pad 回退 命中",
                individual(b, d, g),
            )


if __name__ == "__main__":
    report(Path(sys.argv[1]) if len(sys.argv) > 1 else RESULT / "E014/tables")
