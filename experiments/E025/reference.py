"""E025 input oracle, runnable with python -S.

E016's independent integer microsteps and E019's prompt/edge decoder implement
the frozen FIFO, subset search and greedy reference. Nothing here consumes
simulator, cache, event-reader or measured-backend code.
"""

from collections import Counter
from fractions import Fraction
from pathlib import Path
import sys

from experiments.evidence import decode
from experiments.E019.reference import Cost, compare, derive
from experiments.E023.reference import sources, number
from experiments.E023.integrity import check, same, digest, exact, one, sha


RULES = ("A", "L", "IT")
FLOWS = tuple(str(i) * 4 for i in range(1, 9))
TAGS = ("base", "U", "K0", "K14", "K15", "K16")


def unpack(text):
    return [number(t) for t in text]


def branches(x):
    return [unpack(p[len(x["prefix"]):]) for p in x["paths"]]


def dimensions(batch):
    # Evaluate the number of predecessors of each valid query separately.
    n = len(batch)
    c = [b["c"] for b in batch]
    full = [b["h"] + len(b["paths"]) for b in batch]
    new = [u - a for u, a in zip(full, c, strict=True)]
    w, p, q = max(full), max(c), max(new)
    counts = [
        list(range(1, b["h"] + 1)) + [b["h"] + len(x) for x in b["paths"]]
        for b in batch
    ]
    return dict(
        m=n, W=w, P=p, Q=q, u=sum(full), k=sum(new),
        padded_u=n * w, padded_k=n * q, rect_u=n * w**2, rect_k=n * q * (p + q),
        reuse=sum(c), visible_u=sum(map(sum, counts)),
        visible_k=sum(sum(x[a:]) for x, a in zip(counts, c, strict=True)),
    )


class Price(Cost):
    def __init__(self, flow, tag, case):
        super().__init__(flow, 0, 0, "R", None)
        self.source = sources(flow)
        self.case = case
        self.tag = tag
        self.rate = int(tag[1:]) if tag.startswith("K") else 0
        self.bump = 2 if case.startswith("tick-") else 0
        self.bounds = {}
        if case.startswith("late-"):
            self.arrivals = (0, 0, 10115, 11000)
            self.bounds = {flow + "A": 2, flow + "B": 3}
            # The old decoder stops at the end of an integer trace. Truncate
            # only the two quota-limited private streams in this AR control.
            text, lengths, targets, menus = self.corpus
            y = targets.copy()
            for owner, cap in self.bounds.items():
                name = self.source[owner]
                y[name] = targets[name][:cap]
            self.corpus = text, lengths, y, menus

    def header(self):
        h = super().header()
        if self.tag != "base":
            h["kv"] = dict(backend=self.tag[0], lam=self.rate, bump=self.bump)
        return h

    def begin(self, case, rule, j, slots, roots, plans, emit, job):
        self.step = j
        for i in roots:
            i["remaining"] = self.bounds.get(i["request_id"], 12) - len(i["root"])
        def publish(kind, **payload):
            if self.bounds and kind == "begin":
                # E017's reference used a uniform quota of 12. In this
                # AR-only perturbation the tail flag tracks the local quota.
                check(rule == "A", "variable limits are only specified for AR")
                payload["triggers"]["T"] = all(i["remaining"] == 1 for i in roots)
            emit(kind, **payload)

        return super().begin(case, rule, j, slots, roots, plans, publish, job)

    def invoice(self, k, t, details, group):
        quoted = super().invoice(k, t, details, group)
        if k != "V" or self.tag == "base":
            return quoted
        rows = []
        for (owner, _, prompt), x in zip(details["bindings"], details["inputs"], strict=True):
            seq = prompt + unpack(x["prefix"])
            v = x["round_id"] - 1 if self.tag.startswith("K") else 0
            rows.append(dict(
                case=self.case, owner=owner, work=f"{self.step}.A.V", step=self.step,
                context=seq, paths=branches(x), version=v, h=len(seq), c=len(seq) - 1 if v else 0,
            ))
        a = dimensions(rows)
        details["kv"] = dict(rows=rows, shape=a, key=digest([self.tag[0], rows]))
        mat = a["rect_u"] if self.tag == "U" else a["rect_k"]
        value = 5000 + mat + self.rate * a["reuse"] + int(self.step == self.bump)
        details["charged"] = value
        return value

    def finish(self, events, plans):
        super().finish(events, plans)
        if not self.tag.startswith("K"):
            return
        live = {}
        pending = {}
        for e in events:
            owner = e["request_id"]
            if e["event"] == "arrival":
                e["limit"] = self.bounds.get(owner, 12)
            if e["event"] == "start" and e["stage"] == "V":
                for row in e["kv"]["rows"]:
                    name = row["owner"]
                    same(live.get(name, (0, [])), (row["version"], row["context"][:row["c"]]), name)
                    pending[name] = row
            if e["event"] == "commit":
                r = pending.pop(owner)
                out = unpack(e["tokens"])
                done = out[-1] == 0 or len(e["prefix"]) == self.bounds.get(owner, 12)
                n = r["h"] - r["c"]
                offsets = {tuple(p): j for j, p in enumerate(r["paths"], n)}
                retain = [*range(n), *(offsets[tuple(out[:i])] for i in range(1, len(out)))]
                end = [offsets[tuple(out)]] if tuple(out) in offsets else []
                after = r["context"] + out[:-1]
                v = r["version"] + 1
                live[owner] = v, after
                e["kv"] = dict(
                    before=r["c"], after=len(after), version=v, keep=retain,
                    drop=sorted(set(offsets.values()) - set(retain)),
                    terminal=done, terminal_drop=end,
                )
            if e["event"] == "stop":
                version, history = live.pop(owner)
                e["kv"] = dict(release=len(history), version=version)
        check(not live and not pending, self.case + " stale rows")


def predict(flow, rule, tag, case=None):
    key = case or f"{flow}-{rule}-{tag}"
    cost = Price(flow, tag, key)
    _, _, model = derive(("4902", flow, "equal", rule), key, switch=cost)
    return model


def inspect(flow, rule, tag, raw, case=None):
    key = case or f"{flow}-{rule}-{tag}"
    model = predict(flow, rule, tag, key)
    try:
        compare(key, raw, model)  # accepts legal publication and retirement permutations
    except (KeyError, TypeError, AttributeError, IndexError) as err:
        raise ValueError(f"{key} malformed events") from err
    return model


def rounds(model):
    for e in model["events"]:
        if e["event"] == "start" and e["stage"] == "V":
            start = e
            commits = []
        if e["event"] == "commit":
            commits.append(e)
            if len(commits) == len(start["members"]):
                yield start, commits


def path(flow, rule, model=None):
    model = model or predict(flow, rule, "base")
    return dict(flow=flow, rule=rule, rounds=[
        dict(step=a["step"], members=a["members"], paths=[branches(x) for x in a["inputs"]],
             out=[unpack(e["tokens"]) for e in commits])
        for a, commits in rounds(model)
    ])


def workload(flow, rule, model):
    for start, commits in rounds(model):
        sh = start["kv"]["shape"]
        a, c = sh["m"], sh["reuse"]
        after = [e["kv"]["after"] for e in commits]
        stop = sum(e["kv"]["after"] for e in commits if e["kv"]["terminal"])
        second = sum(
            len(e["tokens"]) > 1 and len(x["paths"]) >= 2 and x["paths"][1][-1] == e["tokens"][0]
            for x, e in zip(start["inputs"], commits, strict=True)
        )
        pad, working = a * sh["P"], a * (sh["P"] + sh["Q"])
        yield dict(
            flow=flow, rule=rule, step=start["step"], shape=sh,
            inherited=sum(len(e["tokens"]) - 1 for e in commits),
            dropped=sum(len(e["kv"]["drop"]) for e in commits),
            second=second, release=stop, read=c, write=sum(after) - c, gather=c,
            cat=working if pad else 0, zero=pad, peak=c + pad + working + sum(after),
        )


def headline(bills, rows, prompts, outputs):
    main = [b for b in bills if b["case"].endswith("-K0")]
    cost = {t: sum(b["ticks"] for b in bills if b["case"].endswith("-" + t)) for t in TAGS}
    count = Counter()
    for b in main:
        count.update(d=b["d"], v=b["v"])
    for r in rows:
        x = r["shape"]
        count.update(wide=int(x["P"] + x["Q"] > x["W"]), inflated=int(x["rect_k"] > x["rect_u"]))
        count.update({k: n for k, n in x.items() if k not in ("W", "P", "Q")})
        count.update({k: n for k, n in r.items() if k not in ("flow", "step", "rule", "shape", "peak")})
    count["peak"] = max(r["peak"] for r in rows)
    count.update({key + "_bytes": count[key] * (2 * 8 * 64 * 4) for key in ("read", "write", "peak")})
    return dict(
        prompts=prompts, outputs=outputs, participations=count.pop("m"),
        candidates=count["inherited"] + count["dropped"], charges=cost,
        threshold=str(Fraction(cost["U"] - cost["K0"], count["reuse"])), **count,
    )


def verify(out):
    directory = out / "raw"
    bills, work, paths, totals = [], [], [], {}

    def audit(f, r, tag, case):
        p = directory / (case + ".gz")
        expected = inspect(f, r, tag, one(p), case)
        regs = expected["registrations"]
        events = expected["events"]
        by = Counter(z["stage"] for z in regs)
        bills.append(dict(
            case=case, d=by["D1"], v=by["V"], events=len(events), jobs=len(regs),
            ticks=events[-1]["t_us"], raw=sha(p),
        ))
        return expected

    for rule in RULES:
        start, first = len(work), len(bills)
        prompts = outputs = 0
        for flow in FLOWS:
            for tag in TAGS:
                key = f"{flow}-{rule}-{tag}"
                model = audit(flow, rule, tag, key)
                p = path(flow, rule, model)
                if tag == "base":
                    paths.append(p)
                else:
                    same(paths[-1], p, key + " path diverged")
                if tag == "K0":
                    work.extend(workload(flow, rule, model))
                    for e in model["events"]:
                        if e["event"] == "arrival":
                            prompts += e["prompt_tokens"]
                        if e["event"] == "commit":
                            outputs += len(e["tokens"])
        totals[rule] = headline(bills[first:], work[start:], prompts, outputs)
    for case in ["late-K0", "late-K16", "tick-K0"]:
        audit("1111", "A" if case.startswith("late") else "L", case.split("-")[1], case)

    same(sorted(x.name for x in directory.iterdir()), sorted(b["case"] + ".gz" for b in bills), "raw")
    for key, expected in [("bills", bills), ("rounds", work), ("paths", paths)]:
        for j, (row, ref) in enumerate(zip(exact(out / (key + ".gz"), len(expected)), expected, strict=True)):
            same(row, ref, f"{key}[{j}] {ref.get('case', ref.get('flow'))}")
    same(decode((out / "totals.json").read_text()), totals, "totals")
    return len(bills), len(work)


if __name__ == "__main__":
    print("integer reference", *verify(Path(sys.argv[1])))
