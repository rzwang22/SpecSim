"""No timers or prompts selected by acceptance. Use the original checkpoints and score protocol."""

import math
import json, os, sys
from functools import cache
from pathlib import Path
from itertools import combinations
from collections import Counter
from experiments.E012 import capture as c
from experiments.E012.codec import pack
from experiments.E013.work import save, read, CODES
from experiments.E018.inputs import config
from specsim.staged import Layers
from .engine import ROOT

PLAN = json.loads(Path(__file__).with_name("plan.json").read_bytes())


def collect(path):
    if path.exists():
        raise FileExistsError(path)
    from tokenizers import Tokenizer
    import torch

    c.setup()
    cache_dir = Path(os.environ.get("SPECSIM_MODEL_CACHE", str(Path.home() / ".cache/specsim-e012")))
    dirs = c.files(cache_dir, download=os.getenv("SPECSIM_FETCH") == "1")
    if PLAN["models"] != c.PLAN["models"] or c.vocab(dirs)["prompts"] != CODES:
        raise ValueError("source")
    enc = [Tokenizer.from_file(str(d / "tokenizer.json")) for d in dirs.values()]
    codes = {}
    for i, p in PLAN["prompts"].items():
        a, b = [tok.encode(p, add_special_tokens=False).ids for tok in enc]
        if not a or a != b or any(tok.decode(a, skip_special_tokens=False) != p for tok in enc):
            raise ValueError(i)
        codes[i] = a
    d, v = [c.load(dirs[k]) for k in ("draft", "target")]
    rows = []
    with torch.inference_mode():
        for i, x in codes.items():
            tokens = []
            draft = []
            target = []
            for _ in range(12):
                draft.append(c.forward(d, x + tokens, 2))
                target.append(c.forward(v, x + tokens, 1))
                tokens.append(target[-1]["edges"][0]["id"])
                if tokens[-1] == 0:
                    break
            logits = v(input_ids=torch.tensor([x + tokens[:-1]]), use_cache=False).logits[
                0, len(x) - 1 :, :50277
            ]
            full = logits.argmax(-1).tolist()
            rows.append(dict(id=i, ids=x, tokens=tokens, draft=draft, target=target, full=full))
    save(path, rows)
    for r in rows:
        if r["tokens"] != r["full"]:
            raise ValueError(("causal discrepancy", r["id"]))
    print(
        "matched",
        len(rows),
        sum(len(r["tokens"]) for r in rows),
        "EOS",
        [r["id"] for r in rows if not r["tokens"][-1]],
    )


def validate_scores(row, count):
    # The unmasked top list can contain unused embedding rows.
    raw, edges = row["raw"], row["edges"]
    if (
        not isinstance(raw, list)
        or len(raw) != count
        or any(type(v) != int or not 0 <= v < 50304 for v in raw)
        or len(set(raw)) != count
    ):
        raise ValueError("unmasked output")
    ids = [x["id"] for x in edges]
    visible = [v for v in raw if v < 50277]
    if len(ids) != count or len(set(ids)) != count or ids[: len(visible)] != visible:
        raise ValueError("ordering")
    pack(ids)
    gap = row["margin"]
    cut = row["boundary"]
    values = [gap, cut] + [x[field] for x in edges for field in ("p", "logit")]
    if any(type(v) not in (float, int) or not math.isfinite(v) for v in values) or min(gap, cut) < 0:
        raise ValueError("nonfinite")
    for j, x in enumerate(edges, 1):
        if (
            type(x["rank"]) != int
            or x["rank"] != j
            or not 0 < x["p"] <= 1
            or type(x["u"]) != int
            or x["u"] != int(1e6 * x["p"])
        ):
            raise ValueError("quantization")
    if count == 1:
        if gap != cut:
            raise ValueError("inconsistent target margin")
    else:
        a, b = edges
        if (
            a["logit"] - b["logit"] != gap
            or (gap == 0 and ids != sorted(ids))
            or not math.isclose(b["p"] / a["p"], math.exp(-gap), rel_tol=1e-12)
        ):
            raise ValueError("odds")
    remaining = 1 - math.fsum(e["p"] for e in edges)
    peak = edges[-1]["p"] * math.exp(-cut)
    if not peak - 1e-12 <= remaining <= (50277 - count) * peak + 1e-12:
        raise ValueError("impossible remaining mass")


@cache
def corpus():
    data = {}
    for item in read(ROOT / "trace.gz"):
        i = item["id"]
        y = item["tokens"]
        if (
            i in data
            or y != item["full"]
            or not 1 <= len(y) <= 12
            or 0 in y[:-1]
            or (len(y) < 12 and y[-1])
        ):
            raise ValueError("target trace")
        pack(y)
        for t, a, b in zip(y, item["target"], item["draft"], strict=True):
            validate_scores(a, 1)
            validate_scores(b, 2)
            if a["edges"][0]["id"] != t:
                raise ValueError("target identity")
        data[i] = item
    if data.keys() != PLAN["prompts"].keys():
        raise ValueError("trace coverage")
    return data


def overlaps():
    a = {i: x["ids"] for i, x in {**CODES, **corpus()}.items()}
    pairs = Counter()
    for i, j in combinations(a, 2):
        if i[0] == j[0] == "S":
            continue
        x, y = a[i], a[j]
        n = next((k for k, (u, v) in enumerate(zip(x, y)) if u != v), min(len(x), len(y)))
        pairs[(i[0] + j[0], n)] += 1
        if n == min(len(x), len(y)):
            print("prefix", i, j, n, x == y)
    print(
        "common prefixes",
        sorted(pairs.items()),
        "N lengths",
        sorted(Counter(len(x) for i, x in a.items() if i[0] == "N").items()),
    )


def fresh(f, r, t, name, **kw):
    args = config("S01", r, 1994, 1994, t, case=name, **kw)
    bank = {}
    for row, role in zip(args["requests"], "ABCD", strict=True):
        i = f + role
        data = corpus()[i]
        y = pack(data["tokens"])
        row.update(
            id=i,
            source_id=i,
            input_ids=data["ids"],
            prompt_tokens=len(data["ids"]),
            prompt=PLAN["prompts"][i],
            private_target=y,
        )
        for n, x in enumerate(data["draft"]):
            bank[i, y[:n]] = [(pack([z["id"]]), z["u"] // 1000) for z in x["edges"]]
    args.update(
        source=Layers(bank, None), deadlines={f + i[-1]: v for i, v in args["deadlines"].items()}
    )
    return args


if __name__ == "__main__":
    collect(Path(sys.argv[1]))
