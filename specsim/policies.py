"""Named strategies and independent decision checks, separate from execution."""
from .prefix import efficiency, trim
from .selection_audits import AUDITS, PRICED_AUDITS
from .pricing import Priced
from .progress import progress
from .selection import highest, round_robin

POLICIES = {"round_robin": round_robin, "global": highest, "progress": progress,
            "trim": Priced(trim), "efficiency": Priced(efficiency)}
