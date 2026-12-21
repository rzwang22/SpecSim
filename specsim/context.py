"""Immutable quotes for full-context batches. No trace or engine dependencies."""

from dataclasses import dataclass, asdict
import hashlib, json


@dataclass(frozen=True, slots=True)
class Bill:
    H: tuple
    r: tuple
    L: int
    P: int
    S: int
    mS: int
    head: int
    pad: int
    band: int
    ticks: int
    source: str
    fallback: bool

    @property
    def duration_us(self):
        # Legacy engine interface. The protocol header declares the clock unit.
        return self.ticks

    def record(self):
        return dict(asdict(self), H=list(self.H), r=list(self.r))


@dataclass(frozen=True, slots=True)
class Curve:
    cells: tuple

    def __post_init__(self):
        if type(self.cells) is not tuple or len(self.cells) != 8:
            raise ValueError("expected two by four cells")
        for row in self.cells:
            if (
                type(row) is not tuple
                or len(row) != 2
                or type(row[0]) is not int
                or row[0] < 1
                or row[1] not in ("fixed", "bin", "member", "global")
            ):
                raise ValueError("invalid price cell")

    @property
    def minimum(self):
        return min(t for t, s in self.cells)

    def bill(self, h, r):
        if (
            type(h) is not tuple
            or type(r) is not tuple
            or len(h) != len(r)
            or not 1 <= len(h) <= 2
            or any(type(z) is not int or z < 1 for z in h + r)
        ):
            raise ValueError("invalid context or row vector")
        lengths = [a + b - 1 for a, b in zip(h, r)]
        s = max(lengths)
        positions = len(h) * s
        b = sum(s > x for x in (8, 16, 24))
        ticks, src = self.cells[4 * (len(h) - 1) + b]
        return Bill(
            h,
            r,
            sum(r),
            sum(r),
            s,
            positions,
            positions,
            positions - sum(lengths),
            b,
            ticks,
            src,
            src in ("member", "global"),
        )


def fixed(ticks=5000):
    return Curve(((ticks, "fixed"),) * 8)


@dataclass(frozen=True, slots=True)
class Contract:
    quote: Curve
    charge: Curve

    def record(self):
        doc = dict(
            quote=list(map(list, self.quote.cells)),
            charge=list(map(list, self.charge.cells)),
            unit="ticks",
            bins=[8, 16, 24],
        )
        return dict(
            doc,
            sha256=hashlib.sha256(
                json.dumps(doc, sort_keys=True, separators=(",", ":")).encode()
            ).hexdigest(),
        )
