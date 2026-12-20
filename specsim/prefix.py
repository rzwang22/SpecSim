"""Global ordered prefixes. Clip after the original caps, without refilling."""
from .selection import highest


def menu(view, prices):
    offsets = {o.request_id: i for i, o in enumerate(view.offers)}
    counts = [1] * len(offsets)
    kept, order, clipped, quotes = [], [], [], []

    def append():
        execution = prices.quote(tuple(counts))
        quotes.append(dict(k=len(kept), L=execution.L, P=execution.P, H=execution.P-execution.L,
                           V_us=execution.duration_us, fallback=execution.fallback,
                           penalty_us=execution.penalty_us,
                           step_us=prices.d+prices.x+execution.duration_us+prices.y))

    append()
    for pick in highest(view):
        node = pick.option.node
        i = offsets[node.request_id]
        offer = view.offers[i]
        key = [node.request_id, node.path]
        order.append(key)
        if len(node.path) == len(offer.root) + offer.remaining:
            clipped.append(key)
            continue
        kept.append(pick)
        counts[i] += 1
        append()
    return kept, dict(order=order, clipped=clipped, quotes=quotes)


def trim(view, prices):
    kept, evidence = menu(view, prices)
    return kept, dict(evidence, chosen=len(kept))
