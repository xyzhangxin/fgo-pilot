"""Ordinary confirmation from the existing HD stream; no device inputs."""
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
import re
import subprocess
from time import monotonic_ns, sleep

from PIL import Image, ImageOps
from confirm_local import parse_number

MODAL_REGIONS = ((278/530,127/244,325/530,139/244),
                 (435/530,159.5/244,474/530,168.5/244))

def _digits(crop):
    img=crop.convert("L").resize((crop.width*4,crop.height*4),Image.Resampling.BICUBIC)
    results=[]
    for threshold in (173,203):
        # Keep the light glyph fill; discard dark stroke and neighboring UI.
        mask=ImageOps.expand(img.point(lambda v:0 if v>=threshold else 255),
                             border=12,fill=255)
        buf=BytesIO()
        mask.save(buf,"PNG")
        p=subprocess.run(["tesseract","stdin","stdout","--psm","7","-c",
                          "tessedit_char_whitelist=0123456789,"],input=buf.getvalue(),
                         stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,check=True,timeout=.8)
        raw=p.stdout.decode().strip()
        if not re.fullmatch(r"(?:[0-9]{1,3}|[0-9]{1,3}(?:,[0-9]{3})+)",raw):
            return None
        results.append(raw)
    return parse_number(results[0]) if results[0]==results[1] else None


def review_from_stream(frames, classify, approved, after_ns, *, seconds=1.9,
                       clock=monotonic_ns, delay=sleep, read=_digits):
    """classify(frame) must verify ordinary modal + current batch identity and slots.
    Returns (source, Review or None); the caller retains the native review path.
    """
    last=after_ns
    first=None
    end=clock()+int(seconds*1e9)
    while clock()<end:
        row=frames.latest
        if row and last<row[0]<=clock() and clock()-row[0]<=200_000_000:
            ts,im=row
            last=ts
            stage=classify(im)
            if stage in ("protected","wrong_batch"):
                return "stop",None
            if stage=="ordinary_exact_batch":
                if first is None:
                    first=ts
                elif ts-first>=75_000_000:
                    crops=frames.native_crops(ts,MODAL_REGIONS)
                    if crops is not None:
                        try:
                            with ThreadPoolExecutor(max_workers=2) as e:
                                values=tuple(e.map(read,crops))
                        except (subprocess.SubprocessError,OSError,ValueError):
                            return "fallback",None
                        if clock()-ts>450_000_000:
                            return "fallback",None
                        if values==(approved.expected_qp,approved.expected_base_xp):
                            return "stream",approved
                        return "fallback",None
            else:
                first=None
        delay(.015)
    return "fallback",None

