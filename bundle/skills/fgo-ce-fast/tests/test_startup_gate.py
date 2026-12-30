import sys,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import startup_gate
from local_batch import Review,execute
from command_code_sweep import run_page
from filtered_code_sweep import run
class NoBridge:
 def __getattr__(self,name):raise AssertionError("bridge accessed before startup gate: "+name)
class TestStartup(unittest.TestCase):
 def test_all_public_ce_entrypoints_block_before_bridge(self):
  b=NoBridge()
  r=execute(b,[],Review("target",("material",),100,100),recognize_result=None,read_final=None,journal=object())
  self.assertEqual(r["reason"],"startup_version_not_verified")
  self.assertEqual(run_page(b,None,None),"startup_version_not_verified")
  self.assertEqual(run(b,None,active_stars=[1],stock=2,authorized=True),("startup_version_not_verified",0))
 def test_offline_needs_approval_and_single_use(self):
  with self.assertRaises(ValueError):startup_gate.prepare(offline=True)
  p=startup_gate.prepare(offline=True,approved_unverified_single=True)
  self.assertEqual(p.status["status"],"offline_unverified")
  self.assertTrue(startup_gate.consume(p));self.assertFalse(startup_gate.consume(p));p.close()
if __name__=="__main__":unittest.main()
