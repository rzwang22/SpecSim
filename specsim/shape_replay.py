"""Recompute a V charge from the public rate record and frozen request inputs."""


def validate_tariff(rate):
    """An event must contain the complete effective tariff, even for an empty run."""
    fields = {"fixed": {"us"}, "exact": {"a", "b"},
              "bucket": {"a", "b", "buckets", "fallback_us"}}
    kind = rate["kind"]
    if (kind not in fields or set(rate) != fields[kind] | {"kind", "unit", "version"}
            or rate["unit"] != "us" or type(rate["version"]) is not int or rate["version"] != 1):
        raise ValueError("invalid batch trace: verification tariff")
    for key in fields[kind] - {"buckets"}:
        if type(rate[key]) is not int or rate[key] < 0:
            raise ValueError("invalid batch trace: verification coefficient")
    if (rate["us"] if kind == "fixed" else rate["a"] + rate["b"]) == 0:
        raise ValueError("invalid batch trace: zero verification duration")
    if kind == "bucket":
        buckets = rate["buckets"]
        if (not isinstance(buckets, list) or not buckets
                or any(type(p) is not int or p <= 0 for p in buckets)
                or sorted(set(buckets)) != buckets):
            raise ValueError("invalid batch trace: bucket sequence")


def rebuild_execution(rate, inputs):
    """Audit.validate_inputs separately binds every selected ID to its producer."""
    rows = [1 + len(i["selected"]) for i in inputs]
    logical = sum(rows)
    kind = rate["kind"]
    bucket = min((p for p in rate.get("buckets", ()) if p >= logical), default=None)
    fallback = kind == "bucket" and bucket is None
    physical = logical if bucket is None else bucket
    base = rate["us"] if kind == "fixed" else rate["a"]
    variable = rate.get("b", 0) * physical
    penalty = rate["fallback_us"] if fallback else 0
    return dict(n=len(rows), member_rows=rows, L=logical, P=physical, H=physical - logical,
                method="exact" if fallback else kind, bucket=bucket, fallback=fallback,
                base_us=base, rows_us=variable, penalty_us=penalty,
                duration_us=base + variable + penalty, tariff=rate)
