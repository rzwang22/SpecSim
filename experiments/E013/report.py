"""Deterministic companion tables from raw measurement and compact release records."""

from statistics import median
from collections import Counter, defaultdict
from itertools import combinations
import sys, json, gzip
from pathlib import Path

labels = dict(
    ar_single="AR",
    fill="填满 AR",
    cap1="上限 1 AR",
    root_only="根",
    efficiency="E",
    tree_guard="G",
    deadline_tree="T",
)
key = "deadline_tree"
names = ["ar_single", "root_only", "efficiency", "tree_guard", key]
titles = ["AR", "根", "E", "G", "T"]
clocks = ["pooled", "13013", "23013", "33013"]
models = ["M0", "M1", "M2"]


def read(p):
    with gzip.open(p, "rt") as f:
        return list(map(json.loads, f))


def row(*args):
    print("| " + " | ".join(str(x) for x in args) + " |")


def table(title, head):
    print("\n## " + title + "\n")
    row(*head)
    row(*(["---"] * len(head)))


def ranking(cost):
    groups = defaultdict(list)
    for k in titles:
        groups[cost[k]].append(k)
    return " < ".join(" = ".join(groups[v]) for v in sorted(groups))


def sign(q):
    return (q > 0) - (q < 0)


def fmt(x):
    return f"{x / 1e6:.4f}"


def distribution(data):
    # Each vector retains the per-component spread, including both physical D passes.
    base = Path(__file__).resolve().parents[2] / "results/E013"
    t = data / "timing" if (data / "timing").exists() else base / "timing"
    meta = json.loads((t / "meta.json").read_bytes())
    observations = defaultdict(list)
    for block in clocks[1:]:
        for k, *x in read(t / (block + ".gz")):
            observations[k].append(x)

    def summary(a):
        seq = sorted(a)
        assert len(seq) == 15
        return [(seq[3] + seq[4]) / 2, seq[7], (seq[10] + seq[11]) / 2, (7 * seq[13] + 3 * seq[14]) / 10]

    return {
        k: {col: summary(a) for col, a in zip(meta["columns"][k.split("/")[1]], zip(*values))}
        for k, values in observations.items()
    }


def time_summary(data):
    components = distribution(data)
    m = json.loads((data / "offline/metrics.json").read_bytes())
    keys = dict(read(data / "timing/keys.gz"))
    desc = {k: (q, v) for k, q, v in read(data / "offline/summary.gz")}
    print("# E013 可重建结果表\n")
    print("AR、根、E、G、T 依次为同规则 AR、付费只验根、Efficiency、tree_guard、deadline_tree。")
    print("本节单位为 CPU 毫秒。各键有 3 个轮块，每块 5 次。这里的 P95 仅作描述。")
    table(
        "同形状及机制配对",
        ["输入", "L", "m", "H", "S", "head 行", "pad", "p25", "p50", "p75", "p95", "三块中位数"],
    )
    for k in keys:
        if not k.startswith("probe/"):
            continue
        s = keys[k]["shape"]
        q, v = desc[k]
        row(
            k.split("/")[-1],
            s["L"],
            s["m"],
            s["H"],
            s["S"],
            s["head"],
            s["pad"],
            *map(fmt, q),
            " / ".join(fmt(v[x]["total"]) for x in clocks[1:]),
        )
    table(
        "真实阶段与计时噪声",
        [
            "分区",
            "阶段",
            "键数",
            "总时长中位数",
            "纯前向中位数",
            "读回或分数处理中位数",
            "相对 IQR 中位数",
            "最大相对 IQR",
            "块间极差比中位数",
        ],
    )
    for group in ["train", "hold"]:
        for stage in ["D", "D1", "D2", "V"]:
            keys0 = [k for k in keys if k.startswith(group + "/" + stage[0] + "/")]
            lead = "" if len(stage) == 1 else stage.lower() + "_"
            keys0 = [k for k in keys0 if desc[k][1]["pooled"][lead + "total"]]
            v = [desc[k][1]["pooled"] for k in keys0]
            total = median(t[lead + "total"] for t in v)
            pure = median(
                t["d1_forward"] + t["d2_forward"] if stage == "D" else t[lead + "forward"] for t in v
            )
            readback = median(t["post"] if stage == "D" else t[lead + "read"] for t in v)
            jitter = []
            swing = []
            for k in keys0:
                q, vs = desc[k]
                q = components[k][lead + "total"]
                jitter.append((q[2] - q[0]) / q[1])
                samples = [vs[c][lead + "total"] for c in clocks[1:]]
                swing.append((max(samples) - min(samples)) / vs["pooled"][lead + "total"])
            row(
                group,
                stage,
                len(v),
                fmt(total),
                fmt(pure),
                fmt(readback),
                f"{median(jitter):.2%}" if jitter else "见原表",
                f"{max(jitter):.2%}" if jitter else "见原表",
                f"{median(swing):.2%}",
            )
    print("\n每列单独取中位数。D 的纯前向按键取 D1 与 D2 纯前向中位数之和。D2 空批不计。")
    table(
        "保留流费用误差",
        [
            "权重",
            "模型",
            "阶段",
            "分母",
            "MAE ms",
            "MedAPE",
            "WAPE",
            "回退",
            "最大误差 ms",
            "最差键",
            "H",
            "S",
            "pad",
        ],
    )
    for axis in ["unique", "frequency"]:
        for k, r in m[axis]["metrics"].items():
            shape = keys[r["worst"]]["shape"]
            row(
                axis,
                k[:2],
                k[-1],
                r["n"],
                fmt(r["mae"]),
                f"{r['medape']:.2%}",
                f"{r['wape']:.2%}",
                f"{r['fallback']:.2%}",
                fmt(r["max_error"]),
                r["worst"],
                shape["H"],
                shape["S"],
                shape["pad"],
            )
    table(
        "固定动作的费用和与排序",
        ["权重", "流", "来源", *titles, "从短到长", "根/E/G/T 较 AR", "非 AR 对中误序或并列改变"],
    )
    print_order = (*clocks, *models)
    for axis in ["unique", "frequency"]:
        for i in range(1, 9):
            flow = f"S{i:02}"
            stats = {
                labels[k.split("-")[2].split("#")[0]]: v
                for k, v in m[axis]["totals"].items()
                if k.startswith(flow)
            }
            for col in print_order:
                if axis == "frequency" and col in clocks:
                    continue
                cost = {k: d[col] for k, d in stats.items()}
                disagreements = sum(
                    sign(cost[i] - cost[j]) != sign(stats[i]["pooled"] - stats[j]["pooled"])
                    for i, j in combinations(titles[1:], 2)
                )
                row(
                    axis,
                    flow,
                    col,
                    *(fmt(cost[k]) for k in titles),
                    ranking(cost),
                    "".join(
                        "+" if cost[k] > cost["AR"] else "−" if cost[k] < cost["AR"] else "="
                        for k in titles[1:]
                    ),
                    disagreements,
                )
    print(
        "\n+ 表示阶段成本和高于 AR，− 表示低于 AR。三个数字来源对应轮块。误序与 pooled 相比，每格有 6 对非 AR 策略。"
    )
    table(
        "保留流无日志顺序实测",
        ["序列", "阶段中位数之和", "p25", "p50", "p75", "p95", "实测减累加", "三块中位数"],
    )
    for k, r in m["sequence"].items():
        row(
            k, fmt(r["sum"]), *map(fmt, r["quartiles"]), fmt(r["delta"]), " / ".join(map(fmt, r["block"]))
        )
    table("价格归一化", ["来源", "D* ns", "D 键数", "V* ns", "V 键数", "D 刻度", "V 刻度"])
    for k in clocks:
        q = m["prices"][k]
        row(k, *(q[x] for x in ["D_ns", "D_n", "V_ns", "V_n", "D_tick", "V_tick"]))


def paths(people, field):
    return " ".join(x["request_id"][-1] + " " + str([ord(c) - 983040 for c in x[field]]) for x in people)


def online(data):
    pre = read(data / "pre/scenarios.jsonl.gz")
    priced = read(data / "priced/scenarios.jsonl.gz")

    def show(seq):
        return "、".join(seq) or "无"

    table("每格全前缀达标人数", ["时钟", "目标", *labels.values(), "T 严格全胜的流"])
    for src in (pre, priced):
        for name, goal in dict.fromkeys((r["grid"], r["goal"]) for r in src):
            if name.endswith("scaled"):
                continue
            group = [r for r in src if (r["grid"], r["goal"]) == (name, goal)]
            row(
                name,
                goal,
                *(sum(len(r["ok"]) for r in group if r["policy"] == k) for k in labels),
                show([r["flow"] for r in group if r["win"] and r["policy"] == key]),
            )
    print("\n每列每格为 8 条流、32 人次。上限 2 与填满共用。六个千倍对照与原格的动作和逐位是否按时一致。")
    table(
        "S02 与 S03 的首轮边界",
        [
            "流",
            "时钟",
            "目标",
            "接纳",
            "D 发布/V 开工",
            "入选绝对路径",
            "交付",
            "后继 D 的根",
            "首个违约位置",
        ],
    )
    for subset in ("pre", "priced"):
        for s in read(data / subset / "samples.jsonl.gz"):
            if s["grid"].endswith("scaled"):
                continue
            d, v = [e for e in s["round"] if e["event"] == "start"]
            picks = " ".join(
                a["request_id"][-1] + " " + str([[ord(c) - 983040 for c in p] for p in a["paths"]])
                for a in v["inputs"]
            )
            t = next(e["t_us"] for e in s["round"] if e["event"] == "sync")
            row(
                s["case"][:3],
                s["grid"],
                s["case"].split("#")[1].split("@")[0],
                show(d["members"]),
                v["t_us"],
                picks,
                t,
                paths(s["next"]["inputs"], "prefix"),
                show([f"{k[-1]} 第{j}位" for k, j in s["late"].items()]),
            )
    print(
        "\n原始锚点单位为合成微秒。pooled 和数字轮块采用归一化刻度。后继 D 的根等于首轮提交的整数前缀。"
    )
    table(
        "归一化时钟各八流均值与总收费",
        [
            "来源",
            "目标",
            "策略",
            "达标/32",
            "平均响应",
            "最慢响应",
            "平均排空",
            "接受合计",
            "D 次数",
            "V 次数",
            "总工作刻度",
        ],
    )
    for clock, goal, p in dict.fromkeys((r["grid"], r["goal"], r["policy"]) for r in priced):
        group = [r for r in priced if (r["grid"], r["goal"], r["policy"]) == (clock, goal, p)]
        row(
            clock,
            goal,
            labels[p],
            sum(len(r["ok"]) for r in group),
            sum(r["mean"] for r in group) / 8,
            max(r["worst"] for r in group),
            sum(r["drain"] for r in group) / 8,
            *(sum(r[k] for r in group) for k in ("accepted", "D", "V", "cost")),
        )
    table(
        "T 相对各对照的逐人损益",
        ["时钟", "目标", "对照", "增/平/减", "每格救回和新增违约人次", "救回 ID", "新增违约 ID"],
    )
    for src in (pre, priced):
        for g, t in dict.fromkeys((r["grid"], r["goal"]) for r in src):
            if g.endswith("scaled"):
                continue
            for other in labels:
                if other == key:
                    continue
                group = [
                    r["vs"][other] for r in src if (r["grid"], r["goal"], r["policy"]) == (g, t, key)
                ]
                gain, loss = [[x for r in group for x in r[j]] for j in [0, 1]]
                stat = Counter(sign(len(a) - len(b)) for a, b in group)
                row(
                    g,
                    t,
                    labels[other],
                    "/".join(str(stat[s]) for s in [1, 0, -1]),
                    f"{len(gain)}/{len(loss)}",
                    show(gain),
                    show(loss),
                )
    print("\n逐场所有方向的身份差集、实际平均与最慢响应、排空、注册次数和费用见两个 scenarios.jsonl.gz。")


if __name__ == "__main__":
    src = Path(sys.argv[1])
    if len(sys.argv) > 2:
        print(json.dumps(distribution(src), sort_keys=True, separators=(",", ":")))
        raise SystemExit
    time_summary(src)
    online(src)
