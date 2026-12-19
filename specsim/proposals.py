"""Serial proposal protocol. All times, dependencies and charges belong to Engine."""

from dataclasses import asdict, dataclass

from .e001 import fixed_latency
from .engine import Engine
from .parallel import termination
from .policy import Node, Plan, Work
from .verification import EOS, TreeVerifier


@dataclass(frozen=True)
class DraftInput:
    work_id: str | None
    request_id: str
    round_id: int
    prompt: str
    prefix: str
    parent: str
    depth: int
    nodes: tuple[Node, ...]

    def record(self):
        fields = asdict(self)
        fields["nodes"] = list(fields["nodes"])
        return fields


@dataclass(frozen=True)
class DraftResult:
    status: str
    nodes: tuple[Node, ...] = ()
    more: bool = False  # continue one step from a single newly published leaf
    provided: int = 0  # usable but unpublished tokens before a replay gap


def paths_result(snapshot, paths, *, more=False):
    """Build edges from absolute paths in any order. Preserve duplicates for validation."""
    paths = tuple(paths)
    if any(not isinstance(p, str) or not p for p in paths):
        raise ValueError("expected nonempty candidate paths")
    ids = {n.path: n.node_id for n in snapshot.nodes}
    ids.update((p, f"{snapshot.work_id or 'initial'}/{p}") for p in paths)
    nodes = tuple(Node(ids[p], snapshot.request_id, p, p[-1], ids.get(p[:-1]),
                       snapshot.work_id, snapshot.round_id) for p in paths)
    return DraftResult("hit" if nodes else "miss", nodes, more)


class CandidatePool:
    """Keep physical producers in Request.pending, logical edges scoped to this round."""

    def __init__(self, prompt, limit, max_depth, capacity, budget):
        self.settings = dict(prompt=prompt, limit=limit, max_depth=max_depth,
                             capacity=capacity, budget=budget)
        self.live = {}  # absolute path -> frozen Node
        self.used = set()  # node IDs never reissued, even across rounds

    def seed(self, state, paths, emit):
        snapshot = self.snapshot(state)
        self.publish(state, None, snapshot, paths_result(snapshot, paths), emit)

    def snapshot(self, state, work=None):
        prefix = state.prefix
        parent = work.parent if work else prefix
        if parent != prefix and parent not in self.live:
            raise ValueError("missing draft parent")
        return DraftInput(work.id if work else None, state.rid, work.round_id if work else 1,
                          self.settings["prompt"], prefix, parent,
                          min(self.settings["max_depth"], self.settings["limit"] - len(prefix)),
                          tuple(self.live.values()))

    def validate(self, s, result):
        if (not isinstance(result, DraftResult) or not isinstance(result.nodes, tuple)
                or type(result.more) is not bool
                or result.status not in ("miss", "hit", "draft_uncovered")
                or type(result.provided) is not int or result.provided < 0
                or (result.provided and (result.status != "draft_uncovered" or result.provided >= s.depth))
                or (result.status == "hit") != bool(result.nodes)
                or len(self.live) + len(result.nodes) > self.settings["capacity"]):
            raise ValueError("invalid draft result or pool capacity exceeded")
        ids = set()
        pool = self.live.copy()
        for n in result.nodes:
            if (not isinstance(n, Node) or not isinstance(n.node_id, str) or not n.node_id
                    or n.node_id in self.used or n.node_id in ids
                    or n.request_id != s.request_id or n.producer != s.work_id
                    or type(n.round_id) is not int or n.round_id != s.round_id
                    or not isinstance(n.path, str) or not n.path.startswith(s.parent)
                    or len(n.path) <= len(s.parent) or len(n.path) > len(s.prefix) + s.depth
                    or n.path in pool or n.path[-1] != n.token or EOS in n.path[:-1]):
                raise ValueError("invalid node identity, path, depth or EOS")
            ids.add(n.node_id)
            pool[n.path] = n
        # Every parent edge strictly shortens the path, ruling out cycles.
        for n in result.nodes:
            parent = pool.get(n.path[:-1])
            if ((n.path[:-1] != s.prefix and parent is None)
                    or n.parent_id != (parent.node_id if parent else None)):
                raise ValueError("broken candidate parent")
        if result.more and (len(result.nodes) != 1 or result.nodes[0].token == EOS
                            or len(result.nodes[0].path) >= len(s.prefix) + s.depth
                            or len(pool) >= self.settings["capacity"]):
            raise ValueError("invalid step continuation")
        return tuple(sorted(result.nodes, key=lambda n: n.path))

    def publish(self, state, work, snapshot, result, emit):
        nodes = self.validate(snapshot, result)
        if work:
            emit("draft_read", work, snapshot=snapshot.record(), status=result.status,
                 more=result.more, nodes=[asdict(n) for n in nodes])
        for n in nodes:
            self.live[n.path] = n
            self.used.add(n.node_id)
            state.retired.pop(n.path, None)
            state.pending[n.path] = n.producer
            emit("pending", work, request_id=state.rid, branch_id=n.path[:-1], path=n.path,
                 node_id=n.node_id, producer=n.producer, parent_id=n.parent_id,
                 reason="draft_complete" if work else "initial")
        return "more" if result.more else result.status

    def selection(self, state, work):
        ids = work.selected
        by_id = {n.node_id: n for n in self.live.values()}
        if (not isinstance(ids, tuple) or any(not isinstance(i, str) for i in ids)
                or len(set(ids)) != len(ids) or not set(ids) <= by_id.keys()
                or 1 + len(ids) > self.settings["budget"]):
            raise ValueError("unknown, duplicate or over-budget selection")
        for key in ids:
            n = by_id[key]
            if (n.request_id != state.rid or n.round_id != work.round_id
                    or n.path not in state.pending or state.pending[n.path] != n.producer
                    or (n.parent_id is None and n.path[:-1] != state.prefix)
                    or (n.parent_id is not None and n.parent_id not in ids)):
                raise ValueError("stale or non-closed selection")
        return tuple(by_id[key].path for key in ids)


class PoolPolicy:
    """One physical action per settlement. No candidate is visible while D runs."""

    def __init__(self, draft, selector):
        self.draft = draft
        self.selector = selector

    def __call__(self, view):
        if stop := termination(view):
            return stop
        batch = f"r{view.round_id}"
        common = dict(members=(view.request_id,), batch=batch, round_id=view.round_id,
                      deps=() if view.previous_id is None else (view.previous_id,), resource="device")
        if self.draft and (view.outcome == "more" or (not view.nodes and view.outcome != "miss")):
            parent = view.nodes[-1].path if view.nodes else view.prefix
            return Work(f"{batch}.D{len(view.nodes)+1}", "D", parent=parent, **common)
        # Even an empty pool must reject explicit references to absent nodes.
        available = () if view.outcome == "miss" else view.nodes
        selected = tuple(self.selector(view.prefix, available))
        if selected and not available:
            raise ValueError("unknown selection on empty pool")
        return Work(f"{batch}.V", "V", selected=selected, **common)


def select_all(root, nodes):
    return tuple(n.node_id for n in nodes)


def run_pool(*, drafter, target, limit, prompt="", selector=select_all, initial=(),
             max_depth=3, capacity=32, budget=33, case_id="decode", events=None,
             draft_us=2, verify_us=5, latency=None, protocol="serial"):
    if protocol != "serial":
        raise ValueError("candidate pools support only serial execution")
    if (type(limit) is not int or limit < 0 or not isinstance(prompt, str)
            or any(type(v) is not int or v <= 0 for v in
                   (max_depth, capacity, budget, draft_us, verify_us))
            or events or (drafter is not None and not callable(drafter)) or not callable(selector)):
        raise ValueError("invalid public parameters or nonempty event sink")
    plan = Plan.empty_request("R")
    plan.initial["R"] = tuple(initial)
    pool = CandidatePool(prompt, limit, max_depth, capacity, budget)
    cost = latency if latency is not None else fixed_latency({"D": draft_us, "V": verify_us})
    return Engine(case_id, plan, cost, TreeVerifier(target, limit),
                  events if events is not None else [], policy=PoolPolicy(drafter is not None, selector),
                  draft_provider=drafter, limit=limit, pool=pool).run()
