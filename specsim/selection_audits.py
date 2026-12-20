"""Replay dispatch is independent of the executable policy registry."""

from .order_replay import check_highest, check_rotation, check_progress
from .prefix_replay import check_efficiency, check_trim

AUDITS = {"round_robin": check_rotation, "global": check_highest, "progress": check_progress}
PRICED_AUDITS = {"trim": check_trim, "efficiency": check_efficiency}
