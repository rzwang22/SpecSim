"""Strict E024 compatibility entry. No modification of historical code or evidence."""

from pathlib import Path
from experiments.E023.integrity import check, one, exact
from experiments.E024 import oracle, protocol
from .publication import transact


def production(root):
    last = None
    for i in range(1, 7):
        d = root / f"s{i}"
        try:
            launch, end = one(d / "launch.gz"), one(d / "end.gz")["end"]
            a = launch["start"]
            check(type(a) is type(end) is int and 0 <= a <= end, f"s{i} {a}..{end}")
            check(last is None or last <= a, f"s{i - 1} end {last} > s{i} start {a}")
            last = end
        except OSError as exc:
            raise ValueError(f"s{i} incomplete") from exc


def reference(root):
    try:
        windows = [
            (one(root / f"s{i}/launch.gz")["start"], one(root / f"s{i}/end.gz")["end"])
            for i in range(1, 7)
        ]
    except OSError as exc:
        raise ValueError("missing session " + str(exc.filename)) from exc
    stamps = [x for w in windows for x in w]
    for j, t in enumerate(stamps):
        check(type(t) == int and t >= 0, f"s{j // 2 + 1} invalid {t}")
        if j:
            check(t >= stamps[j - 1], f"s{(j - 1) // 2 + 1} {stamps[j - 1]} overlaps s{j // 2 + 1} {t}")


def inspect(r, tag, p, uid, last, den, partial):
    # Validate idle independently of how many candidates have already been emitted.
    body = r["body"]
    wait = body["idle"]
    cursor = 0
    origin = end = body["origin"]

    def problem():
        return f"s{uid[0]}/{uid[1]}.gz {uid} {tag} idle[{cursor}]"

    check(type(wait) is list, problem())
    for row in body["rounds"]:
        if cursor < len(wait):
            pair = wait[cursor]
            check(
                type(pair) is list and len(pair) == 2 and all(type(v) == int for v in pair), problem()
            )
            a, b = pair
            if a <= row["boundary"]:
                due = [n for n in (0, 0, 6000, 11000) if n * den > (a - origin) * 5000]
                done = sum(times[-1] <= a for times in body["delivery"].values() if times)
                check(
                    end <= a < b <= row["boundary"]
                    and due
                    and done + len(due) == 4
                    and due[0] * den <= (b - origin) * 5000,
                    problem(),
                )
                cursor += 1
        end = row["end"]
    check(cursor == len(wait), problem())
    return oracle.inspect_run(r, tag, p, uid, last, den, partial)


def idle_rows(folder):
    # Cover both completed blocks and failed prefixes, plus individual warmups.
    for plan in exact(protocol.ROOT / "schedule.gz", 6):
        s = plan["session"]
        base = folder / f"s{s}"
        for j, r in enumerate(exact(base / "warm.gz", len(plan["warm"]))):
            if r["body"]["idle"] != []:
                inspect(
                    r,
                    [*plan["warm"][j], -1],
                    plan["blocks"][0],
                    [s, 0, 1, j],
                    r["window"][:3],
                    7000000,
                    False,
                )
        for p in plan["blocks"]:
            b = p["seed"]
            for path in base.glob(f"*{b}*.gz"):
                z = one(path)
                for j, r in enumerate(z["runs"]):
                    if r["body"]["idle"] != []:
                        inspect(
                            r,
                            p["order"][j],
                            p,
                            [s, b, z["attempt"], j],
                            r["window"][:3],
                            z["den"],
                            "error" in z,
                        )


def audit(folder, out, formal):
    from experiments.E024.audit import audit as old

    reference(folder)
    idle_rows(folder)
    old(folder, out, formal)


def post(folder, out, formal=False):
    from experiments.E024.post import process

    def build(d):
        if formal:
            protocol.bind(folder, True)
        production(folder)
        return process(folder, d, formal)

    return transact(out, build, lambda d: audit(folder, d, formal))
