"""Bounded breadth-first audit of the clipped global prefix action space.

Separate from the hindsight producer. Reconstruct all reachable histories,
including repeated states at different costs. Only transitions use targets.
"""
from collections import deque
from fractions import Fraction

from experiments.E006.reference import EOS, Tree, cost, prefix_decision


def menu(specs, roots, budget, model, overhead, history=()):
    trees = []
    masses = {}
    for rid, root in roots.items():
        s = specs[rid]
        paths = s["drafts"].get(root)
        if paths is None:
            raise ValueError(f"incomplete draft tape for {rid!r} at {root!r}")
        if len(paths) > s["capacity"]:
            raise ValueError(f"history {history} request {rid!r} root {root!r} "
                             f"node count {len(paths)} exceeds capacity {s['capacity']}")
        scores = dict(s["scores"].get(root, []))
        if (len(paths) != len(scores) or set(paths) != scores.keys()
                or any(len(p) > min(s["limit"], len(root)+s["depth"]) for p in paths)):
            raise ValueError(f"invalid counterfactual tree for {rid!r} at {root!r}")
        trees.append(Tree(rid, root, scores, s["budget"], 0, 0))
        masses.update({(rid, p): value for p, value in scores.items()})
    if len(masses) > 10:
        raise ValueError("more than ten published nodes")
    ordering, _ = prefix_decision(trees, budget, "global")
    kept = [[rid, p] for rid, p, _ in ordering if len(p) != specs[rid]["limit"]]
    numerator = 1000*len(roots)
    quotes = []
    best = None
    for k in range(1+len(kept)):
        if k:
            rid, p = kept[k-1]
            if not p.endswith(EOS):
                numerator += masses[rid, p]
        size = len(roots)+k
        bill = cost(model, [size])
        elapsed = overhead+bill["duration_us"]
        quotes.append(dict(k=k, numerator=numerator, L=size, P=bill["P"], step_us=elapsed))
        priority = (Fraction(numerator, elapsed), -elapsed, -k)
        if best is None or priority > best:
            best = priority
            chosen = k
    return kept, quotes, chosen


def advance(specs, roots, edges):
    remaining = {}
    for rid, root in roots.items():
        s = specs[rid]
        tape = s["private_target"]
        # Take matching edges one at a time. The first non-edge consumes one
        # correction/bonus. A stop on a matched edge needs no further read.
        pos = len(root)
        while pos < s["limit"]:
            if pos >= len(tape):
                raise ValueError(f"incomplete target tape for {rid!r} at offset {pos}")
            pos += 1
            if tape[pos-1] == EOS:
                break
            if (rid, tape[:pos]) not in edges:
                if pos < s["limit"]:
                    remaining[rid] = tape[:pos]
                break
    return remaining


def search(case, model, budget):
    specs = {s["id"]: s for s in case["requests"] if s["limit"] > 0}
    if (any(s["method"] != "tree" for s in specs.values()) or
            len(specs) > min(10, budget, case["m"]) or sum(s["limit"] for s in specs.values()) > 20):
        raise ValueError("requires small tree inputs, enough root rows and no waiters")
    overhead = sum(case[k] for k in ("d", "x", "y"))
    queue = deque([((), dict.fromkeys(specs, ""), 0)])
    states, finished = {}, {}
    while queue:
        history, roots, elapsed = queue.popleft()
        if not roots:
            finished[history] = elapsed
            continue
        if len(states) >= 10000:
            raise ValueError("more than 10000 nonterminal histories")
        kept, quotes, choice = menu(specs, roots, budget, model, overhead, history)
        states[history] = dict(history=list(history), roots=roots, kept=kept, quotes=quotes, chosen=choice)
        edges = set()
        for q in quotes:
            k = q["k"]
            if k:
                edges.add(tuple(kept[k-1]))
            queue.append((history+(k,), advance(specs, roots, edges), elapsed+q["step_us"]))
    local = ()
    while local in states:
        local += (states[local]["chosen"],)
    optimum = min(finished.values())
    paths = [dict(ks=list(h), drain_us=finished[h], local=h == local) for h in sorted(finished)]
    return dict(case=case["id"], model=model["id"], budget=budget,
                paths=paths, states=[states[h] for h in sorted(states)],
                fastest_us=optimum, fastest_ks=[p["ks"] for p in paths if p["drain_us"] == optimum],
                local_ks=list(local), local_us=finished[local], regret_us=finished[local]-optimum)
