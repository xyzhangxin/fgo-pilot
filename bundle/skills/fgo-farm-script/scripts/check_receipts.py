#!/usr/bin/env python3
"""Aggregate an ordered synthetic or live JSONL FGO receipt log; no input."""
import argparse
import json
from pathlib import Path


def check(rows, run_cap, apple_cap, apple_kind):
    active = pending = None
    runs, refills, scenes = set(), set(), {}
    used = {}
    for e in rows:
        name, ident = e.get("event"), e.get("id")
        if not isinstance(ident, str) or not ident.strip():
            raise ValueError("event id required")
        if ident in used:
            if e != used[ident]:
                raise ValueError("conflicting replay of event ID")
            continue
        used[ident] = e
        if name == "scene":
            view = e.get("scene")
            if view not in {"support","formation","skill_target","skill_animation","order_change","cards",
                            "bond","bond_level_up","xp","loot","repeat","ap_items","apple_confirm",
                            "network_error","unknown"}:
                raise ValueError("unknown scene label")
            scenes[view] = scenes.get(view, 0) + 1
        elif name == "battle_enter":
            if active or pending or not e.get("verified") or len(runs) >= run_cap:
                raise ValueError("battle entered with an unresolved or out-of-scope state")
            active = ident
        elif name == "clear_verified":
            if active is None or e.get("run_id") != active or e.get("page") != "loot" or e.get("verified") is not True:
                raise ValueError("clear needs matching battle and verified loot receipt")
            runs.add(active); active = None
        elif name == "apple_pending":
            before, after = e.get("before"), e.get("expected_after")
            if (pending or active or len(refills) >= apple_cap or e.get("kind") != apple_kind
                or e.get("verified") is not True or type(before) is not int or type(after) is not int
                or not 0 <= before < after):
                raise ValueError("unverified, repeated, or over-budget apple")
            pending = e
        elif name == "apple_receipt":
            if (not pending or e.get("pending_id") != pending["id"] or e.get("verified") is not True
                or e.get("after") != pending["expected_after"]):
                raise ValueError("apple receipt does not reconcile; do not retry")
            refills.add(pending["id"]); pending = None
        else:
            raise ValueError(f"unknown event: {name}")
    return {"clears": len(runs), "apples": len(refills), "unclosed_run": active,
            "unresolved_apple": pending["id"] if pending else None, "scene_entries": scenes}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("log", type=Path)
    p.add_argument("--run-cap", type=int, default=1)
    p.add_argument("--apple-cap", type=int, default=0)
    p.add_argument("--apple-kind", choices=("none","copper","blue","silver","gold"), default="none")
    a = p.parse_args()
    if a.run_cap < 1 or a.apple_cap < 0 or (a.apple_cap == 0) != (a.apple_kind == "none"):
        p.error("invalid counters or type")
    try:
        events = (json.loads(line) for line in a.log.read_text().splitlines() if line.strip())
        print(json.dumps(check(events, a.run_cap, a.apple_cap, a.apple_kind), ensure_ascii=False))
    except (ValueError, OSError) as e:
        p.exit(1, f"Invalid log: {e}\n")


if __name__ == "__main__":
    main()

