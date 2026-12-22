"""Render checked quantities without a second pass through production summaries."""

from fractions import Fraction
from io import StringIO


def render(stats, alignment):
    out = StringIO()

    def emit(*a):
        print(*a, file=out)

    def row(*cells):
        emit("| " + " | ".join(map(str, cells)) + " |")

    def head(text):
        row(*text.split())
        row(*(["---"] * len(text.split())))

    def ms(q):
        return f"{float(Fraction(q) / 1000000):.4f}"

    emit(
        "# E020 独立复算表\n\n每块先在流内镜像平均，再按流求和。表格展示舍入不参与判定。总差和分项均取 IT 减 L。误差取预测减实测。\n"
    )
    head(
        "块 口径 分母ns L_ns IT_ns A_ns Δ_ns Δ刻度 预选 最优 统一损失ns 相对损失 逐流损失ns 先知空间ns 命中"
    )
    for s in stats:
        for n in [2, 3]:
            d = s["deploy"][f"P0/{n}/all"]
            a = d["observed"]
            row(
                s["block"],
                n,
                s["den"],
                a[-2],
                a[-1],
                a[0] if n == 3 else "—",
                d["delta"],
                f"{float(d['delta'] * 5000 / s['den']):.3f}",
                d["pick"],
                ",".join(d["optimal"]),
                d["uniform"],
                f"{float(d['relative']):.4%}" if d["relative"] is not None else "—",
                d["local"],
                d["oracle"],
                d["hits"],
            )
    emit("\n## 按流和去一，单位 ms\n")
    head("块 流 A L IT Δ 去掉该流的Δ 去掉后P选 去掉后统一损失")
    for s in stats:
        for f, c in s["components"].items():
            d = s["deploy"]["P0/2/" + f]
            row(
                s["block"],
                f,
                *[ms(c[k]["T"]) for k in ["A", "L", "IT"]],
                ms(c["IT"]["T"] - c["L"]["T"]),
                ms(d["delta"]),
                d["pick"],
                ms(d["uniform"]),
            )
    emit("\n## 自然开销差，单位 ms\n")
    cols = "D1 V build select residual T schedule settle wrapper idle other".split()
    head("块 " + " ".join(cols))
    for s in stats:
        row(s["block"], *[ms(s["totals"]["IT"][k] - s["totals"]["L"][k]) for k in cols])
    emit(
        "\n## 历史预测与配对误差，单位 ms\n\n共享、独有两列合并 D1 与 V，取实测减预测。再加遗漏决策与余量即等于总差误差的相反数。R+ 已含决策。\n"
    )
    head("块 预测 Δ预测 逐流MAE 总差误差 统一损失 共享 独有 遗漏决策 余量")
    for s, x in zip(stats, alignment):
        for k, v in x["drift"].items():
            d = s["deploy"][k.replace("-", "") + "/2/all"]
            row(
                s["block"],
                k,
                ms(d["estimate"]),
                ms(d["mae"]),
                ms(d["error"]),
                ms(d["uniform"]),
                *[ms(Fraction(v[t + "_V"]) + Fraction(v[t + "_D1"])) for t in ("shared", "unique")],
                ms(v["omitted"]),
                ms(v["residual"]),
            )
    emit(
        "\n## 交付质量，单位为该块刻度\n\n每臂每块 32 个请求各 2 次，列为均值/P95，最后两列为全位置均准时的人次。\n"
    )
    head("块 臂 等待 入批至首位 TTFT 响应 equal tiered")
    for s in stats:
        for a, m in s["latency"].items():
            row(
                s["block"],
                a,
                *[
                    "/".join(f"{float(u):.2f}" for u in m[k])
                    for k in ("wait", "service", "ttft", "response")
                ],
                m["equal"],
                m["tiered"],
            )
    emit("\n## IT 相对 L 的个体交换\n\n后缀为镜像半段。全部 ID、逐位违约与时差在 analysis.gz。\n")
    head("块 指标 提早 延后 最大伤害刻度 最受损ID")
    for s in stats:
        for k in ("wait", "service", "ttft", "response"):
            m = s["contrast"]["L"][k]
            row(
                s["block"],
                k,
                len(m["better"]),
                len(m["worse"]),
                f"{float(m['max_harm']):.2f}",
                max(m["delta"], key=m["delta"].get) if m["worse"] else "—",
            )
    for s in stats:
        m = s["contrast"]["L"]
        emit("\n###", s["block"], "\n")
        for k in ("equal", "tiered"):
            for v, title in (("rescue", "救回"), ("harm", "新增违约")):
                emit(k, title, "、".join(m[k][v]) or "无", "\n")
        emit("首位更早但完成更晚", "、".join(m["early_late"]) or "无", "\n")
        emit("N06A 第二位刻度，equal 截止 20000，tiered 截止 11000。\n")
        for a, i, r, x in s["people"]:
            if i == "N06A":
                emit(f"- {a}.{r} 为 {float(x['relative'][1]):.3f}")
    return "\n".join(s.rstrip() for s in out.getvalue().splitlines())+"\n"
