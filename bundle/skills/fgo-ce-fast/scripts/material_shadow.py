"""P30 material grid shadow classifier. Reports proposals; never taps."""
from pathlib import Path
from PIL import Image
from receipt_gate import soft_delta

COLS=(130,191,252,313,374,435,496)
ROWS=(112,177,242) # last row is cut off at this layout
ANCHORS=((50,9,105,33),(438,5,700,30),(567,47,649,68))
ART=(-20,-15,21,23)
ART_WITH_STATUS=(-34,-15,21,27)
CATALOG={"purple":(0,0),"yellow-grid":(0,1),"red-teeth":(0,2),
         "blue-stripes":(0,3),"dark":(0,4),"sun":(1,1)}

def tile(im,row,col,bounds):
    x,y=COLS[col],ROWS[row]
    a,b,c,d=bounds
    return im.crop((x+a,y+b,x+c,y+d))

def norm(im):
    if not 2.12 < im.width/im.height < 2.20:
        raise ValueError("unexpected viewport")
    return im.convert("RGB").resize((720,332),Image.Resampling.BILINEAR)

def calibrate(reference, directory):
    ref=norm(reference)
    out=Path(directory)
    out.mkdir(exist_ok=True,parents=True)
    for i,b in enumerate(ANCHORS):
        ref.crop(b).save(out/f"anchor-{i}.png")
    for k,(r,c) in CATALOG.items():
        tile(ref,r,c,ART).save(out/f"{k}-art.png")
        tile(ref,r,c,ART_WITH_STATUS).save(out/f"{k}-tile.png")

class Shadow:
    def __init__(self,directory):
        def get(name):
            with Image.open(Path(directory)/f"{name}.png") as im:
                return im.convert("RGB")
        self.anchors=[get(f"anchor-{i}") for i in range(len(ANCHORS))]
        self.glyphs={k:(get(k+'-art'),get(k+'-tile')) for k in CATALOG}

    def inspect(self,frame):
        try:
            im=norm(frame)
            if any(soft_delta(im.crop(b),ref)>12 for b,ref in zip(ANCHORS,self.anchors)):
                return None
            out={}
            for r in range(len(ROWS)):
                for c in range(len(COLS)):
                    art=tile(im,r,c,ART)
                    ranked=sorted((soft_delta(art,v[0]),k) for k,v in self.glyphs.items())
                    score,k=ranked[0]
                    if score>8 or ranked[1][0]-score<6:
                        continue
                    full=soft_delta(tile(im,r,c,ART_WITH_STATUS),self.glyphs[k][1])
                    if full<=8:
                        out[(r,c)]=k
            return out
        except (ValueError,OSError,AttributeError):
            return None

    def compare(self,first,second,*,verified_gate=None):
        """Intersect two fresh frames. External evidence gates any selection.

        verified_gate(row,col,kind) must independently verify a newly summoned
        duplicate, kept copy, unlocked/unused, and zero invested experience.
        With no external proof this API only proposes; it cannot stage actions.
        """
        a,b=self.inspect(first),self.inspect(second)
        if a is None or b is None:
            return {"state":"unverified_page","proposals":[],"eligible":[]}
        stable=[(r,c,k) for (r,c),k in sorted(a.items()) if b.get((r,c))==k]
        eligible=[] if verified_gate is None else [v for v in stable if verified_gate(*v) is True]
        return {"state":"observed","proposals":stable,"eligible":eligible}

def eligible_by_evidence(observed, evidence):
    """Accept only independently checked slot metadata on the same stable page."""
    if observed.get("state")!="observed" or not isinstance(evidence,dict):
        return []
    output=[]
    for r,c,k in observed["proposals"]:
        v=evidence.get((r,c))
        if (isinstance(v,dict) and v.get("kind")==k
                and type(v.get("stars")) is int and 1<=v["stars"]<=2
                and type(v.get("level")) is int and v["level"]==1
                and type(v.get("stored_xp")) is int and v["stored_xp"]==0
                and v.get("new_from_verified_draw") is True
                and v.get("kept_copy_elsewhere") is True
                and v.get("locked") is False and v.get("in_use") is False):
            output.append((r,c,k))
    return output
