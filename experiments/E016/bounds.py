"""Oracle only. No planner, hidden key or future query crosses into staged_rule."""

from functools import cache
from experiments.E015.bounds import INITIAL, advance, inputs, MemberTime, public, unpack, ARR
from specsim.staged import best, execute
from .fit import fit, scalar
from .inputs import arguments, FLOWS


def options(req, active, curve, fees):
    shallow, full, people = [], [], []
    h = []
    for i, k in active:
        r = req[i]
        who = r["id"]
        root = r["private_target"][:k]
        h.append(r["prompt_tokens"] + k)
        people.append(MemberTime(who, i, 0, 1, 1, k, True))
        pool = [[unpack(p[k:]), q] for p, q in r["scores"][root]]
        full.append(dict(id=who, prefix=unpack(root), pool=pool))
        shallow.append(dict(full[-1], pool=[e for e in pool if len(e[0]) == 1]))
    h = tuple(h)
    result = {"A": dict(ids=[], T=curve.bill(h, (1,) * len(h)).ticks)}
    result["L"] = best(public(shallow, people, 0, fees["a"]), h, curve)
    if any(k < 11 for i, k in active):
        result["F"] = best(public(full, people, 0, fees["a"] + fees["b"]), h, curve)
    return result


def grant(case, step, stage, roots, action):
    return dict(
        case=case,
        step=step,
        stage=stage,
        members=[r["request_id"] for r in roots],
        roots=[r["root"] for r in roots],
        action=action,
    )


def certificate(f, domain):
    curve, fees = fit()[0], scalar(4902)
    if domain not in ("AL", "ALF") or f not in FLOWS or 4 * curve.minimum <= max(ARR):
        raise ValueError("oracle domain")
    req = inputs()[f]
    case = "oracle/" + domain + "-" + f
    states = []

    @cache
    def menu(active):
        return options(req, active, curve, fees)

    @cache
    def solve(state):
        c, slots = state
        if not slots:
            return 0, ""
        choices = menu(tuple((i, c[i]) for i in sorted(slots)))
        edges = []
        for rank, k in enumerate(domain):
            if k not in choices:
                continue
            w = choices[k]
            dest = advance(req, state, list(map(tuple, w["ids"])))
            t, path = solve(dest)
            edges.append([t + w["T"], rank, k + path, w, dest])
        t, _, route, _, _ = min(edges)
        states.append([state, t, route[0], [[e[2][0], e[3], e[4]] for e in edges]])
        return t, route

    ticks, path = solve(INITIAL)
    state = INITIAL
    plan = []
    for j, k in enumerate(path, 1):
        c, slots = state
        roots = [dict(request_id=req[i]["id"], root=req[i]["private_target"][: c[i]]) for i in slots]
        plan.append(grant(case, j, "begin", roots, "A" if k == "A" else "D"))
        if k != "A":
            plan.append(grant(case, j, "extend", roots, k == "F"))
        w = menu(tuple((i, c[i]) for i in sorted(slots)))[k]
        state = advance(req, state, list(map(tuple, w["ids"])))
    solve.cache_clear()
    menu.cache_clear()
    return dict(case=case, flow=f, domain=domain, path=path, plan=plan, ticks=ticks, states=states)


def witness(c):
    raw = execute(
        **arguments(c["case"], c["flow"], "equal", "U", fit()[0], scalar(4902)), plan=c["plan"]
    )
    if raw["events"][-1]["t_us"] != c["ticks"] or not raw["events"][-1]["covered"]:
        raise ValueError("witness delivery")
    return raw


if __name__ == "__main__":
    for d in ("AL", "ALF"):
        total = 0
        for f in FLOWS:
            c = certificate(f, d)
            raw = witness(c)
            print(d, f, c["ticks"], len(c["states"]), c["path"], len(raw["plan"]))
            total += c["ticks"]
        print(d, total / len(FLOWS))
