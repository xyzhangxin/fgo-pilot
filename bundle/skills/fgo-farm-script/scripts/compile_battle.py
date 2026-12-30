#!/usr/bin/env python3
"""Compile a slot-based FGO sequence to guarded operations, never tap or connect."""
import argparse
import json
from pathlib import Path


def need(ok, message):
    if not ok:
        raise ValueError(message)


def number(value, low, high):
    return type(value) is int and low <= value <= high


def compile_battle(plan, profile):
    need(isinstance(plan, dict), "plan must be an object")
    c = profile["canvas"]
    width, height = profile["screen"]
    out = []
    calibrated = dict(profile["tap"])
    for name, p in plan.get("calibrated_taps", {}).items():
        need(name in profile["calibration_required"], f"{name}: unexpected override")
        need(isinstance(p, dict) and isinstance(p.get("evidence"), str) and p["evidence"].strip(),
             f"{name}: a fresh calibration reference is required")
        calibrated[name] = p.get("canvas_xy")

    def op(name, guard, **extra):
        row = {"action": name, "guard": guard, **extra}
        if name in calibrated:
            pt = calibrated[name]
            need(isinstance(pt, list) and len(pt) == 2, f"{name}: invalid point")
            x, y = pt
            need(number(x, c["x_origin"] + 1, c["x_origin"] + c["width"] - 1)
                 and number(y, 1, c["height"] - 1), f"{name}: out of game bounds")
            row["xy"] = [round((x - c["x_origin"]) * width / c["width"]),
                         round(y * height / c["height"])]
        elif name in profile["calibration_required"]:
            row["blocked"] = "fresh_calibration_required"
        out.append(row)

    cap = plan.get("max_runs")
    need(number(cap, 1, 1000), "explicit run cap required")
    apple = plan.get("apple", {})
    need(isinstance(apple, dict), "invalid apple policy")
    kind, count = apple.get("kind", "none"), apple.get("cap", 0)
    need(kind in ("none", "copper", "blue", "silver", "gold"), "unknown refill type")
    need(number(count, 0, 999) and (count == 0) == (kind == "none"), "invalid apple cap")
    need(kind == "none" or apple.get("approved") is True, "explicit refill approval required")
    support = plan.get("support")
    need(isinstance(support, dict) and isinstance(support.get("name"), str)
         and bool(support["name"].strip()) and number(support.get("min_np"), 1, 5)
         and isinstance(support.get("ce"), str) and bool(support["ce"].strip())
         and number(support.get("max_refreshes", 0), 0, 20), "invalid support allowlist")
    op("support.pick", "new_support_page_and_unique_matching_row", resolver="matched_live_row",
       verify=support, on_miss="bounded_refresh_then_stop")
    op("formation.verify", "quest_difficulty_party_positions_cost_and_start_AP_verified")

    turns = plan.get("turns")
    need(isinstance(turns, list) and 1 <= len(turns) <= 30, "expected non-empty planned turns")
    for index, turn in enumerate(turns, 1):
        need(isinstance(turn, dict) and number(turn.get("turn"), index, index), "turns must be in order")
        out.append({"action": "turn.verify", "guard": "current_turn_and_front_line_verified", "turn": index})
        actions = turn.get("actions")
        need(isinstance(actions, list), f"T{index}: actions must be an array")
        for a in actions:
            need(isinstance(a, dict), "action must be an object")
            t, k = a.get("type"), a.get("number")
            if t in ("skill", "master"):
                need(number(k, 1, 3), "skill number must be 1–3")
                target = a.get("target")
                need(target == "none" or number(target, 1, 3), "explicit skill target required")
                if t == "skill":
                    slot = a.get("slot")
                    need(number(slot, 1, 3), "servant slot must be 1–3")
                    op(f"skill.{slot}.{k}", "same_verified_turn_no_modal_next_planned_tile_or_known_animation",
                       tap_policy="repeat_current_planned_position_until_game_accepts", interval_ms=180, bounded=True)
                else:
                    op("master.open", "same_verified_turn_and_master_menu_closed",
                       tap_policy="repeat_current_planned_position_until_menu_visible", interval_ms=180, bounded=True)
                    op(f"master.{k}", "verified_mystic_code_menu_and_tile_available",
                       tap_policy="repeat_current_planned_position_until_game_accepts", interval_ms=180, bounded=True)
                if target != "none":
                    op(f"target.{target}", "target_modal_visible_and_matching_actual_portrait",
                       tap_policy="repeat_verified_target_until_selection_accepted", interval_ms=180, bounded=True)
                op("skill.accepted", "fresh_game_feedback_current_skill_banner_animation_or_tile_changed_after_click",
                   on_accept="immediate_next_planned_action", not_proof="transport_success_or_stale_frame", cooldown_wait=False)
            elif t == "swap":
                front, back = a.get("front"), a.get("back")
                need(number(front, 1, 3) and number(back, 4, 6), "Order Change needs front 1–3 and back 4–6")
                need(number(k, 1, 3), "set the actual Order Change skill number")
                op("master.open", "battle_ready_no_modal_master_closed")
                op(f"master.{k}", "verified_mystic_code_order_change_tile")
                op(f"swap.{front}", "order_change_dialog_and_front_portrait")
                op(f"swap.{back}", "order_change_dialog_and_back_portrait")
                op("swap.confirm", "both_expected_selections_highlighted")
                op("lineup.verify", "new_front_line_and_skill_slots_verified")
            else:
                raise ValueError(f"unsupported action: {t}")
        order = turn.get("np")
        need(isinstance(order, list) and 1 <= len(order) <= 3
             and all(number(n, 1, 3) for n in order) and len(set(order)) == len(order), "invalid NP order")
        fillers = turn.get("fillers", [])
        need(isinstance(fillers, list) and len(order) + len(fillers) == 3
             and all(number(n, 1, 5) for n in fillers) and len(set(fillers)) == len(fillers),
             "explicit unique command cards must fill the remaining slots")
        op("turn.skills.verify", "all_required_skill_effects_targets_master_cooldowns_debuffs_and_np_verified_before_attack")
        op("attack", "battle_ready_no_modal_and_each_requested_NP_at_least_100", slots=order)
        bundle = f"verified_card_board_T{index}"
        for slot in order:
            op(f"np.{slot}", "fresh_card_board_and_ready_expected_NP_icons", group=bundle, min_interval_ms=155)
        for slot in fillers:
            op(f"card.{slot}", "fresh_card_board_and_expected_card_selection_count", group=bundle,
               min_interval_ms=155, purpose="submit_only_unless_strategy_says_otherwise")
        op("attack.verify", "card_board_closed_and_attack_started_no_resend")
    for page, guard in [("bond", "verified_bond_results_no_popup"), ("xp", "verified_player_and_mystic_XP"),
                         ("loot", "verified_loot_page")]:
        op(f"{page}.next", guard)
    op("run.record", "positive_verified_loot_receipt_once_per_run")
    op("repeat.yes", "verified_repeat_modal_matching_quest_AP_affordable_and_below_run_cap", optional=True)
    op("repeat.no", "verified_repeat_modal_or_stop_without_tap", optional=True)
    if kind != "none":
        op(f"apple.{kind}", "verified_insufficient_AP_matching_item_row_and_within_cap", optional=True)
        op("apple.pending", "verified_apple_confirmation_name_and_before_after_AP_write_pending_first")
        op(f"apple.confirm.{kind}", "same_verified_confirmation_and_pending_written")
        op("apple.commit", "new_screen_and_confirmed_AP_delta_or_manual_reconciliation")
    return {"mode": "dry_compile_only", "screen": profile["screen"], "actions": out,
            "blocked_count": sum("blocked" in row for row in out), "max_runs": cap,
            "refill": {"kind": kind, "cap": count}}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("plan", type=Path)
    p.add_argument("--profile", type=Path, default=Path(__file__).resolve().parents[1] / "assets" / "ui-p30-landscape.json")
    args = p.parse_args()
    try:
        print(json.dumps(compile_battle(json.loads(args.plan.read_text()), json.loads(args.profile.read_text())),
                         ensure_ascii=False, indent=2))
    except (KeyError, TypeError, ValueError, OSError) as ex:
        p.exit(1, f"Invalid plan: {ex}\n")


if __name__ == "__main__":
    main()

