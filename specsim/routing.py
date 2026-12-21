"""One batch-wide decision after admission, before creating physical work."""

from dataclasses import dataclass, asdict
from hashlib import sha256
import json
from .context import Contract
from .online import Online, simulate
from .intervention import Permits


@dataclass(frozen=True, slots=True)
class Rule:
    kind: str
    mask: int = 0

    def __post_init__(self):
        if (
            self.kind not in ("A", "S", "alternate", "mask")
            or type(self.mask) != int
            or not 0 <= self.mask <= 255
            or self.kind != "mask"
            and self.mask
        ):
            raise ValueError("unsupported rule or mask")

    def choose(self, value):
        if self.kind == "alternate":
            return "A" if value else "S"
        if self.kind == "mask":
            return "S" if (self.mask >> value) & 1 else "A"
        return self.kind


def digest(x):
    return sha256(
        json.dumps(
            x, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
        ).encode()
    ).hexdigest()


def identity(args):
    # Used only by the offline intervention harness, never the online rule.
    return digest({k: asdict(v) if k in ("curve", "rule") else v for k, v in args.items()})


def manifest(args, controls):
    return dict(case=args["case"], input_sha=identity(args), actions=controls)


@dataclass
class Routing:
    rule: Rule
    tau: int
    permits: Permits
    authorization: str | None

    def header(self):
        return dict(version=1, rule=asdict(self.rule), tau=self.tau, authorization=self.authorization)


class Routed(Online):
    previous = None

    def claim(self, stage):
        group = self.group("A")
        return self.routing.permits.take(
            self.step, stage, group, [self.engine.requests[i].prefix for i in group]
        )

    def receipt(self, permit):
        if permit:
            self.emit("receipt", control=permit, authorization=self.routing.authorization)

    def launch(self, deps, prepared):
        ids = self.group("A")
        roots = [self.engine.requests[i].prefix for i in ids]
        h = [self.prompt_sizes[i] + len(p) for i, p in zip(ids, roots)]
        b = 4 * (len(h) - 1) + min(3, (max(h) - 1) // 8)
        rule = self.routing.rule
        natural = rule.choose(self.step % 2 if rule.kind == "alternate" else b)
        permit = self.claim("mode")
        chosen = natural if not permit else permit["action"]
        changed = self.previous is not None and self.previous != chosen
        cost = self.routing.tau if changed else 0
        if chosen == "A" and (self.step, "tree") in self.routing.permits.pending:
            raise ValueError("tree cannot be consumed on A")
        self.emit(
            "route",
            group=list(ids),
            prefixes=roots,
            H=h,
            band=b,
            previous=self.previous,
            natural=natural,
            chosen=chosen,
            source="forced" if permit else "rule",
            changed=changed,
            charge=cost,
        )
        self.previous = chosen
        self.receipt(permit)
        self.ar = chosen == "A"
        if cost:
            self.submit("W", "A", deps)
        else:
            super().launch(deps, False)

    def start(self, work):
        if work.stage == "W":
            if work.members != self.group("A"):
                raise ValueError("membership changed")
            return dict(destination=self.previous)
        return super().start(work)

    def complete(self, batch):
        if batch[0].stage == "W":
            (job,) = batch
            self.begin = self.engine.env.now
            self.deps = (job.id,)
            super().launch(self.deps, False)
        else:
            super().complete(batch)

    def choose(self, view):
        self.tree_permit = self.claim("tree")
        result = super().choose(view)
        if self.tree_permit:
            original = result["analysis"]
            self.interventions[self.step] = self.tree_permit["action"]
            result = super().choose(view)
            result["analysis"]["natural"] = original
        return result

    def sent(self, deps):
        self.receipt(self.tree_permit)
        super().sent(deps)


def execute(*, requests, d, curve, tau, rule, deadlines, case, plan=None, reverse=False, events=None):
    if type(tau) != int or tau < 0 or not isinstance(rule, Rule):
        raise ValueError("invalid routing")
    requests = list(requests)
    args = dict(requests=requests, d=d, curve=curve, tau=tau, rule=rule, deadlines=deadlines, case=case)
    permits = Permits(
        plan,
        case,
        identity(args) if plan else None,
        [x["id"] for x in requests],
        sum(x["limit"] for x in requests),
    )
    routing = Routing(rule, tau, permits, digest(plan) if plan else None)
    jobs = []
    log = simulate(
        requests,
        m=2,
        mode="single",
        selector="tree_rate",
        batch_budget=4,
        d=d,
        v=dict(kind="fixed", us=5000),
        case_id=case,
        registrations=jobs,
        reverse=reverse,
        admission="fill",
        deadlines=deadlines,
        forest=True,
        context=Contract(curve, curve),
        routing=routing,
        events=events,
    )
    return log, jobs
