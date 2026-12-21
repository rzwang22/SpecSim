"""Second forward pass built from integer identity and path-prefix tests, without layout helpers."""

from collections import Counter
import json, os, sys
from pathlib import Path
from .audit import dec, digest, need, lines, truth, ROOT, TRACE, DATA, rows


def check(src, dest, *, diagnostic=False):
    import torch
    from transformers import AutoModelForCausalLM

    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    snap = dec(ROOT / "experiments/E012/plan.json")["models"]["target"]
    cache = Path(os.environ.get("SPECSIM_MODEL_CACHE", str(Path.home() / ".cache/specsim-e012")))
    path = cache / snap["revision"]
    for name, expected in snap["sha256"].items():
        need(digest(path / name) == expected, "checkpoint")
    net = (
        AutoModelForCausalLM.from_pretrained(
            str(path),
            torch_dtype=torch.float32,
            attn_implementation="eager",
            use_safetensors=True,
            local_files_only=True,
            trust_remote_code=False,
        )
        .cpu()
        .eval()
    )
    code = dec(ROOT / "experiments/E012/codes.json")["prompts"]
    targets = truth()
    specs = lines(TRACE / "trees.jsonl.gz")
    jobs = []
    for j in range(12):
        selected = [r for r in specs if len(r["prefix"]) == j]
        for start in range(0, len(selected), 2):
            batch = []
            for r in selected[start : start + 2]:
                batch.append(
                    dict(
                        id=r["id"],
                        prefix=r["prefix"],
                        paths=[q["branch"] + [e["id"]] for q in r["queries"] for e in q["edges"]],
                    )
                )
            jobs.append(dict(case="full", step=len(jobs) + 1, members=batch))
    output = Counter()
    import itertools

    with torch.inference_mode():
        for label, tasks in [("full", jobs), ("work", lines(DATA / "work.jsonl.gz"))]:
            logs = lines(src / (label + ".jsonl.gz"))
            if label == "work" and not diagnostic:
                rows(logs)
            stream = iter(logs)
            for task in tasks:
                ms = task["members"]
                contexts = [code[m["id"]]["ids"] + m["prefix"] for m in ms]
                sizes = [len(x) + len(m["paths"]) for x, m in zip(contexts, ms)]
                length = max(sizes)
                ids = torch.zeros((len(ms), length), dtype=torch.long)
                pos = torch.zeros_like(ids)
                mask = torch.full((len(ms), 1, length, length), torch.finfo(torch.float32).min)
                for i, (m, x) in enumerate(zip(ms, contexts)):
                    h = len(x)
                    ids[i, : sizes[i]] = torch.tensor(x + [p[-1] for p in m["paths"]])
                    for j in range(length):
                        if j < h:
                            pos[i, j] = j
                        elif j < sizes[i]:
                            pos[i, j] = h - 1 + len(m["paths"][j - h])
                        for k in range(length):
                            seen = (k <= j and k < h) if j < sizes[i] else j == k
                            if h <= k <= j < sizes[i]:
                                a, b = m["paths"][k - h], m["paths"][j - h]
                                seen = b[: len(a)] == a
                            if seen:
                                mask[i, 0, j, k] = 0
                actual = net(input_ids=ids, position_ids=pos, attention_mask=mask, use_cache=False).logits
                output["calls"] += 1
                for i, (m, x) in enumerate(zip(ms, contexts)):
                    for j, p in enumerate([[]] + m["paths"]):
                        r = next(stream)
                        owner = m["id"]
                        row = len(x) - 1 + j
                        left = actual[i, row, :50277]
                        right = net(input_ids=torch.tensor([x + p]), use_cache=False).logits[
                            0, -1, :50277
                        ]
                        error = float((left - right).abs().amax())
                        margins = [
                            float(z.topk(2).values.double().diff().neg()[0]) for z in (left, right)
                        ]
                        prefix = m["prefix"] + p
                        a = targets[owner]
                        frozen = (
                            a[len(prefix)]
                            if len(prefix) < len(a) and a[: len(prefix)] == prefix
                            else None
                        )
                        record = [
                            label,
                            task["case"],
                            task["step"],
                            owner,
                            len(m["prefix"]),
                            p,
                            row,
                            int(left.argmax()),
                            int(right.argmax()),
                            *margins,
                            error,
                            error / max(1.0, float(right.abs().amax())),
                            frozen,
                        ]
                        if r != record:
                            if not output["differences"]:
                                dest.with_suffix(".first.json").write_text(json.dumps([r, record]))
                            if not diagnostic:
                                raise ValueError(("independent reconstruction", r[:7]))
                            output["differences"] += 1
                        output[label] += 1
                        output["flips"] += record[7] != record[8]
                        output["alerts"] += error > 0.001 or record[12] > 0.0001
            need(next(stream, None) is None, "extra row")
    dest.write_text(json.dumps(output, indent=2, sort_keys=True) + "\n")
    print(output)


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:3]), diagnostic=sys.argv[3:] == ["diagnose"])
