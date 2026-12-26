"""Opt-in physical regression with a tiny artificial NeoX instance. No checkpoints."""

from experiments.E013 import backend
from experiments.E021.live import Timers
from experiments.E023.integrity import check
from .model import State, query, gather, incremental
from .diagnose import promote, serial


def trial(net):
    import torch

    prompts = {"x": [11, 12, 13], "y": [5, 6, 7, 8], "z": [55, 56, 57]}

    def force(ids, depth):
        # Only this synthetic test chooses a tree using artificial causal logits.
        a = int(serial(net, ids).argmax())
        b = int(serial(net, ids + [a]).argmax())
        check(a and b, "artificial branch unexpectedly terminated")
        return [[a % 127 + 1], [a]] + ([[a, b]] if depth == 2 else [])

    paths = [force(prompts["x"], 1), force(prompts["y"], 2)]
    t = Timers()
    state = State((0, "toy", 0), "K", prompts, {"x": 2, "y": 12, "z": 12})
    obs = []
    first = state.advance(net, t, ["x", "y"], paths, obs)
    check(first["visit"] == [[0, 2], [0, 2, 3]], "second sibling and descendant")
    check(first["proof"]["kv"][1]["keep"] == [0, 1, 2, 3, 5, 6], "rollback")
    check(list(state.bank) == ["y"], "retired x")
    members = ["z", "y"]
    xs = [prompts["z"], prompts["y"] + first["out"][1]]
    paths = [[], [[91], [92], [92, 93]]]
    p, q, layouts = query(xs, paths, [0, 6])
    check((p, q) == (6, 4), "mixed layout")

    def probe(contaminate=None):
        import copy

        rows = copy.deepcopy(layouts)
        history = gather(net, p, [None, state.bank["y"]])
        if contaminate == "dead":
            for k, v in history:
                k[0].fill_(1000)
                v[0].fill_(-99)
            rows[0]["ids"][-1] = 97
        if contaminate == "live":
            history[0][1][1, :, 0, 0] += 13
        if contaminate == "sibling":
            rows[1]["ids"][1] = 98
        logits, _ = incremental(net, rows, p, history, t)
        return logits[0, 2], logits[1, -1]

    ref, y = probe()
    pad, y2 = probe("dead")
    live, spoiled = probe("live")
    side, cousin = probe("sibling")
    check(torch.equal(ref, pad) and torch.equal(y, y2), "released slot or padding")
    check(torch.equal(ref, live) and not torch.equal(y, spoiled), "active history control")
    check(torch.equal(ref, side) and torch.equal(y, cousin), "sibling isolation")

    # Verify changing batch positions as well as filling a released slot.
    second = state.advance(net, t, members[::-1], paths[::-1], obs)
    check(second["c"] == [6, 0], "swapped batch")
    full = backend.inputs([dict(x=x, paths=r) for x, r in zip(xs, paths, strict=True)])
    u = backend.forward(net, full)[0]
    tol = 1e-12 if net.dtype == torch.float64 else 1e-5
    for i, r in enumerate(full):
        torch.testing.assert_close(obs[-1][1-i], u[i, r["rows"]], atol=tol, rtol=0)
    return float((y - spoiled).abs().max())


def main():
    from experiments.E012.capture import setup
    import torch
    from transformers import GPTNeoXConfig, GPTNeoXForCausalLM

    setup()
    cfg = GPTNeoXConfig(
        vocab_size=128, num_hidden_layers=2, num_attention_heads=4,
        hidden_size=32, intermediate_size=64, attn_implementation="eager"
    )
    net = GPTNeoXForCausalLM(cfg).eval()
    with torch.inference_mode():
        control = trial(net)
        with promote(net.double()) as count:
            control64 = trial(net)
            check(count[0] == 22, "two promoted softmax calls per artificial forward")
    print("artificial only, positive-control error FP32/FP64", control, control64)


if __name__ == "__main__":
    main()
