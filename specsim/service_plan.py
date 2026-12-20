"""An explicit set of per-flow service plans. No role inferred from a trial string."""

import json
from .experiment_config import decode, fields, load_cases, require
from .service import validate


def normalize(raw):
    doc = fields(decode(raw), "$", ("version", "cases"), {})
    require(type(doc["version"]) is int and doc["version"] == 3, "$", "expected version 3")
    extras = ("study", "objectives", "rules")
    require(isinstance(doc["cases"], list), "cases", "expected array")
    pure = []
    for flow in doc["cases"]:
        require(isinstance(flow, dict) and all(k in flow for k in extras), "case", "missing service plan")
        pure.append({k: v for k, v in flow.items() if k not in extras})
    cases = load_cases(
        json.dumps(dict(cases=pure)), shaped=True, online=True, extra_policies=("trim", "efficiency")
    )
    for c, source in zip(cases, doc["cases"], strict=True):
        c.update({k: source[k] for k in extras})
        require(isinstance(c["study"], str) and c["study"].strip(), c["id"], "expected study")
        require(isinstance(c["rules"], list) and c["rules"], c["id"], "expected rules")
        profiles = c["objectives"]
        require(isinstance(profiles, dict) and profiles, c["id"], "expected objectives")
        for name, targets in profiles.items():
            require(name.strip(), c["id"], "empty objective name")
            validate([s["id"] for s in c["requests"]], targets)
    return dict(version=3, cases=cases)


def plans(doc):
    from .admission import resolve
    from .e006 import trials

    seen = set()
    for case in doc["cases"]:
        for model in case["models"]:
            for objective, terms in case["objectives"].items():
                for plan in trials([dict(case, models=[model])]):
                    for spec in case["rules"]:
                        rule, cap, _ = resolve(spec, case["m"], timed=True)
                        suffix = rule if cap is None else f"cap{cap}"
                        key = f"{plan['case_id']}#{objective}@{suffix}"
                        require(key not in seen, key, "ambiguous experiment or duplicate rule")
                        seen.add(key)
                        tag = dict(
                            study=case["study"],
                            flow=case["id"],
                            objective=objective,
                            model=model["id"],
                            m=case["m"],
                            policy=plan.get("selector", "ar_single"),
                            B=plan.get("batch_budget"),
                            rule=rule,
                            cap=cap,
                            case_id=key,
                        )
                        yield tag, dict(plan, admission=spec, deadlines=terms, case_id=key)
