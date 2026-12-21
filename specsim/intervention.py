"""Fail closed on malformed, aliased, duplicate or unconsumed controls."""

from copy import deepcopy


def tree(action, ids):
    if type(action) != list:
        raise ValueError("tree action must be a list")
    seen = set()
    for pair in action:
        if (
            type(pair) != list
            or len(pair) != 2
            or not all(type(v) == str and v for v in pair)
            or pair[0] not in ids
            or tuple(pair) in seen
        ):
            raise ValueError("node identity")
        seen.add(tuple(pair))
    return deepcopy(action)


def legacy(plan, ids, ar):
    if plan is None:
        return {}
    if type(plan) != dict or ar:
        raise ValueError("tree controls require SD and integer steps")
    out = {}
    for j, v in plan.items():
        if type(j) != int or j < 1:
            raise ValueError("positive integer step")
        out[j] = tree(v, ids)
    return out


def exhausted(remaining):
    if remaining:
        raise ValueError(("unconsumed controls", sorted(remaining)))


class Permits:
    """Version-independent control manifest. No action is inferred from event claims."""

    def __init__(self, plan, case, digest, ids, limit):
        self.pending = {}
        self.used = set()
        if plan is None:
            return
        if (
            type(plan) != dict
            or set(plan) != {"case", "input_sha", "actions"}
            or plan["case"] != case
            or type(digest) != str
            or len(digest) != 64
            or set(digest) - set("0123456789abcdef")
            or plan["input_sha"] != digest
            or type(plan["actions"]) != list
            or not plan["actions"]
        ):
            raise ValueError("unbound control")
        stages = {}
        for rec in deepcopy(plan["actions"]):
            if type(rec) != dict or set(rec) != {"step", "stage", "members", "roots", "action"}:
                raise ValueError("bad record")
            j, stage, who, roots, action = (
                rec[k] for k in ("step", "stage", "members", "roots", "action")
            )
            if (
                type(j) != int
                or not 1 <= j <= limit
                or stage not in ("mode", "tree")
                or (j, stage) in self.pending
                or type(who) != list
                or not 1 <= len(who) <= 2
                or not all(type(i) == str and i in ids for i in who)
                or len(set(who)) != len(who)
                or type(roots) != list
                or len(roots) != len(who)
                or not all(type(x) == str for x in roots)
            ):
                raise ValueError("invalid control identity")
            if stages.setdefault(j, (who, roots)) != (who, roots):
                raise ValueError("inconsistent controls")
            if stage == "mode":
                if action not in ("A", "S"):
                    raise ValueError("invalid mode")
            else:
                paths = tree(action, who)
                if len(paths) + len(who) > 4:
                    raise ValueError("budget")
                for i, p in paths:
                    base = roots[who.index(i)]
                    if (
                        not p.startswith(base)
                        or len(p) <= len(base)
                        or "␃" in p
                        or p[:-1] != base
                        and [i, p[:-1]] not in paths
                        or sum(r == i for r, _ in paths) > 2
                    ):
                        raise ValueError("invalid subtree")
            self.pending[j, stage] = rec
        for j in stages:
            if (j, "tree") in self.pending and self.pending.get((j, "mode"), {}).get("action") == "A":
                raise ValueError("tree on AR")

    def take(self, j, stage, members, roots):
        key = j, stage
        if key in self.used:
            raise ValueError("duplicate consumption")
        row = self.pending.get(key)
        if row is None:
            return
        if list(members) != row["members"] or list(roots) != row["roots"]:
            raise ValueError("control binding")
        self.used.add(key)
        return self.pending.pop(key)

    def close(self):
        exhausted(self.pending)
