"""One public label. Any refusal irrevocably poisons this invocation."""

from dataclasses import dataclass
from types import MappingProxyType
from .integrity import check, digest


@dataclass(frozen=True, slots=True)
class Table:
    data: MappingProxyType
    sha: str

    def __init__(self, values):
        pairs = list(values.items() if hasattr(values, "items") else values)
        data = dict(pairs)
        check(
            data
            and len(pairs) == len(data)
            and all(type(i) is str and i and rule in ("IT", "L") for i, rule in pairs),
            "table",
        )
        object.__setattr__(self, "sha", digest(data))
        object.__setattr__(self, "data", MappingProxyType(data))


class Denied(ValueError):
    def __init__(self, record):
        self.record = record
        super().__init__("invalid lookup receipt")


def direct(tag, read):
    return read(tag)


def bind(label, table, clock, pick=direct):
    start = clock()
    opened = True
    reads = []
    attempts = []
    denied = 0

    def read(key):
        nonlocal denied
        if not opened:
            raise ValueError("closed")
        attempts.append(key if type(key) is str else None)
        if len(attempts) != 1 or type(key) is not str or key != label or key not in table.data:
            denied += 1
            raise ValueError("refused")
        value = table.data[key]
        reads.append([key, value])
        return value

    try:
        rule = pick(label, read)
    except ValueError:
        rule = None
    finally:
        opened = False
    record = dict(
        category=label,
        table=table.sha,
        chosen=rule,
        reads=reads,
        attempts=len(attempts),
        tried=attempts,
        denied=denied,
        lookups=len(reads),
    )
    end = clock()
    check(type(start) is type(end) is int and 0 <= start <= end, "clock")
    record["entry"] = [start, end]
    if denied or type(rule) is not str or reads != [[label, rule]]:
        raise Denied(record)
    return rule, record
