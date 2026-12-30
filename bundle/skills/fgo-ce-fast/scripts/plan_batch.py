#!/usr/bin/env python3
"""Offline CE enhancement batch planner. No network, no clicks, no changes."""
import argparse
import json
from pathlib import Path

BUCKETS = ("servants", "ces", "embeds")
SOURCES = {"dedicated_exp", "verified_low_star_duplicate"}

def n(x, lo=0):
    return type(x) is int and x >= lo

def name(x):
    return isinstance(x, str) and bool(x.strip())

def hold(reason):
    return {"mode": "dry_only", "action": "stop", "reason": reason}

def choose_tail(safe, budget, cap):
    # Keep the shortest path for each XP sum; mutable state never crosses a page.
    paths = {0: ()}
    for idx, c in enumerate(safe):
        xp = c["xp"]
        for total, path in tuple(paths.items()):
            new = total + xp
            if new > budget or len(path) >= cap:
                continue
            current = paths.get(new)
            if current is None or len(path) + 1 < len(current):
                paths[new] = (*path, idx)
        if len(paths) > 6000:
            break
    return [safe[i] for i in paths[max(paths)]]


def plan(s):
    if s.get("pending") is not False:
        return hold("unreconciled_previous_operation")
    target = s.get("target", {})
    if (not name(target.get("id")) or not name(target.get("name")) or target.get("verified") is not True
        or target.get("locked") is not True or not n(target.get("level"), 1) or not n(target.get("goal"), 1)
        or not n(target.get("limit"), 1) or not n(target.get("xp_needed"))):
        return hold("target_not_verified")
    if target["level"] >= target["goal"]:
        return {"mode": "dry_only", "action": "already_at_goal", "target": target["name"]}
    if target["limit"] < target["goal"] or target["xp_needed"] == 0:
        return hold("locked_cap_or_xp_disagrees")
    if not name(s.get("screen_token")):
        return hold("no_fresh_page_fingerprint")
    rows = s.get("candidates", [])
    cap = s.get("materials_per_batch")
    if not isinstance(rows, list) or not n(cap, 1) or cap > 30:
        return hold("bad_batch_limits")
    safe, seen, skipped = [], set(), []
    for c in rows:
        ident = c.get("id")
        if not name(ident) or ident in seen:
            return hold("candidate_identity_ambiguous")
        seen.add(ident)
        source = c.get("kind")
        guard = (ident != target["id"] and source in SOURCES and c.get("source_verified") is True
                 and c.get("locked") is False and c.get("in_party") is False
                 and c.get("protected") is False and c.get("retention_verified") is True
                 and c.get("epoch") == s["screen_token"] and n(c.get("xp"), 1)
                 and n(c.get("stars"), 1) and c["stars"] <= 5
                 and (source == "dedicated_exp" or c["stars"] <= 3))
        if guard:
            safe.append(c)
        else:
            skipped.append(ident)
    # Prefer verified materials already in stock; near cap use smaller material first.
    left = target["xp_needed"]
    picks = []
    for c in sorted(safe, key=lambda c: (-c["xp"], c["id"])):
        if c["xp"] <= left and len(picks) < cap:
            picks.append(c)
            left -= c["xp"]
    if left and 0 < target["xp_needed"] <= 100000:
        tail = choose_tail(safe, target["xp_needed"], cap)
        tail_left = target["xp_needed"] - sum(c["xp"] for c in tail)
        if tail_left < left:
            picks, left = tail, tail_left
    if picks:
        return {"mode": "dry_only", "action": "preview_one_feed_batch", "picked": [c["id"] for c in picks],
                "skipped": skipped, "target": target["name"], "screen_token": s["screen_token"],
                "expected_base_xp": target["xp_needed"] - left, "remaining_base_xp": left,
                "requires_native_warning_check": any(c["stars"] >= 4 for c in picks)}
    if safe and min(c["xp"] for c in safe) > left:
        return hold("tail_only_overfill_choose_manually")
    pool, account = s.get("pool", {}), s.get("account", {})
    if (pool.get("verified") is not True or pool.get("currency") != "friendship"
        or not name(pool.get("expected_name")) or pool.get("observed_name") != pool["expected_name"]
        or account.get("auto_return_verified_safe") is not True or account.get("gift_route_safe") is not True):
        return hold("no_safe_materials_or_unverified_pool")
    free = account.get("free_slots", {})
    if not all(n(free.get(k)) for k in BUCKETS):
        return hold("inventory_capacity_unverified")
    min_free = min(free[k] for k in BUCKETS)
    if min_free >= 10 and pool.get("free_ten") is True and s.get("allow_free_ten") is True:
        return {"mode": "dry_only", "action": "preview_free_ten", "pool": pool["expected_name"], "cost_fp": 0}
    paid = s.get("paid", {})
    if paid.get("approved") is not True or not n(paid.get("remaining_fp"), 1) or not n(account.get("fp")):
        return hold("paid_friendship_not_authorized")
    prices = pool.get("observed_prices", {})
    for quantity in (100, 10):
        cost = prices.get(str(quantity))
        if (min_free >= quantity and n(cost, 1) and cost == quantity * 200
            and cost <= min(paid["remaining_fp"], account["fp"])):
            return {"mode": "dry_only", "action": "preview_friendship_batch", "pool": pool["expected_name"],
                    "quantity": quantity, "cost_fp": cost}
    return hold("safe_capacity_or_budget_insufficient")

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("batch", type=Path)
    a = p.parse_args()
    try:
        print(json.dumps(plan(json.loads(a.batch.read_text())), ensure_ascii=False, indent=2))
    except (OSError, ValueError, AttributeError, TypeError) as e:
        p.exit(2, f"Invalid input: {e}\n")

if __name__ == "__main__":
    main()

