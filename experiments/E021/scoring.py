"""The sign of IT-L and inclusion in the minimizer set are different estimands."""

from fractions import Fraction

ORDER = ("A", "L", "IT")


def domain(pairs):
    items = list(pairs.items() if isinstance(pairs, dict) else pairs)
    d = dict(items)
    if (
        len(d) != len(items)
        or set(d) not in (set(ORDER), set(ORDER[1:]))
        or any(type(v) not in (int, Fraction) or v < 0 for v in d.values())
    ):
        raise ValueError("arms")
    return d


def compare(pred, real):
    p, r = domain(pred), domain(real)
    if set(p) != set(r):
        raise ValueError("panel")
    chosen = min((a for a in ORDER if a in p), key=p.get)
    opt = [a for a in ORDER if r.get(a) == min(r.values())]
    gap = r[chosen] - min(r.values())

    def sign(q):
        return (q["IT"] > q["L"]) - (q["IT"] < q["L"])

    return dict(
        pick=chosen,
        optimal=opt,
        loss=gap,
        relative=Fraction(gap, min(r.values())) if min(r.values()) else None,
        it_l_sign_hits=int(sign(p) == sign(r)),
        arm_hits=int(chosen in opt),
        sign_n=1,
        arm_n=1,
    )
