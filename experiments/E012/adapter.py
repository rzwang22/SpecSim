"""Materialize per-request replay keys before execution. No PyTorch dependency."""

import gzip
import json
import math
from .codec import PLAN, ROOT, bind, pack


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def read(folder, stem):
    with gzip.open(folder / (stem + ".jsonl.gz"), "rt") as f:
        return [json.loads(line) for line in f]


def model_queries(record):
    """Softmax evidence is required only for model capture, never for generic synthetic trees."""
    for q in record["queries"]:
        edges = sorted(q["edges"], key=lambda e: (-e["logit"], e["id"]))
        k = 1 if q["branch"] else 2
        require(len(edges)==k, "top k")
        raw=q["raw"]
        require(len(raw)==k and len(set(raw))==k and all(type(t)is int and 0<=t<50304 for t in raw),
                "raw shape")
        kept=[i for i in raw if i<50277]
        require(kept==[e["id"] for e in edges[:len(kept)]],"raw order")
        require(all(type(x)in (float,int) and math.isfinite(x) and x>=0 for x in (q["margin"], q["boundary"])), "gaps")
        for e in edges:
            require(type(e["rank"])is int and type(e["logit"])is float and math.isfinite(e["logit"])
                    and type(e["p"])in (int,float) and 0<e["p"]<=1, "softmax numbers")
        p=edges[0]["p"]
        require(p+2e-12>=1/50277, "below uniform")
        if k==2:
            gap=edges[0]["logit"]-edges[1]["logit"]
            require(gap==q["margin"] and math.isclose(p*math.exp(-gap),edges[1]["p"],rel_tol=1e-11),"odds")
        else:
            require(q["boundary"]==q["margin"],"branch margin")
        remaining=1-math.fsum(e["p"]for e in edges)
        c=edges[-1]["p"]*math.exp(-q["boundary"])
        require(c-2e-12<=remaining<=(50277-k)*c+2e-12,"softmax tail")


def publish(records, rid, binding, limit, variant="prob"):
    require(variant in ("prob", "rank", "positive"), "scoring")
    drafts, scores = {}, {}
    for record in records:
        require(set(record) == {"id","binding","prefix","queries"} and
                (record["id"],record["binding"]) == (rid,binding), "identity")
        root = pack(record["prefix"])
        require(root not in drafts and len(root) < limit and "␃" not in root, "invalid root")
        paths, weights = [], []
        need = {(): (0, 1)}
        roots=[q for q in record["queries"] if q["branch"]==[]]
        require(len(roots)==1, "unique root")
        ranks={e["id"]:e["rank"] for e in roots[0]["edges"]}
        for query in sorted(record["queries"],key=lambda q: ranks.get(q["branch"][0],3) if q["branch"] else 0):
            parent = tuple(query["branch"])
            pack(parent)
            require(parent in need, "missing or duplicate parent")
            rank, mass = need.pop(parent)
            edges = query["edges"]
            require(len(edges) == (1 if parent else 2), "incomplete top-k")
            require(sum(e["u"] for e in edges) <= 1000000, "excess conditional mass")
            order = sorted(edges, key=lambda e: (-e["logit"], e["id"]))
            for i, edge in enumerate(order, 1):
                token, u = edge["id"], edge["u"]
                path = root + pack([*parent, token])
                require(path not in paths and i == edge["rank"], "rank or duplicate")
                require(type(u) is int and 0 <= edge["p"] <= 1
                        and math.floor(edge["p"] * 1000000) == u, "conditional score")
                q = 1000 * (u * mass) // 1000000 ** (len(parent)+1)
                require(type(edge["q"]) is int and edge["q"] == q, "path score")
                if variant == "rank" or (variant == "positive" and q):
                    q = PLAN["ranking"][(rank or i)-1][len(parent)]
                paths.append(path)
                weights.append([path, q])
                if not parent and token and len(root)+1 < limit:
                    need[(token,)] = (i, u)
        require(not need, "missing branch")
        drafts[root] = paths
        scores[root] = weights
    return drafts, scores


def requests(folder, variant="prob"):
    codes = json.loads((ROOT / "codes.json").read_bytes())["prompts"]
    trees = {name: [] for name in codes}
    for item in read(folder, "trees"):
        require(item["id"] in codes, "unknown tree")
        model_queries(item)
        trees[item["id"]].append(item)
    answers = {}
    for item in read(folder, "targets"):
        name = item["id"]
        require(name not in answers and name in codes and item["binding"] == codes[name]["binding"],
                "target identity")
        answers[name] = pack(item["tokens"])
    require(answers.keys() == codes.keys(), "missing target")
    for name, code in codes.items():
        identity = bind(name, PLAN["prompts"][name], code["ids"], PLAN["models"])
        require(identity == code["binding"], "prompt binding")
        drafts, scores = publish(trees[name], name, identity, PLAN["limit"], variant)
        yield dict(id=name, method="tree", prompt=PLAN["prompts"][name], drafts=drafts, scores=scores,
                   private_target=answers[name], limit=PLAN["limit"], depth=PLAN["depth"],
                   capacity=PLAN["capacity"], budget=PLAN["cap"],
                   arrival_us=PLAN["arrival_us"]["ABCD".index(name[-1])])
