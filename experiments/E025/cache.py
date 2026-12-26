"""Transactional, symbolic target KV. A row corresponds to an input, not its prediction."""

from copy import deepcopy
from experiments.E023.integrity import check, same


def ids(x):
    return type(x) == list and all(type(i) is int and i >= 0 for i in x)


def tree(paths):
    known = {()}
    for path in paths:
        check(ids(path) and path and 0 not in path[:-1], "path")
        p = tuple(path)
        check(p[:-1] in known and p not in known, "ancestry")
        known.add(p)


def resolve(paths, pred, limit):
    tree(paths)
    check(type(limit) == int and limit >= 0, "limit")
    if not limit:
        return []
    check(ids(pred) and len(pred) == 1 + len(paths), "replay gap")
    out = []
    row = 0
    while len(out) < limit:
        out.append(pred[row])
        if out[-1] == 0 or out not in paths:
            break
        row = 1 + paths.index(out)
    return out


def layout(context, c, paths, P, Q):
    tree(paths)
    h = len(context)
    check(0 <= c < h and c <= P and h - c + len(paths) <= Q, "shape")
    lineages = [context[: i + 1] for i in range(c, h)] + [context + path for path in paths]
    mask = []
    for i, line in enumerate(lineages):
        mask.append([*range(c), *(P + j for j, x in enumerate(lineages) if line[: len(x)] == x)])
    n = len(lineages)
    return dict(
        keys=context[:c] + [None] * (P - c) + [x[-1] for x in lineages] + [None] * (Q - n),
        position=[len(x) - 1 for x in lineages] + [0] * (Q - n),
        mask=mask + [[P + j] for j in range(n, Q)],
        tags=[[[l, x] for x in lineages] for l in range(2)],
    )


def toy(values, mask):
    return [sum((j + 1) * values[k] for j, k in enumerate(row)) for row in mask]


def shape(rows):
    rows = list(rows)
    m = len(rows)
    check(m > 0 and all(0 <= c < h for h, c, _ in rows), "missing root")
    for _, _, paths in rows:
        tree(paths)
    W = max(h + len(p) for h, c, p in rows)
    P = max(c for h, c, p in rows)
    Q = max(h - c + len(p) for h, c, p in rows)
    u = sum(h + len(p) for h, c, p in rows)
    reuse = sum(c for h, c, p in rows)
    vu = sum(h * (h + 1) // 2 + sum(h + len(node) for node in p) for h, c, p in rows)
    return dict(
        m=m,
        W=W,
        P=P,
        Q=Q,
        u=u,
        k=u - reuse,
        padded_u=m * W,
        padded_k=m * Q,
        rect_u=m * W * W,
        rect_k=m * Q * (P + Q),
        reuse=reuse,
        visible_u=vu,
        visible_k=vu - sum(c * (c + 1) // 2 for h, c, p in rows),
    )


class Cache:
    def __init__(self, case):
        self.case = case
        self.active = {}
        self.pending = {}
        self.closed = set()
        self.producers = set()

    def prefix(self, owner):
        return self.active[owner][2][:-1] if owner in self.active else ()

    def start(self, owner, step, work, context, paths):
        check(
            owner not in self.closed
            and owner not in self.pending
            and (owner, work) not in self.producers,
            "owner or work",
        )
        tree(paths)
        check(ids(context) and context and type(step) is int and step > 0, "input")
        version, prev, expected = self.active.get(owner, (0, 0, tuple(context)))
        check(prev < step and tuple(context) == expected, "stale context")
        s = dict(
            case=self.case,
            owner=owner,
            step=step,
            work=work,
            version=version,
            h=len(context),
            c=len(self.prefix(owner)),
            paths=paths,
            context=context,
        )
        self.pending[owner] = deepcopy(s)
        self.producers.add((owner, work))
        return deepcopy(s)

    def _owner(self, s):
        o = s["owner"]
        check(o in self.pending, "retired")
        same(s, self.pending[o], "snapshot")
        return o

    def abort(self, s):
        del self.pending[self._owner(s)]

    def release(self, owner):
        self.pending.pop(owner, None)
        self.active.pop(owner, None)
        self.closed.add(owner)

    def commit(self, s, tokens, terminal):
        o = self._owner(s)
        check(
            type(terminal) == bool
            and ids(tokens)
            and tokens
            and 0 not in tokens[:-1]
            and (terminal or tokens[-1] != 0),
            "no or illegal commit",
        )
        paths = s["paths"]
        n = s["h"] - s["c"]
        keep = list(range(n))
        for j in range(1, len(tokens)):
            check(tokens[:j] in paths, "wrong lineage")
            keep.append(n + paths.index(tokens[:j]))
        drop = [j for j in range(n, n + len(paths)) if j not in keep]
        tail = []
        if tokens in paths:
            check(terminal, "unterminated hit")
            tail = [n + paths.index(tokens)]
        v = s["version"] + 1
        self.abort(s)
        if terminal:
            self.release(o)
        else:
            self.active[o] = (v, s["step"], tuple(s["context"] + tokens))
        return dict(
            before=s["c"],
            after=s["h"] + len(tokens) - 1,
            version=v,
            keep=keep,
            drop=drop,
            terminal=terminal,
            terminal_drop=tail,
        )
