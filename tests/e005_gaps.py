"""Offline source check for E005. Never used by execution or policy code."""


def missing(spec, root, depth):
    """Return the number of available but unpublished tokens, or None for no gap."""
    table = spec.get("drafts", {})
    method = spec.get("method", "step")
    if method == "tree":
        return None if root in table else 0  # Explicit [] is a legal miss.
    if method in ("step", "block"):
        text = table.get(root, "")
        if len(text) < depth and "␃" not in text:
            return len(text)
    return None


def check_gaps(specs, events, requests):
    """Compare one completed run with independent synthetic input and request rows."""
    for spec, row in zip(specs, requests, strict=True):
        rid = spec["id"]

        def require(ok):
            if not ok:
                raise ValueError(f"inconsistent tape or gap evidence for {rid}")

        target = spec["private_target"][:spec["limit"]]
        if "␃" in target:
            target = target[:target.index("␃") + 1]
        output = ""
        expected, recorded = [], []
        for e in events:
            if e["request_id"] != rid:
                continue
            if e["event"] == "commit":
                output += "".join(e["tokens"])
                require(e["prefix"] == output and target.startswith(output))
            elif e["event"] == "draft_read":
                depth = min(spec.get("depth", 1), spec["limit"] - len(output))
                snap = e["snapshot"]
                require(snap["prefix"] == output and type(snap["depth"]) is int and snap["depth"] == depth > 0)
                j = missing(spec, output, depth)
                require((e["status"] == "draft_uncovered") == (j is not None))
                require(type(e.get("provided", 0)) is int and e.get("provided", 0) == (j or 0))
                if j is not None:
                    require(e["nodes"] == [])
                    expected.append((e["work_id"], "draft_uncovered", output, len(output) + j))
            elif e["event"] == "target_read":
                i = e["offset"]
                require(type(i) is int and len(output) <= i <= len(target) and e["token"] == target[i:i+1])
                if i == len(target):
                    require(i < spec["limit"] and not target.endswith("␃"))
                    expected.append((e["work_id"], "target_uncovered", target, i))
            elif e["event"] == "gap":
                require(type(e["offset"]) is int)
                recorded.append((e["work_id"], e["reason"], e["confirmed"], e["offset"]))
        require(row["request_id"] == rid and row["output"] == output)
        require(len(expected) <= 1 and expected == recorded)
        if expected:
            _, reason, confirmed, offset = expected[0]
            require(row["stop_reason"] == reason and confirmed == output)
            require(str(row["gap_offset"]) == str(offset))
        else:
            require(row["gap_offset"] in (None, "") and
                    row["stop_reason"] not in ("target_uncovered", "draft_uncovered"))
