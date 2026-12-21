"""Collect only in the separate locked model environment, writing a new directory."""

from functools import partial
from hashlib import sha256
from pathlib import Path
import argparse
import gzip
import json
import platform
import subprocess
import time

from .codec import PLAN, ROOT, canonical
from .capture import setup, files, vocab, load, forward


def tree(name, binding, prompt, prefix, limit, ask):
    queries = []

    def inspect(branch, prior):
        evidence = ask(prompt + prefix + branch, 1 if branch else 2)
        for edge in evidence["edges"]:
            edge["q"] = 1000 * prior * edge["u"] // (1000000 ** (1+len(branch)))
        queries.append(dict(branch=branch, **evidence))
        return evidence["edges"]

    for e in inspect([], 1):
        if e["id"] and len(prefix)+1 < limit:
            inspect([e["id"]], e["u"])
    return dict(id=name, binding=binding, prefix=prefix, queries=queries)


def save(folder, stem, rows):
    with (folder / (stem + ".jsonl.gz")).open("xb") as f:
        with gzip.GzipFile(filename="", mode="wb", fileobj=f, mtime=0) as z:
            for item in rows:
                z.write((canonical(item)+"\n").encode())


def generate(folder, cache, download=False):
    import torch, tokenizers, transformers, safetensors
    folder.mkdir()
    setup()
    for file in ("plan","codes"):
        for line in (ROOT.parents[1] / f"results/E012/{file}.sha256").read_text().splitlines():
            h, path = line.split()
            if sha256(Path(path).read_bytes()).hexdigest() != h:
                raise ValueError(path)
    dirs = files(cache, download)
    source = vocab(dirs)
    if source != json.loads((ROOT / "codes.json").read_bytes()):
        raise ValueError("tokenizer preflight")
    before = time.perf_counter_ns()
    target, draft = load(dirs["target"]), load(dirs["draft"])
    records, trees = [], []
    for name, code in source["prompts"].items():
        prompt, binding = code["ids"], code["binding"]
        tokens, evidence = [], []
        for _ in range(PLAN["limit"]):
            result = forward(target, prompt + tokens, 1)
            tokens.append(result["edges"][0]["id"])
            evidence.append(dict(raw=result["raw"][0], margin=result["margin"]))
            if tokens[-1] == 0:
                break
        # A separate full causal call predicts y[j] at prompt_len-1+j.
        with torch.inference_mode():
            entire = target(torch.tensor([prompt + tokens]), use_cache=False).logits
            relevant = entire[0,len(prompt)-1:-1,:50277]
            check = relevant.argmax(dim=-1).tolist()
            high = relevant.topk(2, dim=-1).values.double()
            margins = (high[:,0] - high[:,1]).tolist()
        record = dict(id=name, binding=binding, tokens=tokens, steps=evidence,
                      causal=check, margins=margins, stop="eos" if tokens[-1]==0 else "limit")
        if check != tokens:
            (folder / "first-disagreement.json").write_text(canonical(record))
            raise ValueError(f"{name} causal target disagreement")
        records.append(record)
        for c in range(len(tokens)):
            trees.append(tree(name, binding, prompt, tokens[:c], PLAN["limit"], partial(forward,draft)))
    save(folder, "targets", records)
    save(folder, "trees", trees)
    meta = dict(python=platform.python_version(), os=platform.platform(), machine=platform.machine(),
                cpu=subprocess.check_output(["sysctl","-n","machdep.cpu.brand_string"], text=True).strip()
                if platform.system()=="Darwin" else platform.processor(),
                torch=torch.__version__, tokenizers=tokenizers.__version__,
                transformers=transformers.__version__, safetensors=safetensors.__version__,
                target_calls=len(trees), causal_calls=len(records),
                draft_calls=sum(len(t["queries"]) for t in trees),
                wall_ns=time.perf_counter_ns()-before,
                digests={p.name:sha256(p.read_bytes()).hexdigest() for p in folder.glob("*.gz")})
    (folder/"environment.json").write_text(json.dumps(meta,indent=2,sort_keys=True)+"\n")
    print(meta)


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("folder", type=Path)
    cli.add_argument("--cache", type=Path, default=Path.home()/".cache/specsim-e012")
    cli.add_argument("--download", action="store_true")
    args = cli.parse_args()
    generate(args.folder, args.cache, args.download)
