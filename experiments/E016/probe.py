"""Black-box reproducer for the reviewed online-6 sample."""

from itertools import permutations
from copy import deepcopy
from functools import cache
from experiments.E015.inputs import arguments, run
from experiments.E015.reference import verify
from specsim.route_replay import replay

KEY = (0, 3000, "equal", "S02", 500, "alternate")
MUT = [
    (28, dict(branch_id="junk")),
    (28, dict(request_id="S02C")),
    (28, dict(rows=666, inputs=["extra"])),
    (25, dict(stage="V", work_id="2.A.V", members=["S02C"], resource="switch", deps=["999"])),
    (25, dict(members=["S02C"])),
    (25, dict(deps=["999"])),
    (25, dict(resource="verify")),
    (48, dict(branch_id="fake")),
    (67, dict(resource="switch")),
    (67, dict(deps=["junk"])),
    (67, dict(stage="W")),
    (49, dict(stage="D", work_id="2.A.D")),
    ((34, 35), dict(step=999)),
    (28, dict(duration_us=501)),
    (28, dict(resource="verify")),
    (28, dict(members=["S02A"])),
    (34, dict(step=999)),
    (25, dict(changed=1)),
    (28, dict(branch_id=False)),
    (34, dict(rank=True)),
    (39, dict(producer="1.A.D")),
    (39, dict(node_id="OLD")),
    (39, dict(parent_id="foo")),
]


@cache
def sample():
    return run(arguments("online/0-3000-equal-S02-500-alternate", "S02", 3000, 500, rule="alternate"))[
        0
    ]


def inject(order=None, mutation=None):
    x = deepcopy(sample())
    e = x["events"]
    if order:
        e[38:42] = [e[38 + n] for n in order]
        for j, r in enumerate(e, 1):
            r["seq"] = j
    if mutation is not None:
        where, changes = MUT[mutation]
        for n in where if type(where) == tuple else [where]:
            e[n - 1].update(changes)
    return x


def audit(x, i):
    return verify(KEY, 0, x) if i else replay(x["events"])


def admit(x, i):
    try:
        audit(x, i)
    except ValueError:
        return 0
    return 1


if __name__ == "__main__":
    for kind, group in (
        ("order", [(p, inject(p)) for p in permutations(range(4))]),
        ("mutation", [(n + 1, inject(mutation=n)) for n in range(len(MUT))]),
    ):
        for k, v in group:
            print(kind, k, *(admit(v, i) for i in range(2)))
    for c in [[], {}, False, 0, "", None]:
        try:
            _, index = run(arguments("probe", "S01", 3000, rule="S"), controls=c)
        except ValueError as e:
            print("control", repr(c), str(e))
        else:
            print("control", repr(c), "accepted", index["jobs"])
