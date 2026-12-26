"""Single-filesystem, exclusive directory publication on macOS and Linux."""

import ctypes, os, sys, tempfile
from pathlib import Path
from experiments.E023.integrity import check, wire


def install(src, dst):
    # Do not fall back to replacing an existing empty directory.
    c = ctypes.CDLL(None, use_errno=True)
    args = os.fsencode(src), os.fsencode(dst)
    if sys.platform == "darwin":
        rc = c.renamex_np(*args, 4)  # RENAME_EXCL
    elif sys.platform.startswith("linux"):
        rc = c.renameat2(-100, args[0], -100, args[1], 1)
    else:
        raise OSError("exclusive directory rename unavailable")
    if rc:
        n = ctypes.get_errno()
        raise OSError(n, os.strerror(n), dst)


def transact(dst, build, verify):
    dst = Path(dst)
    if os.path.lexists(dst):
        raise FileExistsError(dst)
    stage = "staging"
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=dst.parent) as d:
            tmp = Path(d) / "stage"
            tmp.mkdir()
            stage = "build"
            r = build(tmp)
            check(r["status"] in ("complete", "incomparable"), "invalid result")
            stage = "summary.json"
            blob = wire(r) + b"\n"
            (tmp / stage).write_bytes(blob)
            stage = "audit"
            verify(tmp)
            check((tmp / "summary.json").read_bytes() == blob, "changed during audit")
            stage = "rename"
            install(tmp, dst)
            return r
    except Exception as exc:
        if isinstance(exc, FileExistsError) and stage == "rename":
            raise
        failure = dict(
            status="invalid",
            stage=stage,
            primary=None,
            error=f"{type(exc).__name__} {str(exc)[:400]}",
            retry="repair cause and use an absent target",
        )
        try:
            with tempfile.NamedTemporaryFile(
                prefix="." + dst.name + "-failure-", suffix=".json", dir=dst.parent, delete=False
            ) as log:
                log.write(wire(failure) + b"\n")
        except OSError:
            pass  # The caller still receives the structured failure.
        return failure
