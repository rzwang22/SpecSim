"""Batch mode policy. No identities, clocks, prices, tokens or trace access."""

from dataclasses import dataclass

RULES = ("A", "L", "I", "T", "IT", "C", "CT")


@dataclass(frozen=True, slots=True)
class View:
    first: bool
    delivered: tuple[int, ...]
    remaining: tuple[int, ...]

    def __post_init__(self):
        if (
            type(self.first) is not bool
            or type(self.delivered) is not tuple
            or type(self.remaining) is not tuple
            or not (1 <= len(self.delivered) == len(self.remaining) <= 2)
            or any(type(x) is not int or x < 0 for x in self.delivered)
            or any(type(x) is not int or x < 1 for x in self.remaining)
        ):
            raise ValueError("public batch")

    def triggers(self):
        return dict(I=self.first, T=all(n == 1 for n in self.remaining), C=0 in self.delivered)


def decide(rule, view):
    if rule not in RULES or type(view) is not View:
        raise ValueError("rule")
    bits = view.triggers()
    return "A" if rule == "A" or any(bits.get(x, False) for x in rule) else "L"
