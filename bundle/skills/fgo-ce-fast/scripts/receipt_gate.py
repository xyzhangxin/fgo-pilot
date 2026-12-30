"""Read-only receipt gate: fresh frame, matching page and target, stable result."""
from dataclasses import dataclass
from time import monotonic, sleep
from statistics import mean

# Ratios against the known P30 530x244 landscape screenshot.
HINT=(.399,.887,.589,.953)  # bottom "请点击游戏界面", absent until animation ends
PANEL=(.344,.574,.416,.617) # common result label only; exclude Great/Super suffix
ART=(.152,.204,.341,.554)  # target artwork, avoid its changing frame markers
VALUES=(.605,.613,.882,.753) # changing level and earned XP; for stability only

def patch(im, box, size=(90,34)):
    from PIL import Image
    w,h=im.size
    x0,y0,x1,y1=box
    return im.crop((int(x0*w),int(y0*h),int(x1*w),int(y1*h))).convert("RGB").resize(size,Image.Resampling.BILINEAR)

def normalize_frame(frame, source):
    from PIL import Image
    w,h=frame.size
    if not w or not h or not 2.10 <= w/h <= (2.25 if source=="stream" else 2.23):
        return None
    return frame.resize((530,244),Image.Resampling.BILINEAR).convert("RGB")


def stream_hint_score(ref, sample):
    from PIL import ImageChops, ImageFilter, ImageStat
    # Bright, narrow glyphs persist despite size/compression; a plain colored
    # panel is not enough. Require coverage in both directions.
    def mask(im):
        return im.convert("L").point(lambda v:255 if v>=163 else 0)
    a,b=mask(ref),mask(sample)
    ma,mb=ImageStat.Stat(a).mean[0],ImageStat.Stat(b).mean[0]
    if ma<3 or mb<3 or not .48<=mb/ma<=1.65:
        return False
    hit_a=ImageStat.Stat(ImageChops.multiply(a,b.filter(ImageFilter.MaxFilter(3)))).mean[0]/ma
    hit_b=ImageStat.Stat(ImageChops.multiply(b,a.filter(ImageFilter.MaxFilter(3)))).mean[0]/mb
    return min(hit_a,hit_b)>=.68


def soft_delta(a,b):
    from PIL import ImageFilter
    k=ImageFilter.GaussianBlur(radius=.65)
    return delta(a.filter(k),b.filter(k))


def delta(a,b):
    from PIL import ImageChops, ImageStat
    return mean(ImageStat.Stat(ImageChops.difference(a,b)).mean)

class Recognition:
    def __init__(self, reference, stream_reference=None):
        native=normalize_frame(reference,"snapshot")
        if native is None:raise ValueError("invalid native reference size")
        live=normalize_frame(stream_reference,"stream") if stream_reference is not None else native
        if live is None:raise ValueError("invalid stream reference size")
        self.native=self._anchors(native)
        self.live=self._anchors(live)

    @staticmethod
    def _anchors(im):
        return patch(im,HINT),patch(im,PANEL),patch(im,ART)

    def read(self, frame):
        im=normalize_frame(frame,"snapshot")
        if im is None:return None
        hint,panel,art=self.native
        if delta(hint,patch(im,HINT))>11 or delta(panel,patch(im,PANEL))>11 or delta(art,patch(im,ART))>14:
            return None
        return patch(im,VALUES)

    def read_stream(self, frame):
        im=normalize_frame(frame,"stream")
        if im is None:return None
        hint,panel,art=self.live
        if not stream_hint_score(hint,patch(im,HINT)):
            return None
        if soft_delta(panel,patch(im,PANEL))>15 or soft_delta(art,patch(im,ART))>16:
            return None
        return patch(im,VALUES)

    __call__ = read


@dataclass
class Receipt:
    observed_at: float
    mode: str
    probes: int
    frame: object

class StableGate:
    def __init__(self, recognize, after, stable_s=.22, max_age=.5):
        self.recognize=recognize
        self.after=after
        self.stable_s=stable_s
        self.max_age=max_age
        self.previous=None
        self.last_ts=after

    def step(self, sample, now):
        if sample is None:
            return False
        at, frame=sample
        if not self.last_ts<at<=now or now-at>self.max_age:
            return False
        self.last_ts=at
        try:
            value=self.recognize(frame)
        except (OSError, ValueError):
            # A partial JPEG or a frame from a reconnect is not evidence.
            value=None
        if value is None:
            self.previous=None
            return False
        if self.previous is not None and delta(value,self.previous[1])<=2.1:
            return at-self.previous[0]>=self.stable_s
        self.previous=(at,value)
        return False

def wait_receipt(recognize, submitted_at, *, stream=None, snapshot=None, timeout=24,
                 fallback_after=1.4, first_snapshot_at=9.0, max_snapshots=4,
                 clock=monotonic, delay=sleep):
    """All observations are read-only; never reopen a stream or retry input.

    stream() returns (local acquisition timestamp, PIL frame) or None without
    blocking. snapshot() may block and must return a new (timestamp, frame).
    Bind only the authorized watcher and capture path. None = unavailable.
    """
    if stream is None and snapshot is None:
        return None
    live=StableGate(getattr(recognize,"read_stream",recognize),submitted_at)
    shots=StableGate(recognize,submitted_at,max_age=.8)
    deadline=submitted_at+timeout
    due=submitted_at+first_snapshot_at
    # Reserve probes for after the animation instead of spending them back to
    # back on the first slow or corrupt capture. Once we see a real result,
    # request its second, independent frame promptly.
    negative_interval=max(.35,(timeout-first_snapshot_at-3.0)/max(1,max_snapshots-1))
    probes=0
    last_live=submitted_at
    last_positive=submitted_at
    while clock()<deadline:
        now=clock()
        try:
            sample=stream() if stream else None
        except OSError:
            sample=None  # loss of transport never authorizes a new input
        if sample and live.last_ts<sample[0]<=now and now-sample[0]<=live.max_age:
            last_live=sample[0]
        old_frame=live.last_ts
        if live.step(sample,now):
            return Receipt(sample[0],"stream",probes,sample[1])
        if live.last_ts>old_frame and live.previous is not None:
            last_positive=now
        fallback_needed=(stream is None or now-last_live>=fallback_after
                         or now-last_positive>=fallback_after
                         or now>=submitted_at+first_snapshot_at+2.0)
        if snapshot and now>=due and fallback_needed and probes<max_snapshots:
            try:
                sample=snapshot()
            except OSError:
                sample=None
            probes+=1
            t=clock()
            if t<=deadline and shots.step(sample,t):
                return Receipt(sample[0],"snapshot",probes,sample[1])
            due=t+(.35 if shots.previous is not None else negative_interval)
        elif probes>=max_snapshots and (stream is None or now-last_live>=fallback_after):
            return None
        delay(.045)
    return None

