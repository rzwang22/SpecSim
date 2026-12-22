"""Recompute the report's main tables with the standard library and stored event projections."""

import sys
from .reference import S, N, A, DATA, OLD, NEW, rows, name, same, unique
from .checks import verdict, stats

START = "<!-- evidence:start -->"
END = "<!-- evidence:end -->"


def block():
    new = unique(rows(DATA / "C/cases.gz"))
    old = unique(rows(DATA / "A/cases.gz"))
    yield START
    yield "|新组零费|A|L|IT|IT−L|两臂 / 三臂统一损失|两臂 / 三臂逐流损失|两臂 / 三臂离线空间|"
    yield "|---|---:|---:|---:|---:|---:|---:|---:|"
    for b in NEW:

        def scores(arms, h):
            return {f: {a: new[name(f, a, h, 0)]["ticks"] for a in arms} for f in N}

        z = [verdict(scores(arms, 0), scores(arms, b), dict.fromkeys(N, 1)) for arms in (A[1:], A)]

        def both(field):
            return " / ".join(str(q[field][0]) for q in z)

        a, l, i = (z[1]["R"][a] for a in A)
        yield f"|{b or 'P'}|{a}|{l}|{i}|{i - l}|{both('uniform')}|{both('individual')}|{both('space')}|"
    yield ""
    yield "|条件，差值为 IT−L|P|计时块 1|计时块 2|计时块 3|"
    yield "|---|---:|---:|---:|---:|"
    for title, source, blocks, flows, t in [
        ("旧流原块，0", old, OLD, S, 0),
        ("S08 换 S04，0", old, OLD, S[:-1] + ("S04",), 0),
        ("S01/03/04/05，0", old, OLD, [S[i] for i in (0, 2, 3, 4)], 0),
        ("旧流原块，750", old, OLD, S, 750),
        ("S08 原块，1700", old, OLD, ["S08"], 1700),
        ("旧流重测，0", new, NEW, S, 0),
        ("旧流重测，750", new, NEW, S, 750),
        ("S08 重测，1700", new, NEW, ["S08"], 1700),
        ("新流，750", new, NEW, N, 750),
        ("新流，1700", new, NEW, N, 1700),
    ]:

        def delta(b):
            return sum(
                source[name(f, "IT", b, t)]["ticks"] - source[name(f, "L", b, t)]["ticks"]
                for f in flows
            )

        yield "|" + title + "|" + "|".join(str(delta(b)) for b in blocks) + "|"
    yield ""
    yield "|新组零费|TTFT 总差|响应总差|equal 达标数差|tiered 达标数差|D1 差|V 差|"
    yield "|---|---:|---:|---:|---:|---:|---:|"
    for b in NEW:

        def totals(a):
            xs = [new[name(f, a, b, 0)] for f in N]
            return list(
                map(sum, zip(*(stats(x)[1:] + [x["busy"][s] for s in ("D1", "V")] for x in xs)))
            )

        yield (
            "|"
            + str(b or "P")
            + "|"
            + "|".join(str(i - l) for i, l in zip(totals("IT"), totals("L")))
            + "|"
        )
    yield END


if __name__ == "__main__":
    text = "\n".join(block())
    if sys.argv[1:] == ["check"]:
        doc = (DATA.parents[1] / "reports/E019.md").read_text()
        same(doc[doc.index(START) : doc.index(END) + len(END)], text, "report")
        print("report tables verified")
    else:
        print(text)
