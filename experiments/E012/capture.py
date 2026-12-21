"""Explicit opt-in CPU model access. No ML imports at module import time."""

from hashlib import sha256
import json
import math
import os
from pathlib import Path
import subprocess
import tempfile

from .codec import PLAN, bind, pack, unpack, canonical


def files(cache, download=False):
    dirs = {}
    for role, spec in PLAN["models"].items():
        folder = cache / spec["revision"]
        folder.mkdir(parents=True, exist_ok=True)
        for key, expected in spec["sha256"].items():
            p = folder / key
            if not p.exists() and download:
                url = f"https://huggingface.co/{spec['repo']}/resolve/{spec['revision']}/{key}"
                with tempfile.NamedTemporaryFile(dir=folder) as temp:
                    subprocess.run(["curl", "--retry", "3", "-fsSL", "--proto", "=https",
                                    "--proto-redir", "=https", url, "-o", temp.name], check=True)
                    if sha256(Path(temp.name).read_bytes()).hexdigest() != expected:
                        raise ValueError(f"{role} {key} download hash")
                    os.link(temp.name, p)
            if sha256(p.read_bytes()).hexdigest() != expected:
                raise ValueError(f"{role} {key} hash")
        dirs[role] = folder
    return dirs


def vocab(dirs):
    from tokenizers import Tokenizer
    import unicodedata

    probes = ["\x00\xff", "  \t", "a\r\nb", "é", "e\u0301", "汉🙂", "<|endoftext|>", ""]
    names = list(PLAN["prompts"])
    texts = list(PLAN["prompts"].values()) + probes
    data = []
    post = {}
    for role, folder in dirs.items():
        conf = json.loads((folder / "config.json").read_bytes())
        if (conf["vocab_size"], conf["eos_token_id"]) != (50304, 0):
            raise ValueError("unexpected output space")
        tok = Tokenizer.from_file(str(folder / "tokenizer.json"))
        parsed = json.loads((folder / "tokenizer.json").read_bytes())
        post[role] = parsed["post_processor"]["type"]
        mapping = tok.get_vocab(with_added_tokens=True)
        inverse = [tok.id_to_token(i) for i in range(50277)]
        if parsed["normalizer"] != {"type": "NFC"}:
            raise ValueError("unexpected tokenizer normalizer")
        if (len(mapping) != 50277 or mapping.get("<|endoftext|>") != 0
                or any(mapping.get(t) != i for i, t in enumerate(inverse))):
            raise ValueError("vocabulary alignment")
        ids = [tok.encode(x, add_special_tokens=False).ids for x in texts]
        for i, (seq, txt) in enumerate(zip(ids, texts)):
            # Both frozen BPE normalizers compose the extra decomposed probe.
            # Never normalize model IDs or the 32 formal prompts.
            rendered = txt if i < len(names) else unicodedata.normalize("NFC", txt)
            if unpack(pack(seq)) != seq or tok.decode(seq, skip_special_tokens=False) != rendered:
                raise ValueError("prompt bytes changed")
        # A lossy text rendering must never identify a logical edge.
        collision = [i for i in range(50277) if tok.decode([i], skip_special_tokens=False) == "�"]
        if len(collision) < 2 or pack(collision[:1]) == pack(collision[1:2]):
            raise ValueError("byte-level collision not checked")
        data.append((mapping, inverse, parsed["model"]["merges"], parsed["added_tokens"],
                     parsed["model"]["vocab"], ids, collision[:2]))
    if data[0] != data[1]:
        raise ValueError("tokenizer mismatch")
    rows = {}
    for name, encoding in zip(names, ids):
        tag = bind(name, PLAN["prompts"][name], encoding, PLAN["models"])
        rows[name] = dict(ids=encoding, binding=tag)
    return dict(prompts=rows, boundary_ids=ids[len(names):], same_text_ids=collision[:2],
                valid=len(mapping), post_processor=post, mismatches=0,
                mapping_sha256=sha256(canonical(mapping).encode()).hexdigest())


def top(logits, count):
    """Logits are exact FP32 values promoted to binary64. Never renormalize top-k."""
    if len(logits) != 50304 or count not in (1, 2) or not all(map(math.isfinite, logits)):
        raise ValueError("invalid logits")

    def order(row, n):
        best = []
        for _ in range(n):
            value = max(row)
            i = row.index(value)
            best.append(i)
            row[i] = -math.inf
        return best

    raw = order(list(logits), count)
    valid = logits[:50277]
    first, second, third = order(list(valid), 3)
    peak = valid[first]
    total = math.fsum(math.exp(v - peak) for v in valid)
    edges = []
    for rank, i in enumerate((first, second)[:count], 1):
        p = math.exp(valid[i] - peak) / total
        edges.append(dict(id=i, rank=rank, logit=valid[i], p=p, u=math.floor(p * 1_000_000)))
    return dict(raw=raw, edges=edges, margin=peak-valid[second],
                boundary=valid[second]-valid[third] if count == 2 else peak-valid[second])


def setup():
    import torch
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    torch.use_deterministic_algorithms(True)
    torch.manual_seed(0)


def load(folder):
    import torch
    from transformers import GPTNeoXForCausalLM
    model, info = GPTNeoXForCausalLM.from_pretrained(
        str(folder), local_files_only=True, trust_remote_code=False, use_safetensors=True,
        torch_dtype=torch.float32, attn_implementation="eager", output_loading_info=True)
    if any(info[k] for k in ("missing_keys", "unexpected_keys", "mismatched_keys", "error_msgs")):
        raise ValueError(str(info))
    model = model.cpu().eval()
    if model.get_output_embeddings().weight.shape[0] != 50304:
        raise ValueError("wrong logit dimension")
    return model


def forward(model, ids, k):
    import torch
    with torch.inference_mode():
        y = model(input_ids=torch.tensor([ids], dtype=torch.long), use_cache=False)
        return top(y.logits[0, -1].tolist(), k)
