"""Independent integer input reference for complete formal runs. Standard library only."""

from hashlib import sha256
from statistics import median
from fractions import Fraction
from itertools import product
from functools import cache
from pathlib import Path
import sys
from experiments.E014.reference import (
    check,
    canon,
    same,
    unique,
    original,
    estimate,
    band,
    bill,
    subsets,
    rows,
    TIMING,
)

FLOWS = tuple(f"S0{i}" for i in range(1, 9))
HOLD = ("S02", "S03", "S07", "S08")
BLOCKS = (13013, 23013, 33013)
ARR = (0, 0, 6000, 11000)
RES = dict(D1="draft", D2="draft", V="verify")
TEXT, SIZE, Y, POOL = original()


def digest(x):
    return sha256(canon(x)).hexdigest()


def rounded(x):
    return int(x + Fraction(1, 2))


@cache
def coefficients(block):
    shapes = {k: v["shape"] for k, v in rows(TIMING / "keys.gz") if k.startswith("train/")}
    normal = {
        k
        for c, j, s, k in rows(TIMING / "links.gz")
        if k in shapes and s == "V" and "-ar_single#" in c and shapes[k]["m"] == 2
    }
    series = {k: [] for k in shapes}
    for b in [block] if block else BLOCKS:
        for x in rows(TIMING / f"{b}.gz"):
            if x[0] in series:
                series[x[0]].append(x)
    check(
        len(normal) == 85 and all(len(v) == (5 if block else 15) for v in series.values()),
        "timing coverage",
    )
    ref = median([Fraction(median(x[1] for x in series[k])) for k in normal])
    data = []
    base = []
    for k, s in shapes.items():
        if "/D/" not in k:
            continue
        rs = series[k]
        t = median(x[1] for x in rs)
        a = median(x[3] for x in rs)
        if s["m"] == 2 and sum(s["expand"]) == 4:
            base.append((t, a))
        data.append(("D1", s["m"], band(max(s["H"])), Fraction(a)))
        q = [x + 1 for x, n in zip(s["H"], s["expand"]) for _ in range(n)]
        if q:
            data.append(("D2", len(q), band(max(q)), Fraction(median(x[1] - x[3] for x in rs))))
    check(len(base) == 115 and len(data) == 271, "train D")
    table = {}
    for stage in ("D1", "D2"):
        for m, b in product(range(1, 3 if stage == "D1" else 5), range(4)):
            for level, name in ((3, "bin"), (2, "count"), (1, "global")):
                ns = [v[-1] for v in data if v[:level] == (stage, m, b)[:level]]
                if ns:
                    break
            table[f"{stage}/{m}/{b}"] = [rounded(median(ns) * 5000 / ref), name]
    totals, d1 = zip(*base)
    return table, Fraction(median(d1), median(totals))


@cache
def rates(family, rule):
    block = int(family) if family in map(str, BLOCKS) else 0
    v = estimate(block)
    d, factor = coefficients(block)
    if block or family == "shape":
        return v, d
    if family.startswith("scan") or (family.startswith("total") and rule == "L"):
        return v, dict(a=int(family[4:] if family.startswith("scan") else family[5:]), b=1)
    p = int(family.removeprefix("total"))
    a = rounded(p * factor)
    return v, dict(a=a, b=p - a, **(dict(total=p) if family.startswith("total") else {}))


def quote(d, k, h, tail=False):
    m = len(h)
    s = max(h)
    b = band(s)
    if "a" in d:
        t = d["total"] if k == "D1" and tail and "total" in d else d["a" if k == "D1" else "b"]
        origin = "fixed"
    else:
        t, origin = d[f"{k}/{m}/{b}"]
    return dict(ticks=t, source=origin, pad=m * s - sum(h), n=m, band=b, width=s)


@cache
def pick(active, kind, family, cost):
    # Independent global bit masks, including virtual child placeholders only inside this oracle.
    g = rates(family, "U")[0]
    prefix = {i: Y[i][:n] for i, n in active}
    ids = list(prefix)
    rank = {i: j for j, i in enumerate(ids)}
    h = [SIZE[i] + n for i, n in active]
    pool = {}
    for i, p in prefix.items():
        base = POOL[i, p]
        first = {z: q for z, q in base.items() if len(z) == len(p) + 1}
        if kind == "cap":
            first.update({z + "?": q for z, q in first.items() if not z.endswith("␃")})
        pool[i, p] = base if kind == "F" else first

    def option(edges):
        r = [1 + sum(i == a for a, p, q in edges) for i in ids]
        v = bill(g, h, r)
        t = cost + v["ticks"]
        n = len(ids) * 1000 + sum(q for a, p, q in edges)
        key = (-Fraction(n, t), t, len(edges), [(rank[a], len(p), p) for a, p, q in edges])
        return key, dict(
            ids=[[a, p] for a, p, q in edges], N=n, T=t, V=v["ticks"], S=v["S"], source=v["source"], r=r
        )

    return min(
        (option(edges) for edges in subsets("tree_rate", ids, prefix, rank, pool)), key=lambda x: x[0]
    )[1]


def frontier(flow, domain):
    check(flow in FLOWS and domain in ("AL", "ALF"), "domain")
    grid, fees = rates("4902", "U")
    start = ((0, 0, 0, 0), (0, 1))
    graph = {}
    pending = [start]
    while pending:
        node = pending.pop()
        if node in graph:
            continue
        counts, slots = node
        active = tuple((flow + "ABCD"[i], counts[i]) for i in sorted(slots))
        graph[node] = edges = []
        for k in domain:
            if k == "A":
                w = dict(
                    ids=[], T=bill(grid, [SIZE[i] + n for i, n in active], [1] * len(active))["ticks"]
                )
            else:
                if k == "F" and min(n for i, n in active) == 11:
                    continue
                w = pick(active, k, "4902", fees["a"] + (k == "F") * fees["b"])
            c = list(counts)
            for i in slots:
                who = flow + "ABCD"[i]
                c[i] += 1 + sum(a == who and Y[a].startswith(p) for a, p in w["ids"])
            queue = [i for i, n in enumerate(c) if n == 0]
            nxt = [i if c[i] < 12 else queue.pop(0) if queue else None for i in slots]
            dest = tuple(c), tuple(i for i in nxt if i is not None)
            if dest[1]:
                pending.append(dest)
            edges.append([k, w, dest])
    labels = {}
    states = {}
    for node in sorted(graph, key=lambda x: -sum(x[0])):
        edges = graph[node]
        t, j = min((w["T"] + (labels[y][0] if y[1] else 0), j) for j, (k, w, y) in enumerate(edges))
        labels[node] = t, j
        states[canon(node)] = [node, t, edges[j][0], edges]
    plan = []
    path = ""
    case = f"oracle/{domain}-{flow}"
    node = start
    while node[1]:
        c, slots = node
        k, _, node = graph[node][labels[node][1]]
        path += k
        names = [flow + "ABCD"[i] for i in slots]
        u = dict(
            case=case, step=len(path), members=names, roots=[Y[a][: c[i]] for i, a in zip(slots, names)]
        )
        plan.append(dict(u, stage="begin", action="A" if k == "A" else "D"))
        if k != "A":
            plan.append(dict(u, stage="extend", action=k == "F"))
    return dict(
        case=case, flow=flow, domain=domain, path=path, ticks=labels[start][0], plan=plan
    ), states


def audit_proof(c):
    header, states = frontier(c["flow"], c["domain"])
    same({k: v for k, v in c.items() if k != "states"}, header, "oracle header")
    check(len(c["states"]) == len(states), "oracle states")
    for x in c["states"]:
        same(x, states.pop(canon(x[0]), None), "Bellman edge/value")
    return header


def derive(key, case=None, authorized=None, flip=None, *, switch=None):
    texts, sizes, targets, pools = getattr(switch, "corpus", (TEXT, SIZE, Y, POOL))
    arr = ARR if switch is None else switch.arrivals
    resources = RES if switch is None else switch.resources
    if flip is not None:
        check(
            type(flip) is int and flip > 0 and authorized is None and key[-1] == "U",
            "positive reversal step",
        )
    family, f, term, rule = key
    case = case or "-".join(key)
    grid, d = rates(family, rule)
    d = getattr(switch, 'tariff', d)
    context = dict(bins=[8, 16, 24], charge=grid, quote=grid, unit="ticks")
    context["sha256"] = digest(context)
    names = [f + s for s in "ABCD"]
    source = getattr(switch, 'source', {i: i for i in names})
    budgets = (
        [(14000, 6000)] * 4
        if term == "equal"
        else [(7000, 4000), (15000, 9000), (12000, 5000), (22000, 8000)]
    )
    queue = []
    slots = [None, None]
    now = j = cursor = 0
    plans = [] if flip else list(authorized or [])
    registrations = []
    expected = []
    physical = {k: dict(count=0, busy=0, width=0, pad=0, positions=0) for k in resources}
    delivered = {i: [] for i in names}
    ordinal = dict.fromkeys(names, 1)
    prefix = dict.fromkeys(names, "")
    cf = []
    chosen = [0, 0]
    accepted = [0, 0]
    better = 0

    def emit(kind, i=None, branch=None, job=False, at=None, **attrs):
        who = group if job else [i] if i else []
        expected.append(
            dict(
                event=kind,
                seq=len(expected) + 1,
                case_id=case,
                t_us=now if at is None else at,
                step=j,
                members=who,
                request_id=i or (who[0] if len(who) == 1 else None),
                branch_id=branch,
                batch_id="A" if job else None,
                stage=stage if job else None,
                work_id=wid if job else None,
                resource=resources[stage] if job else None,
                deps=dep if job else [],
                **attrs,
            )
        )

    def arrivals(until):
        nonlocal cursor
        while cursor < 4 and arr[cursor] <= until:
            i = names[cursor]
            a, b = budgets[cursor]
            emit(
                "arrival",
                i,
                at=arr[cursor],
                rank=cursor,
                prompt=texts[source[i]],
                prompt_tokens=sizes[source[i]],
                limit=12,
                max_depth=2,
                budget=3,
                capacity=4,
                goal=0,
                phase_cap=0,
                first_budget_us=a,
                period_us=b,
            )
            emit("enqueue", i, at=arr[cursor])
            queue.append(i)
            cursor += 1

    def job(k, t, q, **details):
        nonlocal now, stage, wid, dep
        dep = [wid] if wid else []
        stage = k
        wid = f"{j}.A.{k}"
        registrations.append(dict(stage=k, work_id=wid, t_us=now))
        emit("create", job=True)
        arrivals(now)
        emit("ready", job=True)
        if hasattr(switch, "invoice"):
            t = switch.invoice(k, t, details, group)
        emit("start", job=True, duration_us=t, **details)
        now += t
        arrivals(now - 1)
        emit("complete", job=True)
        emit("release", job=True)
        r = physical[k]
        r["count"] += 1
        r["busy"] += t
        r["pad"] += q["pad"]
        r["width"] += q["width"] if k != "V" else q["S"]
        r["positions"] += q["width"] * q["n"] if k != "V" else q["mS"]

    def decision(name, natural, **fields):
        identity = dict(case=case, step=j, stage=name, members=group, roots=[prefix[i] for i in group])
        if flip == j and name == "extend":
            check(natural is True, "invalid reversal")
            plans.append(dict(identity, action=False))
        permits = [p for p in plans if p["step"] == j and p["stage"] == name]
        action = permits[0]["action"] if permits else natural
        emit("extension" if name == "extend" else name, natural=natural, action=action, **fields)
        if permits:
            emit("receipt", grant=dict(identity, action=action))
        return action

    emit(
        "scenario",
        resources=resources,
        **(dict(protocol="staged-1") if switch is None else switch.header()),
        fees=d,
        context=context,
        rule=rule,
        m=2,
        batch_budget=4,
    )
    stage = wid = dep = None
    while True:
        arrivals(now)
        while queue and None in slots:
            s = slots.index(None)
            slots[s] = queue.pop(0)
            emit("admit", slots[s], slot=s, batch="A", balance=slots.count(None) - 2)
        group = [i for i in slots if i]
        if not group:
            if cursor < 4:
                now = arr[cursor]
                continue
            break
        j += 1
        emit(
            "step",
            target="A",
            draft=None,
            slots=dict(A=list(slots), B=[None, None]),
            waiting=list(queue),
            balance=-len(group),
            prepared=False,
            producer=None,
            fallback=False,
        )
        roots = [
            dict(
                request_id=i,
                root=prefix[i],
                round_id=ordinal[i],
                H=sizes[source[i]] + len(prefix[i]),
                remaining=12 - len(prefix[i]),
            )
            for i in group
        ]
        if switch is None:
            sd = decision("begin", "A" if rule == "A" else "D", frozen=roots) == "D"
        else:
            sd = switch.begin(case, rule, j, slots.copy(), roots, plans, emit, job)
        active = tuple(sorted((i, len(prefix[i])) for i in group))
        src = {i: {} for i in group}

        def layer(k, qs, quote_d):
            job(k, quote_d["ticks"], quote_d, queries=qs, quote=quote_d)
            count = 0
            for x in qs:
                i = x["request_id"]
                p = x["parent"]
                nodes = [[a, v] for a, v in pools[source[i], prefix[i]].items() if a[:-1] == p]
                emit("read", i, p, True, query=x, nodes=nodes)
                for a, v in nodes:
                    src[i][a] = wid
                count += len(nodes)
            for i in group:
                for p in sorted(src[i]):
                    if src[i][p] != wid:
                        continue
                    emit(
                        "pending",
                        i,
                        p[:-1],
                        True,
                        path=p,
                        producer=wid,
                        node_id=wid + "/" + p,
                        parent_id=None if k == "D1" else src[i][p[:-1]] + "/" + p[:-1],
                        score=pools[source[i], prefix[i]][p],
                        reason="draft_complete",
                        round_id=ordinal[i],
                    )
            emit("published", job=True, count=count)

        ids = []
        if sd:
            q = quote(d, "D1", [x["H"] for x in roots], all(x["remaining"] == 1 for x in roots))
            layer("D1", [dict(x, parent=x["root"], parent_id=None, producer=None) for x in roots], q)
            if hasattr(switch, "after_publish"):
                switch.after_publish(emit, job, roots, wid)
            if hasattr(switch, "choose"):
                w = switch.choose(active, emit)
            elif switch is not None:
                w = pick(active, "L", family, q["ticks"])
                emit("select", paid=q["ticks"], winner=w)
            else:
                qs = [
                    dict(x, parent=p, parent_id=wid + "/" + p, producer=wid)
                    for x in roots
                    if x["remaining"] > 1
                    for p in sorted(src[x["request_id"]])
                    if not p.endswith("␃")
                ]
                extra = quote(d, "D2", [x["H"] + 1 for x in qs]) if qs else None
                paid = q["ticks"]
                w = pick(active, "L", family, paid)
                upper = actual = improve = None
                natural = False
                reason = "ineligible"
                if qs:
                    cap = pick(active, "cap", family, paid + extra["ticks"])
                    upper = [cap["N"], cap["T"]]
                    natural = rule == "F" or rule == "U" and cap["N"] * w["T"] > w["N"] * cap["T"]
                    reason = "fixed" if rule != "U" else "opportunity" if natural else "bounded"
                act = decision("extend", natural, shallow=w, extra=extra, upper=upper, reason=reason)
                if act:
                    layer("D2", qs, extra)
                # This offline branch cannot affect the already fixed decision.
                if qs:
                    actual = pick(active, "F", family, paid + extra["ticks"])
                    check(upper[0] * actual["T"] >= upper[1] * actual["N"], "cap")
                    improve = actual["N"] * w["T"] > actual["T"] * w["N"]
                if rule == "U":
                    cf.append([case, j, act, improve, actual])
                if act:
                    w = actual
                    paid += extra["ticks"]
                    better += improve
                emit(
                    "select",
                    paid=paid,
                    winner=w,
                    rho2=[w["N"], w["T"]] if act else None,
                    missing=None if act else "stopped" if qs else "ineligible",
                )
            ids = w["ids"]
        inputs = []
        sources = []
        for x in roots:
            i = x["request_id"]
            ps = [p for a, p in ids if a == i]
            for p in ps:
                chosen[len(p) - len(prefix[i]) - 1] += 1
            sources.append([src[i][p] for p in ps])
            inputs.append(
                dict(
                    request_id=i,
                    prefix=prefix[i],
                    remaining=x["remaining"],
                    round_id=ordinal[i],
                    budget=3,
                    producer=f"{j}.A.D1" if sd else None,
                    paths=ps,
                    rows=1 + len(ps),
                    selected=[src[i][p] + "/" + p for p in ps],
                )
            )
        v = bill(grid, [x["H"] for x in roots], [x["rows"] for x in inputs])
        job("V", v["ticks"], v, inputs=inputs, rows=v["L"], execution=v, sources=sources)
        verdicts = {}
        for x in inputs:
            i = x["request_id"]
            p = prefix[i]
            matches = []
            while True:
                token = targets[source[i]][len(p)]
                emit("target_read", i, prefix[i], True, offset=len(p), token=token)
                if p + token not in x["paths"]:
                    break
                p += token
                matches.append(p)
            reason = (
                "correction" if any(z[:-1] == p for z in x["paths"]) else "bonus" if matches else "ar"
            )
            emit("verdict", i, prefix[i], True, matched=matches, extra=token, reason=reason)
            verdicts[i] = p + token, matches, reason
        if sd:
            emit("returned", batch="A", source=wid, recipients=group)
        emit(
            "sync",
            target="A",
            verification=wid,
            v_done_us=now,
            y_done_us=now if sd else None,
            d_ready_us=None,
        )
        for i in group:
            old = prefix[i]
            end, matched, reason = verdicts[i]

            def edge(k, p, **fields):
                emit(
                    k,
                    i,
                    old,
                    True,
                    path=p,
                    node_id=src[i][p] + "/" + p,
                    producer=src[i][p],
                    round_id=ordinal[i],
                    **fields,
                )

            for depth, p in enumerate(matched):
                accepted[depth] += 1
                edge("accept", p, token=p[-1])
            emit("commit", i, old, True, tokens=list(end[len(old) :]), prefix=end, reason=reason)
            delivered[i].extend([now] * (len(end) - len(old)))
            trailing = [p for p in src[i] if p.startswith(end) and p != end]
            for p in sorted(src[i], key=lambda z: (z in trailing, z)):
                edge(
                    "retire",
                    p,
                    reason="round_closed"
                    if p in trailing
                    else "resolved"
                    if end.startswith(p)
                    else "prefix_conflict",
                )
            prefix[i] = end
            ordinal[i] += 1
            if end == targets[source[i]]:
                s = slots.index(i)
                slots[s] = None
                emit("stop", i, prefix=end, reason="eos" if end.endswith("␃") else "limit")
                emit("recycle", i, batch="A", slot=s, balance=slots.count(None) - 2)
    emit("end", covered=True)
    if switch is not None:
        switch.finish(expected, plans)
    if flip is not None:
        check(len(plans) == 1, "unconsumed reversal")
    people = {}
    for i, t, s, (a, b) in zip(names, delivered.values(), arr, budgets):
        late = [max(0, z - s - a - b * k) for k, z in enumerate(t)]
        first = next((k + 1 for k, v in enumerate(late) if v), None)
        people[i] = dict(
            state="late" if first else "pass",
            count=len(t),
            delivery=t,
            late=late,
            ttft=t[0] - s,
            response=t[-1] - s,
            observed=t[-1] - s,
            overdue=False,
            max_late=max(late),
            first_late=first,
        )
    return (
        dict(
            people=people,
            n=dict.fromkeys(("eligible", "complete", "observed", "ttft"), 4),
            cutoff=now,
            ticks=now,
            physical=now,
            rounds=j,
            physical_jobs=physical,
            expanded=physical["D2"]["count"] if switch is None else 0,
            selected=chosen,
            accepted=accepted,
            deep=chosen[1],
            used=accepted[1],
            improved=better,
        ),
        cf,
        dict(events=expected, registrations=registrations, plan=plans or None),
    )


def verify(key, raw, case=None, authorized=None, flip=None):
    case = case or "-".join(key)
    result, cf, model = derive(key, case, authorized, flip)
    compare(case, raw, model)
    return result, cf


def compare(case, raw, model):
    plans, expected, registrations = model["plan"], model["events"], model["registrations"]
    same(raw["plan"], plans or None, "authorization")
    same(raw["registrations"], registrations, (case, "jobs"))
    check(
        set(raw) == {"events", "registrations", "plan"} and len(expected) == len(raw["events"]),
        (case, "count"),
    )
    remaining = {}
    for a, b in zip(raw["events"], expected):
        if b["event"] in ("pending", "retire"):
            if not remaining:
                for r in expected[b["seq"] - 1 : b["seq"] + 7]:
                    if r["event"] != b["event"] or (
                        b["event"] == "retire" and r["request_id"] != b["request_id"]
                    ):
                        break
                    remaining[r["request_id"], r["path"]] = r
            if b["event"] == "retire":
                check(
                    (a.get("request_id"), a.get("path", "")[:-1]) not in remaining,
                    (case, "parent retirement"),
                )
            row = remaining.pop((a.get("request_id"), a.get("path")), None)
            check(row is not None, (case, "pending"))
            b = dict(row, seq=b["seq"])
        same(a, b, (case, b["seq"], b["step"], b["event"]))


def audit(out):
    from experiments.E016.derived import choose, audit_tables

    selected = choose()
    check(selected is not None, "missing improving case")
    folder = out / "tables"
    proofs = unique((c["case"], audit_proof(c)) for c in rows(out / "proof.gz"))
    mandatory = {}
    for family in ("4902", "4000", "3000", "2000", "shape", *map(str, BLOCKS)):
        for f, g, r in product(
            HOLD if family in map(str, BLOCKS) else FLOWS, ("equal", "tiered"), "ALFU"
        ):
            key = [family, f, g, r]
            mandatory["-".join(key)] = (key, "matrix")
    for a, rs, f in [("total" + str(p), "LF", i) for p, i in product((1994, 4902), FLOWS)] + [
        ("scan" + str(p), "L", i) for p, i in product((1994, 2551, 2552), FLOWS)
    ]:
        for r in rs:
            k = [a, f, "equal", r]
            mandatory["-".join(k)] = (k, "ablation" if a.startswith("total") else "scan")
    expected = {f"oracle/{d}-{f}" for d, f in product(("AL", "ALF"), FLOWS)}
    check(set(proofs) == expected, "certificate coverage")
    for case, h in proofs.items():
        mandatory[case] = (["4902", h["flow"], "equal", "U"], "oracle")
    stats = unique(rows(folder / "cases.gz"))
    seen = set()
    forks = []
    flips = set()
    negative = []
    count = 0
    for case, key, group, name, n, z, sha, jsha, rsha in rows(out / "manifest.gz"):
        check(case not in seen and name == case.replace("/", "_") + ".gz", "identity")
        seen.add(case)
        flip = None
        if group == "flip":
            check(key[0] != "2000" or case == selected[1], "counterfactual sample")
            flip = int(case.split("-")[-1])
            check(
                case == "flip/" + "-".join(key) + "-" + str(flip)
                and key[-2:] == ["equal", "U"]
                and key[0] in ("4902", "2000"),
                "flip",
            )
            if key[0] == "4902":
                flips.add(case)
            else:
                negative.append(case)
        else:
            same([key, group], mandatory.pop(case, None), "domain")
        (raw,) = rows(out / "raw" / name)
        row, cf = verify(key, raw, case, proofs.get(case, {}).get("plan"), flip)
        same(row, stats[case], (case, "stats"))
        if group == "matrix":
            forks.extend(cf)
        same(
            [n, z, sha, jsha, rsha],
            [
                len(raw["events"]),
                len(raw["registrations"]),
                digest(raw),
                digest(raw["registrations"]),
                digest(row),
            ],
            "index",
        )
        count += n
    check(not mandatory and set(stats) == seen and len(negative) == 1, "matrix coverage")
    same(list(rows(folder / "forks.gz")), forks, "U branches")
    check(
        flips
        == {
            f"flip/{case}-{s}"
            for case, s, act, _, _ in forks
            if act and case.startswith("4902-") and "-equal-" in case
        },
        "flip coverage",
    )
    audit_tables(folder, stats)
    print("input", len(seen), count, len(proofs), len(forks), len(flips) + len(negative))


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
