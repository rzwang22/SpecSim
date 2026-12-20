"""Serialize audit tables and atomically reserve their destination, without the engine."""

import csv
from hashlib import sha256
import os
from pathlib import Path
from tempfile import TemporaryDirectory

from .batch_stats import encode


def write_csv(path, rows, fields):
    # Teach the CSV encoder to quote both CR and LF. Keep the historical LF
    # record terminator without normalizing any characters inside a field.
    class Records:
        def write(self, record):
            return output.write(record.removesuffix("\r\n") + "\n")

    with path.open("w", newline="", encoding="utf-8") as output:
        writer = csv.DictWriter(Records(), fieldnames=fields, lineterminator="\r\n")
        writer.writeheader()
        writer.writerows(rows)


def publish(directory, data, columns, logs=None, effective=None, meta=None, writer=write_csv):
    if os.path.lexists(directory):
        raise FileExistsError(directory)
    directory.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=directory.parent) as tmp:
        staged = Path(tmp)
        for name, rows in data.items():
            fields = columns[name]
            writer(staged / (name + ".csv"), rows, fields)
        if meta is not None:
            (staged / "effective.json").write_text(encode(effective) + "\n", encoding="utf-8")
            for name, records in logs.items():
                with (staged / (name + ".jsonl")).open("x", encoding="utf-8", newline="") as f:
                    for row in records:
                        f.write(encode(row) + "\n")
            digest = {p.name: sha256(p.read_bytes()).hexdigest() for p in staged.iterdir()}
            (staged / "manifest.json").write_text(
                encode(dict(meta, sha256=digest)) + "\n", encoding="utf-8"
            )
        directory.mkdir()  # exclusive reservation after successful encoding
        done = []
        try:
            for p in sorted(staged.iterdir(), key=lambda p: p.name == "manifest.json"):
                os.link(p, directory / p.name)
                done.append(p)
        except BaseException:
            for p in done:
                dest = directory / p.name
                if dest.exists() and os.path.samestat(dest.lstat(), p.stat()):
                    dest.unlink()
            if not any(directory.iterdir()):
                directory.rmdir()
            raise
