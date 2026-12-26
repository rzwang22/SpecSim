"""One physical target batch per opened plan step. Model imports stay opt-in."""

from contextlib import nullcontext
from dataclasses import dataclass
from experiments.E013 import backend
from experiments.E021.live import Timers
from experiments.E023.integrity import check, digest


@dataclass(frozen=True)
class Stored:
    uid: tuple
    owner: str
    step: int
    version: int
    prefix: tuple
    layers: tuple

    def require(self, uid, owner, step, version, prefix):
        source = self.uid, self.owner, self.step, self.version, self.prefix
        check(source == (uid, owner, step, version, prefix), (owner, step, "KV producer"))


def query(xs, paths, c):
    """Logical RoPE positions and physical columns use different origins."""
    check(xs and len(xs) == len(paths) == len(c), "members")
    for x, n in zip(xs, c):
        check(type(n) is int and x and n in (0, len(x) - 1), "past")
    p = max(c)
    q = max(len(x) - n + len(t) for x, n, t in zip(xs, c, paths))
    rows = []
    for x, n, tree in zip(xs, c, paths):
        r = backend.layout(x[n:], tree, q)
        valid = len(x) - n + len(tree)
        for j, keys in enumerate(r["see"]):
            r["see"][j] = [p + k for k in keys]
            if j < valid:
                r["pos"][j] += n
                r["see"][j][:0] = range(n)
        rows.append(r)
    return p, q, rows


def verdict(paths, pred, remain):
    check(type(remain) is int and remain > 0, "stopped")
    check(all(type(t) is int and 0 <= t < 50277 for t in pred), "output vocabulary")
    out = backend.descend(paths, pred, remain)[0]
    return out, [0, *(paths.index(out[:i]) + 1 for i in range(1, len(out)))]


def columns(h, c, p, visit):
    # Every visit after the root is the producer of another committed token.
    return [*range(c), *range(p, p + h - c), *(p + h - c - 1 + j for j in visit[1:])]


def gather(net, p, old):
    """Keep the allocated history alive alongside DynamicCache's concatenations."""
    if not p:
        return []
    import torch

    cfg = net.config
    m, heads = len(old), cfg.num_attention_heads
    shape = (m, heads, p, cfg.hidden_size // heads)
    pairs = []
    for layer in range(cfg.num_hidden_layers):
        pair = tuple(torch.zeros(shape, dtype=net.dtype) for _ in range(2))
        for b, source in enumerate(old):
            if source:
                for dst, src in zip(pair, source.layers[layer], strict=True):
                    dst[b, :, : len(source.prefix)].copy_(src)
        pairs.append(pair)
    return pairs


def incremental(net, rows, p, history, timers):
    import torch
    from transformers.cache_utils import DynamicCache

    ids = torch.tensor([r["ids"] for r in rows])
    pos = torch.tensor([r["pos"] for r in rows])
    m, q = ids.shape
    mask = torch.full((m, 1, q, p + q), torch.finfo(net.dtype).min, dtype=net.dtype)
    for b, row in enumerate(rows):
        for j, keys in enumerate(row["see"]):
            mask[b, 0, j, keys] = 0
    cache = DynamicCache(history)
    slots = torch.arange(p, p + q)
    start = timers.open()
    y = net(
        input_ids=ids,
        attention_mask=mask,
        position_ids=pos,
        use_cache=True,
        past_key_values=cache,
        cache_position=slots,
    )
    timers.finish(start)
    check(y.past_key_values is cache and len(cache) == net.config.num_hidden_layers, "KV API")
    return y.logits, cache


class State:
    """A fresh state per independent window. No reference predictions enter advance()."""

    def __init__(self, uid, arm, prompts, limits):
        check(arm in ("K", "U"), "arm")
        self.uid, self.cached, self.prompts, self.limits = uid, arm == "K", prompts, limits
        self.output, self.count, self.bank, self.done = {}, {}, {}, set()
        self.step = 0

    def advance(self, net, timers, members, paths, observe=None):
        import torch

        self.step += 1
        check(len(members) == len(set(members)) == len(paths) > 0, "membership")
        check(not self.done.intersection(members) and self.bank.keys() <= set(members), "retirement")
        xs = [self.prompts[k] + self.output.get(k, []) for k in members]
        h = list(map(len, xs))
        versions = [self.count.get(k, 0) if self.cached else 0 for k in members]
        c = [n - 1 if v else 0 for n, v in zip(h, versions)]
        old = [self.bank.get(k) for k in members]
        if self.cached:
            for i, k in enumerate(members):
                check(bool(old[i]) == bool(versions[i]), (k, "cache version"))
                if old[i]:
                    old[i].require(self.uid, k, self.step - 1, versions[i], tuple(xs[i][:-1]))
            p, q, rows = query(xs, paths, c)
            history = gather(net, p, old)
        else:
            rows = backend.inputs([dict(x=x, paths=t) for x, t in zip(xs, paths)])
            p, q, history = 0, len(rows[0]["ids"]), []
        before = len(timers.windows)
        if observe is not None:
            from .diagnose import Witness

            witness = Witness(net, rows, p, c, old, history, self.cached)
        with witness if observe is not None else nullcontext():
            if self.cached:
                logits, cache = incremental(net, rows, p, history, timers)
            else:
                logits, _ = backend.forward(net, rows)
                cache = None
        check(len(timers.windows) == before + 1, "network timing")
        values = [logits[b, r["rows"], :50277] for b, r in enumerate(rows)]
        pred = [v.argmax(-1).tolist() for v in values]
        for v in values:
            lo, hi = torch.aminmax(v)
            check(torch.isfinite(lo) and torch.isfinite(hi), "nonfinite prediction")
        read = timers.wall()
        out, visit = [], []
        for k, tree, z in zip(members, paths, pred):
            y, trail = verdict(tree, z, self.limits[k] - len(self.output.get(k, [])))
            out.append(y)
            visit.append(trail)
        decision = timers.wall()

        # Index-select every layer into new compact, non-aliased owner allocations
        # before replacing old references. Terminal requests use the same write rule.
        after, kept = {}, []
        if self.cached:
            for i, k in enumerate(members):
                keep = columns(h[i], c[i], p, visit[i])
                kept.append(keep)
                indices = torch.tensor(keep)
                layers = tuple(tuple(t[i].index_select(1, indices) for t in pair) for pair in cache)
                after[k] = Stored(
                    self.uid, k, self.step, versions[i] + 1, tuple(xs[i] + out[i][:-1]), layers
                )
        row = dict(
            step=self.step,
            members=members,
            paths=paths,
            h=h,
            c=c,
            p=p,
            q=q,
            versions=versions,
            pred=pred,
            visit=visit,
            out=out,
            fwd=timers.windows[-1],
            read=read,
            decision=decision,
            xs=xs,
        )
        if observe is not None:
            row["proof"] = witness.finish(logits, history, cache, kept, list(after.values()))
            observe.append(values)
        for k, y in zip(members, out):
            self.count[k] = self.count.get(k, 0) + 1
            prefix = self.output.setdefault(k, [])
            prefix.extend(y)
            if len(prefix) == self.limits[k] or prefix[-1] == 0:
                self.done.add(k)
                after.pop(k, None)
        self.bank = after
        return row


def execute(net, prompts, identity, steps, progress, observe=None):
    """Run one whole V path. The clock encloses actual cache maintenance and release."""
    import torch

    check(torch.is_inference_mode_enabled(), "inference mode")
    timers = Timers()
    token = backend.forward_timer.set(timers)
    calls = []
    handle = net.register_forward_hook(lambda *_: calls.append(1))
    rows = []
    progress.clear()
    progress.update(identity=identity, rounds=rows)
    try:
        start = timers.open()
        # Unforgeable process-local generation in addition to the recorded window ID.
        # Even a precision rerun of the same diagnostic cannot consume an old bank.
        uid = (*identity["uid"], object())
        state = State(uid, identity["arm"], prompts, dict.fromkeys(prompts, 12))
        for current in steps:
            progress["step"] = current["step"]
            opening = timers.open()
            row = state.advance(net, timers, current["members"], current["paths"], observe)
            row["window"] = timers.close(opening)
            rows.append(row)
            check(len(calls) == row["step"] == current["step"], "physical count")
            # This is the first read of this round's expected output.
            if row["out"] != current["out"]:
                progress["reference"] = current["out"]
                raise ValueError((identity["uid"], row["step"], "committed prediction"))
        check(not state.bank and state.done == prompts.keys(), "unfinished flow")
        window = timers.close(start)
    finally:
        handle.remove()
        backend.forward_timer.reset(token)
    key = [identity[k] for k in ("uid", "rule", "flow", "arm", "mirror")]
    for r in rows:
        r["signature"] = digest(
            key
            + [r["step"], r["members"], r["paths"], r.pop("xs"), r["c"], r["versions"], r["p"], r["q"]]
        )
    return dict(identity, window=window, rounds=rows)
