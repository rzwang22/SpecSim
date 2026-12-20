"""Public selection contract. Only prepared options and opt-in public prices."""
from collections import Counter
from copy import deepcopy
from dataclasses import asdict, dataclass
from itertools import islice
import json

from .policy import Node
from .pricing import Priced, Prices


@dataclass(frozen=True, slots=True)
class Option:
    node: Node
    score: int


@dataclass(frozen=True, slots=True)
class Offer:
    request_id: str
    arrival: int
    root: str
    remaining: int
    round_id: int
    producer: str
    cap: int
    goal: int
    phase_cap: int
    options: tuple[Option, ...]


@dataclass(frozen=True, slots=True)
class View:
    budget: int
    offers: tuple[Offer, ...]


@dataclass(frozen=True, slots=True)
class Pick:
    option: Option
    phase: int


def bind_scores(root, nodes, pairs):
    """Validate path mass on an already checked tree before publishing it."""
    scores = {}
    if not isinstance(pairs, (list, tuple)):
        raise ValueError("expected path-score pairs")
    for pair in pairs:
        if not isinstance(pair, (list, tuple)) or len(pair) != 2:
            raise ValueError("expected one score per path")
        path, value = pair
        if (not isinstance(path, str) or path in scores or type(value) is not int
                or not 0 <= value <= 1000):
            raise ValueError("duplicate path or invalid score")
        scores[path] = value
    if scores.keys() != {n["path"] for n in nodes}:
        raise ValueError("score paths do not match published nodes")
    mass = Counter()
    for path, score in scores.items():
        mass[path[:-1]] += score
    if any(total > (1000 if p == root else scores[p]) for p, total in mass.items()):
        raise ValueError("children exceed parent score")
    for node in nodes:
        node["score"] = scores[node["path"]]
    return scores


def decide(view, selector, costs=None):
    """Isolate the live pool and validate even lazy callbacks before any transfer."""
    public = deepcopy(view)
    details = {}
    if isinstance(selector, Priced):
        prices = Prices.from_costs(costs)
        snapshot = json.dumps(asdict(prices))
        result, details["analysis"] = selector.plan(public, prices)
    else:
        result = selector(public)
    try:
        sequence = iter(result)
    except TypeError as exc:
        raise ValueError("expected a sequence of picks") from exc
    # One surplus pick suffices to prove overflow, even for an unbounded iterator.
    picks = tuple(islice(sequence, 1 + sum(len(o.options) for o in view.offers)))
    if json.dumps(asdict(public)) != json.dumps(asdict(view)):
        raise ValueError("selector modified the published snapshot")
    if details and json.dumps(asdict(prices)) != snapshot:
        raise ValueError("selector modified public prices")
    return freeze(public, picks) | details


def freeze(view, decision):
    """Only offered identities may be picked. Do not bind a partial decision."""
    if decision is None:
        raise ValueError("missing selection")
    offers = {o.request_id: o for o in view.offers}
    options = {(o.request_id, item.node.node_id): item for o in view.offers for item in o.options}
    selected = {rid: [] for rid in offers}
    picks, scores, first = [], Counter(), Counter()
    phase = 1
    for pick in decision:
        if (not isinstance(pick, Pick) or not isinstance(pick.option, Option)
                or not isinstance(pick.option.node, Node) or type(pick.phase) is not int
                or not phase <= pick.phase <= 2):
            raise ValueError("invalid selection phase or item")
        phase = pick.phase
        item, node = pick.option, pick.option.node
        rid, key = node.request_id, node.node_id
        if (not isinstance(rid, str) or not isinstance(key, str)
                or options.get((rid, key)) is not item or item.score <= 0):
            raise ValueError("foreign, stale or zero-score option")
        ids, offer = selected[rid], offers[rid]
        if key in ids or (node.parent_id is not None and node.parent_id not in ids):
            raise ValueError("duplicate or unrooted pick")
        if (len(picks) + len(offers) >= view.budget or len(ids) + 1 >= offer.cap
                or (phase == 1 and len(ids) >= offer.phase_cap)):
            raise ValueError("selection exceeds budget")
        ids.append(key)
        scores[rid] += item.score
        if phase == 1:
            first[rid] += item.score
        picks.append(dict(request_id=rid, round_id=node.round_id, producer=node.producer,
                          node_id=key, path=node.path, score=item.score, phase=phase))
    allocations = [
        dict(request_id=rid, root=o.root, round_id=o.round_id, producer=o.producer,
             cap=o.cap, goal=o.goal, phase_cap=o.phase_cap,
             candidates=[item.node.node_id for item in o.options], selected=selected[rid],
             rows=1+len(selected[rid]), score=scores[rid],
             phase_left=max(0, o.goal-first[rid]), final_left=max(0, o.goal-scores[rid]))
        for rid, o in offers.items()]
    rows = len(offers) + len(picks)
    return dict(batch_budget=view.budget, rows=rows, idle=view.budget-rows,
                score=sum(scores.values()), allocations=allocations, picks=picks)
