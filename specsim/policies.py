"""Named strategies and independent decision checks, separate from execution."""
from .progress import check_progress, progress
from .selection import check_highest, check_rotation, highest, round_robin

POLICIES = {"round_robin": round_robin, "global": highest}
AUDITS = {"round_robin": check_rotation, "global": check_highest}

POLICIES["progress"] = progress
AUDITS["progress"] = check_progress
