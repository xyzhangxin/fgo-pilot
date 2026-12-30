"""Deterministic verification for an already authorized ordinary CE batch.
No inputs, no screenshot capture, no AI calls. Consumes fresh caller evidence.
"""
from collections import Counter
from dataclasses import dataclass
from math import isfinite
import re
from time import monotonic
from local_batch import Review
from receipt_gate import normalize_frame, patch, soft_delta


@dataclass(frozen=True)
class Card:
    key: str        # canonical ordinary-CE identity, not inventory position
    instance: str   # unique selected row/slot token from the verified source page
    thumb: object   # art crop excluding date text, lock, level, and selection tint
    stars: int
    retained_copy: bool
    protected: bool


def parse_number(s):
    if type(s) is int:
        return s if s>=0 else None
    if not isinstance(s,str):
        return None
    s=s.strip()
    if not re.fullmatch(r"(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)",s):
        return None
    return int(s.replace(",",""))


def within(box):
    return (isinstance(box,(tuple,list)) and len(box)==4
            and all(type(x) in (int,float) and isfinite(x) and 0<=x<=1 for x in box)
            and box[2]>box[0] and box[3]>box[1])


def cut(frame,box):
    w,h=frame.size
    return frame.crop(tuple(round(v*(w if i%2==0 else h)) for i,v in enumerate(box)))


def thumb_signature(crop):
    from PIL import Image
    return crop.convert("RGB").resize((30,42),Image.Resampling.BILINEAR)


class LocalConfirm:
    """Any None from read_fields means no match. Never use an AI guess as proof.

    The layout must be calibrated for the exact viewport, card count and modal
    variant. read_fields returns verified selected count, QP, base XP from
    named screen regions or a paired immediately preceding preview whose
    stable target/card/total evidence was not invalidated before this modal.
    If an amount is obscured, return None; don't substitute expected numbers.
    """
    def __init__(self, positive_modal, *, anchors, target_box, target_reference,
                 slots, cards, expected, threshold=16, margin=2.5):
        if (len(anchors)<3 or not all(within(k) for k in [*anchors,target_box,*slots])
            or len(slots)!=len(cards) or not 1<=len(cards)<=20
            or not isinstance(expected,Review) or expected.stars_at_most>3
            or Counter(expected.material_keys)!=Counter(c.instance for c in cards)
            or len(set(c.instance for c in cards))!=len(cards)
            or any(not c.key or not c.instance or not 1<=c.stars<=3
                   or c.retained_copy is not True or c.protected is not False for c in cards)):
            raise ValueError("unverified regular confirmation profile")
        # Keep layout and fingerprints separate from dynamic counters.
        self.anchors=[(k,patch(positive_modal,k)) for k in anchors]
        self.target=(target_box,thumb_signature(target_reference))
        self.slots=slots
        self.cards=cards
        self.thumbs=[thumb_signature(c.thumb) for c in cards]
        self.expected=expected
        self.threshold=min(float(threshold),16.)
        self.margin=max(float(margin),2.5)

    def review(self, frame, frame_at, *, arrived_after, read_fields,
               now=None, source="stream", setup_verified=False):
        if now is None:now=monotonic()
        if (setup_verified is not True or not arrived_after<frame_at<=now or
            now-frame_at>(.2 if source=="stream" else .7)):
            return None
        frame=normalize_frame(frame,source)
        if frame is None:
            return None
        if any(soft_delta(ref,patch(frame,box))>13 for box,ref in self.anchors):
            return None
        tbox,tref=self.target
        if soft_delta(tref,thumb_signature(cut(frame,tbox)))>13:
            return None
        # Reordered thumbnails are acceptable; distinct similar art is not.
        seen=Counter()
        for box in self.slots:
            obs=thumb_signature(cut(frame,box))
            scores={}
            for known,img in zip(self.cards,self.thumbs):
                score=soft_delta(obs,img)
                scores[known.key]=min(scores.get(known.key,1e6),score)
            best=sorted((v,k) for k,v in scores.items())
            if best[0][0]>self.threshold or (len(best)>1 and best[1][0]-best[0][0]<self.margin):
                return None
            seen[best[0][1]]+=1
        if seen!=Counter(c.key for c in self.cards):
            return None
        numbers=read_fields(frame)
        if not isinstance(numbers,dict) or any(
            parse_number(numbers.get(k))!=v for k,v in (
                ("count",len(self.cards)),("qp",self.expected.expected_qp),("base_xp",self.expected.expected_base_xp))
            ):
            return None
        return self.expected



def same_render_batch(reference, frame, *, slots, anchors):
    """Verify unchanged ordered slots of an independently reviewed exact batch.
    
    Use separately captured references for preview and normal confirmation.
    Not a card classifier or commit guard: the caller still owns freshness,
    device/session continuity, stable identity, numeric checks and receipt.
    """
    if (frame.size != reference.size or not 1 <= len(slots) <= 20
        or len(anchors) < 3 or not all(within(box) for box in (*slots,*anchors))):
        return False
    return (all(soft_delta(patch(reference,k),patch(frame,k))<=8 for k in anchors)
            and all(soft_delta(thumb_signature(cut(reference,k)),
                               thumb_signature(cut(frame,k)))<=9 for k in slots))
