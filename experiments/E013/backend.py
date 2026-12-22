"""CPU, eager, uncached. Tensors are created only by explicit real-model calls."""

from time import perf_counter_ns as clock
from contextvars import ContextVar

# Optional observation of exactly one uncached forward. No policy or price input.
forward_timer = ContextVar("forward_timer", default=None)
from pathlib import Path
import os


def layout(x, paths, width=None):
    if not x or any(type(t) is not int or not 0 <= t < 50277 for t in x):
        raise ValueError("context")
    h = len(x)
    ids = list(x)
    see = [list(range(i + 1)) for i in range(h)]
    pos = list(range(h))
    rows = [h - 1]
    by = {(): []}
    for path in map(tuple, paths):
        if (
            path in by
            or path[:-1] not in by
            or 0 in path[:-1]
            or type(path[-1]) is not int
            or not 0 <= path[-1] < 50277
        ):
            raise ValueError("not topological")
        i = len(ids)
        by[path] = by[path[:-1]] + [i]
        ids.append(path[-1])
        rows.append(i)
        pos.append(h + len(path) - 1)
        see.append(list(range(h)) + by[path])
    if width is not None:
        if width < len(ids):
            raise ValueError("width")
        for i in range(len(ids), width):
            ids.append(0)
            pos.append(0)
            see.append([i])
    return dict(ids=ids, pos=pos, see=see, rows=rows)


def descend(paths, pred, remain):
    if len(pred) != len(paths) + 1:
        raise ValueError("missing row")
    children = {tuple(p): j for j, p in enumerate(paths, 1)}
    y = []
    node = 0
    while len(y) < remain:
        t = pred[node]
        y.append(t)
        if tuple(y) not in children:
            why = "correction" if any(p[:-1] == y[:-1] for p in paths) else "bonus" if node else "ar"
            return y, len(y) - 1, why
        node = children[tuple(y)]
        if t == 0:
            break
    return y, len(y), "accepted"


def load():
    import torch
    from experiments.E012 import capture

    capture.setup()
    cache = Path(os.getenv("SPECSIM_MODEL_CACHE", str(Path.home() / ".cache/specsim-e012")))
    dirs = capture.files(cache, download=os.getenv("SPECSIM_FETCH") == "1")
    from .work import CODES

    if capture.vocab(dirs)["prompts"] != CODES:
        raise ValueError("tokenization")
    return torch, capture.load(dirs["draft"]), capture.load(dirs["target"])


def inputs(batch):
    width = max(len(m["x"]) + len(m["paths"]) for m in batch)
    return [layout(m["x"], m["paths"], width) for m in batch]


def forward(net, layouts):
    import torch

    ids = torch.tensor([r["ids"] for r in layouts])
    pos = torch.tensor([r["pos"] for r in layouts])
    size = ids.shape[1]
    mask = torch.full((len(layouts), 1, size, size), torch.finfo(net.dtype).min, dtype=net.dtype)
    for b, r in enumerate(layouts):
        for i, keys in enumerate(r["see"]):
            mask[b, 0, i, keys] = 0
    meter = forward_timer.get()
    mark = meter.open() if meter is not None else None
    tick = mark[0] if mark is not None else clock()
    logits = net(input_ids=ids, attention_mask=mask, position_ids=pos, use_cache=False).logits
    elapsed = (meter.finish(mark) if meter is not None else clock()) - tick
    return logits, elapsed


def verify(net, batch):
    start = clock()
    layouts = inputs(batch)
    logits, pure = forward(net, layouts)
    end = clock()
    predictions = [logits[b, r["rows"], :50277].argmax(-1).tolist() for b, r in enumerate(layouts)]
    done = clock()
    return predictions, dict(
        total=done - start, forward=pure, read=done - end, calls=1, head=logits.shape[0] * logits.shape[1]
    )


def stage(net, seqs, k):
    import torch

    start = clock()
    width = max(map(len, seqs))
    batch = [layout(x, [], width) for x in seqs]
    logits, pure = forward(net, batch)
    post = clock()
    row = logits[range(len(seqs)), [len(x) - 1 for x in seqs], :50277]
    prob = row.double().softmax(-1)
    ids = []
    for _ in range(k):
        nxt = row.argmax(-1, keepdim=True)
        ids.append(nxt)
        row.scatter_(1, nxt, -torch.inf)
    ids = torch.cat(ids, dim=1)
    u = (prob.gather(1, ids) * 1_000_000).floor().to(torch.long)
    out = [list(zip(z, v)) for z, v in zip(ids.tolist(), u.tolist())]
    end = clock()
    return out, dict(
        total=end - start, forward=pure, read=end - post, calls=1, head=logits.shape[0] * logits.shape[1]
    )


def draft(net, batch):
    start = clock()
    first, d1 = stage(net, [m["x"] for m in batch], 2)
    branches = [
        (b, t, u) for b, edges in enumerate(first) for t, u in edges if t and len(batch[b]["prefix"]) < 11
    ]
    seqs = [batch[b]["x"] + [t] for b, t, _ in branches]
    d2 = dict(total=0, forward=0, read=0, calls=0, head=0)
    second = []
    if seqs:
        second, d2 = stage(net, seqs, 1)
    pool = [[[[i], u // 1000] for i, u in edges] for edges in first]
    for (b, t, u), [(s, v)] in zip(branches, second, strict=True):
        pool[b].append([[t, s], u * v // 10**9])
    end = clock()
    return pool, dict(
        total=end - start,
        d1=d1,
        d2=d2,
        branches=list(map(len, seqs)),
        post=end - start - d1["total"] - d2["total"] + d1["read"] + d2["read"],
    )
