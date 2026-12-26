"""Explicit, preregistered target-only collection. No hardware access on import."""

import os
import platform
import subprocess
import sys
import time
import traceback
import uuid
from importlib.metadata import version
from pathlib import Path

from experiments.E013.work import save
from experiments.E021.live import Timers
from experiments.E023.integrity import check, exact, one, same, sha
from .diagnose import diagnostics
from .model import execute
from .origin import PLAN, ROOT, git, preflight


def inputs():
    """Check frozen revisions and recover prompts independently of generated tokens."""
    from experiments.E012 import capture
    from experiments.E019.collect import PLAN as corpus
    from tokenizers import Tokenizer

    cache = Path(os.getenv("SPECSIM_MODEL_CACHE", Path.home() / ".cache/specsim-e012"))
    dirs = capture.files(cache)
    same(capture.PLAN["models"], corpus["models"], "checkpoints")
    same(capture.vocab(dirs)["valid"], 50277, "tokenizer")
    expected = {x["id"]: x["ids"] for x in exact(Path("results/E019/trace.gz"), 32)}
    tokenizer = Tokenizer.from_file(str(dirs["target"] / "tokenizer.json"))
    ids = {}
    for k, prompt in corpus["prompts"].items():
        ids[k] = tokenizer.encode(prompt, add_special_tokens=False).ids
        same(tokenizer.decode(ids[k], skip_special_tokens=False), prompt, k)
    same(ids, expected, "prompt ids")
    prompts = {
        str(j) * 4: {str(j) * 4 + role: ids[f"N0{j}{role}"] for role in "ABCD"} for j in range(1, 9)
    }
    return dirs["target"], prompts


def environment(torch):
    versions = {}
    for line in Path("experiments/E012/collect.lock").read_text().splitlines():
        if "==" in line:
            name, value = line.split()[0].split("==")
            versions[name] = version(name)
            same(versions[name], value, name)
    return dict(
        machine=platform.machine(),
        system=platform.system(),
        release=platform.release(),
        python=platform.python_version(),
        versions=versions,
        threads=torch.get_num_threads(),
        interop=torch.get_num_interop_threads(),
        deterministic=torch.are_deterministic_algorithms_enabled(),
        clock="perf_counter_ns",
        dtype="float32",
        device="cpu",
        attn="eager",
        kv=False,
    )


def setup(folder):
    import torch
    from experiments.E012 import capture

    capture.setup()
    env = environment(torch)
    save(folder / "env.gz", [env])
    same(env, one(Path("results/E024/cpu/s1/env.gz")), "locked CPU")
    target, prompts = inputs()
    net = capture.load(target)
    check(not net.training and net.dtype == torch.float32 and net.device.type == "cpu", "mode")
    cfg = net.config
    same(
        [
            cfg.num_hidden_layers,
            cfg.num_attention_heads,
            cfg.hidden_size,
            cfg.rope_theta,
            cfg.vocab_size,
            cfg.eos_token_id,
            cfg._attn_implementation,
        ],
        [6, 8, 512, 10000, 50304, 0, "eager"],
        "target configuration",
    )
    check(
        len(net.gpt_neox.layers) == 6
        and all(
            layer.attention.head_size == 64 and layer.attention.rotary_ndims == 16
            for layer in net.gpt_neox.layers
        ),
        "attention geometry",
    )
    return torch, net, prompts


def launch(root, s):
    revision, tree = (git("rev-parse", k).decode().strip() for k in ("HEAD", "HEAD^{tree}"))
    preflight(revision, tree)
    machine = subprocess.check_output(["sysctl", "-n", "machdep.cpu.brand_string"], text=True).strip()
    batch = root / "batch.gz"
    if not s:
        stamp = time.perf_counter_ns()
        name = uuid.uuid4().hex
    else:
        last = one(root / f"s{s - 1}/end.gz")
        check(last["session"] == s - 1 and last["error"] is None, "failed previous process")
        stamp = one(batch)["start"]
        name = last["batch"]
    common = dict(
        revision=revision,
        tree=tree,
        batch=name,
        plan=sha(PLAN),
        clock=time.get_clock_info("perf_counter").implementation,
    )
    envelope = dict(common, machine=machine, start=stamp, order=list(range(7)))
    if not s:
        save(batch, [envelope])
    same(one(batch), envelope, "batch and clock domain")
    folder = root / f"s{s}"
    folder.mkdir()
    start = time.perf_counter_ns()
    check(stamp <= start and (not s or last["end"] <= start), "cross-process overlap")
    save(
        folder / "launch.gz",
        [dict(common, session=s, start=start, pid=os.getpid(), profile=Timers().profile())],
    )
    return folder, name


def collect(root, s):
    check(0 <= s <= 6, "session")
    folder, batch = launch(root, s)
    records = {k: [] for k in (("warm", "runs") if s else ("runs", "details", "precision"))}
    progress = {}
    error = None
    try:
        schedule = [r for r in exact(ROOT / "schedule.gz", 660) if r["uid"][0] == s]
        paths = {(r["rule"], r["flow"]): r["rounds"] for r in exact(ROOT / "paths.gz", 24)}
        torch, net, prompts = setup(folder)
        with torch.inference_mode():
            if s == 0:
                diagnostics(net, schedule, paths, prompts, records, progress)
            else:
                for spec in schedule:
                    flow, rule = spec["flow"], spec["rule"]
                    bucket = "warm" if spec["uid"][1] == "warm" else "runs"
                    row = execute(net, prompts[flow], spec, paths[rule, flow], progress)
                    records[bucket].append(row)
    except BaseException as exc:
        last = traceback.extract_tb(exc.__traceback__)[-1]
        error = dict(
            kind=type(exc).__name__,
            module=Path(last.filename).name,
            function=last.name,
            line=last.lineno,
        )
        if isinstance(exc, ValueError) and "/" not in str(exc):
            error["reason"] = str(exc)[:240]
        save(folder / "failure.gz", [dict(error=error, progress=progress)])
        raise
    finally:
        # No retries. Commit even a partial observation on a controlled failure.
        for name, rows in records.items():
            save(folder / (name + ".gz"), rows)
        save(folder / "end.gz", [dict(session=s, batch=batch, end=time.perf_counter_ns(), error=error)])
    print("s", s, {k: len(v) for k, v in records.items()}, flush=True)


if __name__ == "__main__":
    dest, session = sys.argv[1:]
    check(session in ("diagnose", "1", "2", "3", "4", "5", "6"), "session argument")
    collect(Path(dest), 0 if session == "diagnose" else int(session))
