"""Opt-in public prices. A quote only computes an immutable shape."""
from collections.abc import Callable
from dataclasses import dataclass

from .shape import Tariff, describe, tariff


@dataclass(frozen=True, slots=True)
class Prices:
    d: int
    x: int
    y: int
    rate: Tariff

    @classmethod
    def from_costs(cls, costs):
        value = costs["V"]
        rate = tariff(value) if isinstance(value, dict) else Tariff("fixed", value)
        return cls(costs["D"], costs["X"], costs["Y"], rate)

    def quote(self, member_rows):
        return describe(self.rate, member_rows)


@dataclass(frozen=True, slots=True)
class Priced:
    """A rule receiving (View, Prices) and returning (picks, decision evidence)."""
    plan: Callable
