"""Standard-library input oracle. E016's independent masks, rates and per-token accounting."""

from pathlib import Path
import sys
from itertools import product
from hashlib import sha256
from fractions import Fraction
from experiments.E016.reference import derive, compare, digest, check, same, rows, unique, FLOWS, HOLD

ARR = {
    "orig": (0, 0, 6000, 11000),
    "burst": (0, 0, 0, 0),
    "spread": (0, 6000, 55000, 90000),
    "gap": (0, 0, 61000, 130000),
}
RULES = ("A", "L", "I", "T", "IT", "C", "CT")
CONTRASTS = "L/A I/L T/L IT/L IT/I IT/T C/I CT/IT CT/C C/L CT/L IT/A".split()


def domain():
    for a, p, t in (
        [("orig", p, t) for p in ("4902", "2000", "shape") for t in (0, 125, 500, 1250)]
        + [("orig", p, 0) for p in ("13013", "23013", "33013")]
        + [("orig", "4902", t) for t in (652, 653, 654, 962, 963)]
        + [(a, "4902", t) for a in ("burst", "spread", "gap") for t in (0, 500)]
    ):
        kind = (
            "jitter"
            if a != "orig"
            else "block"
            if p.endswith("013")
            else "edge"
            if t not in (0, 125, 500, 1250)
            else "main"
        )
        for f in HOLD if kind == "block" else FLOWS:
            for g in ("equal",) if kind == "edge" else ("equal", "tiered"):
                for r in ("L", "IT") if kind == "edge" else RULES:
                    yield kind, (a, p, t, f, g, r)


def identity(key, step=None):
    a, p, t, f, g, r = key
    return f"{a}-{p}-{t}-{f}-{g}-{r}" + (f"-reverse{step}" if step is not None else "")


class Schedule:
    resources = {"D1": "draft", "V": "verify", "W": "switch"}

    def __init__(self, key, step):
        self.arrivals = ARR[key[0]]
        self.tau = key[2]
        self.reverse = step
        self.actions = []
        self.flags = []
        check(step is None or type(step) is int and step > 0, "counterfactual")

    def header(self):
        return dict(protocol="switch-1", authorization=None, tau=self.tau)

    def begin(self, case, rule, j, slots, roots, plans, emit, job):
        flags = dict(
            I=j == 1,
            T=all(len(q["root"]) == 11 for q in roots),
            C=min(len(q["root"]) for q in roots) == 0,
        )
        i, c, t = flags["I"], flags["C"], flags["T"]
        ar = {"A": True, "L": False, "I": i, "T": t, "IT": i or t, "C": c, "CT": c or t}[rule]
        old = self.actions[-1] if self.actions else None
        forced = j == self.reverse
        actual = "A" if ar != forced else "L"
        changed = j > 1 and actual != old
        cost = self.tau * changed
        emit(
            "begin",
            changed=changed,
            charge=cost,
            forced=forced,
            slots=slots,
            triggers=flags,
            previous=old,
            natural="A" if ar else "L",
            action=actual,
            frozen=roots,
        )
        if forced:
            grant = dict(
                case=case,
                action=actual,
                step=j,
                stage="mode",
                slots=slots,
                roots=[m["root"] for m in roots],
                members=[q for q in slots if q],
            )
            plans.append(grant)
            emit("receipt", grant=grant, authorization=digest(plans))
        if cost:
            job("W", cost, dict(pad=0, width=0, n=0), destination=actual)
        self.actions.append(actual)
        self.flags.append(flags)
        return actual == "L"

    def finish(self, expected, plans):
        check(len(plans) == int(self.reverse is not None), "unused grant")
        if plans:
            expected[0]["authorization"] = digest(plans)


def expected(key, step):
    a, p, t, f, g, r = key
    sched = Schedule(key, step)
    x, _, model = derive((p, f, g, r), identity(key, step), switch=sched)
    return summarize(x, model, sched, a)


def summarize(x, model, sched, a):
    dev = x["physical_jobs"]
    times = {e["request_id"]: e["t_us"] for e in model["events"] if e["event"] == "admit"}
    for (i, v), time in zip(x["people"].items(), ARR[a], strict=True):
        u = v["delivery"]
        v.update(
            arrival=time,
            admit=times[i],
            wait=times[i] - time,
            service=u[0] - times[i],
            first=u[0],
            last=u[-1],
            stop=u[-1],
        )
    jobs = {k: v["count"] for k, v in dev.items()}
    busy = {k: v["busy"] for k, v in dev.items()}
    modes = sched.actions
    valid = dict(
        people=x["people"],
        n=x["n"],
        ticks=x["ticks"],
        physical=x["physical"],
        cutoff=x["cutoff"],
        rounds=x["rounds"],
        actions="".join(modes),
        triggers={k: sum(e[k] for e in sched.flags) for k in "ITC"},
        switches=sum(modes[j] != modes[j - 1] for j in range(1, len(modes))),
        jobs=jobs,
        busy=busy,
        idle=x["ticks"] - sum(busy.values()),
    )
    return valid, model


def verify(key, raw, step=None):
    stats, model = expected(key, step)
    compare(identity(key, step), raw, model)
    return stats


def table(found, wanted, label):
    check(len(found) == len(wanted), (label, "coverage"))
    for j, (a, b) in enumerate(zip(found, wanted)):
        same(a, b, (label, j))


def pair(l, r, data):
    x, y = data[l], data[r]
    dif = {}
    for i, a in x["people"].items():
        b = y["people"][i]
        wait = a["admit"] - b["admit"]
        first = a["first"] - b["first"]
        dif[i] = [
            wait,
            first - wait,
            first,
            a["last"] - b["last"],
            max(a["late"]) - max(b["late"]),
            int(any(b["late"])) - int(any(a["late"])),
        ]
    return [
        l,
        r,
        x["physical"] - y["physical"],
        x["switches"] - y["switches"],
        x["idle"] - y["idle"],
        dif,
    ]


def audit(out):
    data = {}
    ix = []
    groups = {}
    links = []
    reverse = []
    dirs = set()

    def accept(kind, key, step=None):
        case = identity(key, step)
        check(case not in data, case)
        path = out / "raw" / (case + ".gz")
        dirs.add(path.name)
        (raw,) = rows(path)
        stats = verify(key, raw, step)
        log = raw["events"]
        regs = raw["registrations"]
        ix.append(
            [
                case,
                kind,
                list(key),
                len(log),
                len(regs),
                sha256(path.read_bytes()).hexdigest(),
                digest(stats),
                digest(regs),
                digest([log[0]["context"], log[0]["fees"]]),
            ]
        )
        data[case] = stats

    for kind, key in domain():
        accept(kind, key)
        groups.setdefault(key[:-1], {})[key[-1]] = identity(key)
    check(len(data) == 2264, "scope")
    for p, f in [("4902", i) for i in FLOWS] + [("shape", "S02")]:
        for comp in CONTRASTS if p == "4902" else ["IT/L"]:
            left, right = [("orig", p, 0, f, "equal", r) for r in comp.split("/")]
            u, v = map(identity, [left, right])
            actions = data[u]["actions"], data[v]["actions"]
            j = next((n for n, (x, y) in enumerate(zip(*actions), 1) if x != y), None)
            case = identity(left, j) if j else None
            links.append([u, v, j, case])
            if case and case not in data:
                accept("reverse", left, j)
                reverse.append(pair(case, u, data))
    check({p.name for p in (out / "raw").iterdir()} == dirs, "raw inventory")
    check(
        {p.name for p in out.iterdir()}
        == {"raw", "manifest.gz", "cases.gz", "forks.gz", "interaction.gz", "cross.gz", "pairs.gz"},
        "file inventory",
    )
    table(rows(out / "manifest.gz"), ix, "manifest")
    table(rows(out / "cases.gz"), [[i, v] for i, v in data.items()], "cases")
    table(rows(out / "forks.gz"), links, "first divergence")
    pairs = list(reverse)
    interactions = []
    crossings = []
    for key, g in groups.items():
        for comp in CONTRASTS:
            l, r = comp.split("/")
            if l in g and r in g:
                pairs.append(pair(g[l], g[r], data))
        if "I" in g:
            for r in ("I", "C"):
                x = pair(g[r + "T"], g["T"], data)
                y = pair(g[r], g["L"], data)
                interactions.append([g[r], x[2] - y[2], {i: x[-1][i][2] - y[-1][i][2] for i in x[-1]}])
        if key == ("orig", "4902", 0, key[3], "equal"):
            _, _, d, s, _, _ = pair(g["IT"], g["L"], data)
            crossings.append([key[3], d, s, str(-Fraction(d, s))])
    for label, want in [("pairs", pairs), ("interaction", interactions), ("cross", crossings)]:
        table(rows(out / (label + ".gz")), want, label)
    print(
        "input",
        len(data),
        sum(x[3] for x in ix),
        sum(x[4] for x in ix),
        len(reverse),
        len(pairs),
        len(interactions),
        len(crossings),
    )


if __name__ == "__main__":
    audit(Path(sys.argv[1]))
