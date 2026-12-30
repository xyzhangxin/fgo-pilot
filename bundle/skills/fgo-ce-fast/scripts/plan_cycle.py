#!/usr/bin/env python3
"""Dry phase planner: accumulate at the friendship pool, then process in the workshop."""
import argparse
import copy
import json
from pathlib import Path

from plan_batch import BUCKETS, hold, n, plan

def cycle(s):
    if s.get("pending") is not False:
        return hold("unreconciled_previous_operation")
    phase = s.get("phase")
    if phase not in ("draw", "feed"):
        return hold("invalid_cycle_phase")
    resumed = s.get("resume_min_slots", 100)
    if not n(resumed, 10) or resumed > 100:
        return hold("invalid_resume_threshold")
    account = s.get("account", {})
    free = account.get("free_slots", {})
    minimum = min((free[key] for key in BUCKETS), default=0) if all(n(free.get(k)) for k in BUCKETS) else None
    if s.get("full_dialog") not in (None, *BUCKETS, "gift_box"):
        return hold("unrecognized_capacity_dialog")
    if phase == "draw":
        if s.get("full_dialog") is not None and s.get("full_dialog_verified") is not True:
            return hold("capacity_dialog_not_verified")
        request = copy.deepcopy(s)
        request["candidates"] = []
        result = plan(request)
        if result["action"] == "already_at_goal" or result.get("reason") in {"target_not_verified",
            "locked_cap_or_xp_disagrees","no_fresh_page_fingerprint","no_safe_materials_or_unverified_pool"}:
            return result
        if s.get("full_dialog") or (minimum is not None and minimum < 10):
            kind = s.get("full_dialog") or min(BUCKETS, key=free.get)
            return {"mode":"dry_only", "action":"switch_to_feed" if kind == "ces" else "pause_for_separate_capacity",
                    "limiting_inventory":kind}
        if result.get("reason") in {"paid_friendship_not_authorized", "safe_capacity_or_budget_insufficient"}:
            if minimum is None:
                return hold("inventory_capacity_unverified")
            return {"mode":"dry_only","action":"switch_to_feed","reason":result["reason"]}
        return result
    if s.get("full_dialog") is not None:
        return hold("feed_page_not_verified_after_dialog")
    request = copy.deepcopy(s)
    request["allow_free_ten"] = False
    request["paid"] = {}
    result = plan(request)
    if result.get("reason") == "paid_friendship_not_authorized":
        if minimum is not None and minimum >= resumed and s.get("recheck_pool_budget") is True:
            return {"mode":"dry_only","action":"can_return_to_verified_pool","min_free_slots":minimum}
        return hold("no_verified_material_left_or_draw_threshold_unmet")
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("state",type=Path)
    a=p.parse_args()
    try:
        print(json.dumps(cycle(json.loads(a.state.read_text())),ensure_ascii=False,indent=2))
    except (ValueError, OSError, AttributeError, TypeError) as ex:
        p.exit(2,f"Invalid input: {ex}\n")
if __name__ == "__main__":
    main()

