#!/usr/bin/env python3
"""Offline overlap check for consecutive inventory frames; does not control a device."""
import argparse,json
from PIL import Image, ImageChops, ImageStat

def norm(im):
    return im.convert("RGB").resize((1170,533))
def roi(im, box):
    return norm(im).crop(box).convert("L")
def diff(a,b):
    return ImageStat.Stat(ImageChops.difference(a,b)).mean[0]
def measure(before,after,reference):
    # Calibrated only for the CN held-item list; re-calibrate other layouts.
    header=(840,0,1104,55)
    h=max(diff(roi(before,header),roi(reference,header)),
          diff(roi(after,header),roi(reference,header)))
    x=roi(before,(242,78,895,520)).resize((327,221))
    y=roi(after,(242,78,895,520)).resize((327,221))
    candidates=[]
    for d in range(195):
        a=x.crop((0,d,327,221));b=y.crop((0,0,327,221-d))
        candidates.append((diff(a,b),d))
    score,d=min(candidates)
    status="review"
    if h>7:status="wrong_page"
    elif d<2:status="no_movement"  # NOT necessarily end-of-list
    elif d<185 and score<=12:status="candidate_overlap"
    return {"status":status,"header_mae":round(h,2),"overlap_mae":round(score,2),"shift_px":d*2}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("before");p.add_argument("after");p.add_argument("--reference",required=True)
    a=p.parse_args()
    with Image.open(a.before) as b, Image.open(a.after) as c, Image.open(a.reference) as r:
        result=measure(b,c,r)
    print(json.dumps(result,ensure_ascii=False))
    return 0 if result["status"]=="candidate_overlap" else 2
if __name__=="__main__":raise SystemExit(main())
