"""Optional out-of-band numeric diagnostic. Neither scores nor times flow back to a run."""

import json
from pathlib import Path
import sys
from experiments.E013.work import read, DATA
from experiments.E013.bench import b, mapping


def inspect(path, forward=False):
    env, manifest, answers, *_ = read(path)
    fixed, _ = mapping()
    changes = []
    total = 0
    for key in sorted(set(env["sample"].values())):
        ms = fixed[key]["members"]
        if answers[key]["L"] != [x[:2] for x in answers[key]["F"]]:
            raise ValueError("arms disagree")
        for j, (r, actual) in enumerate(zip(ms, answers[key]["F"], strict=True)):
            trace = {tuple(p): q for p, q in r["pool"]}
            measured = {tuple(p): q for p, q in actual}
            if set(trace) != set(measured):
                raise ValueError((key, j, "token drift"))
            total += len(trace)
            for p, s in sorted(trace.items()):
                if measured[p] != s:
                    changes.append(
                        dict(
                            key=key,
                            case=manifest[key]["case"],
                            step=manifest[key]["step"],
                            slot=j,
                            request=r["id"],
                            prefix=r["prefix"],
                            path=list(p),
                            trace=s,
                            measured=measured[p],
                        )
                    )
    result = dict(nodes=total, changes=changes)
    if not forward or not changes:
        return result
    first = changes[0]
    ms = fixed[first["key"]]["members"]
    slot = first["slot"]
    path = first["path"]
    torch, d, _ = b.load()
    probe = {}
    with torch.inference_mode():
        seq = [r["x"] for r in ms]
        joint = b.stage(d, seq, 2)[0]
        branches = [
            (j, token, seq[j] + [token])
            for j, edges in enumerate(joint)
            for token, u in edges
            if token and len(ms[j]["prefix"]) < 11
        ]
        for mode in ("single", "batch"):
            root = joint[slot] if mode == "batch" else b.stage(d, [seq[slot]], 2)[0][0]
            u = dict(root)[path[0]]
            p = dict(root=root, u=u)
            if len(path) == 2:
                index = next(n for n, (j, t, x) in enumerate(branches) if (j, t) == (slot, path[0]))
                sequences = [x for _, _, x in branches]
                child = (
                    b.stage(d, sequences, 1)[0][index]
                    if mode == "batch"
                    else b.stage(d, [sequences[index]], 1)[0][0]
                )
                v = dict(child)[path[1]]
                p.update(child=child, v=v, product=u * v, q=u * v // 10**9)
            probe[mode] = p
    result["diagnostic"] = probe
    return result


if __name__ == "__main__":
    print(json.dumps(inspect(DATA.parent / "E016/measured.gz", "--forward" in sys.argv), indent=2))
