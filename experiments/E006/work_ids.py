"""Independent physical identity checks for serial E005/E006 evidence, including AR."""

PHASES = ("create", "ready", "start", "complete", "release")


def owner(event):
    kind = event["event"]
    if kind in ("draft_read", "pending", "prepared"):
        return "D"
    if kind == "gap":
        return "D" if event["reason"] == "draft_uncovered" else "V"
    if kind == "retire" and event["reason"] == "request_stopped":
        return None  # Unverified pool discarded after a missing draft.
    if kind in ("target_read", "verdict", "commit", "accept", "retire"):
        return "V"


def dependencies(stage, previous, jobs, ar):
    # D depends on the previous return. X also waits for the new D.
    # With X, V depends directly on both X and the original D.
    if stage == "D" or ar:
        return previous
    if stage == "Y":
        return [jobs["V"]]
    return ([jobs["X"]] if stage == "V" and "X" in jobs else previous) + [jobs["D"]]


def references(event, jobs, ar):
    """Compare references to the already validated names, with no type coercion."""
    kind, stage = event["event"], event["stage"]

    def bind(row, field, expected):
        if row[field] != expected:
            raise ValueError(f"seq {event['seq']} invalid {field} reference")

    if kind == "start":
        if stage == "D":
            for item in event["inputs"]:
                bind(item, "work_id", jobs["D"])
        elif stage == "V":
            for item in event["inputs"]:
                bind(item, "producer", None if ar else jobs["D"])
        else:
            bind(event, "source", jobs["D" if stage == "X" else "V"])
    if kind == "draft_read":
        bind(event["snapshot"], "work_id", jobs["D"])
        for node in event["nodes"]:
            bind(node, "producer", jobs["D"])
    if kind == "select":
        for row in event["picks"] + event["allocations"]:
            bind(row, "producer", jobs["D"])
    if kind in ("pending", "select", "sent", "accept", "retire", "discard"):
        bind(event, "producer", jobs["D"])
    if kind == "step":
        bind(event, "producer", None)
    if kind == "returned":
        bind(event, "source", jobs["V"])
    if kind == "sync":
        bind(event, "verification", jobs["V"])


def check_work_ids(stream):
    """Return opaque names in launch order. No work is concurrent in these protocols."""
    seen, names, jobs, previous = set(), [], {}, []
    step = phase = 0
    try:
        ar = stream[0]["mode"] in ("ar", "ar_single")
        for seq, e in enumerate(stream, 1):
            kind, stage, key = e["event"], e["stage"], e["work_id"]
            if kind == "step":
                step += 1
                previous, jobs = names[-1:], {}
            if type(e["step"]) is not int or e["step"] != step:
                raise ValueError(f"seq {seq} invalid work step")
            if kind in PHASES:
                if kind != PHASES[phase] or stage not in ("D", "X", "V", "Y"):
                    raise ValueError(f"seq {seq} invalid lifecycle")
                if phase == 0:
                    if type(key) is not str or not key.strip() or key in seen or stage in jobs:
                        raise ValueError(f"seq {seq} invalid or duplicate work_id")
                    seen.add(key)
                    names.append(key)
                    jobs[stage] = key
                if key != names[-1]:
                    raise ValueError(f"seq {seq} inconsistent work_id")
                phase = (phase + 1) % len(PHASES)
            elif phase or stage != owner(e):
                raise ValueError(f"seq {seq} invalid work callback")
            expected = None if stage is None else jobs[stage]
            deps = [] if stage is None else dependencies(stage, previous, jobs, ar)
            if key != expected or e["deps"] != deps:
                raise ValueError(f"seq {seq} invalid work_id or dependencies")
            references(e, jobs, ar)
    except (KeyError, TypeError, IndexError) as exc:
        raise ValueError(f"malformed work reference: {exc}") from exc
    if phase:
        raise ValueError("incomplete physical lifecycle")
    return names
