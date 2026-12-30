"""One reviewed page: guard fixed geometry and cards, then stage once."""
from dataclasses import dataclass
from time import monotonic, sleep
from receipt_gate import patch, soft_delta
from batch_actions import bundle

def box(*xy):
    return tuple(a/(720 if i%2==0 else 332) for i,a in enumerate(xy))

# No counter, cost, projected XP, or animated background in these checks.
PAGE=(box(49,9,104,33),box(443,5,700,31),box(572,48,647,68),
      box(579,292,657,303))

@dataclass(frozen=True)
class Candidate:
    point: tuple
    key: str
    stars: int
    unlocked: bool
    reserve_verified: bool

class Selection:
    """reference is one fresh independently reviewed material page, same source.
    
    Candidates must already be classified (including lock, use and kept copy).
    Comparing a card patch proves that the reviewed slot is unchanged, not
    that the pictured card is eligible in an unreviewed page.
    """
    def __init__(self, reference, candidates):
        self.points=tuple(x.point for x in candidates)
        bundle(list(self.points),reviewed_count=len(self.points),open_confirmation=False)
        if any(not c.key or type(c.stars) is not int or not 1<=c.stars<=3
               or c.unlocked is not True or c.reserve_verified is not True
               for c in candidates):
            raise ValueError("unverified material")
        self.size=reference.size
        self.anchors=[(p,patch(reference,p)) for p in PAGE]
        self.tiles=[]
        for x,y in self.points:
            # Include the side margins and lower corner lock marker; exclude
            # the floating date/banner above the art.
            p=box(x-25,y-16,x+25,y+28)
            self.tiles.append((p,patch(reference,p)))

    def unchanged(self, frame):
        return bool(frame and frame.size==self.size
            and all(soft_delta(patch(frame,p),r)<=7 for p,r in self.anchors)
            and all(soft_delta(patch(frame,p),r)<=5 for p,r in self.tiles))

def stage(selection, current, tap, verify_preview, *, interval=.12,
          clock=monotonic, delay=sleep):
    """Acknowledge each tap, but no screenshot/OCR per card. Never submit."""
    if not selection.unchanged(current):
        return "stale_grid",0,0
    if not .075<=interval<=.15:
        raise ValueError("invalid calibrated interval")
    start=clock()
    n=0
    for x,y in selection.points:
        before=clock()
        if tap(x,y) is not True:
            return "tap_uncertain",n,clock()-start
        n+=1
        if n<len(selection.points):
            delay(max(0,interval-(clock()-before)))
    selected=clock()-start
    # The last selection must settle before preview steals focus.
    delay(.16)
    if tap(622,296) is not True:
        return "preview_tap_uncertain",n,selected
    # Callback must verify actual ordered selected cards and count; no
    # retries or commit if a fast tap was dropped or the viewport changed.
    if verify_preview(selection.points) is not True:
        return "preview_unverified",n,selected
    return "preview_verified",n,selected

