import json,sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"scripts"))
import version_check as v
class TestVersion(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
 def data(self,vn="v0.1-preview.9",suffix="x"):
  files={"README.md":b"read","install.py":b"never execute"}
  files.update({f"skills/{n}/SKILL.md":(n+suffix).encode() for n in v.SKILLS})
  rows=[dict(path=p,url=f"{v.BASE}/skills/{vn}/{p}",sha256=v.sha(b),bytes=len(b)) for p,b in files.items()]
  m=dict(schema=1,channel="preview",version=vn,skills=list(v.SKILLS),readme=f"{v.BASE}/skills/{vn}/README.md",files=rows)
  raw=json.dumps(m).encode()
  return raw,{v.LATEST:raw,**{e["url"]:files[e["path"]] for e in rows}}
 def stage_install(self,name,version="v0.1-preview.9",suffix="x"):
  raw,data=self.data(version,suffix);b=self.root/(name+"-bundle");v.stage(b,lambda u,l:data[u]);r=self.root/name;v.install_verified_bundle(b,r);return r,b,data
 def test_latest_and_modified(self):
  r,b,d=self.stage_install("installed")
  x=v.check(r,fetcher=lambda u,l:d[u]);self.assertTrue(x["verified_latest"])
  (r/v.SKILLS[0]/"SKILL.md").write_text("edited")
  self.assertFalse(v.check(r,fetcher=lambda u,l:d[u])["verified_latest"])
 def test_offline_never_latest(self):
  r,b,d=self.stage_install("installed")
  self.assertEqual(v.check(r,offline=True)["status"],"offline_unverified")
  self.assertFalse(v.check(r,fetcher=lambda u,l:(_ for _ in ()).throw(OSError("network")))["verified_latest"])
 def test_update_available_and_extra(self):
  r,b,d=self.stage_install("old","v0.1-preview.8","old");_,new=self.data()
  self.assertEqual(v.check(r,fetcher=lambda u,l:new[u])["status"],"update_available")
  (r/v.SKILLS[0]/"private.md").write_text("local")
  self.assertTrue(v.check(r,fetcher=lambda u,l:d[u])["verified_latest"])
  self.assertTrue(v.check(r,fetcher=lambda u,l:d[u])["latest_audit"]["unverified_extra"])
 def test_fixed_url_and_path(self):
  raw,ds=self.data();m=json.loads(raw);m["files"][0]["url"]="https://example.invalid/evil"
  with self.assertRaises(ValueError):v.manifest(json.dumps(m).encode())
  m=json.loads(raw);m["files"][0]["path"]="skills/fgo-agent-kit/../evil"
  with self.assertRaises(ValueError):v.manifest(json.dumps(m).encode())
 def test_bad_hash_no_stage_or_execute(self):
  raw,ds=self.data();key=next(k for k in ds if k.endswith("install.py"));ds[key]=b"BAD"
  dest=self.root/"bad"
  with self.assertRaises(ValueError):v.stage(dest,lambda u,l:ds[u])
  self.assertFalse(dest.exists())
 def test_prepare_requires_approval_and_safe_boundary(self):
  r,b,d=self.stage_install("old");_,new=self.data("v0.1-preview.10","new");nb=self.root/"new-bundle";v.stage(nb,lambda u,l:new[u]);nr=self.root/"new";bk=self.root/"backup"
  with self.assertRaises(ValueError):v.activation_plan(r,nb,nr,bk,False,True,[],None)
  j=self.root/"journal.json";j.write_text('{"pending_run":{"x":1}}')
  with self.assertRaises(ValueError):v.activation_plan(r,nb,nr,bk,True,True,[j],None)
  self.assertFalse(nr.exists());self.assertFalse(bk.exists())
  j.write_text('{"pending_run":null}')
  z=v.activation_plan(r,nb,nr,bk,True,True,[j],None);self.assertFalse(z["changes_live_discovery"])
  self.assertTrue(r.exists());self.assertTrue(bk.exists());self.assertTrue(nr.exists())
  self.assertEqual(v.check(r,fetcher=lambda u,l:d[u])["status"],"latest_verified")
  self.assertEqual(v.check(nr,fetcher=lambda u,l:new[u])["status"],"latest_verified")
class TestPublicRunGate(unittest.TestCase):
 def test_direct_run_no_permit_stops_before_device(self):
  import kit
  from unittest.mock import patch
  with patch.object(kit,"device_lock",side_effect=AssertionError("no device")):
   with self.assertRaisesRegex(kit.Stop,"permit"):kit.run(object(),"NEVER-REAL",None,1)
 def test_prepare_offline_bulk_rejected(self):
  import kit
  with self.assertRaisesRegex(kit.Stop,"release not confirmed"):kit.prepare_launch("NOFILE",2,offline=True,allow_unverified=True,approved_single_trial=True)
if __name__=="__main__":unittest.main()
