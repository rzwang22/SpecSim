"""Strict JSON control plane shared by the batch CLIs and offline checks."""
import json


class Pairs(list):
    """Preserve duplicates until the full path is known."""


def require(condition, where, reason):
    if not condition:
        raise ValueError(f"{where}: {reason}")


def decode(raw):
    def expand(value, path):
        if isinstance(value, Pairs):
            obj = {}
            for key, child in value:
                at = f"{path}.{key}"
                require(key not in obj, at, "duplicate key")
                obj[key] = expand(child, at)
            return obj
        if isinstance(value, list):
            return [expand(v, f"{path}[{i}]") for i, v in enumerate(value)]
        return value

    return expand(json.loads(raw, object_pairs_hook=Pairs), "$")


def fields(obj, path, required, defaults):
    require(isinstance(obj, dict), path, "expected object")
    for key in obj:
        require(key in required or key in defaults, f"{path}.{key}", "unknown control")
    for key in required:
        require(key in obj, f"{path}.{key}", "missing control")
    return defaults | obj


def integer(value, at, least=0):
    require(type(value) is int and value >= least, at, f"expected integer >= {least}")


def name(value, at, seen):
    require(isinstance(value, str) and value.strip(), at, "expected nonempty name")
    if value in seen:
        raise ValueError(f"{at}: duplicate name, first at {seen[value]}")
    seen[value] = at


def request(data, path, seen, *, online=False):
    defaults = dict(method="step", depth=1, capacity=32, budget=None, prompt="", goal=0,
                    phase_cap=0, drafts={}, scores={})
    required = ("id", "limit", "private_target") + (("arrival_us",) if online else ())
    spec = fields(data, path, required, defaults)
    if online:
        integer(spec["arrival_us"], path+".arrival_us")
    name(spec["id"], path + ".id", seen)
    integer(spec["capacity"], path + ".capacity", 1)
    if "budget" not in data:
        spec["budget"] = spec["capacity"] + 1
    for key in ("limit", "goal", "phase_cap", "depth", "budget"):
        integer(spec[key], f"{path}.{key}", int(key in ("depth", "budget")))
    for key in ("prompt", "private_target"):
        require(isinstance(spec[key], str), f"{path}.{key}", "expected text")
    method = spec["method"]
    require(method in ("step", "block", "tree", "ngram", "modulo"), path + ".method",
            "unsupported draft method")
    require(method != "step" or spec["depth"] == 1, path + ".depth", "step requires depth 1")
    for key in ("drafts", "scores"):
        require(isinstance(spec[key], dict), f"{path}.{key}", "expected prefix table")
    # Prefixes are data, not control names. Do not use a target to check coverage.
    for prefix, value in spec["drafts"].items():
        if method == "tree":
            valid = isinstance(value, list) and all(isinstance(p, str) and p for p in value)
        else:
            valid = isinstance(value, str)
        require(valid, f"{path}.drafts[{prefix!r}]", "invalid draft data")
    for prefix, pairs in spec["scores"].items():
        at = f"{path}.scores[{prefix!r}]"
        require(isinstance(pairs, list), at, "expected array of path-score pairs")
        paths = set()
        for i, pair in enumerate(pairs):
            require(isinstance(pair, list) and len(pair) == 2, f"{at}[{i}]", "expected pair")
            require(isinstance(pair[0], str) and pair[0] and pair[0] not in paths,
                    f"{at}[{i}][0]", "invalid or duplicate path")
            paths.add(pair[0])
            integer(pair[1], f"{at}[{i}][1]")
            require(pair[1] <= 1000, f"{at}[{i}][1]", "score exceeds 1000")
    return spec


def models(data, path):
    from .shape import tariff

    require(isinstance(data, list) and data, path, "expected nonempty model array")
    ids, result = {}, []
    for i, value in enumerate(data):
        at = f"{path}[{i}]"
        require(isinstance(value, dict), at, "expected model object")
        name(value.get("id"), at + ".id", ids)
        rate = tariff({k: v for k, v in value.items() if k != "id"}, at)
        result.append(dict(id=value["id"], **rate.record()))
    return result


def load_cases(raw, *, shaped=False, extra_policies=(), online=False):
    cases = fields(decode(raw), "$", ("cases",), {})["cases"]
    require(isinstance(cases, list) and cases, "$.cases", "expected nonempty array")
    seen = {}
    normalized = []
    for i, data in enumerate(cases):
        path = f"$.cases[{i}]"
        controls = ("models", "budgets") if shaped else ("batch_budget",)
        defaults = dict(m=1, d=2, x=0, y=0)
        if not shaped:
            defaults["v"] = 5
        case = fields(data, path, ("id", "requests", "policies", *controls), defaults)
        name(case["id"], path + ".id", seen)
        for k in defaults:
            integer(case[k], f"{path}.{k}", int(k in ("m", "d", "v")))
        policies = case["policies"]
        require(isinstance(policies, list) and policies, path + ".policies", "expected nonempty array")
        used = {}
        for j, policy in enumerate(policies):
            at = f"{path}.policies[{j}]"
            name(policy, at, used)
            require(policy in ("round_robin", "global", "progress", *extra_policies), at, "unknown selection rule")
        members = case["requests"]
        require(isinstance(members, list), path + ".requests", "expected array")
        ids = {}
        case["requests"] = [request(r, f"{path}.requests[{j}]", ids, online=online) for j, r in enumerate(members)]
        n = min(case["m"], sum(r["limit"] > 0 for r in case["requests"]))
        if shaped:
            case["models"] = models(case["models"], path + ".models")
            budgets = case["budgets"]
            require(isinstance(budgets, list) and budgets, path + ".budgets", "expected nonempty array")
            for j, b in enumerate(budgets):
                integer(b, f"{path}.budgets[{j}]", case["m"] if online else n)
                require(b not in budgets[:j], f"{path}.budgets[{j}]", "duplicate budget")
        else:
            integer(case["batch_budget"], path + ".batch_budget", n)
        normalized.append(case)
    return normalized
