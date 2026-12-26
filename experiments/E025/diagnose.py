"""Untimed physical observations and independent causal/precision diagnostics."""

from contextlib import contextmanager
from copy import deepcopy
from hashlib import sha256
from unittest.mock import patch
from experiments.E013.model import serial
from experiments.E023.integrity import check, digest, same
from .model import execute


def row_hash(layers, j):
    # Pair in key, value order, each traversed head first, then head coordinate.
    result = []
    for layer in layers:
        tag = sha256()
        for t in layer:
            tag.update(t[:, j].contiguous().numpy().tobytes())
        result.append(tag.hexdigest())
    return result


def contents(batch):
    h = sha256()
    for k, v in batch:
        for x in (k, v):
            h.update(x.contiguous().numpy().tobytes())
    return h.hexdigest()


def stamps(states):
    return [contents(s.layers) if s else None for s in states]


def isolated(states, temporaries):
    used = {t.untyped_storage().data_ptr() for kv in temporaries for t in kv}
    for state in states:
        if not state:
            continue
        for i, kv in enumerate(state.layers):
            for t in kv:
                addr = t.untyped_storage().data_ptr()
                check(addr not in used, (state.owner, i, "alias"))
                used.add(addr)


class Witness:
    """Hook inputs to each physical decoder layer, not the planner's nominal shapes."""

    def __init__(self, net, rows, p, c, old, history, cached):
        self.net, self.rows, self.p, self.c, self.old = net, rows, p, c, old
        self.cached, self.m, self.q = cached, len(rows), len(rows[0]["ids"])
        self.ids, self.layers, self.projections = [], [], []
        self.before = stamps(old), contents(history)
        isolated(old, history)

    def enter(self, i, inputs, kw):
        import torch

        hidden = inputs[0]
        mask, pos = kw["attention_mask"], kw["position_ids"].tolist()
        cache = kw["layer_past"]
        check((cache is not None) == kw["use_cache"] == self.cached, (i, "cache mode"))
        p = cache.get_seq_length(i) if self.cached else 0
        m, q, _ = hidden.shape
        check((m, p, q) == (self.m, self.p, self.q), (i, "query/past dimensions"))
        check(kw["cache_position"].tolist() == list(range(p, p + q)), (i, "physical slots"))
        check(mask.shape == (m, 1, q, p + q), (i, "mask shape"))
        check(torch.isfinite(hidden).all(), (i, "hidden"))
        visible = mask == 0
        check((visible | (mask == torch.finfo(hidden.dtype).min)).all(), (i, "mask values"))
        see = [
            [[a for a, v in enumerate(flags) if v] for flags in group]
            for group in visible[:, 0].tolist()
        ]
        same(see, [r["see"] for r in self.rows], (i, "attention"))
        same(pos, [r["pos"] for r in self.rows], (i, "RoPE positions"))
        self.layers.append([i, p, q, mask.shape[-1], digest(pos), digest(see)])

    def __enter__(self):
        self.handles = [
            self.net.gpt_neox.embed_in.register_forward_pre_hook(
                lambda _, args: self.ids.append(args[0].tolist())
            ),
            self.net.embed_out.register_forward_hook(
                lambda _, args, y: self.projections.append(list(y.shape))
            ),
        ]
        for i, layer in enumerate(self.net.gpt_neox.layers):
            self.handles.append(
                layer.register_forward_pre_hook(
                    lambda _, args, kw, i=i: self.enter(i, args, kw), with_kwargs=True
                )
            )

    def __exit__(self, *_):
        for h in self.handles:
            h.remove()

    def finish(self, logits, history, cache, keep, after):
        import torch

        cfg = self.net.config
        same(self.ids, [[r["ids"] for r in self.rows]], "embedding input")
        same(self.projections, [[self.m, self.q, cfg.vocab_size]], "output projection")
        same([x[0] for x in self.layers], list(range(cfg.num_hidden_layers)), "layers")
        check(torch.isfinite(logits).all(), "nonfinite logit, including padding")
        proof = dict(
            ids=self.ids[0],
            layers=self.layers,
            projection=self.projections[0],
            kv=[],
            pos=[r["pos"] for r in self.rows],
            see=[r["see"] for r in self.rows],
        )
        if self.cached:
            check(self.before == (stamps(self.old), contents(history)), "mutated past")
            isolated(self.old + after, history + list(cache))
            heads = cfg.num_attention_heads
            expected = (self.m, heads, self.p + self.q, cfg.hidden_size // heads)
            for l, pair in enumerate(cache):
                for t in pair:
                    check(t.shape == expected and torch.isfinite(t).all(), (l, "K/V shape or value"))
            for b, state in enumerate(after):
                c = self.c[b]
                indices = [*range(c), *range(self.p, self.p + self.rows[b]["rows"][-1] + 1)]
                kv = [(k[b], v[b]) for k, v in cache]
                rows = [row_hash(kv, j) for j in indices]
                written = [row_hash(state.layers, j) for j in range(len(state.prefix))]
                same(rows[:c], [row_hash(self.old[b].layers, j) for j in range(c)], (b, "past"))
                same(written, [rows[indices.index(j)] for j in keep[b]], (b, "retained rows"))
                proof["kv"].append(dict(rows=rows, keep=keep[b], written=written))
        return proof


def alert(row):
    return (
        len({x[0] for x in row["top"]}) > 1
        or any(a - b <= 0.001 for _, a, _, b in row["top"])
        or any(abs(a - b) >= 0.001 for _, a, b in row["delta"])
    )


@contextmanager
def promote(net):
    """The pinned eager kernel forces both attention and RoPE through FP32."""
    import torch

    count = [0]
    original = torch.nn.functional.softmax

    def softmax(x, *args, **kw):
        check(x.dtype == torch.float64 and kw["dtype"] == torch.float32, "softmax dispatch")
        kw["dtype"] = torch.float64
        count[0] += 1
        return original(x, *args, **kw)

    rot = net.gpt_neox.rotary_emb
    check(rot.rope_type == "default" and rot.attention_scaling == 1, "RoPE scaling")
    dim = net.gpt_neox.layers[0].attention.rotary_ndims
    inv = net.config.rope_theta ** (-torch.arange(0, dim, 2, dtype=torch.float64) / dim)

    def rotary(x, position_ids):
        check(x.dtype == torch.float64, "RoPE input")
        freq = position_ids.double().unsqueeze(-1) * inv
        angles = torch.cat([freq, freq], dim=-1)
        return angles.cos(), angles.sin()

    with patch.object(torch.nn.functional, "softmax", softmax), patch.object(rot, "forward", rotary):
        yield count


def compare(u, k, causal):
    import torch

    def top(x):
        check(torch.isfinite(x).all(), "nonfinite reference")
        i = int(x.argmax())
        rest = x.clone()
        rest[i] = -torch.inf
        j = int(rest.argmax())
        return [i, float(x[i]), j, float(x[j])]

    def delta(a, b):
        i = int((a.double() - b.double()).abs().argmax())
        return [i, float(a[i]), float(b[i])]

    return dict(
        top=[top(x) for x in (u, k, causal)], delta=[delta(u, k), delta(u, causal), delta(k, causal)]
    )


def diagnostics(net, schedule, paths, prompts, records, progress):
    """Diagnose each whole flow before any measured process starts."""
    stats = dict(flows=[], tree_calls=0, serial_calls=0, promoted=0)
    high_net = None
    pairs = iter(schedule)
    for u in pairs:
        k = next(pairs)
        rule, flow = u["rule"], u["flow"]
        check(u["arm"] == "U" and k["arm"] == "K", "diagnostic order")
        same([k["rule"], k["flow"]], [rule, flow], "pair")
        init, steps = prompts[flow], paths[rule, flow]
        left, right = [], []
        for spec, values in ((u, left), (k, right)):
            result = execute(net, init, spec, steps, progress, values)
            records["runs"].append(result)
        a, b = records["runs"][-2:]
        trigger = []
        contexts = dict(init)
        for n, (ru, rk) in enumerate(zip(a["rounds"], b["rounds"], strict=True)):
            same(ru["visit"], rk["visit"], (rule, flow, n, "visits"))
            for i, owner in enumerate(ru["members"]):
                for j, path in enumerate([[]] + ru["paths"][i]):
                    x = contexts[owner] + path
                    row = dict(
                        rule=rule,
                        flow=flow,
                        step=n + 1,
                        owner=owner,
                        node=j,
                        key=digest(x),
                        seen=j in ru["visit"][i],
                        high=None,
                    )
                    progress["comparison"] = row
                    row.update(compare(left[n][i][j], right[n][i][j], serial(net, x)))
                    records["details"].append(row)
                    if len(records["details"]) == 1 or alert(row):
                        trigger.append((row, n, i, j, x))
                contexts[owner] = contexts[owner] + ru["out"][i]
        if not trigger:
            continue
        if high_net is None:
            high_net = deepcopy(net).double()
        stats["flows"].append([rule, flow])
        hu, hk = [], []
        with promote(high_net) as calls:
            for spec, values in ((u, hu), (k, hk)):
                execute(high_net, init, spec, steps, progress, values)
                stats["tree_calls"] += len(steps)
            for row, n, i, j, x in trigger:
                progress["comparison"] = row
                row["high"] = compare(hu[n][i][j], hk[n][i][j], serial(high_net, x))
                stats["serial_calls"] += 1
                if row["seen"]:
                    ids = {t[0] for t in row["top"] + row["high"]["top"]}
                    check(len(ids) == 1, (rule, flow, n + 1, i, j, "visited Top-1"))
            stats["promoted"] += calls[0]
    expected = net.config.num_hidden_layers * (stats["tree_calls"] + stats["serial_calls"])
    check(stats["promoted"] == expected > 0, "incomplete FP64 attention")
    records["precision"].append(stats)
