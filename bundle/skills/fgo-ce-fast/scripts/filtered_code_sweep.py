"""Fast rarity-filtered command-code cleanup (no device discovery)."""
from startup_gate import consume as consume_startup
from collections import Counter
from dataclasses import dataclass
from time import monotonic,sleep
from command_code_sweep import GRID

COMPACT_GRID=tuple((x,y) for y in (112,177,242,306)
                  for x in (130,191,252,313,374,435,496))
GRIDS={"standard":GRID,"compact":COMPACT_GRID}

@dataclass(frozen=True)
class Slot:
    point: tuple
    stars: int
    locked: bool
    equipped: bool
    selected: bool

@dataclass(frozen=True)
class Page:
    kind: str
    active_stars: tuple
    total_stock: int
    selected_total: int
    cursor: str
    visible: tuple
    more_below: bool
    layout: str="standard"

@dataclass(frozen=True)
class Modal:
    kind: str
    count: int
    qp: int
    mana_prisms: int
    rare_prisms: int
    protected_warning: bool

def valid_page(page,stars,before,selected):
    return (isinstance(page,Page) and page.kind=="command_code_burn"
        and page.active_stars==stars and page.total_stock==before
        and page.selected_total==selected and bool(page.cursor)
        and page.layout in GRIDS
        and len(page.visible)==len({s.point for s in page.visible})
        and all(isinstance(s,Slot) and s.point in GRIDS[page.layout] and s.stars in stars
                and type(s.stars) is int and all(type(x) is bool for x in
                    (s.locked,s.equipped,s.selected)) for s in page.visible))

def run(bridge, journal, *, active_stars, stock, authorized=False, commit=False,
        max_pages=3, cap=54, clock=monotonic, delay=sleep,startup_permit=None):
    """All bridge reads are fresh. The host verifies in-game filters and signed UI
    labels: actual star count, protection/equipment, selection and scrollbar.
    If those state labels are uncertain, it must return None, not a guess.
    The filtered mode does not require a whitelist of different card artworks.
    """
    if not consume_startup(startup_permit):return "startup_version_not_verified",0
    stars=tuple(sorted(set(active_stars)))
    if (authorized is not True or stars not in ((1,),(2,),(1,2))
        or type(stock) is not int or not 1<=stock<=1000
        or not 1<=max_pages<=6 or not 1<=cap<=108):
        return "unsafe_start",0
    counts=Counter()
    visited=set()
    last_cursor=None
    exhausted=False
    for _ in range(max_pages):
        n=sum(counts.values())
        page=bridge.read_page()
        if (not valid_page(page,stars,stock,n) or page.cursor in visited):
            return "page_unverified",n
        visited.add(page.cursor)
        room=cap-n
        candidates=[s for s in page.visible if not (s.locked or s.equipped or s.selected)][:room]
        if candidates:
            for s in candidates:
                t=clock()
                if bridge.tap(*s.point) is not True:return "input_uncertain",sum(counts.values())
                counts[s.stars]+=1
                delay(max(0,.12-(clock()-t)))
            delay(.16)
            verified=bridge.read_page()
            n=sum(counts.values())
            selected={s.point:s for s in verified.visible} if isinstance(verified,Page) else {}
            if (not valid_page(verified,stars,stock,n) or verified.cursor!=page.cursor or verified.layout!=page.layout or
                any(s.point not in selected or not selected[s.point].selected
                    or selected[s.point].locked or selected[s.point].equipped
                    or selected[s.point].stars!=s.stars for s in candidates)):
                return "selection_unverified",n
        n=sum(counts.values())
        if n>=cap or not page.more_below:
            exhausted=not page.more_below and len(candidates)<room
            break
        if len(visited)<max_pages and bridge.scroll_grid() is not True:
            return "scroll_uncertain",n
    n=sum(counts.values())
    if not n:return ("filtered_end" if exhausted else "no_eligible_on_scanned_pages"),0
    if bridge.tap(619,304) is not True:return "modal_input_uncertain",n
    # In-game measured command-code return: ★1 = 100 QP, ★2 = 200 QP,
    # each yields one mana prism and no rare prism.
    expected=Modal("command_code_burn",n,100*counts[1]+200*counts[2],n,0,False)
    if bridge.read_modal()!=expected:return "modal_totals_unverified",n
    if not commit:return "preview_verified",n
    if journal("pending",expected) is not True:return "journal_failed",n
    if bridge.tap(451,290) is not True:return "pending_do_not_retry",n
    if bridge.read_receipt()!=stock-n:return "pending_do_not_retry",n
    if journal("complete",expected) is not True:return "receipt_not_saved",n
    return "sold_verified",n

