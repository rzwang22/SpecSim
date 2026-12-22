"""Counterexamples on public E018 objects. No changes to the archive."""

from experiments.E018.inputs import config
from experiments.E018.snapshot import expand
from experiments.E018.audit import clock, rows, unique, digest, DATA
from experiments.E018.bench import work, prices
from specsim.priced import execute
from specsim.priced_replay import replay


def requests(n=5):
    a = config("S01", "A", 1994, 1994, 0)
    first = a["requests"][0]
    for j in range(4, n):
        i = "extra" if j == 4 else f"alias-{j * 7}"
        a["requests"].append(dict(first, id=i, arrival_us=100000, limit=1))
        a["deadlines"][i] = a["deadlines"][first["id"]].copy()
    a["requests"] = a["requests"][:n]
    a["deadlines"] = {r["id"]: a["deadlines"][r["id"]] for r in a["requests"]}
    return a


def end(r):
    ns = r["ns"]
    return r["at"] + sum(ns.get(k, 0) for k in ("total", "build", "select"))


def variant(tag):
    d = expand(DATA / "cpu.gz")
    v = d["records"]
    if tag in ("build", "select"):
        v[1]["ns"][tag] = 10**10
    elif tag == "overlap":
        v[2]["at"] = v[1]["at"] + v[1]["ns"]["total"]
    elif tag in ("boundary", "exact", "minus"):
        i = 2190 if tag == "boundary" else 2
        v[i]["at"] = end(v[i - 1]) - (tag != "exact")
    elif tag in ("one", "every", "swap"):
        for x in v:
            if not x["name"].startswith("train/"):
                continue
            a = d["answers"][x["answer"]]
            if tag == "swap":
                if a[0] == a[1]:
                    continue
                wrong = a[::-1]
            else:
                if x["name"] != "train/V/f45316f5dc4533ea":
                    continue
                wrong = [[188], [187]]
            x["answer"] = digest(wrong)
            d["answers"][x["answer"]] = wrong
            if tag != "every":
                break
        d["answers"] = {r["answer"]: d["answers"][r["answer"]] for r in v}
    elif tag == "reorder":
        v.reverse()
    elif tag == "type":
        v[2]["at"] = float(v[2]["at"])
    elif tag == "extra":
        v[0]["ns"]["select"] = 7
    elif tag == "missing":
        v.pop()
    elif tag == "duplicate":
        v.append(v[1])
    return d


def run(tag, side):
    d = variant(tag)
    if side == "price":
        return prices(d)
    return clock(work(), d, unique(rows(DATA / "prices.gz")))


if __name__ == "__main__":
    for n in (4, 5, 8):
        x = execute(**requests(n))["events"]
        try:
            q = replay(x)["ticks"]
        except ValueError as e:
            q = str(e)
        print(n, x[-1]["t_us"], q)
    v = variant("")["records"]
    print("minimum gap", min(b["at"] - end(a) for a, b in zip(v, v[1:])))
    for tag in ("", "overlap", "build", "select", "every", "exact", "reorder"):
        for side in ("price", "audit"):
            try:
                print(tag or "clean", side, digest(run(tag, side)))
            except ValueError as e:
                print(tag, side, "reject", str(e)[:150])
