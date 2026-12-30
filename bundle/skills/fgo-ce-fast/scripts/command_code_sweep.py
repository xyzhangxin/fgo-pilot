"""Fail-closed planner for one visible filtered command-code page.

Use with the already authorized game UI bridge. No network or device I/O.
A catalog entry describes a code, never proof that a particular slot is safe.
"""
from startup_gate import consume as consume_startup
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from time import monotonic,sleep
import json
from receipt_gate import patch,soft_delta

CATALOG=Path(__file__).resolve().parents[1]/"assets"/"fp-command-codes.json"
GRID=tuple((x,y) for y in (119,194,271) for x in (134,206,277,350,421,494))
def box(*q):
    return tuple(x/(720 if i%2==0 else 332) for i,x in enumerate(q))

@dataclass(frozen=True)
class CodeSlot:
    point: tuple
    visual_key: str
    stars: int
    unlocked: bool
    unequipped: bool

@dataclass(frozen=True)
class SaleCheck:
    page_kind: str
    codes: tuple
    count: int
    before: int

def catalog():
    entries=json.loads(CATALOG.read_text())["codes"]
    if len(entries)!=10 or {c["collection_id"] for c in entries}!=set(range(1,11)):
        raise ValueError("unexpected command code catalog")
    return entries

class SweepPlan:
    def __init__(self, reference, reviewed, *, active_stars, page_kind, before,
                 selected_count, authorized=False):
        active=set(active_stars)
        if (authorized is not True or page_kind!="command_code_burn" or
            not active or not active.issubset({1,2}) or any(type(x) is not int for x in active) or type(before) is not int or
            not 1<=before<=1000 or type(selected_count) is not int or selected_count!=0):
            raise ValueError("page or authorization not proven")
        eligible=[c for c in reviewed if c.unlocked is True and c.unequipped is True
                  and type(c.stars) is int and c.stars in active and c.visual_key]
        if not 1<=len(eligible)<=min(18,before) or len({c.point for c in eligible})!=len(eligible):
            raise ValueError("no unique eligible slots")
        if not all(c.point in GRID for c in eligible):
            raise ValueError("unrecognized slot geometry")
        self.size=reference.size
        self.slots=eligible
        self.before=before
        anchors=[box(214,46,298,70),box(518,47,565,73),box(580,291,657,316)]
        self.anchors=[(a,patch(reference,a)) for a in anchors]
        self.tiles=[]
        for x,y in [c.point for c in eligible]:
            # Cover art and state/lock marker; exclude the animated NEW badge.
            a=box(x-28,y-22,x+29,y+30)
            self.tiles.append((a,patch(reference,a)))

    @property
    def sale(self):
        return SaleCheck("command_code_burn",tuple((s.visual_key,s.stars) for s in self.slots),
                         len(self.slots),self.before)

    def matches(self, frame):
        return (frame is not None and frame.size==self.size
            and all(soft_delta(patch(frame,a),b)<=8 for a,b in self.anchors)
            and all(soft_delta(patch(frame,a),b)<=6 for a,b in self.tiles))

def same_sale(expected, actual):
    return (isinstance(actual,SaleCheck)
        and actual.page_kind==expected.page_kind
        and actual.count==expected.count==len(actual.codes)
        and actual.before==expected.before
        and Counter(actual.codes)==Counter(expected.codes))

def run_page(bridge, plan, journal, *, commit=False, clock=monotonic, delay=sleep,startup_permit=None):
    """Bridge readings must be independently verified and fresh.
    read_selected verifies the exact slots and count on the still filtered tab.
    read_sale verifies the actual modal entries (not from planned clicks).
    read_receipt returns the verified new command-code stock, not an estimate.
    """
    if not consume_startup(startup_permit):return "startup_version_not_verified"
    if not plan.matches(bridge.frame()):return "stale_grid"
    for x,y in (s.point for s in plan.slots):
        t=clock()
        if bridge.tap(x,y) is not True:return "input_uncertain"
        delay(max(0,.12-(clock()-t)))
    delay(.16)
    if bridge.read_selected(plan.slots) is not True:return "selection_not_verified"
    if bridge.tap(619,304) is not True:return "dialog_uncertain"
    if not same_sale(plan.sale,bridge.read_sale()):return "sale_mismatch"
    if not commit:return "sale_preview_verified"
    if journal("pending",plan.sale) is not True:return "journal_not_saved"
    if bridge.tap(451,290) is not True:return "pending_do_not_retry"
    if bridge.read_receipt()!=plan.before-plan.sale.count:return "pending_do_not_retry"
    if journal("complete",plan.sale) is not True:return "receipt_not_saved"
    return "sold_verified"

