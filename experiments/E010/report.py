"""Render the paper tables from the independently checked business records, with no simulator."""

import csv
import gzip
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path


def read(folder, name):
    path = folder / (name + ".csv")
    with path.open(newline="") if path.exists() else gzip.open(str(path) + ".gz", "rt", newline="") as f:
        return list(csv.DictReader(f))


def index(rows, *keys):
    out = defaultdict(list)
    for row in rows:
        out[tuple(row[k] for k in keys)].append(row)
    return out


def joined(values, sep=","):
    return sep.join(str(x) for x in values) or "—"


def names(field):
    return joined(json.loads(field))


def label(row):
    return "/".join(row[k] for k in ("flow", "model", "objective", "policy"))


def decimal(v):
    return f"{float(v):.3f}".rstrip("0").rstrip(".")


def table(title, text, head, data):
    print("\n## " + title + "\n\n" + text + "\n")
    for values in (head.split(), ["---"] * len(head.split()), *data):
        assert len(values) == len(head.split())
        print("| " + " | ".join(map(str, values)) + " |")


def generate(folder):
    runs, pairs, fixes, impacts, slo, decisions, tokens, reqs, adm, quotes, predictions = (
        read(folder, name)
        for name in [
            "runs",
            "comparisons",
            "fixed",
            "impacts",
            "slo",
            "decisions",
            "slo_tokens",
            "requests",
            "admission_requests",
            "admission_quotes",
            "forecasts",
        ]
    )
    by_id = {r["case_id"]: r for r in runs}
    assert len(by_id) == len(runs)
    scores = {r["case_id"]: r for r in slo}
    actions = index(decisions, "case_id")
    options = index(quotes, "case_id", "decision_id")
    effects = index(impacts, "case_id", "reference_id")
    delivery = index(tokens, "case_id", "request_id")
    gaps = index(adm, "case_id")
    print("# E010 实测表\n")
    print(
        "由 experiments/E010/report.py 直接读取 [归档](../results/E010/data/)，时间单位为虚拟 µs。"
        "下表按流、桶、时限、模式定位，每行可通过 runs.csv 找到完整 case_id。"
        "同一输入切换目标或模式会重复出现，不能当作独立随机样本。"
    )
    totals = []
    for (study,), subset in index(runs, "study").items():
        subset_pairs = [r for r in pairs if r["study"] == study]
        keys = {r["case_id"] for r in subset}
        forecasts = [r for r in predictions if r["case_id"] in keys]
        chosen = [p for p in forecasts if p["chosen"] == "True"]
        counts = Counter(r["outcome"] for r in chosen)
        assert all(not p["outcome"] and not p["actual_us"] for p in forecasts if p["chosen"] == "False")
        totals.append(
            [
                study,
                len(keys),
                sum(r["policy"] == "ar_single" for r in subset),
                sum(int(r["calls"]) for r in subset),
                sum(int(r["valid_n"]) for r in subset_pairs),
                len(subset_pairs),
                len(forecasts),
                len(chosen),
                counts["false_on_time"],
                counts["false_late"],
                counts["censored"],
            ]
        )
    totals.append(["C1–C5", *map(sum, zip(*(a[1:] for a in totals if a[0] != "fee"), strict=True))])
    table(
        "覆盖范围",
        "fee 单列。预测按动作与参与者计，同一 token 可在多次决策中出现。"
        "误报按时指预测按时却超期。其反向为误报超期。未选动作没有结果。",
        "组 场数 独立AR 决策 有效配对 全部配对 预测 已选 误报按时 误报超期 截尾",
        totals,
    )

    win = []
    for (study, rule, ref), subset in index(
        (
            p
            for p in pairs
            if p["test"] == "deadline"
            and p["reference"] in ("split", "first_only", "fill", "split_guard", "AR/deadline")
        ),
        "study",
        "test",
        "reference",
    ).items():
        valid = [p for p in subset if p["valid_n"] == "1"]
        d = [int(p["delta_passed"]) for p in valid]
        win.append(
            [
                study,
                rule,
                ref,
                sum(i > 0 for i in d),
                d.count(0),
                sum(i < 0 for i in d),
                len(valid),
                sum(len(json.loads(p["rescued"])) for p in valid),
                sum(len(json.loads(p["lost"])) for p in valid),
            ]
        )
    for ref in sorted({row[2] for row in win}):
        values = [row[3:] for row in win if row[0] not in ("fee", "C1–C5") and row[2] == ref]
        win.append(["C1–C5", "deadline", ref, *map(sum, zip(*values, strict=True))])
    table(
        "达标人数的配对方向",
        "各组分开计，含消融和反事实。每个对照单独计分母。"
        "最后两列为请求实例次数，跨模式或变体不去重。AR/deadline 行只比较两种 SD 与同规则 AR。",
        "组 策略 参照 增 平 减 有效配对 救回 新增违约",
        win,
    )

    c5 = []
    for p in pairs:
        if (p["study"], p["test"], p["reference"]) != ("c5", "deadline", "split"):
            continue
        x, y = p["case_id"], p["reference_id"]
        case = by_id[x]
        local = []
        for d in actions[x,]:
            price = options[x, d["decision_id"]]
            split = min(price, key=lambda q: (int(q["J"]), -int(q["a"])))["a"]
            if d["a"] != split:
                local.append((d["t_us"], split, d["a"]))
        assert len(local) == int(case["changed"])
        first = "—"
        for a, b in zip(actions[x,], actions[y,]):
            assert all(a[k] == b[k] for k in ("t_us", "slots_before", "queue", "prior", "r", "u"))
            if a["a"] != b["a"]:
                first = f"{a['t_us']} ({b['a']}→{a['a']})"
                assert local[0] == (a["t_us"], b["a"], a["a"])
                break
        if first == "—":
            assert not local and len(actions[x,]) == len(actions[y,])
        changed = [
            i["request_id"]
            for i in effects[x, y]
            if any(int(i[col + "_delta"]) for col in ("wait", "ttft", "response"))
            or i["passed"] != i["reference_passed"]
        ]
        c5.append(
            [
                label(case),
                p["delta_passed"],
                names(p["rescued"]),
                names(p["lost"]),
                first,
                f"{len(local)}/{case['calls']}",
                case["smaller"],
                len(changed),
                joined(changed),
                decimal(p["mean_delta"]),
                p["drain_delta"],
            ]
        )
    table(
        "C5 同流异质请求",
        "首次分歧按共同前缀给出时刻及 split→deadline。"
        "分叉后在 deadline 自己的每个实际边界用原报价最小化 (J,−a)，列出不同次数/边界总数。"
        "少接指 a<u。受影响指达标状态、等待、TTFT 或响应至少一项改变。",
        "条件 Δ达标 救回 新违约 首次分歧 局部变化 少接 受影响 请求ID Δ均响 Δ排空",
        c5,
    )

    small = []
    for r in runs:
        if r["study"] == "c5" or r["rule"] not in (
            "deadline",
            "split",
            "first_only",
            "split_guard",
            "fill",
        ):
            continue
        key = r["case_id"]
        ds = actions[key,]
        groups = defaultdict(list)
        for entry in gaps[key,]:
            rid = entry["request_id"]
            groups[joined(u["delivered_us"] for u in delivery[key, rid])].append(rid)
        small.append(
            [
                label(r),
                r["rule"],
                f"{r['passed']}/{r['eligible']}",
                joined(a["a"] for a in ds),
                joined(a["L"] + "/" + a["P"] for a in ds),
                joined((joined(ids) + " " + t for t, ids in groups.items()), " · "),
            ]
        )
    table(
        "实际执行与交付",
        "decisions 与 slo_tokens。相同交付时刻向量合列 ID。"
        "相同时间重复表示一次提交多位。行数列每轮按逻辑行/physical_rows 列示。",
        "条件 规则 达标 动作 行数 逐位交付",
        small,
    )

    older = []
    for r in reqs:
        item = by_id[r["case_id"]]
        if item["study"] != "c4" or item["rule"] == "cap":
            continue
        ts = delivery[r["case_id"], r["request_id"]]
        older.append(
            [
                item["policy"],
                item["rule"],
                r["request_id"],
                int(not any(int(t["late_us"]) for t in ts)),
                r["wait_us"],
                r["ttft_decode_us"],
                joined(t["delivered_us"] for t in ts),
                joined(t["late_us"] for t in ts),
                r["e2e_us"],
            ]
        )
    table(
        "C4 逐人代价",
        "从 requests 和 slo_tokens 关联，按交付顺序列出超期量。",
        "模式 规则 ID 达标 等待 TTFT 交付 迟到 响应",
        older,
    )

    fixed = []
    for f in fixes:
        group = [d for d in runs if label(d) == label(f) and d["study"] == f["study"]]
        by_cap = {int(d["cap"] or d["m"]): d for d in group if d["rule"] in ("cap", "fill")}
        assert len(by_cap) == int(f["m"])
        vector = [f"{d['passed']}/{d['drain_us']}" for _, d in sorted(by_cap.items())]
        fixed.append(
            [
                label(f),
                joined(vector, " · "),
                f["most_passed"],
                names(f["best_pass"]),
                f["shortest_us"],
                names(f["best_drain"]),
            ]
        )
    table(
        "逐流事后最佳固定上限",
        "fixed 与 runs。每格为达标人数/排空，依次为 1 到 m。"
        "fill 仅计一次。各自保留所有并列上限。在线决策不读取这里的结果。",
        "条件 固定上限序列 最多达标 上限 最短排空 上限",
        fixed,
    )

    metrics = []
    for r in runs:
        s = scores[r["case_id"]]
        ratios = [
            s[k + "_passed"] + "/" + s[k + "_n"] if int(s[k + "_n"]) else "—"
            for k in ("first", "tpot", "joint")
        ]
        high = max(
            (int(a["max_commit_gap_us"]) for a in gaps[r["case_id"],] if a["max_commit_gap_us"]),
            default="—",
        )
        metrics.append(
            [
                label(r),
                r["rule"] + r["cap"],
                f"{s['passed']}/{s['eligible']}",
                *ratios,
                decimal(r["mean_us"]),
                r["p95_us"],
                r["max_us"],
                r["drain_us"],
                decimal(r["mean_ttft_us"]),
                r["max_wait_us"],
                high,
                r["false_on_time"],
                r["false_late"],
            ]
        )
    table(
        "逐场指标",
        "runs、slo 和 admission_requests。单 token 不进入 TPOT 分母。"
        "每场不足 20 人时最近秩 P95 可与最大值相同。末两列仅对有时限预测的策略有意义。"
        "小数只在展示时保留至多三位。",
        "条件 规则 前缀 TTFT TPOT 联合 均响 P95 最大响应 排空 均TTFT 最大等待 最大提交间隔 误报按时 误报超期",
        metrics,
    )

    contrasts = []
    for p in pairs:
        assert p["reason"] == "ok" and p["valid_n"] == "1"
        assert int(p["delta_passed"]) == len(json.loads(p["rescued"])) - len(json.loads(p["lost"]))
        harms = [
            "/".join([p[k + "_worse"], p[k + "_max_delta"], names(p[k + "_ids"])])
            if int(p[k + "_worse"])
            else "0"
            for k in ("wait", "ttft", "response")
        ]
        trade = joined(
            i["request_id"]
            for i in effects[p["case_id"], p["reference_id"]]
            if i["less_wait_later_ttft"] == "True"
        )
        marker = ("优" if p["best_pass"] == "True" else "") + ("快" if p["best_drain"] == "True" else "")
        contrasts.append(
            [
                label(p),
                p["test"],
                p["reference"] + marker,
                p["delta_passed"],
                names(p["rescued"]),
                names(p["lost"]),
                decimal(p["mean_delta"]),
                p["p95_delta"],
                p["max_delta"],
                p["drain_delta"],
                *harms,
                trade,
            ]
        )
    table(
        "每个有效配对与受损者",
        "comparisons 和 impacts，每行一个有效流配对。时延差均为待测减参照。"
        "优、快标记事后达标最多、排空最短的固定参照。恶化列为人数/最大增加/并列 ID，0 为无人变慢。"
        "末列为等待下降但 TTFT 增加。双方违约与双方达标全名单见 comparisons 的 both_failed、both_ok。",
        "条件 待测 参照 Δ达标 救回 新违约 Δ均响 ΔP95 Δ最大响应 Δ排空 等待恶化 TTFT恶化 响应恶化 反向变化",
        contrasts,
    )


if __name__ == "__main__":
    generate(Path(sys.argv[1]))
