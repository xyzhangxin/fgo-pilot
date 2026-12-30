import json, tempfile, unittest, sys, time
from pathlib import Path
from unittest.mock import patch, MagicMock
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import kit
class FakeFrames:
    def __init__(self,images):self.images=iter(images);self.seq=0
    def next(self,after=0,timeout=3):
        try:im=next(self.images)
        except StopIteration:raise kit.Stop("synthetic stream ended")
        self.seq+=1
        return self.seq,time.monotonic(),im
class TestKit(unittest.TestCase):
    def setUp(self):
        self.d=tempfile.TemporaryDirectory();self.addCleanup(self.d.cleanup);self.root=Path(self.d.name)
        self.imgs={name:Image.new("RGB",(200,100),col) for name,col in (("ready",(12,12,12)),("accepted",(180,10,10)),("loot",(20,190,30)),("repeat",(50,50,200)))}
        states={}
        for name,img in self.imgs.items():
            img.save(self.root/(name+".png"));boxes=[[0,0,40,40],[100,50,140,90]]
            anchors=[]
            for i,box in enumerate(boxes):
                file=f"{name}-{i}.png";img.crop(box).save(self.root/file);anchors.append({"box":box,"image":file,"max_mae":10})
            states[name]={"anchors":anchors,"positives":[name+".png"],"negatives":[n+".png" for n in self.imgs if n!=name]}
        self.p={"screen":[200,100],"stream_size":[200,100],"quest":"synthetic","ap_per_run":40,"max_runs":2,"refill":"none","states":states,"steps":[
            {"id":"skill1","type":"skill","before":"ready","after":"accepted","xy":[3,4]},
            {"id":"loot_receipt","type":"commit","before":"loot"},
            {"id":"settlement.next","type":"tap","before":"loot","after":"repeat","xy":[100,20]},
            {"id":"repeat","type":"repeat","before":"repeat","after":"ready","xy":[150,90],"ap_ocr":{"current_box":[0,0,40,20],"cost_box":[50,0,80,20]}}]}
        self.path=self.root/"plan.json"
    def plan(self):
        self.path.write_text(json.dumps(self.p));return kit.Plan(self.path)
    def test_valid(self):self.assertEqual(len(self.plan().steps),4)
    def test_bad_negative(self):
        self.p["states"]["ready"]["negatives"]=["ready.png"]
        with self.assertRaises(kit.Stop):self.plan()
    def test_offscreen(self):
        self.p["steps"][0]["xy"]=[200,0]
        with self.assertRaises(kit.Stop):self.plan()
    def test_no_refill(self):
        self.p["refill"]="gold"
        with self.assertRaises(kit.Stop):self.plan()
    def test_accept_game_not_transport(self):
        plan=self.plan();n=[]
        f=FakeFrames([self.imgs["ready"]]*2+[self.imgs["accepted"]]*2)
        kit.drive(f,plan,plan.steps[0],0,lambda *xy:n.append(xy));self.assertEqual(n,[(3,4)])
    def test_unknown_state_no_click(self):
        plan=self.plan();n=[]
        with self.assertRaises(kit.Stop):kit.drive(FakeFrames([self.imgs["loot"]]*4),plan,plan.steps[0],0,lambda *xy:n.append(xy))
        self.assertEqual(n,[])
    def test_one_tap_no_repeat_on_uncertain(self):
        plan=self.plan();n=[]
        with self.assertRaises(kit.Stop):kit.drive(FakeFrames([self.imgs["loot"]]*5),plan,plan.steps[2],0,lambda *xy:n.append(xy))
        self.assertEqual(n,[(100,20)])
    def test_cap_no_repeat_and_receipt(self):
        plan=self.plan();j=self.root/"journal.json";ident={"serial":"mock"}
        class Context:
            def __enter__(self):return object()
            def __exit__(self,*args):pass
        with patch.object(kit,"device_lock",return_value=Context()),patch.object(kit,"screen",return_value=self.imgs["ready"]),patch.object(kit,"device_identity",return_value=ident),patch.object(kit,"Frames",return_value=Context()),patch.object(kit,"drive",return_value=1) as d:
            r=kit.run(plan,"mock",j,1,permit=kit.prepare_launch(plan.path,1,offline=True,allow_unverified=True,approved_single_trial=True));self.assertEqual(r["completed"],1)
            self.assertEqual([c.args[2]["id"] for c in d.call_args_list],["skill1","loot_receipt"])
            with self.assertRaises(kit.Stop):kit.run(plan,"mock",j,1,permit=kit.prepare_launch(plan.path,1,offline=True,allow_unverified=True,approved_single_trial=True))
    def test_pending_blocks_restart(self):
        plan=self.plan();j=self.root/"journal.json"
        class C:
            def __enter__(self):return object()
            def __exit__(self,*args):pass
        with patch.object(kit,"device_lock",return_value=C()),patch.object(kit,"screen",return_value=self.imgs["ready"]),patch.object(kit,"device_identity",return_value={"serial":"mock"}),patch.object(kit,"Frames",return_value=C()),patch.object(kit,"drive",side_effect=kit.Stop("disconnect")):
            with self.assertRaises(kit.Stop):kit.run(plan,"mock",j,1,permit=kit.prepare_launch(plan.path,1,offline=True,allow_unverified=True,approved_single_trial=True))
            self.assertIsNotNone(json.loads(j.read_text())["pending"])
            with self.assertRaisesRegex(kit.Stop,"pending"):kit.run(plan,"mock",j,1,permit=kit.prepare_launch(plan.path,1,offline=True,allow_unverified=True,approved_single_trial=True))
    def test_ap_insufficient_stops_before_tap(self):
        plan=self.plan();n=[]
        with patch.object(kit,"read_ap_number",side_effect=["39/149","40"]):
            with self.assertRaisesRegex(kit.Stop,"not enough"):kit.drive(FakeFrames([self.imgs["repeat"]]*3),plan,plan.steps[-1],0,lambda *xy:n.append(xy))
        self.assertEqual(n,[])
    def test_ap_disagree_stops_before_tap(self):
        plan=self.plan();n=[]
        with patch.object(kit,"read_ap_number",side_effect=["49/149","40","59/149","40"]):
            with self.assertRaisesRegex(kit.Stop,"double check"):kit.drive(FakeFrames([self.imgs["repeat"]]*3),plan,plan.steps[-1],0,lambda *xy:n.append(xy))
        self.assertEqual(n,[])
    def test_mdns_exact_filter(self):
        with patch.object(kit,"command",return_value=b"List of discovered mdns services\nknown _adb-tls-connect._tcp 10.0.0.2:1234\nno _adb-tls-pairing._tcp 10.0.0.2:5678\n"):
            self.assertEqual(kit.mdns_services(),[("known","10.0.0.2:1234")])
if __name__=="__main__":unittest.main()
