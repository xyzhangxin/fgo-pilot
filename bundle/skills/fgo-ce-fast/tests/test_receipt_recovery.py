import sys
import unittest
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
from receipt_gate import wait_receipt

class Clock:
    t=0.
    def now(self): return self.t
    def sleep(self,s): self.t+=s

class ReceiptRecovery(unittest.TestCase):
    def setup_run(self,frames,stream=None,**kwargs):
        from PIL import Image
        c=Clock()
        samples=iter(frames)
        probes=[]
        def snap():
            probes.append(c.t)
            f=next(samples,None)
            if isinstance(f,Exception): raise f
            return (c.t,f) if f is not None else None
        def recognize(frame):
            if frame=="broken file": raise OSError("partial jpeg")
            return Image.new("RGB",(2,2),"blue") if frame=="receipt" else None
        return wait_receipt(recognize,0,stream=stream,snapshot=snap,
                            clock=c.now,delay=c.sleep,**kwargs),probes

    def test_late_result_after_animation_and_gray_half_frame(self):
        result,probes=self.setup_run(["animation","gray bottom half","receipt","receipt"])
        self.assertEqual((result.mode,result.probes),("snapshot",4))
        self.assertGreater(probes[2],16)
        self.assertLess(probes[3]-probes[2],.5)

    def test_stream_disconnect_and_partial_jpeg_then_recovery(self):
        def broken_stream(): raise ConnectionResetError("scrcpy reconnect")
        result,_=self.setup_run([TimeoutError("snapshot timeout"),"broken file","receipt","receipt"],broken_stream)
        self.assertIsNotNone(result)

    def test_one_good_frame_never_proves_a_receipt(self):
        result,_=self.setup_run(["animation","gray bottom half",None,"receipt"])
        self.assertIsNone(result)

    def test_success_suffix_is_not_part_of_stable_anchors(self):
        from PIL import Image, ImageDraw
        from receipt_gate import Recognition
        frame=Image.new("RGB",(720,332),"#2671a1")
        other=frame.copy()
        ImageDraw.Draw(other).rectangle((301,188,366,206),fill="#ffce05")
        gate=Recognition(frame)
        self.assertIsNotNone(gate.read(other))
        ImageDraw.Draw(other).rectangle((0,125,719,331),fill="#808080")
        self.assertIsNone(gate.read(other))

    def test_expiry_and_repeated_missing_frames(self):
        result,probes=self.setup_run([None,None,None,None])
        self.assertIsNone(result)
        self.assertEqual(len(probes),4)

if __name__=="__main__":
    unittest.main()
