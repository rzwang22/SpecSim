"""Version 4 trial expansion. Caps are additional controls only for listed policies."""

import json
from .experiment_config import decode, fields, require, load_cases
from .service import validate
from .forest import RULES
from .service_plan import plans as prior


def normalize(raw):
    doc = fields(decode(raw), "$", ("version", "cases"), {})
    require(type(doc["version"]) is int and doc["version"] == 4, "version", "expected 4")
    extras = ("study", "rules", "objectives", "fixed")
    require(isinstance(doc["cases"], list), "cases", "expected list")
    control = []
    for c in doc["cases"]:
        require(isinstance(c, dict) and all(k in c for k in extras), "case", "missing controls")
        control.append({k: v for k, v in c.items() if k not in extras})
    allowed = (*RULES, "trim", "efficiency")
    cases = load_cases(json.dumps(dict(cases=control)), online=True, shaped=True, extra_policies=allowed)
    for c, s in zip(cases, doc["cases"]):
        c.update({k: s[k] for k in extras})
        require(all(k in allowed for k in c["policies"]), "selectors", "unsupported rule")
        require(isinstance(c["study"], str) and c["study"].strip(), "study", "empty")
        require(isinstance(c["rules"], list) and c["rules"], "rules", "missing")
        v = c["fixed"]
        require(
            isinstance(v, list)
            and all(x in ["ar_single", *c["policies"]] for x in v)
            and len(set(v)) == len(v),
            "fixed",
            "invalid fixed controls",
        )
        require(isinstance(c["objectives"], dict) and c["objectives"], "objectives", "missing")
        for name, terms in c["objectives"].items():
            require(name.strip(), "objectives", "empty name")
            validate([r["id"] for r in c["requests"]], terms)
    return dict(version=4, cases=cases)


def plans(doc):
    cases = []
    for c in doc["cases"]:
        caps = [dict(cap=i) for i in range(1, c["m"])] if c["fixed"] else []
        cases.append(dict(c, rules=c["rules"] + caps))
    fixed = {c["id"]: c["fixed"] for c in cases}
    for tag, plan in prior(dict(cases=cases)):
        group = fixed[tag["flow"]]
        if tag["cap"] is None or not group or tag["policy"] in group:
            yield tag, dict(plan, forest=True)
