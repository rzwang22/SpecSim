"""Compile a public work graph and a fixed, prefix-closed selection."""

from dataclasses import dataclass
from graphlib import CycleError, TopologicalSorter


@dataclass(frozen=True)
class Node:
    node_id: str
    request_id: str
    path: str
    token: str
    parent_id: str | None
    producer: str | None
    round_id: int


@dataclass(frozen=True)
class Work:
    id: str
    stage: str
    batch: str
    members: tuple[str, ...]
    deps: tuple[str, ...]
    resource: str
    parent: str = ""
    token: str = ""
    round_id: int | None = None
    verify_paths: tuple[str, ...] | None = None
    mode: str = ""
    join_steps: int = 0  # wait for up to N new drafts, compare at most the first
    stop_token: str | None = None
    selected: tuple[str, ...] | None = None  # published node IDs


@dataclass(frozen=True)
class Observation:
    """The complete public input to a decision after settlement."""
    now_us: int
    request_id: str
    prefix: str
    candidates: tuple[str, ...]
    remaining: int
    round_id: int
    previous_id: str | None
    outcome: str | None
    settled: tuple[tuple[str, str | None], ...] = ()
    active: tuple[str, ...] = ()
    nodes: tuple[Node, ...] = ()


@dataclass(frozen=True)
class Stop:
    reason: str


@dataclass(frozen=True)
class Plan:
    requests: tuple[str, ...]
    initial: dict[str, tuple[str, ...]]
    jobs: dict[str, Work]
    registration: tuple[str, ...]
    selection: dict[str, tuple[str, ...]] | None
    budget_rows: int | None
    consumes: dict[str, dict[str, str]]  # verification -> request -> draft ID

    @classmethod
    def empty_request(cls, rid):
        return cls((rid,), {rid: ()}, {}, (), None, None, {})


def verification_sources(work, raw, jobs):
    """Resolve only direct, same-request draft inputs. Other edges order work."""
    sources = {}
    if "consumes" in raw:
        sources = raw["consumes"]
        if work.stage != "V" or not isinstance(sources, dict):
            raise ValueError("consumes must be a request-to-draft map on verification")
        for rid, key in sources.items():
            if (rid not in work.members or key not in work.deps
                    or jobs[key].stage != "D" or jobs[key].members != (rid,)):
                raise ValueError(f"invalid consumes binding for {work.id}/{rid}")
    elif work.stage == "V":
        for key in work.deps:
            producer = jobs[key]
            rid = producer.members[0]
            if producer.stage == "D" and rid in work.members:
                if rid in sources:
                    raise ValueError(f"ambiguous draft for {work.id}/{rid}, specify consumes")
                sources[rid] = key
    return {rid: sources[rid] for rid in work.members if rid in sources}


def label(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"expected a nonempty string for {field}")
    return value


def unique(values, field):
    if not isinstance(values, list):
        raise ValueError(f"expected an array for {field}")
    items = tuple(label(v, field) for v in values)
    if len(items) != len(set(items)):
        raise ValueError(f"duplicate {field}")
    return items


def paths_by_request(requests, entries, pool=None):
    if not isinstance(entries, dict) or set(entries) != set(requests):
        raise ValueError("node sets must cover exactly the request IDs")
    result = {}
    for rid in requests:
        paths = unique(entries[rid], "node")
        for path in paths:
            if pool is not None and path not in pool[rid]:
                if any(path in nodes for nodes in pool.values()):
                    raise ValueError(f"cross-request node {rid}/{path}")
                raise ValueError(f"unknown node {rid}/{path}")
            if len(path) > 1 and path[:-1] not in paths:
                raise ValueError(f"missing parent of {rid}/{path}")
        result[rid] = tuple(sorted(paths))
    return result


def build_plan(workload, resources, selection=None, registration=None):
    """The policy receives public inputs only. Job order is not queue priority."""
    requests = unique(workload["requests"], "request")
    if not requests:
        raise ValueError("empty request list")
    initial = paths_by_request(requests, workload["initial"])
    jobs = {}
    for raw in workload["jobs"]:
        key = label(raw["id"], "work ID")
        stage = raw["stage"]
        if key in jobs or stage not in ("D", "V"):
            raise ValueError(f"duplicate work or unknown stage for {key}")
        members = unique(raw.get("members", list(requests)), "member")
        if not members or not set(members) <= set(requests):
            raise ValueError(f"invalid members for {key}")
        parent, token = raw.get("parent", ""), raw.get("token", "")
        if stage == "D":
            if (len(members) != 1 or not isinstance(parent, str)
                    or len(label(token, "token")) != 1):
                raise ValueError("a draft extends one parent by one token")
        elif parent or token:
            raise ValueError("verification cannot specify draft values")
        jobs[key] = Work(key, stage, label(raw["batch"], "batch"), members,
                         unique(raw["deps"], "dependency"),
                         label(resources.get(stage), "resource"), parent, token)
    if not jobs:
        raise ValueError("empty work graph")
    for work in jobs.values():
        if not set(work.deps) <= jobs.keys():
            raise ValueError(f"unknown dependency of {work.id}")
    try:
        TopologicalSorter({w.id: w.deps for w in jobs.values()}).prepare()
    except CycleError as exc:
        raise ValueError("dependency cycle") from exc
    order = unique(registration if registration is not None else list(jobs), "registration")
    if set(order) != jobs.keys():
        raise ValueError("registration must be a permutation of work IDs")

    budget = workload.get("budget_rows")
    selected = None
    if "budget_rows" in workload or selection is not None:
        if type(budget) is not int:
            raise ValueError("expected an integer row budget")
        selected = paths_by_request(requests, selection, initial)
        if sum(1 + len(nodes) for nodes in selected.values()) > budget:
            raise ValueError("verification row budget exceeded")
        batch = next(iter(jobs.values()))
        if len(jobs) != 1 or batch.stage != "V" or batch.members != requests:
            raise ValueError("fixed selection requires one full verification batch")
    consumes = {raw["id"]: verification_sources(jobs[raw["id"]], raw, jobs)
                for raw in workload["jobs"]}
    return Plan(requests, initial, jobs, order, selected, budget, consumes)


def priority(work, ready_us):
    return ready_us, work.stage != "V", work.id
