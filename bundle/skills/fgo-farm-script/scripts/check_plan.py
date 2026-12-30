#!/usr/bin/env python3
"""Offline preflight for a FGO skill plan. Never opens network, tools, or phone."""
import argparse
import json
from pathlib import Path


def check(p):
    def need(ok, reason):
        if not ok:
            raise ValueError(reason)

    def integer(n, lo, hi):
        return type(n) is int and lo <= n <= hi

    def label(s):
        return isinstance(s, str) and bool(s.strip())

    need(isinstance(p, dict), "plan must be an object")
    need(label(p.get("quest")), "quest name/difficulty required")
    need(integer(p.get("ap_per_run"), 0, 500), "invalid AP cost")
    need(integer(p.get("max_runs"), 1, 1000), "explicit positive run cap required")
    need(p.get("refill") == "none", "template does not authorize refills")
    goal = p.get("turn_goal")
    need(integer(goal, 1, 30), "invalid turn goal")
    party = p.get("party")
    need(isinstance(party, list) and 3 <= len(party) <= 6 and all(map(label, party)),
         "identify three to six distinct roles")
    need(len(set(party)) == len(party), "party roles must be distinct even for duplicate supports")
    support = p.get("support")
    need(isinstance(support, dict) and label(support.get("name")) and label(support.get("ce"))
         and integer(support.get("min_np_level"), 1, 5), "provide support name, NP level and CE")
    turns = p.get("turns")
    need(isinstance(turns, list) and len(turns) == goal, "one row for each planned turn")
    for i, t in enumerate(turns, 1):
        need(isinstance(t, dict) and type(t.get("turn")) is int and t["turn"] == i,
             f"T{i}: invalid turn sequence")
        need(t.get("on_miss") == "stop", f"T{i}: unknown state must stop")
        need(t.get("card_rule") in ("submit_only", "none", "supervised"),
             f"T{i}: specify command card rule")
        skills, nps = t.get("skills"), t.get("nps")
        need(isinstance(skills, list) and isinstance(nps, list) and 1 <= len(nps) <= 3,
             f"T{i}: list skills and ordered NPs (1–3)")
        for s in skills:
            need(isinstance(s, dict) and (s.get("actor") in party or s.get("actor") == "御主")
                 and integer(s.get("skill"), 1, 3)
                 and (s.get("target") in party or s.get("target") in ("全体", "自己", "无")),
                 f"T{i}: unknown skill actor, skill number or target")
        np_actors = []
        for n in nps:
            need(isinstance(n, dict) and n.get("actor") in party
                 and integer(n.get("minimum_np"), 100, 300), f"T{i}: NP actor or NP floor invalid")
            np_actors.append(n["actor"])
        need(len(set(np_actors)) == len(np_actors), f"T{i}: duplicated NP")
        need(t["card_rule"] != "none" or len(nps) == 3,
             f"T{i}: fewer than three NPs require an explicit command card rule")
    need(p.get("settlement") == ["bond", "xp", "loot", "repeat_or_exit"],
         "guard the four settlement stages")
    return {"quest": p["quest"], "turns": goal, "cap_runs": p["max_runs"],
            "nominal_ap_cap": p["ap_per_run"] * p["max_runs"], "refill": "none",
            "validated": "structure_only"}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    try:
        result = check(json.loads(args.plan.read_text(encoding="utf-8")))
    except (OSError, ValueError) as exc:
        parser.exit(1, f"Invalid plan: {exc}\n")
    print(json.dumps(result, ensure_ascii=False))


if __name__ == "__main__":
    main()

