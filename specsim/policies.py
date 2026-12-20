"""Named strategies and independent decision checks, separate from execution."""
from .prefix import efficiency, trim
from .prefix_replay import check_efficiency, check_trim
from .pricing import Priced
from .progress import check_progress, progress
from .selection import check_highest, check_rotation, highest, round_robin

POLICIES = {"round_robin": round_robin, "global": highest, "progress": progress,
            "trim": Priced(trim), "efficiency": Priced(efficiency)}
AUDITS = {"round_robin": check_rotation, "global": check_highest, "progress": check_progress}
PRICED_AUDITS = {"trim": check_trim, "efficiency": check_efficiency}
