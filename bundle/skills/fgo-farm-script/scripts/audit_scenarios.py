#!/usr/bin/env python3
"""Offline FGO scenario coverage audit. Compares declarations, not the phone."""
import argparse
import json
from pathlib import Path

NEEDS_PLAY = {"quest_entry", "party_identity", "support_selection", "np_and_cards",
              "wave_transition", "repeat_and_stop", "completion_accounting"}
OPTIONS = {"enemy_targeting", "special_choice", "lineup_change", "command_spell", "raid",
           "face_cards", "card_shuffle", "drop_limits", "apple", "ap_wait"}

def audit(template, spec, plan=None):
    enabled, reported = spec["features"], spec["scenarios"]
    need = set(NEEDS_PLAY)
    gaps, checked, stops, unused = [], [], [], []
    if set(enabled) != OPTIONS:
        gaps.append("features: missing or unknown switch names")
    for k in sorted(OPTIONS):
        if type(enabled.get(k)) is not bool:
            gaps.append(f"feature {k}: explicitly decide true/false")
    if plan is not None:
        plan_actions = [a for t in plan["turns"] for a in t.get("actions", [])]
        kinds = {a.get("type") for a in plan_actions}
        actual = {"lineup_change": "swap" in kinds,
                  "enemy_targeting": "enemy_target" in kinds,
                  "special_choice": bool({"special_choice", "transform", "np_color"} & kinds),
                  "command_spell": "command_spell" in kinds,
                  "card_shuffle": "shuffle" in kinds,
                  "face_cards": any(t.get("card_policy") in ("damage","before_np","brave") for t in plan["turns"]),
                  "apple": plan.get("apple", {}).get("kind","none") != "none"}
        for k, value in actual.items():
            if value:
                if enabled.get(k) is not True:
                    gaps.append(f"feature {k}: used by the battle plan")
                enabled = {**enabled, k: True}
        if plan.get("ap_policy") == "wait":
            if enabled.get("ap_wait") is not True:
                gaps.append("feature ap_wait: used by the battle plan")
            enabled = {**enabled, "ap_wait": True}
    for k, (_, mode) in template.items():
        if mode != "core" and enabled.get(mode) is False:
            unused.append(k)
            continue
        row = reported.get(k, {})
        status, proof = row.get("status"), row.get("evidence")
        if not isinstance(proof, str) or not proof.strip() or status not in ("tested", "guarded_stop"):
            gaps.append(f"{k}: missing tested behavior or stop evidence")
            continue
        if status == "guarded_stop":
            stops.append(k)
            if k in need:
                gaps.append(f"{k}: required flow cannot be only guarded_stop")
        else:
            checked.append(k)
    for unknown in sorted(set(reported) - set(template)):
        gaps.append(f"unknown scenario {unknown}")
    return {"audit": "declared_evidence_only", "ok": not gaps, "missing": gaps,
            "tested": checked, "guarded_stop": stops, "not_applicable": unused}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("audit", type=Path)
    p.add_argument("--plan", type=Path)
    a = p.parse_args()
    try:
        base = Path(__file__).resolve().parents[1] / "assets" / "fga-scenario-matrix.json"
        result = audit(json.loads(base.read_text()), json.loads(a.audit.read_text()),
                       json.loads(a.plan.read_text()) if a.plan else None)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        p.exit(2, f"Invalid audit: {exc}\n")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    if not result["ok"]:
        p.exit(1)

if __name__ == "__main__":
    main()

