"""Condition-level E012 tables, including every direction and tied AR reference."""

import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def load(src, key):
    file = src / (key + ".csv")
    with file.open() if file.exists() else gzip.open(str(file) + ".gz", "rt") as f:
        return list(csv.DictReader(f))


def ids(seq):
    return "、".join(sorted(set(seq))) or "无"


def table(title, header):
    print("\n## " + title + "\n")
    print("| " + header + " |")
    print("| " + " | ".join(["---"] * (header.count("|") + 1)) + " |")


def line(*values):
    print("| " + " | ".join(str(x) if x != "" else "—" for x in values) + " |")


def tally(seq):
    return "/".join(str(v) for v in (sum(n > 0 for n in seq), seq.count(0), sum(n < 0 for n in seq)))


def build(src):
    contrasts = load(src, "contrasts")
    runs = load(src, "runs")
    fixed = load(src, "fixed")
    scores = load(src, "scores")
    main = {r["case_id"]: r for r in runs if r["study"] == "prob"}
    groups = defaultdict(dict)
    for row in contrasts:
        if row["selector"] == "deadline_tree":
            groups[row["case_id"]][row["contrast"]] = row
    assert len(groups) == 96
    fmt = lambda r: "/".join(r[k] for k in ("flow", "model", "objective"))
    key = lambda r: (r["flow"], r["model"], r["objective"])
    caps = {key(r): r for r in fixed if r["policy"] == "ar_single"}
    control = {
        "efficiency": "Efficiency",
        "tree_guard": "tree_guard",
        "tree_rate": "tree_rate",
        "root_only": "只验根",
        "trim": "Trim",
        "ar_single": "同规则 AR",
        "ar_fill": "AR 填满",
        "best": "最佳固定 AR",
        "joint": "全部指定对照",
    }

    def delta(g, ref):
        if ref == "joint":
            return min(
                delta(g, k)
                for k in ("efficiency", "tree_guard", "root_only", "ar_single", "ar_fill", "best")
            )
        if ref == "best":
            r = g["efficiency"]
            return int(r["passed"]) - int(caps[key(r)]["most_passed"])
        return int(g[ref]["delta"])

    print("# E012 逐条件证据\n")
    print(
        "分母每场 4 人。T 为 deadline_tree，E 为 Efficiency，G 为 tree_guard。增/平/减按全前缀达标人数。"
    )
    print("全部指定对照取 E、G、只验根、同接纳 AR、AR 填满和达标最多的固定上限 AR 的最大值。")
    print("主口径只用 deadline，补充口径包含主口径。相同提示、费率或时限重复出现不代表独立样本。")
    table("严格胜出与唯一流", "口径 | 对照 | 增/平/减 | 严格胜出流数 | 流 ID")
    for scope in ("deadline", "三接纳"):
        take = [g for g in groups.values() if scope == "三接纳" or g["efficiency"]["rule"] == scope]
        for ref, title in control.items():
            seq = [delta(g, ref) for g in take]
            streams = {g["efficiency"]["flow"] for g in take if delta(g, ref) > 0}
            line(scope, title, tally(seq), len(streams), ids(streams))
    table(
        "32 个主条件和交互",
        "条件 | T | E | G | rate | 根 | 同规则 AR | AR 填满 | 最佳 AR 人数及上限 | AR 最短排空及上限 | I | 全胜",
    )
    interactions = {key(x): x for x in load(src, "interaction")}
    for g in groups.values():
        r = g["efficiency"]
        if r["rule"] != "deadline":
            continue
        cap = caps[key(r)]
        line(
            fmt(r),
            r["passed"],
            *(
                g[k]["ref_passed"]
                for k in ("efficiency", "tree_guard", "tree_rate", "root_only", "ar_single", "ar_fill")
            ),
            cap["most_passed"] + " " + cap["best_pass"],
            cap["shortest_us"] + " " + cap["best_drain"],
            interactions[key(r)]["I"],
            "是" if delta(g, "joint") > 0 else "否",
        )
    table(
        "三种接纳逐流结果",
        "流 | 接纳 | T 达标/16 | 对 E 增/平/减 | 对 G | 对同接纳 AR | 对最佳固定 AR | 全胜场数",
    )
    for flow in sorted({k[0] for k in caps}):
        for rule in ("fill", "split", "deadline"):
            take = [
                g
                for g in groups.values()
                if (g["efficiency"]["flow"], g["efficiency"]["rule"]) == (flow, rule)
            ]
            assert len(take) == 4
            line(
                flow,
                rule,
                sum(int(g["efficiency"]["passed"]) for g in take),
                *(
                    tally([delta(g, k) for g in take])
                    for k in ("efficiency", "tree_guard", "ar_single", "best")
                ),
                sum(delta(g, "joint") > 0 for g in take),
            )
    table(
        "主口径逐人损益",
        "条件 | T 相比 | 达标变化 | 救回 | 新增违约 | 首分歧 | 动作 | 整场费用形状和排空均同",
    )
    for g in groups.values():
        for k in ["efficiency", "tree_guard", "root_only", "ar_single", "ar_fill", "ar_cap"]:
            r = g[k]
            if r["rule"] == "deadline" and (r["rescued"] != "[]" or r["lost"] != "[]"):
                line(
                    fmt(r),
                    control.get(k, "AR 上限 1"),
                    r["delta"],
                    ids(json.loads(r["rescued"])),
                    ids(json.loads(r["lost"])),
                    r["step"],
                    r["kind"],
                    r["equal_bill"],
                )
    print(
        "\n前缀相同才比较动作。transfer 指同行数下在请求间转移，replace 指同分配换节点，less 或 more 指总行数变化。"
    )
    print("AR 没有选树。上限 1 和填满分别给出身份，最优并列时两个上限均保留。")
    table(
        "主口径逐条件耗时与费用",
        "条件 | 达标率 | 等待 | TTFT | TPOT | 响应 | P95 | 排空 | 接受/选中 | L/P | D/V 调用 | D/V 忙时",
    )
    timed = [r for r in main.values() if r["rule"] == "deadline"]
    cols = ["wait_us_mean", "mean_ttft_us", "tpot_decode_us_mean", "mean_us", "p95_us", "drain_us"]
    for r in timed:
        if r["policy"] == "deadline_tree":
            line(
                fmt(r),
                f"{int(r['passed']) / 4:.0%}",
                *(f"{float(r[k]):.2f}" for k in cols),
                r["accepted"] + "/" + r["selected"],
                r["L"] + "/" + r["P"],
                r["D_calls"] + "/" + r["V_calls"],
                r["D_busy_us"] + "/" + r["V_busy_us"],
            )
    print(
        "\n下表以 32 场等权，P95 列是场内最近秩 P95 的均值。时间为虚拟 µs。X/Y 零费用，无真实工作，未发生桶外回退。"
    )
    table(
        "主口径 32 场汇总",
        "选择器 | 达标/128 | 等待 | TTFT | TPOT | 响应 | P95 | 排空 | 接受/选中 | L/P | D/V 调用 | D/V 忙时",
    )
    for policy in dict.fromkeys(r["policy"] for r in timed):
        group = [r for r in timed if r["policy"] == policy]
        assert len(group) == 32

        def total(k, group=group):
            return sum(int(r[k]) for r in group)

        line(
            policy,
            total("passed"),
            *(f"{sum(float(r[k]) for r in group) / 32:.2f}" for k in cols),
            *(
                f"{total(k)}/{total(t)}"
                for k, t in (
                    ("accepted", "selected"),
                    ("L", "P"),
                    ("D_calls", "V_calls"),
                    ("D_busy_us", "V_busy_us"),
                )
            ),
        )
    table(
        "分数替换",
        "变化 | 选择器 | 增/平/减 | 救回/新增人次 | 转移 | 替换 | 少验 | 多验 | 同动作 | 首分歧物理行变化 | 总排空变化",
    )
    for mode in ("rank", "positive", "rank-positive"):
        for selector in ("efficiency", "tree_guard", "deadline_tree"):
            a = [r for r in scores if r["contrast"] == mode and r["selector"] == selector]
            if not a:
                continue
            c = Counter(r["kind"] for r in a)
            line(
                mode,
                selector,
                tally([int(r["delta"]) for r in a]),
                "/".join(str(sum(len(json.loads(r[k])) for r in a)) for k in ("rescued", "lost")),
                *(c[k] for k in ("transfer", "replace", "less", "more", "same")),
                sum(r["cross"] == "True" for r in a),
                sum(int(r["drain_delta"]) for r in a),
            )
    print(
        "\nrank 和 positive 各与原概率分比较。rank-positive 仅比较开放原零分节点的影响。固定费用时物理行变化不代表跨桶。"
    )
    table("秩分损益", "条件 | 选择器 | 首分歧轮 | 动作 | 救回 | 新增违约 | 接受变化 | 排空变化")
    for r in scores:
        if r["contrast"] == "rank" and (r["rescued"] != "[]" or r["lost"] != "[]"):
            line(
                fmt(r),
                r["selector"],
                r["step"],
                r["kind"],
                ids(json.loads(r["rescued"])),
                ids(json.loads(r["lost"])),
                r["accepted_delta"],
                r["drain_delta"],
            )
    table("按完整路径计算命中", "池 | 深度 | 分数段下界 | 数量 | 命中 | 频率 | 平均 q")
    for r in load(src, "bands"):
        line(
            r["pool"],
            r["depth"],
            r["lower"],
            r["count"],
            r["hits"],
            f"{float(r['hit_rate']):.2%}" if r["count"] != "0" else "",
            f"{float(r['mean_q']):.2f}" if r["count"] != "0" else "",
        )


if __name__ == "__main__":
    build(Path(sys.argv[1]))
