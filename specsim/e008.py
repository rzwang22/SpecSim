"""Finite online decode workloads."""
from .e006 import trials
from .experiment_config import load_cases


def parse(raw):
    cases = load_cases(raw, shaped=True, extra_policies=("trim", "efficiency"), online=True)
    list(trials(cases))  # reject even a late collision before the first physical call
    return cases
