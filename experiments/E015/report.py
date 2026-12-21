"""Build every presentation table from a verified run directory. No simulator imports."""

from pathlib import Path
import sys, json, gzip
from itertools import product, combinations
from collections import Counter, defaultdict
from fractions import Fraction
from experiments.E014.reference import rows, canon, check, same, estimate
from .independent import D, T, B, F, G, K, TR, HO, lower, points
from .audit import readraw
from .reference import digest


def put(dest, filename, seq):
    with (
        (dest / filename).open("xb") as g,
        gzip.GzipFile(fileobj=g, filename="", mode="wb", mtime=0) as stream,
    ):
        for item in seq:
            stream.write(canon(item) + b"\n")


def line(v):
    return "| " + " | ".join(map(str, v)) + " |"


def table(lines, title, cols, items):
    lines.extend(["", "## " + title, "", line(cols.split()), line(["---"] * len(cols.split()))])
    lines.extend(line(r) for r in items)


def totals(rs):
    return dict(n=len(rs), events=sum(x["events"] for x in rs), jobs=sum(x["jobs"] for x in rs))


def frames(log):
    turns = []
    for e in log:
        name = e["event"]
        if name == "route":
            turns.append(
                dict(
                    h=e["H"],
                    mode=e["chosen"],
                    band=e["band"],
                    begin=e["t_us"],
                    fee=e["charge"],
                    group=e["group"],
                    prefix=e["prefixes"],
                    d=0,
                    out={},
                )
            )
        if name == "start" and e["stage"] == "D":
            turns[-1]["d"] = e["duration_us"]
        if name == "start" and e["stage"] == "V":
            turns[-1].update(v=e["duration_us"], inputs=e["inputs"], bill=e["execution"])
        if name == "commit":
            turns[-1]["out"][e["request_id"]] = e["tokens"]
    return turns


def derive(source, dest):
    dest.mkdir(parents=True, exist_ok=True)
    online = rows(source / "online.gz")
    extra = rows(source / "extra.gz")
    allrows = {tuple(x["key"]): x for x in online}
    pool = rows(source / "bounds.gz")
    masks = json.loads((source / "masks.json").read_bytes())
    main = [v for v in online if not v["key"][0]]
    groups = rows(source / "groups.gz")
    cert = {(x["domain"], x["flow"], x["d"]): x for x in pool}
    lines = [
        "# E015 自动表",
        "",
        "时间单位为归一化刻度。A、S、M、L 分别为全 AR、全 SD、冻结掩码、首轮 A 的交替。时限按请求逐位判断。排空只在 equal 计一次。",
    ]
    volumes = dict(
        main=totals(main),
        blocks=totals([r for r in online if r["key"][0]]),
        extra=totals(extra),
        train=totals(rows(source / "training.gz")),
        witness=totals([w for x in pool for w in x["proofs"]]),
    )
    table(
        lines,
        "规模",
        "集合 场次 物理进程 事件",
        [[i, v["n"], v["jobs"], v["events"]] for i, v in volumes.items()],
    )
    lines += [
        "",
        f"主矩阵不同模式串 {len(set(r['modes'] for r in main))} 条。不同模式串不区分流名。下表均值分母 8。",
    ]

    def mean(xs):
        return f"{sum(xs) / 8:.3f}"

    envelope = []

    def fronts():
        for dom, d in product("RJ", D):
            c = [cert[dom, f, d] for f in F]
            yield [
                dom,
                d,
                *[mean(q["static"][m][0] for q in c) for m in "AS"],
                mean(q["B"][0] for q in c),
                *[mean(lower(q, t)[0] for q in c) for t in T],
            ]

    table(lines, "离线排空均值", "域 D 全A 全S B₀ τ0 τ125 τ500 τ1250", fronts())
    for c in pool:
        key = c["domain"], c["flow"], c["d"]
        cross = Fraction(c["threshold"])
        for t in (*T, cross):
            val, j = min((v + t * s, s) for s, v in enumerate(c["B"]) if v is not None)
            ties = [s for s, v in enumerate(c["B"]) if v is not None and v + s * t == val]
            opt = [
                a
                for a, l in c["first"].items()
                if any(z is not None and z + s * t == val for s, z in enumerate(l))
            ]
            envelope.append(
                dict(
                    key=key,
                    tau=str(t),
                    at_threshold=type(t) == Fraction,
                    ticks=str(val),
                    s=j,
                    ties=ties,
                    first=opt,
                    strict=val < c["B"][0],
                    modes="".join(m for m, ids in c["paths"][j]),
                    path_index=j,
                )
            )
    put(dest, "frontier.gz", envelope)
    table(
        lines,
        "主 D 的静态交点和零费见证",
        "流 A R最短 R切换数集合 R阈值 J最短 J阈值",
        [
            [
                f,
                cert["R", f, 4902]["static"]["A"][0],
                lower(cert["R", f, 4902], 0)[0],
                next(v["ties"] for v in envelope if v["key"] == ("R", f, 4902) and v["tau"] == "0"),
                cert["R", f, 4902]["threshold"],
                lower(cert["J", f, 4902], 0)[0],
                cert["J", f, 4902]["threshold"],
            ]
            for f in F
        ],
    )

    def sums():
        for d in D:
            m = masks[str(d)]
            for part, flows in (("训练", TR), ("保留", HO)):
                item = lambda r: [allrows[0, d, "equal", f, 0, r] for f in flows]
                yield [
                    d,
                    part,
                    m["mask"],
                    m["ties"],
                    *[sum(x["drain"] for x in item(r)) for r in K],
                    sum(x["switches"] for x in item("mask")),
                    list(map(sum, zip(*(a["visits"] for a in item("mask"))))),
                ]

    table(lines, "零费分区总排空和掩码带号访问", "D 分区 掩码 训练并列 A S M L 切换 访问0至7", sums())
    table(
        lines,
        "相对逐流静态的机会兑现",
        "D τ 集合 节省 机会 比率 胜平负",
        [
            [
                r["d"],
                r["t"],
                r["part"],
                r["gain"],
                r["room"],
                r["ratio"] or "NA",
                "/".join(str(len(x)) for x in r["B0"]),
            ]
            for r in groups
            if r["r"] == "mask"
        ],
    )
    table(
        lines,
        "全部32人的时限与个体损益",
        "D τ 时限 A达标 S达标 M达标 L达标 M救回 M新增 M响应更快 M响应更慢",
        (
            [
                d,
                t,
                g,
                *[sum(len(allrows[0, d, g, f, t, r]["ok"]) for f in F) for r in K],
                *[
                    ",".join(i for f in F for i in allrows[0, d, g, f, t, "mask"]["vs"]["A"][k]) or "—"
                    for k in ("saved", "lost", "faster", "slower")
                ],
            ]
            for d, t, g in product(D, T, G)
        ),
    )
    table(
        lines,
        "D=3000，零费掩码相对 A",
        "流 排空 差值 D忙 V忙 切换 命中 响应均值 P95 TTFT均值 TTFT尾 等待最大 更快 更慢",
        (
            [
                f,
                r["drain"],
                r["vs"]["A"]["drain"],
                r["busy"]["D"],
                r["busy"]["V"],
                r["switches"],
                r["hits"],
                *r["response"],
                *r["ttft"],
                r["wait"],
                *["/".join(r["vs"]["A"][s]) or "—" for s in ("faster", "slower")],
            ]
            for f in F
            for r in [allrows[0, 3000, "equal", f, 0, "mask"]]
        ),
    )

    def ranks(b, d, f):
        times = {r: allrows[b, d, "tiered", f, 0, r]["drain"] for r in K[:3]}
        return "<".join(
            "=".join(r for r in K[:3] if times[r] == t) for t in sorted(set(times.values()))
        )

    def sensitivity():
        for d, b in product((3000, 4902), (0, *B)):
            x = lambda f, r: allrows[b, d, "tiered", f, 0, r]
            yield [
                d,
                b,
                *[sum(x(f, r)["drain"] for f in HO) for r in K[:3]],
                "/".join(
                    f + r
                    for f, r in product(HO, K[:3])
                    if x(f, r)["path"] != allrows[0, d, "tiered", f, 0, r]["path"]
                )
                or "—",
                "/".join(f for f in HO if ranks(b, d, f) != ranks(0, d, f)) or "—",
            ]

    table(lines, "保留区块敏感性，0 为合并拟合", "D 区块 A S M 改路径 改排名流", sensitivity())
    fliprows = []
    logs = []

    def fetch(v):
        return readraw(source, v["case"])[0]

    for c in pool:
        if (c["domain"], c["flow"], c["d"]) == ("R", "S08", 4902):
            for p in c["proofs"][-2:]:
                logs.append(fetch(p))
    for flip in extra:
        if "control" not in flip:
            continue
        f = flip["key"][3]
        j = flip["control"]["step"]
        prefix = None
        for v in [allrows[0, 3000, "equal", f, 0, r] for r in ("A", "mask")] + [flip]:
            raw = fetch(v)
            logs.append(raw)
            steps = frames(raw["events"])
            if prefix is None:
                prefix = steps[: j - 1]
            same(steps[: j - 1], prefix, "shared history")
            step = steps[j - 1]
            fliprows.append(
                [
                    f,
                    j,
                    v["key"][-1] if v != flip else "反转",
                    step["begin"],
                    step["d"],
                    step["v"],
                    list(map(len, step["out"].values())),
                    sum(z["d"] for z in steps[j:]),
                    sum(z["v"] for z in steps[j:]),
                    v["switches"],
                    v["drain"],
                ]
            )
    table(
        lines,
        "共同历史后仅反转一轮，零费",
        "流 轮 策略 起点 D V 各交付 后续D 后续V 切换 总排空",
        fliprows,
    )
    for c in pool:
        if (c["domain"], c["flow"], c["d"]) == ("J", "S02", 4902):
            logs.append(fetch(c["proofs"][1]))
    put(dest, "examples.gz", logs)
    # Check the whole physical path under deadline changes and affine switch translations.
    paths = {}
    losses = []
    ties = []
    for x in main:
        _, d, g, f, t, r = x["key"]
        log = fetch(x)["events"]
        ticks = defaultdict(list)
        starts = defaultdict(list)
        state = frames(log)
        shift = 0
        for z in state:
            z["begin"] -= shift
            shift += z.pop("fee")
        path_key = (d, f, r)
        same(state, paths.setdefault(path_key, state), "invariant operation")
        for e in log:
            if e["event"] == "commit":
                i = e["request_id"]
                ticks[i] += [e["t_us"]] * len(e["tokens"])
                starts[i] += [e["step"]] * len(e["tokens"])
        if r == "A":
            base = ticks
        if r == "mask":
            for i, p in x["people"].items():
                ref = allrows[0, d, g, f, t, "A"]["people"][i]
                chg = [n for n, (v, u) in enumerate(zip(ticks[i], base[i], strict=True)) if v > u]
                loss = None
                if chg:
                    j = chg[0]
                    step = starts[i][j]
                    v = state[step - 1]
                    loss = dict(
                        j=j + 1,
                        step=step,
                        mode=v["mode"],
                        d=v["d"],
                        v=v["v"],
                        delay=ticks[i][j] - base[i][j],
                        prior_switches=sum(
                            a != b for a, b in zip(x["modes"][:step], x["modes"][1:step])
                        ),
                    )
                losses.append(
                    dict(
                        key=x["key"],
                        id=i,
                        first_slower=loss,
                        delta={k: p[k] - ref[k] for k in ("response", "wait", "ttft")},
                        first_late=p["first_late"],
                        max_late=p["max_late"],
                        final=p["state"],
                        baseline=ref["state"],
                    )
                )
        for m in K:
            if m >= r:
                continue
            other = allrows[0, d, g, f, t, m]
            if x["drain"] == other["drain"] and x["people"] != other["people"]:
                ties.append([x["case"], other["case"]])
    put(dest, "people.gz", losses)
    lines += [
        "",
        f"同排空而逐人状态、等待或时延有差异的正式策略对共 {len(ties)}。",
        f"67 与 68 的训练掩码合计分别为 {sum(r['drain'] for r in extra if r['key'][4] == 67)}、{sum(r['drain'] for r in extra if r['key'][4] == 68)}。",
        f"主矩阵、分块、反转与阈值、训练、见证共 {sum(a['n'] for a in volumes.values())} 场，{sum(a['jobs'] for a in volumes.values())} 个进程和 {sum(a['events'] for a in volumes.values())} 条事件。",
    ]
    (dest / "E015-tables.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    derive(*map(Path, sys.argv[1:]))
