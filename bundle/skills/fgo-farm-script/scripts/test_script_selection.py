import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import script_selection as s
class TestSelection(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
  self.ctx={k:"x" for k in s.CONTEXT_KEYS};self.ctx.update(region="CN",boundary="support_list",turn_goal=1)
 def ref(self,p):return {"path":p.relative_to(self.root).as_posix(),"sha256":s.sha(p.read_bytes())}
 def add(self,name,times,kind="actual",bad=None,ctx=None):
  cctx=ctx or self.ctx;p=self.root/(name+".py");p.write_text("# synthetic fixture, never executed")
  c={"id":name,"version":"test1","context":cctx,"script":self.ref(p),"config":None,"attempts":[]}
  ident=s.identity(self.root,c)
  for i,t in enumerate(times,1):
   q=self.root/f"{name}-{i}.jsonl";w=s.BenchmarkWriter(q,cctx,ident,i,f"{name}-{i}",synthetic=(kind=="synthetic"))
   start=1_000_000_000_000*i;w.begin(True,start)
   for k,stg in enumerate(s.STAGES):
    begin=start+int(t*k/6*1e9);end=start+int(t*(k+1)/6*1e9)
    w.stage(stg,True,begin);w.stage(stg,False,end)
   end=start+int(t*1e9);flag=bad==i
   w.end(not flag,not flag,1,0,1 if flag else 0,0,stopped=flag,now_ns=end)
   c["attempts"].append(self.ref(q))
  return c
 def cat(self,cs):
  q=self.root/"catalog.json";q.write_text(json.dumps({"schema":"fgp.candidates.v1","context":self.ctx,"candidates":cs}));return q
 def test_rank_and_identity(self):
  a=self.add("older",[80,81,82]);b=self.add("new",[65,66,67]);q=self.cat([a,b]);r=s.compare(q,self.root)
  self.assertEqual(r["winner"],"new");self.assertEqual(r["candidates"][1]["metrics"]["whole"]["p50_s"],66)
  self.assertEqual(r["candidates"][1]["metrics"]["whole"]["p90_s"],67)
  launch=s.verify_launch(q,self.root,"new",self.root/"new.py","test1",None,r["decision_digest"],100)
  self.assertFalse(launch["executed"])
  with self.assertRaises(ValueError):s.verify_launch(q,self.root,"new",self.root/"older.py","test1",None,r["decision_digest"],100)
 def test_first_failure_not_replaced_by_fourth(self):
  a=self.add("bad",[50,51,52,40],bad=2);q=self.cat([a]);r=s.compare(q,self.root)
  self.assertIsNone(r["winner"]);self.assertEqual(len(r["candidates"][0]["attempts"]),3)
  with self.assertRaises(ValueError):s.verify_launch(q,self.root,"bad",self.root/"bad.py","test1",None,r["decision_digest"],2,True)
  self.assertTrue(s.verify_launch(q,self.root,"bad",self.root/"bad.py","test1",None,r["decision_digest"],1,True)["verified"])
 def test_match_context_and_fewer_samples(self):
  a=self.add("wrong",[10,10,10],ctx={**self.ctx,"difficulty":"not same"});b=self.add("unknown",[60]);r=s.compare(self.cat([a,b]),self.root)
  self.assertIsNone(r["winner"]);self.assertEqual(r["pending"],["unknown"]);self.assertEqual(r["incompatible"][0]["id"],"wrong")
 def test_simulated_evidence_not_launchable(self):
  a=self.add("fake",[30,30,30],kind="synthetic");q=self.cat([a]);r=s.compare(q,self.root,synthetic=True)
  self.assertEqual(r["mode"],"simulation_only")
  self.assertIsNone(s.compare(q,self.root)["winner"])
  with self.assertRaises(ValueError):s.verify_launch(q,self.root,"fake",self.root/"fake.py","test1",None,r["decision_digest"],100)
 def test_tamper_scripts_or_evidence(self):
  a=self.add("new",[60,61,62]);q=self.cat([a]);r=s.compare(q,self.root)
  (self.root/"new.py").write_text("# changed")
  with self.assertRaises(ValueError):s.verify_launch(q,self.root,"new",self.root/"new.py","test1",None,r["decision_digest"],100)
 def test_incomplete_stage_and_missing_wait(self):
  a=self.add("new",[60,61,62]);p=self.root/a["attempts"][0]["path"];rs=[json.loads(x) for x in p.read_text().splitlines()]
  del rs[-1]["manual_wait_ns"];p.write_text("\n".join(json.dumps(x) for x in rs));a["attempts"][0]=self.ref(p)
  self.assertIsNone(s.compare(self.cat([a]),self.root)["winner"])
 def test_pending_other_needs_ack_for_bulk(self):
  a=self.add("know",[60,61,62]);b=self.add("pending",[55]);q=self.cat([a,b]);r=s.compare(q,self.root)
  self.assertEqual(r["status"],"ranked_pending_others")
  with self.assertRaises(ValueError):s.verify_launch(q,self.root,"know",self.root/"know.py","test1",None,r["decision_digest"],100)
  self.assertTrue(s.verify_launch(q,self.root,"know",self.root/"know.py","test1",None,r["decision_digest"],100,ack_pending=True)["verified"])
if __name__=="__main__":unittest.main()
