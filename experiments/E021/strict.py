"""Quantization uses open upper endpoints. Rank is not inferred from ties."""


def feasible(u, v):
    return (
        type(u) is type(v) is int
        and 0 <= v <= u
        and u + v <= 1_000_000
        and (u + 1) + 50276 * (v + 1) > 1_000_000
    )
