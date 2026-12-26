"""E025. Physically charge the original V work inside Engine.run, never its selection quote."""

from collections import Counter
from fractions import Fraction
from functools import partial
from pathlib import Path
import json
import sys

from experiments.E013.work import dump, save
from experiments.E023 import population
from experiments.E023.integrity import check, digest, same, sha
from specsim.priced import Metered, codes, physical
from specsim.service import validate
from specsim.staged import drive
from specsim.switching import Permit
from .cache import Cache, shape
from .ledger import replay


class Target(Metered):
    def __init__(self, *args, tariff, **kwargs):
        super().__init__(*args, **kwargs)
        self.tariff = tariff
        self.cached = tariff["backend"] == "K"
        self.bumped = False
        self.rows = {}
        self.releases = {}

    def header(self):
        return dict(super().header(), kv=self.tariff)

    def initialize(self, engine):
        super().initialize(engine)
        self.cache = Cache(engine.case_id)
        self.emit = self.observe

    def start(self, w):
        info = super().start(w)
        if w.stage != "V":
            return info
        desc = physical(w.stage, info["bindings"], info["inputs"])
        rows = []
        for i, (context, paths) in zip(w.members, desc[-1], strict=True):
            if self.cached:
                s = self.cache.start(i, self.step, w.id, context, paths)
                self.rows[i] = s
            else:
                s = dict(
                    case=self.engine.case_id,
                    owner=i,
                    step=self.step,
                    work=w.id,
                    version=0,
                    h=len(context),
                    c=0,
                    paths=paths,
                    context=context,
                )
            rows.append(s)
        bill = shape((x["h"], x["c"], x["paths"]) for x in rows)
        info["kv"] = dict(rows=rows, shape=bill, key=digest([self.tariff["backend"], rows]))
        amount = 5000 + bill["rect_k" if self.cached else "rect_u"] + self.tariff["lam"] * bill["reuse"]
        if self.step == self.tariff["bump"]:
            amount += 1
            self.bumped = True
        # Metered.latency uses this exact amount to occupy the device.
        self.actual = info["charged"] = amount
        return info

    def observe(self, event, work=None, **kw):
        i = kw.get("request_id")
        if self.cached and event == "commit":
            s = self.rows.pop(i)
            check(s["work"] == work.id, "stale V")
            out = codes("".join(kw["tokens"]))
            terminal = (
                kw["reason"] == "target_uncovered"
                or out[-1] == 0
                or len(kw["prefix"]) == self.members[i].limit
            )
            update = self.cache.commit(s, out, terminal)
            self.releases[i] = dict(release=update["after"], version=update["version"])
            kw["kv"] = update
        elif self.cached and event == "stop":
            receipt = self.releases.pop(i, dict(release=0, version=0))
            if i in self.rows:  # no commit. A partial match, if any, was already settled above.
                s = self.rows.pop(i)
                self.cache.abort(s)
                receipt["abort"] = s["h"] - s["c"] + len(s["paths"])
            if i not in self.cache.closed:
                self.cache.release(i)
            kw["kv"] = receipt
        elif event == "end":
            check(
                not (self.cache.active or self.cache.pending or self.rows or self.releases), "live KV"
            )
            check(self.bumped == bool(self.tariff["bump"]), "unapplied one-tick intervention")
        self.engine.emit(event, work, **kw)


def simulate(args, backend="K", lam=0, bump=0):
    check(
        backend in ("K", "U")
        and type(lam) is int
        and lam >= 0
        and (backend == "K" or lam == 0)
        and type(bump) is int
        and bump >= 0,
        "cache price",
    )
    check(
        args["rule"] in ("A", "L", "IT")
        and args["tau"] == 0
        and all(type(args[k]) is int and args[k] == 1994 for k in ("d_quote", "d_exec")),
        "original prices",
    )
    items = tuple(args["requests"])
    for r in items:
        ids = r["input_ids"]
        check(
            type(r["source_id"]) is str
            and r["source_id"]
            and type(ids) is list
            and len(ids) == r["prompt_tokens"]
            and all(type(t) is int and 0 <= t < 50277 for t in ids),
            "binding",
        )
    validate([r["id"] for r in items], args["secondary"])
    terms = dict(
        d_quote=args["d_quote"],
        d_exec=args["d_exec"],
        block=None,
        replace=[],
        secondary=args["secondary"],
    )
    ctor = partial(
        Target,
        tariff=dict(backend=backend, lam=lam, bump=bump),
        terms=terms,
        lookup=None,
        decision=None,
    )
    return drive(
        items,
        args["source"],
        args["curve"],
        dict(a=terms["d_quote"], b=1),
        args["rule"],
        args["case"],
        args["deadlines"],
        False,
        None,
        ctor,
        dict(D1="draft", W="switch", V="verify"),
        Permit(args["case"], None),
        args["tau"],
    )


def controls():
    for lam in (0, 16):
        args = population.config("1111", "A", f"late-K{lam}")
        a, b, c, d = args["requests"]
        a["limit"], b["limit"], c["arrival_us"] = 2, 3, 10115
        yield args["case"], simulate(args, lam=lam)
    args = population.config("1111", "L", "tick-K0")
    yield args["case"], simulate(args, bump=2)


def archive(out, case, raw):
    dest = out / "raw" / (case + ".gz")
    save(dest, [raw])
    regs = raw["registrations"]
    return dict(
        case=case,
        ticks=raw["events"][-1]["t_us"],
        d=sum(z["stage"] == "D1" for z in regs),
        v=sum(z["stage"] == "V" for z in regs),
        events=len(raw["events"]),
        jobs=len(regs),
        raw=sha(dest),
    )


def totals(bills, rounds):
    count = Counter()
    charges = Counter()
    for b in bills:
        tag = b["case"].split("-")[-1]
        charges[tag] += b["ticks"]
        if tag == "K0":
            count.update(d=b["d"], v=b["v"])
    for r in rounds:
        z = r["shape"]
        count.update(
            {
                k: r[k]
                for k in (
                    "inherited",
                    "dropped",
                    "second",
                    "release",
                    "read",
                    "write",
                    "gather",
                    "cat",
                    "zero",
                )
            }
        )
        count.update(
            {
                k: z[k]
                for k in (
                    "u",
                    "k",
                    "padded_u",
                    "padded_k",
                    "rect_u",
                    "rect_k",
                    "reuse",
                    "visible_u",
                    "visible_k",
                )
            }
        )
        count.update(
            wide=int(z["P"] + z["Q"] > z["W"]),
            inflated=int(z["rect_k"] > z["rect_u"]),
            participations=z["m"],
        )
        count["peak"] = max(count["peak"], r["peak"])
    for k in ("read", "write", "peak"):
        count[k + "_bytes"] = 4096 * count[k]
    return dict(
        count,
        charges=dict(charges),
        threshold=str(Fraction(charges["U"] - charges["K0"], count["reuse"])),
    )


def audit_path(case, expected, observed):
    check(not observed["idle"], (case, "unexpected idle"))
    for j, (x, y) in enumerate(zip(expected, observed["plan"], strict=True), 1):
        same(x, y, (case, j, "changed action or output"))


def generate(out):
    (out / "raw").mkdir(parents=True)
    plans, bills, rounds = [], [], []
    report = {}
    for rule in ("A", "L", "IT"):
        first_bill, first_round = len(bills), len(rounds)
        prompts = outputs = candidates = 0
        for n in "12345678":
            flow = n * 4
            stem = f"{flow}-{rule}-"
            raw, base = population.run(flow, rule, stem + "base")
            bills.append(archive(out, stem + "base", raw))
            steps = [
                dict(
                    step=j,
                    members=x["members"],
                    paths=[[[t] for t in options] for options in x["chosen"]],
                    out=x["commit"],
                )
                for j, x in enumerate(base["rounds"], 1)
            ]
            plans.append(dict(flow=flow, rule=rule, rounds=steps))
            for backend, lam in [("U", 0), *(("K", v) for v in (0, 14, 15, 16))]:
                case = stem + ("U" if backend == "U" else f"K{lam}")
                raw = simulate(population.config(flow, rule, case), backend, lam)
                bills.append(archive(out, case, raw))
                actual = replay(raw)
                audit_path(case, steps, actual)
                if backend == "K" and lam == 0:
                    rounds.extend(dict(flow=flow, rule=rule, **r) for r in actual["ledger"])
                    for e in raw["events"]:
                        if e["event"] == "arrival":
                            prompts += e["prompt_tokens"]
                        if e["event"] == "commit":
                            outputs += len(e["tokens"])
                        if e["event"] == "start" and e["stage"] == "V":
                            candidates += sum(len(s["paths"]) for s in e["inputs"])
        report[rule] = dict(
            totals(bills[first_bill:], rounds[first_round:]),
            prompts=prompts,
            outputs=outputs,
            candidates=candidates,
        )
    for case, raw in controls():
        bills.append(archive(out, case, raw))
        replay(raw)
    save(out / "paths.gz", plans)
    save(out / "rounds.gz", rounds)
    save(out / "bills.gz", bills)
    dump(out / "totals.json", report)
    print(
        "E025",
        len(bills),
        "scenes",
        len(plans),
        "paths",
        len(rounds),
        "rounds",
        sum(b["events"] for b in bills),
        "events",
        sum(b["jobs"] for b in bills),
        "registrations",
    )


def example():
    for rule in ("A", "L", "IT"):
        diff = 0
        for n in "12345678":
            flow = n * 4
            args = population.config(flow, rule, flow + "-" + rule)
            for backend, lam, direction in (("U", 0, -1), ("K", 15, 1)):
                result = replay(simulate(args, backend, lam))
                diff += direction * result["ticks"]
                if flow == "1111" and rule == "L" and backend == "K":
                    for j in (1, 2, 9, 10):
                        print(
                            json.dumps([result["plan"][j - 1], result["ledger"][j - 1]], sort_keys=True)
                        )
        print(rule, "K(15) - U =", diff)
    for case, raw in controls():
        replay(raw)
        e = next(e for e in raw["events"] if e["event"] == "start" and e["step"] == 3)
        print(case, "third start", e["work_id"], e["t_us"], e["members"])


if __name__ == "__main__":
    if sys.argv[1] == "--case":
        example()
    else:
        generate(Path(sys.argv[1]))
