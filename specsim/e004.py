"""CPU synthetic multi-request experiments."""

from .batches import simulate
from .policy import label


def trials(data):
    """Each policy starts from fresh state and sees the same public workload."""
    used = set()
    for case in data["cases"]:
        options = data["defaults"] | case
        name = label(options.pop("id"), "case")
        requests = data["workloads"][options.pop("workload")]
        both = options.pop("both_orders", False)
        for mode in options.pop("modes", ["serial", "dual", "ar"]):
            for reverse in ((False, True) if both and mode == "dual" else (False,)):
                variant = mode + ("-reverse" if reverse else "")
                case_id = f"{name}-{variant}"
                if case_id in used:
                    raise ValueError(f"duplicate trial {case_id}")
                used.add(case_id)
                registration = []
                stream = simulate(requests, mode=mode, case_id=case_id, reverse=reverse,
                                  registrations=registration, **options)
                yield name, variant, stream, registration
