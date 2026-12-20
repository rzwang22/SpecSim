"""Explicit versioned experiment plan. Validate every combination before dispatch."""
import json

from .admission import resolve
from .e006 import trials
from .experiment_config import decode, fields, load_cases, require


def parse_plan(raw):
    doc = fields(decode(raw), "$", ("version", "cases", "rules"), {})
    require(type(doc["version"]) is int and doc["version"] == 2, "version", "expected 2")
    rules = doc["rules"]
    require(isinstance(rules, list) and rules, "rules", "expected nonempty list")
    doc["cases"] = load_cases(json.dumps({"cases": doc["cases"]}), shaped=True,
                              online=True, extra_policies=("trim", "efficiency"))
    list(plans(doc))
    return doc


def plans(doc):
    seen = set()
    for case in doc["cases"]:
        for model in case["models"]:
            variants = trials([dict(case, models=[model])])
            for plan in variants:
                for item in doc["rules"]:
                    rule, cap, _ = resolve(item, case["m"])
                    suffix = rule if cap is None else f"cap{cap}"
                    key = plan["case_id"] + "@" + suffix
                    require(key not in seen, key, "duplicate or ambiguous admission trial")
                    seen.add(key)
                    tags = dict(case_id=key, flow=case["id"], model=model["id"], m=case["m"],
                                policy=plan.get("selector", "ar_single"), B=plan.get("batch_budget"),
                                rule=rule, cap=cap)
                    yield tags, dict(plan, case_id=key, admission=item)
