"""Timing helpers. No device I/O; the caller supplies the current guarded adapter."""
from time import monotonic, sleep


def wait_confirmation(observe, expected, *, timeout=2.0, clock=monotonic, delay=sleep):
    """A positive one-shot verify is sufficient before confirm; no extra sleep.
    observe() returns (stage, exact Review, frame timestamp). Do not send input.
    Only a new frame marked 'transition' may be waited on. Mismatch/protection
    stops immediately; stale or absent live frames go to normal verified fallback.
    """
    end=clock()+timeout
    start=clock()
    last=start-.01
    while clock()<end:
        sample=observe()
        if sample is not None:
            status, actual, ts=sample
            now=clock()
            if last<ts<=now and now-ts<=.20:
                last=ts
                if status=="ordinary_confirmation":
                    return ("ready",actual) if actual==expected else ("stop",None)
                if status!="transition":
                    return "stop",None
        delay(.04)
    return "fallback",None


class AnimationBurst:
    """Input pulses only on freshly confirmed animation. Never confirms or returns."""
    def __init__(self, classify, tap, *, submitted_at, xy=(690,99), max_taps=3,
                 gap_s=.16, freshness=.14, clock=monotonic):
        self.classify,self.tap=classify,tap
        self.xy=xy
        self.cap=max(0,min(max_taps,3))
        self.gap=max(gap_s,.15)
        self.fresh=min(freshness,.14)
        self.clock=clock
        self.last_frame=submitted_at
        self.last_tap=submitted_at
        self.armed=0
        self.sent=0
        self.disabled=False

    def __call__(self, sample):
        if self.disabled or self.sent>=self.cap or sample is None:
            return
        ts,im=sample
        now=self.clock()
        if not self.last_frame<ts<=now or now-ts>self.fresh:
            return
        self.last_frame=ts
        status=self.classify(im)
        if status!="skip_safe_animation":
            self.armed=0
            if status in ("result","warning","confirmation","unknown"):
                self.disabled=True
            return
        self.armed+=1
        if self.armed>=2 and now-self.last_tap>=self.gap:
            # No repeated command on unknown transport outcome.
            self.sent+=1
            self.last_tap=now
            if self.tap(*self.xy) is not True:
                self.disabled=True

