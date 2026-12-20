"""Render report tables directly from the archived, input-checked shards."""

import csv
import gzip
import json
from pathlib import Path
import sys


def read(g, name):
    path = ROOT / g / (name + ".csv")
    if path.exists():
        with path.open(newline="", encoding="utf-8") as f:
            return list(csv.DictReader(f))
    with gzip.open(str(path) + ".gz", "rt", newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def show(header, rows):
    print("\n| " + " | ".join(header.split()) + " |")
    print("|" + "---|" * len(header.split()))
    for row in rows:
        assert len(row) == len(header.split())
        print("| " + " | ".join(str(v) for v in row) + " |")
    print()


def fmt(x):
    return f"{float(x):.2f}".rstrip("0").rstrip(".")


def sign_count(values):
    return "/".join(map(str, [sum(v < 0 for v in values), values.count(0), sum(v > 0 for v in values)]))


def margin(table, rule, baseline):
    return sign_count(
        [
            int(p["drain_us_delta"])
            for p in table
            if p["test"] == rule and p["reference"] == baseline and p["valid_n"] == "1"
        ]
    )


def summarize():
    print(
        "# E009　逐组实测表\n\n由 [report.py](../experiments/E009/report.py) 读取[正式归档](../results/E009/)生成。"
        "仅含 CPU 合成仿真。时延为虚拟 µs，面积为请求·µs。均值显示至两位，完整精度见 CSV。"
    )
    print("\n## 计数\n\nC2 的主例 Trim 只追加 11 场。反序、强制和兼容探针单列。")
    counts = []
    members = {}
    for g in GROUPS:
        m = members[g] = read(g, "members")
        for trim in [False, True] if g == "c2" else [False]:
            part = [s for s in m if g != "c2" or (s["policy"] == "trim") == trim]
            proof = [
                r for r in anchors if r["group"] == g and (g != "c2" or (r["policy"] == "trim") == trim)
            ]
            counts.append(
                [
                    g.upper() + ("补充" if trim else ""),
                    len(set(s["flow"] for s in part)),
                    len(set((s["flow"], s["model"]) for s in part)),
                    len(part),
                    sum(s["status"] == "complete" for s in part),
                    *[sum(r[k] for r in proof) for k in ("events", "registrations", "decisions", "quotes")],
                ]
            )
    show("来源 流数 条件数 场次 完整 事件 物理工作 决策 动作报价", counts)

    print(
        "## 物理工作与费用\n\n各项累计于该组实际执行的全部试验，仅作账本核验。H 为填充行，填充费已含在 V 中。"
    )
    fees = []
    for g in GROUPS:
        summary = read(g, "summary")
        columns = "D_calls X_calls V_calls Y_calls D_busy_us X_busy_us V_busy_us Y_busy_us H V_padding_us V_penalty_us".split()
        fees.append([g.upper(), *[sum(int(r[k]) for r in summary) for k in columns]])
    show("组 D次 X次 V次 Y次 D忙 X忙 V忙 Y忙 H 填充费 回退费", fees)
    print(
        "## 主例排空与时延\n\n按冻结配置分别汇报。C1 展示 11 和 12，C2 展示 5/8/12，C5 展示全部模式。"
        "推迟时间按人累加。最近秩 P95 在小样本中等于最大值。"
    )
    for g, rows in members.items():
        print("### " + g.upper())
        main = []
        for r in rows:
            if r["rule"] == "cap" or (g == "c1" and r["flow"] not in ("n7t11", "n7t12")):
                continue
            if g == "c2" and r["flow"] != "wave-5-8-12":
                continue
            main.append(
                [
                    r["flow"],
                    r["model"],
                    r["policy"],
                    r["rule"],
                    *[
                        fmt(r[k])
                        for k in "drain_us e2e_us_mean e2e_us_p95 e2e_us_max ttft_decode_us_mean ttft_decode_us_max wait_us_max deferred_count deferred_us".split()
                    ],
                ]
            )
        show(
            "流 费率 模式 接纳 排空 响应均值 P95 最大响应 TTFT均值 最大TTFT 最大等待 推迟次数 推迟时间",
            main,
        )

    print(
        "## 整场固定上限与逐流固定上限\n\n每行在同一来源、验证费率、模式和预算内求和。最优 c 在整行固定。"
        "右两列分别对每条流事后选择全程最优固定上限，计数顺序为动态快/平/慢。"
    )
    summary = []
    controls = []
    losses = []
    for g, rows in members.items():
        best = read(g, "best")
        totals = read(g, "totals")
        pairs = read(g, "pairs")
        effects = read(g, "effects")
        for model, mode in dict.fromkeys((r["model"], r["policy"]) for r in rows):

            def subset(table):
                return [v for v in table if v["model"] == model and v["policy"] == mode]

            fixed = subset(totals)
            group = subset(rows)
            oracle = [r for r in subset(best) if r["metric"] == "drain_us"]
            ps = subset(pairs)
            n = len(oracle)
            assert all(r["valid_n"] == "1" for r in ps)
            summary.append(
                [
                    g.upper(),
                    model,
                    mode,
                    n,
                    fixed[0]["best_caps"],
                    min(int(r["total_us"]) for r in fixed),
                    *[
                        sum(int(r["drain_us"]) for r in group if r["rule"] == a)
                        for a in ("fill", "split", "split_guard")
                    ],
                    *[sign_count([int(r[k + "_delta"]) for r in oracle]) for k in ("split", "split_guard")],
                ]
            )
            controls.append(
                [
                    g.upper(),
                    model,
                    mode,
                    n,
                    margin(ps, "split", "fill"),
                    margin(ps, "split_guard", "fill"),
                    *(
                        [
                            margin(ps, "fill", "AR/fill"),
                            margin(ps, "split", "AR/fill"),
                            margin(ps, "split", "AR/split"),
                            margin(ps, "split_guard", "AR/split_guard"),
                        ]
                        if mode != "ar_single"
                        else ["—"] * 4
                    ),
                ]
            )
        for e in effects:
            if e["reference"] != "fill" or e["test"] not in ("split", "split_guard"):
                continue
            if max(int(e[k]) for k in ("ttft_decode_us_delta", "e2e_us_delta")) > 0:
                losses.append(
                    [
                        g.upper(),
                        e["flow"],
                        e["model"],
                        e["policy"],
                        e["test"],
                        e["request_id"],
                        e["wait_us_delta"],
                        e["ttft_decode_us_delta"],
                        e["e2e_us_delta"],
                    ]
                )
    show("来源 费率 模式 N 最优c 固定总排空 fill split guard split对逐流 guard对逐流", summary)
    print(
        "## 同流对照\n\n各列分母均为本行 N 个有效配对。快/平/慢按排空，AR 同一试验仅由 ID 引用。"
        "F、S、G 分别代表 fill、split、split_guard。左侧为待测，右侧为参照。"
    )
    show("来源 费率 模式 N S/F G/F F/AR-F S/AR-F S/AR-S G/AR-G", controls)
    print(
        "## 相对 fill 的全部个体时延损失\n\n列出同模式下每个 TTFT 或完整响应变差的请求。差为动态减 fill。"
        "其他参照、纯等待变化及未受损者见各组 effects.csv.gz，获益/持平/受损计数和最差者见 pairs.csv.gz。"
    )
    show("来源 流 费率 模式 规则 请求 等待差 TTFT差 响应差", losses)
    print("## C1 各流的三档费率\n\n每格为 fill / split / 最佳固定排空，按流保留三次费率测量。")
    grid = []
    for r in read("c1", "best"):
        if r["metric"] != "drain_us":
            continue
        same = [x for x in members["c1"] if all(x[k] == r[k] for k in ("flow", "model", "policy"))]
        times = {x["rule"]: x["drain_us"] for x in same}
        grid.append(
            [r["flow"], r["model"], r["policy"], times["fill"], times["split"], r["value"], r["caps"]]
        )
    show("流 费率 模式 fill split 最佳固定 并列c", grid)
    print(
        "## C2 的全程最短对照\n\n仅单 token 空树。每个格子为 fill / split / 最佳固定 / 最短排空。"
        "完整路径、并列首动作和差值见 anchors.jsonl。"
    )
    table = []
    for f in dict.fromkeys(r["flow"] for r in members["c2"]):
        line = [f]
        for p in ("ar_single", "efficiency"):
            sub = [x for x in anchors if x["group"] == "c2" and x["flow"] == f and x["policy"] == p]
            m = {r["rule"]: r["drain_us"] for r in sub}
            line.append(
                "/".join(
                    map(
                        str,
                        [
                            m["fill"],
                            m["split"],
                            min(r["drain_us"] for r in sub if r["rule"] in ("cap", "fill")),
                            sub[0]["minimum"],
                        ],
                    )
                )
            )
        table.append(line)
    show("流 AR Efficiency", table)
    print("## C2 的第二波相位与差距\n\n按第二波与实际同步边界的关系分类。严格落在轮内含 D 接 V 的移交。")
    grouped = {}
    for r in read("c2", "decisions"):
        grouped.setdefault(r["case_id"], []).append((int(r["t_us"]), int(r["sync_us"])))
    cases = json.loads((ROOT / "c2/effective.json").read_bytes())["cases"]
    times = {c["id"]: max(x["arrival_us"] for x in c["requests"]) for c in cases}
    stats = []
    for policy in ("ar_single", "efficiency"):
        for rule in ("fill", "split", "split_guard"):
            outcomes = []
            gaps = []
            for row in anchors:
                if (row["group"], row["policy"], row["rule"]) != ("c2", policy, rule):
                    continue
                t = times[row["flow"]]
                spans = grouped[row["case_id"]]
                phase = (
                    "same"
                    if any(b == t for a, b in spans)
                    else "inside"
                    if any(a < t < b for a, b in spans)
                    else "idle"
                )
                outcomes.append(phase)
                gaps.append(row["gap_us"])
            stats.append(
                [
                    policy,
                    rule,
                    len(gaps),
                    *[outcomes.count(x) for x in ("same", "inside", "idle")],
                    gaps.count(0),
                    sum(gaps),
                    max(gaps),
                ]
            )
    show("模式 接纳 N 同步同刻 轮内 空闲后 达到最短 总差距 最大差距", stats)
    print("## 强制轨迹\n\n逐轮列出冻结人数和实际物理形状。独立于正式策略样本。")
    table = []
    with gzip.open(ROOT / "forced.jsonl.gz", "rt") as f:
        for record in map(json.loads, f):
            log = record["events"]
            v = [e for e in log if e["event"] == "start" and e["stage"] == "V"]
            times = [e["t_us"] for e in log if e["event"] == "sync"]
            table.append(
                [
                    record["id"],
                    [e["a"] for e in log if e["event"] == "decision"],
                    [len(e["members"]) for e in v],
                    [e["execution"]["L"] for e in v],
                    [e["execution"]["P"] for e in v],
                    times,
                    len(record["registrations"]),
                    log[-1]["t_us"],
                ]
            )
    show("探针 动作 冻结 L P 同步 物理登记 排空", table)


if __name__ == "__main__":
    ROOT = Path(sys.argv[1])
    GROUPS = ("c1", "c2", "c3", "c4", "c5")
    anchors = list(map(json.loads, (ROOT / "anchors.jsonl").read_bytes().splitlines()))
    summarize()
    print("强制执行的原始事件和工作登记见 [forced.jsonl.gz](../results/E009/forced.jsonl.gz)。")
