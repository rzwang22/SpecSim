"""Separate model pass: full stable sort, tensor softmax, all roots and alternate batch shape."""

import argparse
from collections import Counter
import gzip
import json
import math
from pathlib import Path
from hashlib import sha256


def read(path, name):
    with gzip.open(path / (name + ".jsonl.gz"), "rt") as f:
        return list(map(json.loads, f))


def difference(old, new):
    affected = set()
    first = None
    changes = Counter()
    for name in ("targets", "trees"):

        def index(path):
            return {(r["id"], tuple(r.get("prefix", []))): r for r in read(path, name)}

        a, b = index(old), index(new)
        for key in sorted(a.keys() | b.keys()):
            if a.get(key) == b.get(key):
                continue
            affected.add(key[0])
            if name == "targets":
                left, right = (m.get(key, {}).get("tokens") for m in (a, b))
            else:

                def nodes(m):
                    return [
                        (q["branch"], e["id"], e["q"])
                        for q in m.get(key, {}).get("queries", [])
                        for e in q["edges"]
                    ]

                left, right = nodes(a), nodes(b)
            changes[name if left != right else "numerical_only"] += 1
            if first is None:
                first = dict(section=name, key=key, old=left, new=right)
    return dict(affected=sorted(affected), first=first, changes=dict(changes))


def audit(folder, cache, old, dest):
    import torch
    from transformers import AutoModelForCausalLM

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    base = Path(__file__).parent
    models = json.loads((base / "plan.json").read_bytes())["models"]
    codes = json.loads((base / "codes.json").read_bytes())["prompts"]
    dest.mkdir()
    stats = Counter()
    evidence = []
    report = difference(old, folder)
    (dest / "difference.json").write_text(json.dumps(report, sort_keys=True) + "\n")
    with torch.inference_mode():
        for role in ("target", "draft"):
            spec = models[role]
            path = cache / spec["revision"]
            if (
                sha256((path / "model.safetensors").read_bytes()).hexdigest()
                != spec["sha256"]["model.safetensors"]
            ):
                raise ValueError("snapshot identity")
            net = AutoModelForCausalLM.from_pretrained(
                str(path),
                attn_implementation="eager",
                local_files_only=True,
                trust_remote_code=False,
                use_safetensors=True,
                torch_dtype=torch.float32,
            ).eval()

            def evaluate(ids, count=1):
                seq = torch.tensor([ids] * count)
                return net(input_ids=seq, use_cache=False).logits[0, -1]

            def result(row, n):
                valid = row[:50277].double()
                order = torch.argsort(valid, descending=True, stable=True)
                chosen = order[:n]
                probs = valid.softmax(dim=0)[chosen].tolist()
                return (
                    chosen.tolist(),
                    [int(p * 10**6) for p in probs],
                    probs,
                    float(valid[order[n - 1]] - valid[order[n]]),
                )

            def test(name, prefix, branch, wanted, mask, us, ps, prior, expected, alternate):
                ids = codes[name]["ids"] + prefix + branch
                k = len(wanted)
                row = evaluate(ids)
                found, u, p, margin = result(row, k)
                raw = row.argsort(descending=True, stable=True)[:k].tolist()
                q = [prior * value // (10 ** (3 + 6 * len(branch))) for value in u]
                if (
                    found != wanted
                    or raw != mask
                    or (us and (us != u or expected != q))
                    or (ps and any(not math.isclose(a, b, rel_tol=1e-11) for a, b in zip(p, ps)))
                ):
                    mismatch = dict(
                        role=role,
                        id=name,
                        prefix=prefix,
                        branch=branch,
                        found=found,
                        wanted=wanted,
                        raw=raw,
                        margin=margin,
                        expected=expected,
                        q=q,
                        u=u,
                        us=us,
                    )
                    (dest / "mismatch.json").write_text(json.dumps(mismatch))
                    raise ValueError(mismatch)
                stats[role + "_checked"] += 1
                stats["near_1e-4"] += margin <= 1e-4
                rec = [role, name, len(prefix), branch, found, u, q, margin]
                if alternate:
                    other = evaluate(ids, 2)
                    alt, au, _, am = result(other, k)
                    stats["paired_calls"] += 1
                    stats["paired_logits_changed"] += int(not torch.equal(row, other))
                    stats["paired_rank_changed"] += int(alt != found)
                    stats["paired_u_changed"] += int(u != au)
                    stats["paired_q_changed"] += int(
                        q != [prior * v // (10 ** (3 + 6 * len(branch))) for v in au]
                    )
                    rec.extend([alt, au, am, float((row - other).abs().max())])
                evidence.append(rec)

            if role == "target":
                targets = {}
                for t in read(folder, "targets"):
                    name = t["id"]
                    seq = targets[name] = t["tokens"]
                    for i, token in enumerate(seq):
                        test(name, seq[:i], [], [token], [t["steps"][i]["raw"]], [], [], 1, [], i == 0)
            else:
                for t in read(folder, "trees"):
                    name = t["id"]
                    n = len(targets[name])
                    probe = name[-1] in "AD" and len(t["prefix"]) in (0, n // 2, n - 1)
                    stats["paired_roots"] += probe
                    parent = {}
                    for query in t["queries"]:
                        branch = query["branch"]
                        edges = query["edges"]
                        columns = [[e[k] for e in edges] for k in ("id", "u", "p", "q")]
                        test(
                            name,
                            t["prefix"],
                            branch,
                            columns[0],
                            query["raw"],
                            columns[1],
                            columns[2],
                            parent[branch[0]] if branch else 1,
                            columns[3],
                            probe,
                        )
                        if not branch:
                            parent = dict(zip(columns[0], columns[1]))
    stats["min_boundary_margin"] = min(r[7] for r in evidence)
    stats["max_paired_abs_logit"] = max(r[-1] for r in evidence if len(r) > 8)
    with (dest / "forward.jsonl.gz").open("xb") as f:
        with gzip.GzipFile(filename="", fileobj=f, mode="wb", mtime=0) as z:
            for row in evidence:
                z.write((json.dumps(row, separators=(",", ":")) + "\n").encode())
    (dest / "audit.json").write_text(json.dumps(stats, sort_keys=True, indent=2) + "\n")
    print(report, dict(stats))


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    for key in ("folder", "cache", "old", "dest"):
        cli.add_argument(key, type=Path)
    audit(**vars(cli.parse_args()))
