import unittest,ssl,urllib.error,tempfile,pathlib,json,hashlib,socket,sys
from unittest.mock import patch
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/"scripts"))
import version_check as v
class Retry(unittest.TestCase):
 def test_transient(self):
  with patch.object(v,'fetch_once',side_effect=[urllib.error.URLError(TimeoutError()),ConnectionResetError(),b'ok']) as f,patch.object(v.time,'sleep') as s:
   self.assertEqual(v.fetch(v.LATEST,100),b'ok');self.assertEqual(f.call_count,3);self.assertEqual([x.args[0] for x in s.call_args_list],[.5,1])
 def test_bounded(self):
  with patch.object(v,'fetch_once',side_effect=TimeoutError()) as f,patch.object(v.time,'sleep'):
   with self.assertRaises(TimeoutError):v.fetch(v.LATEST,100)
   self.assertEqual(f.call_count,3)
 def test_certificate(self):
  with patch.object(v,'fetch_once',side_effect=urllib.error.URLError(ssl.SSLCertVerificationError())) as f:
   with self.assertRaises(urllib.error.URLError):v.fetch(v.LATEST,100)
   self.assertEqual(f.call_count,1)
 def test_http403(self):
  with patch.object(v,'fetch_once',side_effect=urllib.error.HTTPError(v.LATEST,403,'no',None,None)) as f:
   with self.assertRaises(urllib.error.HTTPError):v.fetch(v.LATEST,100)
   self.assertEqual(f.call_count,1)
 def test_permanent_dns(self):
  with patch.object(v,'fetch_once',side_effect=urllib.error.URLError(socket.gaierror(socket.EAI_NONAME,'no'))) as f:
   with self.assertRaises(urllib.error.URLError):v.fetch(v.LATEST,100)
   self.assertEqual(f.call_count,1)
 def test_tamper(self):
  data={};entries=[]
  for rel in ['README.md','install.py',*(f'skills/{k}/SKILL.md' for k in v.SKILLS)]:
   url=f'{v.BASE}/skills/v0.1-preview.9/{rel}';entries.append(dict(path=rel,url=url,bytes=1,sha256=hashlib.sha256(b'x').hexdigest()));data[url]=b'y'
  data[v.LATEST]=json.dumps(dict(schema=1,channel='preview',version='v0.1-preview.9',skills=list(v.SKILLS),readme=entries[0]['url'],files=entries)).encode()
  with tempfile.TemporaryDirectory() as t,patch.object(v,'fetch_once',side_effect=lambda u,l:data[u]) as f:
   d=pathlib.Path(t)/'stage'
   # stage default still uses real retry wrapper, mocked only underlying network.
   with self.assertRaisesRegex(ValueError,'hash/size mismatch'):v.stage(d)
   self.assertEqual(f.call_count,2);self.assertFalse(d.exists())
if __name__=='__main__':unittest.main()
