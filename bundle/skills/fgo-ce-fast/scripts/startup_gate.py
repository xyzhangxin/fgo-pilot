"""Version-startup fence for host-facing CE routines (no inputs)."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/"fgo-agent-kit/scripts"
sys.path.insert(0,str(SOURCE))
import version_check as release
if Path(release.__file__).resolve()!=SOURCE/"version_check.py":
    raise RuntimeError("wrong FGP version helper loaded")
def prepare(*,offline=False,approved_unverified_single=False):
    """Host calls once before new CE task; explicitly convey full result to user."""
    return release.prepare_task(ROOT,"ce",offline=offline,approved_unverified_single=approved_unverified_single)
def consume(permit):
    if not isinstance(permit,release.TaskPermit):return False
    try:permit.consume(ROOT,"ce");return True
    except ValueError:return False
