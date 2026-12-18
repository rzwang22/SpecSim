import json
from pathlib import Path

import pytest


@pytest.fixture
def scenario():
    data = json.loads(Path("experiments/E001/cases.json").read_text())
    cases = {c["case_id"]: c for c in data["cases"]}

    def get(name):
        case = cases[name]
        return data["workloads"][case["workload"]], case

    return get
