"""Input-side oracle. Only stdlib, no simulator, replay, pricing or projection imports."""

from collections import defaultdict, Counter
from fractions import Fraction
from functools import cache
from itertools import product
from pathlib import Path
from statistics import median
from hashlib import sha256
import gzip, json, sys

HERE = Path(__file__).resolve().parent
RESULT = HERE.parents[1] / "results"
TIMING = RESULT / "E013/timing"
CFG = json.loads((HERE / "plan.json").read_bytes())
AR = "ar_single"
T = "deadline_tree"
POLICIES = (AR, "fill", "cap1", "root_only", "efficiency", "tree_rate", "tree_guard", T)


def check(x, where):
    if not x:
        raise ValueError(where)


def canon(x):
    return json.dumps(
        x, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False
    ).encode()


def same(x, y, where):
    if canon(x) != canon(y):
        raise ValueError((where, repr(x)[:240], repr(y)[:240]))


def rows(p):
    with gzip.open(p) as f:
        return list(map(json.loads, f))


def unique(pairs, domain=None):
    d = {}
    for k, x in pairs:
        check(k not in d, ("duplicate", k))
        d[k] = x
    if domain is not None:
        check(d.keys() == set(domain), ("domain", list(d.keys() ^ set(domain))[:4]))
    return d


def pack(nums):
    return "".join(chr(983040 + i) if i else "␃" for i in nums)


@cache
def original():
    master = HERE.parent / "E012"
    text = json.loads((master / "plan.json").read_bytes())["prompts"]
    codes = json.loads((master / "codes.json").read_bytes())["prompts"]
    src = RESULT / "E012/trace"
    targets = unique(((v["id"], pack(v["tokens"])) for v in rows(src / "targets.jsonl.gz")), text)

    def menu(b):
        edges = {}
        for q in sorted(b["queries"], key=lambda v: len(v["branch"])):
            p = pack(q["branch"])
            base = edges[p][0] if p else 1
            for v in q["edges"]:
                path = p + pack([v["id"]])
                n = v["u"] * base
                score = n * 1000 // (10 ** (6 * len(path)))
                check(path not in edges and score == v["q"], ("score", b["id"]))
                edges[path] = (n, score)
        return {pack(b["prefix"]) + k: z[1] for k, z in edges.items()}

    pool = unique(
        (((b["id"], pack(b["prefix"])), menu(b)) for b in rows(src / "trees.jsonl.gz")),
        [(i, t[:j]) for i, t in targets.items() for j in range(12)],
    )
    return text, {i: len(c["ids"]) for i, c in codes.items()}, targets, pool


def band(s):
    return (s > 8) + (s > 16) + (s > 24)


@cache
def estimate(block):
    keys = unique(rows(TIMING / "keys.gz"))
    train = {k: v["shape"] for k, v in keys.items() if k.startswith("train/V/")}
    links = unique(((c, j, a), k) for c, j, a, k in rows(TIMING / "links.gz"))
    normal = set()
    for (c, j, a), k in links.items():
        if a == "V":
            check((k in train) == (c[:3] in CFG["training"]) and k in keys, "training partition")
            if k in train and train[k]["m"] == 2 and "-ar_single#" in c:
                normal.add(k)
    check(
        len(normal) == 85 and {k for k in links.values() if k in train} == train.keys(),
        "AR normalization",
    )
    series = {k: [] for k in train}
    for b in [block] if block else CFG["blocks"]:
        n = Counter()
        for k, total, *_ in rows(TIMING / f"{b}.gz"):
            if k in train:
                check(type(total) is int and total > 0, k)
                series[k].append(total)
                n[k] += 1
        check(n == dict.fromkeys(train, 5), b)
    times = {k: Fraction(median(seq)) for k, seq in series.items()}
    ref = median([times[k] for k in normal])
    table = []
    for m, b in product([1, 2], range(4)):
        sizes = [k for k in train if train[k]["m"] == m]
        exact = [k for k in sizes if band(train[k]["S"]) == b]
        group = exact or sizes or train
        price = median([times[k] for k in group]) * 5000 / ref
        table.append(
            [
                max(1, (2 * price.numerator + price.denominator) // (2 * price.denominator)),
                "bin" if exact else "member" if sizes else "global",
            ]
        )
    return table


def bill(grid, h, r):
    m = len(h)
    s = max(u + v for u, v in zip(h, r, strict=True)) - 1
    t, via = grid[4 * (m - 1) + band(s)]
    return dict(
        H=h,
        r=r,
        L=sum(r),
        P=sum(r),
        S=s,
        mS=m * s,
        head=m * s,
        pad=m * (s + 1) - sum(h) - sum(r),
        band=band(s),
        source=via,
        ticks=t,
        fallback=via in ("member", "global"),
    )


def subsets(policy, active, prefix, rank, pool):
    """One global mask. Efficiency consumes both caps before terminal clipping."""
    weights = {(i, p): q for i in active for p, q in pool[i, prefix[i]].items() if q}
    room = 4 - len(active)
    if policy == "root_only":
        yield []
    elif policy == "efficiency":
        taken = Counter()
        path = []
        yield path
        for i, p in sorted(weights, key=lambda a: (-weights[a], rank[a[0]], a[1])):
            if not room:
                break
            if taken[i] == 2:
                continue
            taken[i] += 1
            room -= 1
            if len(p) < 12:
                path = path + [(i, p, weights[i, p])]
                yield path
    else:
        a = sorted((rank[i], len(p), p, i) for i, p in weights if len(p) < 12 and "␃" not in p)
        for mask in range(1 << len(a)):
            if mask.bit_count() > room:
                continue
            group = {(i, p): weights[i, p] for j, (_, _, p, i) in enumerate(a) if mask >> j & 1}
            if any(n > 2 for n in Counter(i for i, p in group).values()):
                continue
            if all(p[:-1] == prefix[i] or (i, p[:-1]) in group for i, p in group):
                yield [(i, p, n) for (i, p), n in group.items()]


def solve(
    policy, active, prefix, rank, pool, t, d, grid, sizes, late, due, *, all_rows=False, override=None
):
    order = sorted(active, key=rank.get)
    h = [sizes[i] + len(prefix[i]) for i in order]
    c0 = t + d + bill(grid, h, [1] * len(h))["ticks"]
    g = d + min(amount for amount, _ in grid)
    if override is not None:
        c0, g = override
    entries = []
    for subset in subsets(policy, order, prefix, rank, pool):
        r = [1 + sum(a == i for a, _, _ in subset) for i in order]
        v = bill(grid, h, r)
        end = t + d + v["ticks"]
        valid = [i for i in order if i not in late]
        protect = [i for i in valid if due(i, 0) >= end]
        key = [[rank[i], len(p) - len(prefix[i]), p] for i, p, _ in subset]
        hot = [j for j, (i, p, _) in enumerate(subset) if i in protect and due(i, key[j][1]) < c0 + g]
        entries.append(
            dict(
                ids=[[i, p] for i, p, _ in subset],
                key=key,
                r=r,
                k=len(key),
                C=end,
                T=end - t,
                N=1000 * len(h) + sum(q for i, p, q in subset if p[-1] != "␃"),
                M=len(valid) - len(protect),
                W=sum(subset[j][2] for j in hot),
                protected=protect,
                urgent=hot,
                V=v["ticks"],
                S=v["S"],
                source=v["source"],
            )
        )

    def criteria(a):
        return dict(
            M=a["M"] if policy in (T, "tree_guard") else 0,
            W=-a["W"] if policy == T else 0,
            ratio=Fraction(-a["N"], a["T"]),
            T=a["T"],
            k=a["k"],
            canonical=a["key"],
        )

    entries.sort(key=lambda a: tuple(criteria(a).values()))
    if all_rows:
        return entries
    win = entries[0]
    runner = None
    reason, gap = "only", 0
    if len(entries) > 1:
        runner = entries[1]
        a, b = map(criteria, entries[:2])
        reason = next(k for k in a if a[k] != b[k])
        if reason == "ratio":
            gap = win["N"] * runner["T"] - runner["N"] * win["T"]
        elif reason == "canonical":
            gap = 1
        else:
            gap = b[reason] - a[reason]
    reps = {tuple(v["r"]): v for v in reversed(entries)}
    return dict(
        order=order,
        H=h,
        C0=c0,
        g=g,
        H0=c0 + g,
        t0=t,
        t_D=t + d,
        count=len(entries),
        representatives=[reps[k] for k in sorted(reps)],
        winner=win,
        runner=runner,
        reason=reason,
        gap=gap,
    )


@cache
def domain():
    check(
        CFG["policies"] == list(POLICIES)
        and len(set(CFG["flows"])) == 8
        and CFG["cap"] == 3
        and CFG["B"] == 4
        and CFG["m"] == 2
        and CFG["V_proxy"] == 5000
        and CFG["bins"] == [8, 16, 24]
        and CFG["arms"] == dict(F=["fixed", "fixed"], X=["fixed", "shape"], Y=["shape", "shape"])
        and CFG["sensitivity"] == ["X", "Y", "AR"]
        and set(CFG["hold"]).isdisjoint(CFG["training"])
        and set(CFG["hold"] + CFG["training"]) == set(CFG["flows"]),
        "plan",
    )
    index = {}
    for b, d, g, f in product([0, *CFG["blocks"]], CFG["D"], CFG["terms"], CFG["flows"]):
        if b and (f not in CFG["hold"] or d != 4902):
            continue
        for a, p in product("FXY", POLICIES):
            if b and (a, p) not in [("X", T), ("Y", T), ("Y", AR)]:
                continue
            index[f"{b}/{d}/{g}/{a}/{f}/{p}"] = (b, d, g, a, f, p)
    check(len(index) == 840, "grid")
    return index


def admission(t, d, current, waiting, rank, prefix, due):
    n = len(current)
    u = min(2 - n, len(waiting))

    def cost(m):
        return dict(
            L=m, P=m, fallback=False, penalty_us=0, V_us=5000 if m else 0, G=5000 + d if m else 0
        )

    offers = []
    for a in range(int(not current), u + 1):
        end = t + 5000 + d
        finish = end + cost(u - a)["G"]
        people = []
        for j, i in enumerate(current + waiting[:u]):
            pred = end if j < n + a else finish
            people.append(
                dict(
                    rank=rank[i],
                    j=1 + len(prefix[i]),
                    deadline_us=due(i, 0),
                    predicted_us=pred,
                    late_us=max(0, pred - due(i, 0)),
                    scored=True,
                )
            )
        delays = [p["late_us"] for p in people if p["late_us"]]
        offers.append(
            dict(
                a=a,
                eligible=True,
                current=cost(n + a),
                later=cost(u - a),
                J=finish - t,
                C=end,
                H=finish,
                people=people,
                score=[len(delays), sum(delays), finish - t, -a],
            )
        )
    return min(offers, key=lambda x: x["score"])["a"], offers


def verify(key, log, jobs, *, variants=None, routing=None):
    """Advance only from independently computed outputs. Consume events as evidence."""
    b, declared, goal, arm, flow, policy = domain()[key] if routing is None else routing.params
    ar = policy in POLICIES[:3]
    d = 0 if ar else declared
    rule = {AR: "deadline", "fill": "fill", "cap1": "cap"}.get(policy, "deadline")
    who = "ar_single" if ar else policy + "-B4"
    cid = f"{flow}-fixed-{who}#{goal}@" + ("cap1" if policy == "cap1" else rule)
    if routing is not None:
        rule,cid="fill",routing.case
    fixed = [[5000, "fixed"]] * 8
    rates = dict(
        quote=estimate(b) if arm == "Y" else fixed,
        charge=fixed if arm == "F" else estimate(b),
        unit="ticks",
        bins=[8, 16, 24],
    )
    rates["sha256"] = sha256(canon(rates)).hexdigest()

    def expect(e, **fields):
        for k, v in fields.items():
            if k not in e or (e[k] != v or type(e[k]) != type(v) or isinstance(v, (dict, list))):
                check(k in e, (key,"seq", e["seq"], "step", e["step"], k))
                same(e[k], v, (key,"seq",e["seq"],"step",e["step"],k))
        return e["seq"]

    first = log[0]
    expect(
        first,
        event="scenario",
        t_us=0,
        step=0,
        m=2,
        mode=AR if ar else "single",
        admission=dict(rule=rule, cap=1 if policy == "cap1" else None),
        protocol="online-5" if routing is None else "online-6",
        context=rates,
        admission_proxy=dict(D=d, V=5000),
        costs=dict(D=declared, X=0, Y=0, V=dict(kind="fixed", unit="us", version=1, us=5000),
                   **({} if routing is None else {"W":routing.tau})),
    )
    if routing is not None:
        routing.begin(first,expect)
    if not ar:
        expect(first, batch_budget=4, policy=policy)
    text, size, targets, pool = original()
    rank = {flow + c: j for j, c in enumerate("ABCD")}
    arrival = {i: CFG["arrival"][j] for i, j in rank.items()}
    prefix = dict.fromkeys(rank, "")
    stamp = defaultdict(list)
    late = {}

    def due(i, n):
        f, p = CFG["terms"][goal][rank[i]]
        return arrival[i] + f + (len(prefix[i]) + n) * p

    # Group within causal chains, no total ordering of unrelated same-tick reads.
    index = defaultdict(list)
    last = 0
    for n, e in enumerate(log, 1):
        check(
            e["seq"] == n and e["case_id"] == cid and type(e["t_us"]) is int and e["t_us"] >= last,
            (key, n),
        )
        last = e["t_us"]
        index[e["step"], e["event"]].append(e)

    def take(j, name, rid=None, stage=None, after=0, **fields):
        z = index[j, name]
        match = next(
            (
                k
                for k, e in enumerate(z)
                if (rid is None or rid == e["request_id"]) and (not stage or stage == e["stage"])
            ),
            None,
        )
        check(match is not None, (key, j, name, rid, stage))
        e = z.pop(match)
        if routing is not None:routing.evidence(e,prefix,turns if j else {})
        check(e["seq"] > after, (key, j, name, "barrier"))
        return expect(e, **fields)

    turns = Counter()
    take(0, "scenario")
    ready = {}
    for i, j in rank.items():
        f, p = CFG["terms"][goal][j]
        (arrival_step,) = [e["step"] for e in log if e["event"] == "arrival" and e["request_id"] == i]
        q = take(
            arrival_step,
            "arrival",
            i,
            t_us=arrival[i],
            rank=j,
            prompt=text[i],
            prompt_tokens=size[i],
            first_budget_us=f,
            period_us=p,
            limit=12,
            budget=3,
            max_depth=2,
            capacity=4,
        )
        ready[i] = take(arrival_step, "enqueue", i, after=q, t_us=arrival[i])
    slots = [None, None]
    calls = []
    counters = Counter()
    prior = Counter()
    j = t = 0
    barrier = 1
    while any(len(x) < 12 for x in prefix.values()):
        j += 1
        live = list(filter(None, slots))
        waiting = [i for i in rank if arrival[i] <= t and i not in live and not prefix[i]]
        u = min(len(waiting), 2 - len(live))
        a, offers = admission(t, d, live, waiting, rank, prefix, due)
        if rule != "deadline":
            offers = []
            a = u if rule == "fill" else min(u, 1 - len(live))
        front = waiting[:u]
        prev = [prior[i] for i in front]
        prior.update(front[a:])
        barrier = take(
            j - 1,
            "decision",
            after=max([barrier] + [ready[i] for i in waiting]),
            t_us=t,
            decision_id=j,
            next_step=j,
            rule=rule,
            slots_before=list(slots),
            queue=waiting,
            r=len(live),
            q=len(waiting),
            lower=int(not live),
            u=u,
            a=a,
            offers=offers,
            prior=prev,
            counts=[prior[i] for i in front],
            admitted=front[:a],
            deferred=front[a:],
        )
        for i in front[:a]:
            if routing is not None:routing.wait[i]=t-arrival[i]
            slot = slots.index(None)
            slots[slot] = i
            barrier = take(j - 1, "admit", i, after=barrier, slot=slot, t_us=t)
        group = list(filter(None, slots))
        turns.update(group)
        barrier = take(
            j, "step", after=barrier, t_us=t, slots={"A": slots, "B": [None, None]}, waiting=waiting[a:]
        )
        deps = [f"{j - 1}.A.V"] if j > 1 else []

        def work(stage, begin, duration, after, inputs, **extra):
            work_id = f"{j}.A.{stage}"
            calls.append(dict(t_us=begin, work_id=work_id, stage=stage))
            counters[stage] += 1
            counters[stage + "_cost"] += duration
            for name in ["create", "ready", "start", "complete", "release"]:
                attrs = dict(duration_us=duration, inputs=inputs, **extra) if name == "start" else {}
                if stage=="W" and name=="start":
                    attrs.pop("inputs")
                after = take(
                    j,
                    name,
                    stage=stage,
                    after=after,
                    work_id=work_id,
                    members=group,
                    deps=deps,
                    t_us=begin + (duration if name in ("complete", "release") else 0),
                    resource={"D":"draft","V":"verify","W":"switch"}[stage],
                    batch_id="A",
                    **attrs,
                )
            return after

        if routing is not None:
            ar,barrier,fee=routing.choose(take,j,t,group,prefix,size,barrier)
            d=0 if ar else declared
            if fee:
                barrier=work("W",t,fee,barrier,None,destination=routing.modes[-1])
                deps=[f"{j}.A.W"]
                t+=fee
        paths = {i: [] for i in group}
        draft = None
        v_id = f"{j}.A.V"
        if not ar:
            draft = f"{j}.A.D"
            snaps = [
                dict(
                    work_id=draft,
                    request_id=i,
                    round_id=turns[i],
                    prompt=text[i],
                    prefix=prefix[i],
                    parent=prefix[i],
                    depth=min(2, 12 - len(prefix[i])),
                    nodes=[],
                )
                for i in group
            ]
            end_d = work("D", t, d, barrier, snaps)
            for i, snap in zip(group, snaps):
                nodes = []

                def ident(path):
                    return draft + "/" + path

                for path, score in sorted(pool[i, prefix[i]].items()):
                    nodes.append(
                        dict(
                            request_id=i,
                            node_id=ident(path),
                            path=path,
                            token=path[-1],
                            parent_id=ident(path[:-1]) if path[:-1] != prefix[i] else None,
                            producer=draft,
                            round_id=turns[i],
                            score=score,
                        )
                    )
                pos = take(
                    j,
                    "draft_read",
                    i,
                    after=end_d,
                    t_us=t + d,
                    work_id=draft,
                    nodes=nodes,
                    snapshot=snap,
                )
                # A node consumes its own producer and predecessor, not unrelated siblings.
                unseen = {node["path"]: node for node in nodes}
                while unseen:
                    cb = next((r for r in index[j,"pending"] if r["request_id"] == i), None)
                    check(cb is not None, (key, "seq", pos, "step", j, "missing pending"))
                    node = unseen.pop(cb["path"], None)
                    check(node is not None and node["path"][:-1] not in unseen,
                          (key, "seq", cb["seq"], "step", j, "duplicate, unknown or premature child"))
                    pos = take(j, "pending", i, after=pos, t_us=t+d, work_id=draft,
                               path=node["path"], score=node["score"], node_id=node["node_id"],
                               producer=draft, parent_id=node["parent_id"], reason="draft_complete")
                barrier = max(barrier, pos)
            barrier = take(j, "prepared", after=barrier, t_us=t + d, work_id=draft)
            args = (policy, group, prefix, rank, pool, t, d, rates["quote"], size, late, due)
            proof = solve(*args)
            if routing is not None and routing.force:
                opts=solve(*args,all_rows=True)
                (actual,)=[r for r in opts if r["ids"]==routing.force["action"]]
                proof=dict(proof,natural=proof,winner=actual,reason="forced",gap=0)
            if variants is not None and j in variants:
                x, y = [solve(*args[:7], grid, *args[8:]) for grid in (fixed, estimate(b))]
                for bits in product(range(2), repeat=3):
                    q = (fixed, estimate(b))[bits[2]]
                    z = solve(
                        *args[:7], q, *args[8:], override=((x, y)[bits[0]]["C0"], (x, y)[bits[1]]["g"])
                    )
                    variants[j]["".join(map(str, bits))] = {
                        k: z[k] for k in ("reason", "gap", "winner")
                    }
            picks = []
            for i, p in proof["winner"]["ids"]:
                paths[i].append(p)
                picks.append(
                    dict(
                        request_id=i,
                        round_id=turns[i],
                        producer=draft,
                        node_id=ident(p),
                        path=p,
                        score=pool[i, prefix[i]][p],
                        phase=2,
                    )
                )
            barrier = take(
                j,
                "select",
                after=barrier,
                producer=draft,
                t_us=t + d,
                policy=policy,
                batch_budget=4,
                analysis=proof,
                picks=picks,
                rows=len(group) + len(picks),
                idle=4 - len(group) - len(picks),
            )
            if routing is not None:
                barrier=routing.sent(take,j,t+d,barrier,group,draft,paths)
            else:
                barrier = take(j, "sent", after=barrier, t_us=t + d, producer=draft)
            deps.append(draft)
        vinputs = [
            dict(
                request_id=i,
                prefix=prefix[i],
                remaining=12 - len(prefix[i]),
                producer=draft,
                round_id=turns[i],
                selected=[draft + "/" + p for p in paths[i]],
                paths=paths[i],
                budget=3,
                rows=1 + len(paths[i]),
            )
            for i in group
        ]
        if routing is not None:
            routing.path.append([[i,prefix[i],paths[i]] for i in group])
        bill_v = bill(
            rates["charge"], [size[i] + len(prefix[i]) for i in group], [r["rows"] for r in vinputs]
        )
        for field in ("L", "mS", "pad", "fallback"):
            counters[field] += bill_v[field]
        release = work(
            "V", t + d, bill_v["ticks"], barrier, vinputs, execution=bill_v, rows=bill_v["L"]
        )
        t += d + bill_v["ticks"]
        barrier = release
        result = {}
        for i in group:
            start = len(prefix[i])
            end = start
            pos = release
            matched = []
            while True:
                token = targets[i][end]
                pos = take(
                    j, "target_read", i, after=pos, t_us=t, offset=end, token=token, work_id=v_id
                )
                end += 1
                if targets[i][:end] not in paths[i]:
                    break
                matched.append(targets[i][:end])
            pos = take(j, "verdict", i, after=pos, t_us=t, matched=matched, extra=token, work_id=v_id)
            result[i] = (targets[i][start:end], matched)
            barrier = max(barrier, pos)
        if not ar:
            barrier = take(j, "returned", after=barrier, t_us=t, source=v_id)
        sync = take(j, "sync", after=barrier, verification=v_id, t_us=t, v_done_us=t)
        for i, (tokens, matched) in result.items():
            pos = sync
            for p in matched:
                pos = take(j, "accept", i, after=pos, t_us=t, work_id=v_id, path=p)
                counters["hits"] += 1
            pos = take(
                j,
                "commit",
                i,
                after=pos,
                t_us=t,
                tokens=list(tokens),
                prefix=prefix[i] + tokens,
                work_id=v_id,
            )
            if not ar:
                for p in pool[i, prefix[i]]:
                    # Retirement order within a request has no economic effect.
                    z = index[j, "retire"]
                    item = next((row for row in z if row["request_id"] == i and row["path"] == p), None)
                    check(
                        item and item["t_us"] == t and item["seq"] > pos and item["work_id"] == v_id,
                        (j, i, p),
                    )
                    if routing is not None:
                        routing.retire(item,draft,prefix[i],prefix[i]+tokens,turns[i])
                        barrier=max(barrier,item["seq"])
                    z.remove(item)
            for k in range(len(tokens)):
                if t > due(i, k):
                    late.setdefault(i, 1 + len(prefix[i]) + k)
                stamp[i].append(t - arrival[i])
            prefix[i] += tokens
            if len(prefix[i]) == 12:
                pos = take(j, "stop", i, after=pos, t_us=t, prefix=prefix[i], reason="limit")
                pos = take(j, "recycle", i, after=pos, t_us=t, slot=slots.index(i))
                slots[slots.index(i)] = None
            barrier = max(barrier, pos)
    take(j, "end", after=barrier, t_us=t, covered=True)
    check(not any(index.values()), (key, "extra", next((k for k, v in index.items() if v), None)))
    same(jobs, calls, (key, "jobs"))
    if routing is not None:
        return routing.finish(stamp,late,counters,t)
    lat = {i: v[-1] for i, v in stamp.items()}
    return dict(
        ok=sorted(rank.keys() - late.keys()),
        late=late,
        ttft={i: v[0] for i, v in stamp.items()},
        latency=lat,
        mean=sum(lat.values()) / 4,
        p95=max(lat.values()),
        drain=t,
        **{
            k: counters[k] for k in ("D", "V", "D_cost", "V_cost", "L", "mS", "pad", "hits", "fallback")
        },
    )


def relations(records, pairs, expected=None):
    cells = unique(records, domain())
    if expected is not None:
        same(cells, expected, "cells from integer input")
    derived = {}
    for key, (b, d, g, a, f, p) in domain().items():
        x = cells[key]
        ids = {f + i for i in "ABCD"}
        check(
            set(x["latency"]) == set(x["ttft"]) == ids
            and x["ok"] == sorted(ids - set(x["late"]))
            and set(x["late"]) <= ids
            and all(type(v) is int and 1 <= v <= 12 for v in x["late"].values()),
            key,
        )
        check(
            x["drain"] == x["V_cost"] + x["D_cost"]
            and x["D_cost"] == d * x["D"]
            and (x["D"] == 0 if p in POLICIES[:3] else x["D"] == x["V"]),
            key,
        )
        if p in ("fill", "cap1"):
            check(x["V"] == (24 if p == "fill" else 48), (key, "cap"))

        def control(arm, pol):
            return f"{b}/{d}/{g}/{arm}/{f}/{pol}"

        comparisons = {}
        if not b and a == "X":
            comparisons["X-F"] = control("F", p)
        if a == "Y":
            if not b or p == T:
                comparisons["Y-X"] = control("X", p)
            if p == T:
                for pol in POLICIES[:-1] if not b else (AR,):
                    comparisons["Y-" + pol] = control(a, pol)
                if not b:
                    candidates = [control(a, c) for c in ("cap1", "fill")]
                    comparisons["Y-best_fixed"] = min(
                        candidates, key=lambda k: (len(cells[k]["late"]), cells[k]["drain"], k)
                    )
        for name, other in comparisons.items():
            y = cells[other]
            delta = {
                k: x[k] - y[k]
                for k in ("mean", "p95", "drain", "L", "mS", "pad", "D_cost", "V_cost", "hits")
            }
            derived[key, name] = dict(
                id=key,
                comparison=name,
                control=other,
                n=4,
                saved=sorted(set(y["late"]) - set(x["late"])),
                lost=sorted(set(x["late"]) - set(y["late"])),
                **delta,
            )
    actual = unique((((p["id"], p["comparison"]), p) for p in pairs), derived)
    for k, r in derived.items():
        same(actual[k], r, k)
    check(len(derived) == 816, "pair domain")
    return [derived[k] for k in sorted(derived)]


def scan(pub, checks):
    _, sizes, targets, pool = original()
    cuts = unique(((v["case"], v["step"]), v) for v in rows(pub / "cuts.gz"))
    outcomes = {}
    states = {}

    def ratio(a):
        return Fraction(a["N"], a["T"])

    for record in rows(RESULT / "E013/work.jsonl.gz"):
        if record["policy"] == AR:
            continue
        k = record["case"], record["step"]
        check(k in cuts and k not in outcomes, k)
        active = [r["id"] for r in record["members"]]
        state = [[r["id"], r["prefix"]] for r in record["members"]]
        prefix = {i: pack(p) for i, p in state}
        check(all(targets[i].startswith(p) for i, p in prefix.items()), k)
        rank = {i: j for j, i in enumerate(active)}
        actions = solve(
            "tree_rate",
            active,
            prefix,
            rank,
            pool,
            0,
            4902,
            estimate(0),
            sizes,
            {},
            lambda i, n: 1 + len(prefix[i]) + n,
            all_rows=True,
        )
        groups = defaultdict(list)
        for a in actions:
            groups[a["k"]].append(a)
        # The approximate baseline visits vectors in ascending order.
        # Full enumeration already broke within-vector ties by canonical key.
        short = [
            max(sorted(g, key=lambda a: a["r"]), key=lambda x: (x["N"], ratio(x)))
            for g in groups.values()
        ]
        best = max(sorted(short, key=lambda a: a["r"]), key=ratio)
        flags = [
            any(len(set(x["V"] for x in g)) > 1 for g in groups.values()),
            any(ratio(chosen) < ratio(groups[chosen["k"]][0]) for chosen in short),
            ratio(best) < ratio(actions[0]),
        ]
        check(cuts[k]["pruned"] in short and ratio(cuts[k]["pruned"]) == ratio(best), k)
        same(
            cuts[k],
            dict(
                case=k[0],
                step=k[1],
                flags=flags,
                state=state,
                best=actions[0],
                pruned=best,
            ),
            k,
        )
        outcomes[k] = flags
        same(states.setdefault(canon(state), flags), flags, "repeated state")
    check(cuts.keys() == outcomes.keys(), "cuts")
    for label, group in [("steps", outcomes), ("states", states)]:
        same([len(group), *map(sum, zip(*group.values()))], checks["scan"][label], label)


def sha(v):
    return sha256(canon(v)).hexdigest()


def project(events):
    for e in events:
        e = dict(e)
        if e["event"] == "scenario":
            e["protocol"] = "online-4"
        for f in ["context", "admission_proxy", "analysis", "execution", "prompt_tokens"]:
            e.pop(f, None)
        yield e


def run(out):
    pub = out / "tables"
    checks = json.loads((pub / "checks.json").read_bytes())
    scan(pub, checks)
    effects = unique(
        rows(pub / "effects.gz"),
        [f"{d}/{g}/{f}" for d, g, f in product(CFG["D"], CFG["terms"], CFG["flows"])],
    )
    ledger = unique(rows(pub / "ledger.gz"), domain())
    raw = out / "raw"
    names = {k.replace("/", "-") + ".gz" for k in ledger}
    for p in (raw, out / "replay"):
        check({f.name for f in p.iterdir()} == names, "files")
    results = {}
    first = {}
    for key, (b, d, g, a, f, p) in domain().items():
        filename = key.replace("/", "-") + ".gz"
        obj = json.loads(gzip.open(raw / filename).read())
        log, jobs = obj["events"], obj["registrations"]
        variants = None
        if not b and p == T and a in "XY":
            idx = f"{d}/{g}/{f}"
            record = effects[idx]
            acts = [e["inputs"] for e in log if e["event"] == "start" and e["stage"] == "V"]
            if a == "X":
                first[idx] = acts
            else:
                j = next(
                    (n for n, pair in enumerate(zip(first[idx], acts), 1) if pair[0] != pair[1]), None
                )
                same(j, record["step"], idx)
                if j:
                    variants = {j: {}}
        results[key] = verify(key, log, jobs, variants=variants)
        if variants:
            same(variants[j], record["variants"], idx)
        same(
            ledger[key],
            dict(
                events=len(log),
                jobs=len(jobs),
                sha256=sha(obj),
                projected=sha([list(project(log)), jobs]),
            ),
            key,
        )
        # The oracle never consumes replay to infer answers. Compare after verification.
        replay = json.loads(gzip.open(out / "replay" / filename).read())
        same(replay["summary"], results[key], key)
        same(replay["registrations"], jobs, key)
    pairs = relations(rows(pub / "cells.gz"), rows(pub / "comparisons.gz"), results)
    with (
        (out / "input.gz").open("xb") as dest,
        gzip.GzipFile(fileobj=dest, mode="wb", filename="", mtime=0) as z,
    ):
        for k in sorted(results):
            z.write(canon([k, results[k]]) + b"\n")
    check((out / "input.gz").read_bytes() == (pub / "cells.gz").read_bytes(), "independent bytes")
    print("Input oracle", len(results), "cases", len(pairs), "comparisons", sha(pairs))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
