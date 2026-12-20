"""Generate the comparison appendix from the independently checked small tables."""

from collections import Counter
import csv
import gzip
import json
from pathlib import Path
import sys


def build(src):
    def rows(name):
        with (src / (name + ".csv")).open(newline="") as f:
            return list(csv.DictReader(f))

    def key(row):
        return row["flow"], row["model"], row["objective"]

    def header(title, line):
        yield ""
        yield f"## {title}"
        yield ""
        yield "| " + line + " |"
        yield "| " + " | ".join(["---"] * (1 + line.count("|"))) + " |"

    def line(*values):
        return "| " + " | ".join(str(v) if v != "" else "—" for v in values) + " |"

    def ids(value):
        return "、".join(map(str, json.loads(value))) or "无"

    def num(value):
        return f"{float(value):.2f}" if value else ""

    trials = rows("runs")
    runs = {(key(r), r["rule"], r["policy"]): r for r in trials if not r["cap"]}
    fixed = {(key(r), r["policy"]): r for r in rows("fixed")}
    grid = rows("interaction")
    with gzip.open(src / "pairs.csv.gz", "rt", newline="") as f:
        pairs = list(csv.DictReader(f))
    yield "# E011 合成实验逐条件对照"
    yield ""
    yield "每行按流、费率、时限定位。F40 见 mixed/no4/uniform，扫描复用相同外部请求。时间单位为虚拟 µs。"
    yield "E 代表 efficiency，T 代表 deadline_tree。救回和新增违约按 E 切换为 T 计算。"
    yield "交互为 deadline 下的增量减去 fill 下的增量。根列依次列出 fill 和 deadline，均保留 D。"
    yield from header("四格与请求身份", "条件 | 分母 | fill E | fill T | deadline E | deadline T | 根 | I | fill 救回 / 新增 | deadline 救回 / 新增")
    for r in grid:
        k = key(r)
        yield line("/".join(k), runs[k, "deadline", "deadline_tree"]["eligible"],
                   *(r[s] for s in ("fill_eff", "fill_tree", "deadline_eff", "deadline_tree")),
                   r["fill_root"] + "/" + r["deadline_root"], r["I"],
                   ids(r["fill_rescued"]) + " / " + ids(r["fill_lost"]),
                   ids(r["rescued"]) + " / " + ids(r["lost"]))
    yield ""
    yield "下表按 deadline 比较。固定上限是看完全流后的上界对照。仅当所有上限都有效时列最优值和并列上限。填满等同 cap(m)。"
    yield from header("相同接纳与 AR", "条件 | 根 | Trim | E | rate | guard | T | AR | AR 填满 | AR 固定最高人数（上限） | AR 最短排空（上限） | E 固定最高 | T 固定最高")
    for row in grid:
        k = key(row)
        def opt(p, field="most_passed", arg="best_pass"):
            f = fixed[k, p]
            return f[field] + "（" + ids(f[arg]) + "）" if f[field] else ""
        yield line("/".join(k), *(runs.get((k, "deadline", p), {}).get("passed", "")
                   for p in ("root_only", "trim", "efficiency", "tree_rate", "tree_guard", "deadline_tree", "ar_single")),
                   runs[k, "fill", "ar_single"]["passed"], opt("ar_single"),
                   opt("ar_single", "shortest_us", "best_drain"), opt("efficiency"), opt("deadline_tree"))
    yield ""
    yield "下表固定 deadline 与 T。均值按请求汇总，P95 取最近秩。D/X/V/Y 是各资源累计忙时，L/P 是总逻辑行与物理行。"
    yield from header("按期与实际开销", "条件 | 按期率 | 平均等待 | 平均响应 | P95 | 平均 TTFT | 平均 TPOT | 排空 | 接受 | L/P | D/X/V/Y 忙时 | 调用数")
    for row in grid:
        k = key(row)
        x = runs[k, "deadline", "deadline_tree"]
        yield line("/".join(k), f"{int(x['passed'])/int(x['eligible']):.2%}",
                   num(x["wait_us_mean"]), num(x["mean_us"]), x["p95_us"], num(x["mean_ttft_us"]),
                   num(x["tpot_decode_us_mean"]), x["drain_us"], x["accepted"], x["L"] + "/" + x["P"],
                   *("/".join(x[s + field] for s in "DXVY") for field in ("_busy_us", "_calls")))
    yield ""
    yield "一个实际场次可以作为多个配对的参照。每行以 case_id 相对 reference_id 的达标人数差分类。列次序没有整体优劣含义。"
    yield from header("配对次数", "类别 | 有效 | 增 | 平 | 减 | 持平且交换 | 无效")
    for label in sorted({p["kind"] for p in pairs}):
        group = [p for p in pairs if p["kind"] == label]
        valid = [p for p in group if p["valid_n"] == "1"]
        c = Counter((n > 0) - (n < 0) for n in (int(p["delta_passed"]) for p in valid))
        yield line(label, len(valid), c[1], c[0], c[-1],
                   sum(p["delta_passed"] == "0" and p["lost"] != "[]" for p in valid), len(group) - len(valid))
    yield ""
    yield "Q9 在 0 到达，Q25 在 5000 到达。下表取 no4、F=40、P=20。相同时间重复出现代表同次提交多位。"
    yield from header("两名请求的完整提交", "策略 | 请求 | 接纳 | 首位 | 逐位交付 | 首迟 j")
    for r in rows("mixed"):
        if r["request_id"] in ("Q9", "Q25") and "#uniform@" in r["case_id"]:
            yield line(r["case_id"].split("no4-")[1], r["request_id"], r["admit_us"],
                       r["first_commit_us"], r["token_us"], r["first_late_j"] or "无")


if __name__ == "__main__":
    print("\n".join(build(Path(sys.argv[1]))))
