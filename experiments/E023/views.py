"""Readable extracts of the preregistered analysis. No fitting, selection or policy imports."""

from collections import defaultdict
from fractions import Fraction as Q
from pathlib import Path
import sys
from .integrity import ROOT, exact, decode, same, check


def ms(v):
    return f"{float(Q(v) / 10**6):.4f}"


def tick(v):
    return f"{float(Q(v)):.2f}"


def mean(v):
    return Q(sum(v), len(v))


def tsv(rows):
    return "".join("\t".join(map(str, row)) + "\n" for row in rows)


def table(head, rows):
    out = [
        "| " + " | ".join(map(str, row)) + " |"
        for row in [head.split(), ["---"] * len(head.split()), *rows]
    ]
    check(all(z.count("|") == out[0].count("|") for z in out), "columns")
    return "\n".join(out)


def charts(root):
    x = decode((root / "summary.json").read_bytes())
    p = x["performance"]
    m = p["main"]
    values = p["flows"]
    people = dict(exact(root / "individual.gz", typ=list))
    tiles = {}
    files = {}
    data = [
        [
            "flow",
            "H",
            "P_ticks",
            "L-I_ns",
            "sign",
            "result",
            "measured_minus_predicted_ns",
            "loss_ns",
            "H-MH_ns",
            "R-MR_ns",
            "I_ns",
            "L_ns",
            "H_ns",
            "R_ns",
        ]
    ]
    for f, z in values.items():
        data.append(
            [
                f,
                *[z[k] for k in "H P actual sign result error_ns loss residual opposite".split()],
                *z["C"],
            ]
        )
    files["flows.tsv"] = tsv(data)
    tiles["main"] = table(
        "指标 事前刻度 整场均值差（ns） 换算毫秒",
        [
            [name, pred, m[k], ms(m[k])]
            for name, pred, k in (
                ("G（最佳固定−H）", 32965, "G"),
                ("I−H", 52921, "I_H"),
                ("L−H", 32965, "L_H"),
                ("G_count", 32519, "G_count"),
                ("R−H", 85886, "R_H"),
                ("J", 42943, "J"),
                ("D", 42943, "D"),
                ("G_comb", 32965, "G_comb"),
                ("H−M_H", 0, "H_residual"),
                ("R−M_R", 0, "R_residual"),
                ("逐会话先选", 32965, "within"),
            )
        ],
    )
    tiles["sessions"] = table(
        "会话 固定赢家 G J D 镜像0的G 镜像1的G",
        [
            [
                k,
                "/".join(v["fixed"]),
                ms(v["G"]),
                ms(v["J"]),
                ms(v["D"]),
                *[ms(p["split"][f"[{k}, {n}]"]["G"]) for n in (0, 1)],
            ]
            for k, v in p["sessions"].items()
        ],
    )
    files["sessions.tsv"] = tsv(
        [
            [
                "s",
                "mirror",
                "fixed",
                "G_ns",
                "J_ns",
                "D_ns",
                "group_G_ns",
                "comb_G_ns",
                "I_ns",
                "L_ns",
                "H_ns",
                "R_ns",
            ]
        ]
        + [
            [s, n, "/".join(v["fixed"]), v["G"], v["J"], v["D"], v["G_count"], v["G_comb"], *v["C"]]
            for s in ["all", *p["sessions"]]
            for n in ("mean", 0, 1)
            for v in [
                (m if n == "mean" else p["halves"][str(n)])
                if s == "all"
                else p["sessions"][s]
                if n == "mean"
                else p["split"][f"[{s}, {n}]"]
            ]
        ]
    )
    tiles["groups"] = table(
        "I与L的D1/V 流数 H选L 预测L−I 实测L−I 固定赢家 G",
        [
            [
                label,
                z["n"],
                z["L"],
                z["p"],
                ms(Q(z["C"][1]) - Q(z["C"][0])),
                "/".join(z["fixed"]),
                ms(z["G"]),
            ]
            for label, z in p["counts"].items()
        ],
    )
    tiles["arms"] = table(
        "臂 T D1 构造 选树 V 查表 剩余",
        [
            [
                a,
                *[
                    ms(Q(x["parts"]["all/" + a][k]) * 92)
                    for k in ("T", "D1", "build", "select", "V", "entry", "residual")
                ],
            ]
            for a in "ILHR"
        ],
    )
    tiles["shifts"] = table(
        "替换项 G G_count J D G_comb",
        [
            [k, *[ms(p["shifts"][k][t]) for t in ("G", "G_count", "J", "D", "G_comb")]]
            for k in ("P", "D1", "V", "other", "D1+V", "D1+V+other")
        ],
    )
    worst = max(values, key=lambda f: Q(values[f]["loss"]))
    tiles["cases"] = table(
        "流 H 预测L−I（刻度） I L 实测L−I 误差 H−同期同动作固定臂",
        [
            [
                f,
                v["H"],
                v["P"],
                *map(ms, v["C"][:2]),
                ms(v["actual"]),
                ms(v["error_ns"]),
                ms(v["residual"]),
            ]
            for f in ("8561", "8761", "8526", "7488", worst)
            for v in [values[f]]
        ],
    )
    tiles["loss"] = table(
        "对照 时延项 变好/持平/变差 均差 最大损害 最差会话/块/流/镜像/请求/源",
        [
            [
                a,
                label,
                "/".join(map(str, d["counts"])),
                tick(d["mean"]),
                tick(d["max"]),
                "/".join(map(str, d["worst"])),
            ]
            for a in "ILR"
            for k, label in zip(("wait", "ttft", "response"), ("等待", "TTFT", "响应"))
            for d in [x["harm"][a][k]]
        ],
    )
    tiles["slo"] = table(
        "对照 时限 救回 新增 违约位置H/对照 最迟H/对照 救回/新增涉及的不同组合请求",
        [
            [
                a,
                k,
                d["rescue"],
                d["new"],
                "/".join(map(str, d["late"])),
                "/".join(map(tick, d["peak"])),
                "/".join(
                    str(
                        sum(
                            v[k][field] > 0
                            for label, v in people.items()
                            if label.startswith(a + "/") and label[2].isdigit()
                        )
                    )
                    for field in ("rescue", "new")
                ),
            ]
            for a in "ILR"
            for k in ("equal", "tiered")
            for d in [x["harm"][a][k]]
        ],
    )
    omit = []
    for tag in ["session", "flow", "source"]:
        u = p["omit_" + tag]
        for k in ["G", "G_count", "J", "D", "G_comb"]:
            pairs = [(Q(z[k]), i) for i, z in u.items()]
            lo, left = min(pairs)
            hi, right = max(pairs)
            omit.append(
                [
                    tag,
                    k,
                    str(sum(a > 0 for a, b in pairs)) + "/" + str(len(pairs)),
                    ms(lo),
                    left,
                    ms(hi),
                    right,
                    max(pairs, key=lambda r: abs(r[0] - Q(m[k])))[1],
                ]
            )
    tiles["omit"] = table("删除单位 指标 正值/总数 最小值 删除 最大值 删除 最大绝对影响", omit)
    files["exposure.tsv"] = tsv(
        [
            [
                "source",
                "flows_removed",
                "remaining",
                "remaining_H_L",
                "fixed",
                "G_ns",
                "G_count_ns",
                "J_ns",
                "D_ns",
                "G_comb_ns",
            ]
        ]
        + [
            [
                k,
                v["exposure"],
                v["n"],
                v["L"],
                "/".join(v["fixed"]),
                *[v[q] for q in "G G_count J D G_comb".split()],
            ]
            for k, v in p["omit_source"].items()
        ]
    )

    def human(v):
        return [
            *(tick(v[t]["mean"]) for t in ("wait", "ttft", "response")),
            *[v[t][j] for t in ("equal", "tiered") for j in ("rescue", "new")],
        ]

    files["individual.tsv"] = tsv(
        [
            [
                "reference",
                "group",
                "n",
                "wait",
                "ttft",
                "response",
                "equal_rescue",
                "equal_new",
                "tiered_rescue",
                "tiered_new",
            ]
        ]
        + [[*label.split("/"), v["n"], *human(v)] for label, v in people.items()]
    )
    repeat = defaultdict(list)
    for s, b, f, n, xh, xr in exact(root / "matched.gz", 1472, list):
        for a, rule, actual, fixed, delta, key, chosen in [xh, xr]:
            check(key and chosen and delta == actual - fixed, "match")
            repeat[a, rule].append(delta)
    tiles["same"] = table(
        "实跑 同动作固定臂 配对数 较快/相同/较慢 均差 最小 最大",
        [
            [
                a,
                k,
                len(vals),
                "/".join(str(sum((v > 0) - (v < 0) == q for v in vals)) for q in (-1, 0, 1)),
                ms(mean(vals)),
                ms(min(vals)),
                ms(max(vals)),
            ]
            for (a, k), vals in sorted(repeat.items())
        ],
    )
    tiles["clocks"] = table(
        "窗口 个数 wall thread process wall−thread process−thread 负差数（后两列）",
        [
            [
                k,
                vals[0]["n"],
                *[f"{float(Q(v['mean'])):.1f}" if v["n"] else "空" for v in vals],
                "/".join(str(t.get("negative", "空")) for t in vals[-2:]),
            ]
            for k, vals in x["clocks"].items()
        ],
    )
    order = defaultdict(list)
    for s, b, idx, pos, f, a, n, l, prior, place, c, win in exact(root / "order.gz", 5888, list):
        for key, v in (
            ("session", s),
            ("block", b),
            ("panel", pos),
            ("position", l),
            ("mirror", n),
            ("prior", prior or "none"),
            ("seam", place),
        ):
            order[key, v, a].append(c["T"])
    files["position.tsv"] = tsv(
        [["feature", "value", "role", "n", "mean_ns"]]
        + [[*k, len(v), mean(v)] for k, v in sorted(order.items())]
    )
    import ast

    lines = (root / "rounds.tsv").read_text().splitlines()
    rows = []
    for raw in lines[1:]:
        f, a, j, names, h, chosen, width, band, t, delivery, *_ = raw.split("\t")
        if f in ("8561", "8761") and a == "L" and int(j) <= 8:
            render = lambda col: " / ".join(",".join(map(str, v)) or "∅" for v in ast.literal_eval(col))
            rows.append(
                [
                    f,
                    j,
                    "".join(i[-1] for i in ast.literal_eval(names)),
                    h,
                    render(chosen),
                    width,
                    band,
                    t,
                    render(delivery),
                ]
            )
    check(len(rows) == 16, "case rounds")
    tiles["paths"] = table("L流 轮 槽 长度 已选token S 档 V 提交token", rows)
    return tiles, files


def render(root, create=False):
    tiles, files = charts(root)
    for name, v in files.items():
        if create:
            with (ROOT / name).open("x") as fp:
                fp.write(v)
        else:
            same((ROOT / name).read_text(), v, name)
    doc = Path("reports/E023.md")
    if create:
        for name, body in tiles.items():
            print("<!-- " + name + " -->\n" + body + "\n")
    else:
        report = doc.read_text()
        for name, body in tiles.items():
            check(report.count("<!-- " + name + " -->\n" + body + "\n") == 1, name)
        print("verified tables", len(tiles), "indexes", len(files))


if __name__ == "__main__":
    render(Path(sys.argv[1]), "--create" in sys.argv)
