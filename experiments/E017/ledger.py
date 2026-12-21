"""Render a compact human-readable ledger from the independently checked case rows."""

from pathlib import Path
from statistics import median
import sys
from .matrix import name, P
from experiments.E013.work import read, FLOWS


def line(*xs):
    print("|" + "|".join(str(v) for v in xs) + "|")


def head(*labels):
    line(*labels)
    line(*["---"] * len(labels))


def both(x, y):
    return f"{x} → {y}"


def late(x):
    return f"{x['first_late'] or '✓'}/{x['max_late']}"


def show(folder):
    rows = dict(read(folder / "cases.gz"))

    def all_people(r, a="orig", t=0, p="4902", g="equal"):
        res = {}
        for f in FLOWS:
            res.update(rows[name((a, p, t, f, g, r))]["people"])
        return res

    print("# E017 逐人及路径对照\n")
    print(
        "单位为刻度。差取前者减后者。首违一栏给出首次违约位置/最大迟到，✓ 表示全前缀按时。预算副本和重复计时不增加独立样本数。"
    )
    print("\n## 原到达、主价、零切换费\n")
    head(
        "人",
        "等待 L → IT",
        "入批后首交付 L → IT",
        "TTFT L → IT",
        "响应 L → IT",
        "同一首违 L → IT",
        "分层首违 L → IT",
        "ΔTTFT L−A",
        "ΔTTFT CT−IT",
        "Δ响应 CT−IT",
    )
    a, l, it, ct = [all_people(r) for r in ("A", "L", "IT", "CT")]
    u, v = [all_people(r, g="tiered") for r in ("L", "IT")]
    for i, y in it.items():
        x = l[i]
        line(
            i,
            *[both(x[k], y[k]) for k in ("wait", "service", "ttft", "response")],
            both(late(x), late(y)),
            both(late(u[i]), late(v[i])),
            x["ttft"] - a[i]["ttft"],
            ct[i]["ttft"] - y["ttft"],
            ct[i]["response"] - y["response"],
        )

    print("\n## IT−L 个体方向\n")
    print("各行固定一个条件，身份为原输入 ID。只列严格变化，未列代表持平。\n")
    head("到达/价/τ", "指标", "改善", "恶化")
    for a, p, t in [(a, "4902", t) for a in P["arrivals"] for t in P["jitter"]] + [
        ("orig", p, 0) for p in ["2000", "shape"]
    ]:
        for metric in ("ttft", "response", "equal", "tiered"):
            time = metric in ("ttft", "response")
            x, y = [all_people(q, a, t, p, "equal" if time else metric) for q in ("IT", "L")]

            def value(person):
                return person[metric] if time else int(person["state"] == "late")

            d = {i: value(x[i]) - value(y[i]) for i in x}
            line(
                f"{a}/{p}/{t}",
                metric,
                *[
                    ", ".join(f"{i}({n:+})" if time else i for i, n in d.items() if n * sign > 0)
                    or "无"
                    for sign in [-1, 1]
                ],
            )

    print("\n## 首次动作不同的探索\n")
    print("共同前史至该轮 begin 前。左侧只反转此轮，其余轮根据新状态恢复自然动作。同轨迹无反转。\n")
    head("价/流/对照", "轮", "左侧", "强制一次", "右侧")
    for x, y, j, z in read(folder / "forks.gz"):
        _, p, _, f, _, r = x.split("-")
        line(
            p + "/" + f + "/" + r + "−" + y.split("-")[-1],
            j or "同轨迹",
            rows[x]["ticks"],
            rows[z]["ticks"] if j else "—",
            rows[y]["ticks"],
        )


def cpu(folder):
    from experiments.E018.legacy import validate

    validate(folder / "cpu.gz")
    env, cases, _, errors, *rows = read(folder / "cpu.gz")
    print("\n## CPU 诊断\n")
    print(
        "同一 ID、槽序和实根的 L 动作相对 A 的配对。条件不同的样本不进入配对。差为 D1 模型阶段与 V 耗时之和减去 A 的 V 耗时，同块同次配对，单位 ns。构树、选树及假设切换费另列。\n"
    )

    def binding(c):
        return [(m["id"], m["prefix"]) for m in c["members"]]

    head("块", "样本", "AR", "差中位", "差 MAD")
    if errors:
        raise ValueError("model discrepancy")
    for b in env["plan"]["blocks"]:
        costs = {(k, a, j): x["total"] for s, j, k, a, x in rows if s == b}
        for k, c in cases.items():
            if c["mode"] != "L":
                continue
            ref = next((i for i, z in cases.items() if "/A/" in i and binding(c) == binding(z)), None)
            if ref:
                z = [
                    costs[k, "D1", j] + costs[k, "V", j] - costs[ref, "V", j]
                    for j in range(env["plan"]["pairs"])
                ]
                line(b, k, ref, median(z), median(abs(x - median(z)) for x in z))


if __name__ == "__main__":
    show(Path(sys.argv[1]))
    cpu(Path("results/E017"))
