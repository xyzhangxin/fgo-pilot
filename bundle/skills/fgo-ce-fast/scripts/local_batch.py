"""One already-reviewed batch: guarded prepare/submit/observe, fail closed.

This module takes adapters supplied by the host. It never discovers devices,
opens a video connection, or retries unknown taps. A verified receipt is
returned to the caller for independent readback, not auto-used as new stock.
"""
from dataclasses import dataclass
from time import monotonic, monotonic_ns, sleep
from batch_actions import bundle
from receipt_gate import wait_receipt
from fast_feedback import AnimationBurst, wait_confirmation
from startup_gate import consume as consume_startup

@dataclass(frozen=True)
class Review:
    target_key: str
    material_keys: tuple
    expected_base_xp: int
    expected_qp: int
    stars_at_most: int=3

def execute(bridge, points, approved, *, recognize_result, read_final, journal,
            stream=None, confirm_authorized=False, clock=monotonic, delay=sleep,
            observe_confirmation=None, classify_transition=None,
            return_after_receipt=False, verify_returned=None, stream_confirmation=None,
            verified_selection=None, material_frame=None, verify_selected_preview=None,startup_permit=None):
    """Call under the existing single-controller lock.

    bridge.verified_material_page() checks fresh page fingerprint and grid.
    bridge.tap(x,y) returns True for an acknowledged input only.
    bridge.review_confirmation() reads whole modal, gated target/count/cards/XP.
    bridge.snapshot() supplies the existing fallback. journal writes pending
    before the one irreversible tap; it is called only after review matches.
    read_final(receipt.frame) reads stable actual target/level/XP from game.
    """
    begin=clock()
    read_checkpoint=getattr(journal,"load",None)
    if callable(read_checkpoint):
        try:
            if read_checkpoint().get("state")=="pending":
                return {"state":"pending","reason":"prior_batch_pending_observe_only"}
        except (OSError,ValueError,AttributeError):
            return {"state":"stop","reason":"checkpoint_unreadable"}
    if not consume_startup(startup_permit):return {"state":"stop","reason":"startup_version_not_verified"}
    if (not isinstance(approved,Review) or type(approved.stars_at_most) is not int
            or not 1<=approved.stars_at_most<=3 or not approved.target_key
            or not all(approved.material_keys) or len(set(approved.material_keys))!=len(approved.material_keys)
            or type(approved.expected_base_xp) is not int or approved.expected_base_xp<=0
            or type(approved.expected_qp) is not int or approved.expected_qp<0):
        return {"state":"stop","reason":"unsafe_batch_review"}
    try:
        steps=bundle(points,reviewed_count=len(approved.material_keys))
    except ValueError:
        return {"state":"stop","reason":"invalid_grid_actions"}
    if verified_selection is not None:
        from select_materials import Selection, stage
        if (not isinstance(verified_selection,Selection) or
                tuple(points)!=verified_selection.points or
                not callable(material_frame) or not callable(verify_selected_preview)):
            return {"state":"stop","reason":"missing_fast_selection_evidence"}
        selection_state,n,selected_s=stage(verified_selection,material_frame(),bridge.tap,
                                          verify_selected_preview,clock=clock,delay=delay)
        if selection_state!="preview_verified":
            return {"state":"stop","reason":selection_state,"tap_count":n,
                    "selection_s":round(selected_s,3)}
        last_tap_ns=monotonic_ns()
        if bridge.tap(631,296) is not True:
            return {"state":"stop","reason":"confirmation_open_uncertain"}
        if stream_confirmation is None:
            delay(.65)
    else:
        if not bridge.verified_material_page():
            return {"state":"stop","reason":"stale_material_page"}
        for i,(x,y,pause) in enumerate(steps):
            last_tap_ns=monotonic_ns()
            if bridge.tap(x,y) is not True:
                return {"state":"stop","reason":"tap_uncertain_read_screen_first"}
            if pause and not (stream_confirmation is not None and i==len(steps)-1):
                delay(pause)
    prepared_at=clock()
    confirmation_source="native"
    if stream_confirmation is not None:
        confirmation_source,seen=stream_confirmation(last_tap_ns,approved)
        if confirmation_source=="stop":
            return {"state":"stop","reason":"unexpected_or_protected_confirmation"}
        if confirmation_source=="fallback":
            seen=bridge.review_confirmation()
            confirmation_source="native_fallback"
        elif confirmation_source!="stream":
            return {"state":"stop","reason":"invalid_stream_confirmation"}
    elif observe_confirmation is not None:
        state,seen=wait_confirmation(observe_confirmation,approved,clock=clock,delay=delay)
        if state=="stop":
            return {"state":"stop","reason":"unexpected_or_protected_confirmation"}
        if state=="fallback":
            seen=bridge.review_confirmation()
    else:
        seen=bridge.review_confirmation()
    if seen!=approved:
        return {"state":"stop","reason":"preview_mismatch_or_protection"}
    if not confirm_authorized:
        return {"state":"ready","elapsed_s":round(clock()-begin,3),"confirmation_source":confirmation_source}
    if journal("pending",approved) is not True:
        return {"state":"stop","reason":"cannot_persist_pending"}
    sent=clock()
    if bridge.tap(452,272) is not True:
        return {"state":"pending","reason":"submit_uncertain_do_not_retry"}
    burst=None
    read_stream=stream
    if stream is not None and classify_transition is not None:
        burst=AnimationBurst(classify_transition,bridge.tap,submitted_at=sent,clock=clock)
        def read_stream():
            sample=stream()
            burst(sample)
            return sample
    result=wait_receipt(recognize_result,sent,stream=read_stream,snapshot=bridge.snapshot,
                        clock=clock,delay=delay)
    if result is None:
        return {"state":"pending","reason":"result_timeout_do_not_retry"}
    final=read_final(result.frame)
    if (not isinstance(final,dict) or final.get("target_key")!=approved.target_key
        or type(final.get("level")) is not int or final["level"]<1
        or type(final.get("xp")) is not int or final["xp"]<0
        or final["xp"]>approved.expected_base_xp*3):
        return {"state":"pending","reason":"bad_receipt_read_do_not_retry"}
    if journal("complete",final) is not True:
        return {"state":"pending","reason":"receipt_not_persisted"}
    recorded=clock()
    returned="not_requested"
    if return_after_receipt:
        # Same completion view just accepted; keep a strict freshness window.
        if recorded-result.observed_at>.35:
            returned="stale_view_not_tapped"
        elif verify_returned is None:
            returned="no_return_guard_not_tapped"
        elif bridge.tap(353,308) is not True:
            returned="unknown_do_not_repeat"
        else:
            returned="verified" if verify_returned() is True else "unverified_do_not_repeat"
    return {"state":"complete","elapsed_s":round(clock()-begin,3),
            "confirm_wait_s":round(sent-prepared_at,3),
            "submit_to_record_s":round(recorded-sent,3),
            "animation_pulses":burst.sent if burst else 0,
            "return":returned,"receipt_source":result.mode,"confirmation_source":confirmation_source,
            "fallback_snapshots":result.probes,"actual":final}

