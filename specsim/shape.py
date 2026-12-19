"""Deterministic synthetic prices. The only dynamic input is a tuple of real row counts."""
from bisect import bisect_left
from dataclasses import asdict, dataclass

from .experiment_config import fields, integer, require


@dataclass(frozen=True, slots=True)
class Tariff:
    kind: str
    base: int
    per_row: int = 0
    buckets: tuple[int, ...] = ()
    fallback_us: int = 0

    def record(self):
        row = dict(kind=self.kind, unit="us", version=1)
        if self.kind == "fixed":
            return dict(row, us=self.base)
        row.update(a=self.base, b=self.per_row)
        if self.kind == "bucket":
            row.update(buckets=list(self.buckets), fallback_us=self.fallback_us)
        return row


def tariff(value, path="v"):
    require(isinstance(value, dict), path, "expected tariff object")
    kind = value.get("kind")
    require(kind in ("fixed", "exact", "bucket"), path + ".kind", "unknown tariff")
    defaults = dict(us=5) if kind == "fixed" else dict(a=1, b=2)
    if kind == "bucket":
        defaults.update(buckets=[1, 2, 4, 8], fallback_us=3)
    data = fields(value, path, ("kind",), dict(defaults, version=1, unit="us"))
    require(type(data["version"]) is int and data["version"] == 1, path + ".version", "expected 1")
    require(data["unit"] == "us", path + ".unit", "expected us")
    if kind == "fixed":
        integer(data["us"], path + ".us", 1)
        return Tariff(kind, data["us"])
    a, b = data["a"], data["b"]
    integer(a, path + ".a")
    integer(b, path + ".b")
    require(a + b > 0, path, "execution time must be positive")
    if kind == "exact":
        return Tariff(kind, a, b)
    sizes = data["buckets"]
    require(isinstance(sizes, list) and sizes, path + ".buckets", "expected nonempty array")
    previous = 0
    for i, size in enumerate(sizes):
        integer(size, f"{path}.buckets[{i}]", previous + 1)
        previous = size
    integer(data["fallback_us"], path + ".fallback_us")
    return Tariff(kind, a, b, tuple(sizes), data["fallback_us"])


@dataclass(frozen=True, slots=True)
class Execution:
    tariff: Tariff
    member_rows: tuple[int, ...]
    L: int
    P: int
    method: str
    bucket: int | None
    fallback: bool
    base_us: int
    rows_us: int
    penalty_us: int

    @property
    def duration_us(self):
        return self.base_us + self.rows_us + self.penalty_us

    def record(self):
        return dict(asdict(self), tariff=self.tariff.record(), member_rows=list(self.member_rows),
                    n=len(self.member_rows), H=self.P-self.L, duration_us=self.duration_us)


def describe(rate, member_rows):
    if not isinstance(member_rows, tuple) or not member_rows or any(
            type(r) is not int or r <= 0 for r in member_rows):
        raise ValueError("expected immutable positive member row counts")
    logical = sum(member_rows)
    bucket, fallback = None, False
    if rate.kind == "bucket":
        pos = bisect_left(rate.buckets, logical)
        if pos == len(rate.buckets):
            fallback = True
        else:
            bucket = rate.buckets[pos]
    physical = bucket if bucket is not None else logical
    return Execution(rate, member_rows, logical, physical, "exact" if fallback else rate.kind,
                     bucket, fallback, rate.base, rate.per_row * physical,
                     rate.fallback_us if fallback else 0)
