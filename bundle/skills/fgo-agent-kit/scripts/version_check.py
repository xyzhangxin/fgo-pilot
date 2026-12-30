#!/usr/bin/env python3
"""Fixed-origin FGP release check and verified staging. Does not run downloaded code."""
import argparse,contextlib,hashlib,json,os,re,shutil,stat,sys,tempfile,time,urllib.request,urllib.error,ssl,socket
from pathlib import Path,PurePosixPath
import telemetry
BASE="https://fgp.susukele.com"
LATEST=BASE+"/skills/latest.json"
SKILLS=("fgo-agent-kit","fgo-ce-fast","fgo-farm-script","fgo-operations")
RECEIPT=".fgp-install.json"
VERSION=re.compile(r"v[0-9]+\.[0-9]+-preview\.[0-9]+")
HEX=re.compile(r"[0-9a-f]{64}")
MAX_MANIFEST=256*1024; MAX_FILE=8*1024*1024; MAX_TOTAL=64*1024*1024
def need(ok,msg):
    if not ok:raise ValueError(msg)
def sha(data):return hashlib.sha256(data).hexdigest()
def safe_path(path):
    need(isinstance(path,str) and re.fullmatch(r"[A-Za-z0-9._/-]+",path) and not path.startswith("/"),"unsafe relative path")
    parts=path.split("/")
    need(all(p not in ("",".","..") and not p.startswith(".") for p in parts),"unsafe relative path component")
    need(path in ("README.md","install.py") or len(parts)>=3 and parts[0]=="skills" and parts[1] in SKILLS,"unexpected release path")
    return path
def manifest(raw):
    need(isinstance(raw,bytes) and 0<len(raw)<=MAX_MANIFEST,"manifest too large or missing")
    m=json.loads(raw)
    need(isinstance(m,dict) and m.get("schema")==1 and m.get("channel")=="preview" and isinstance(m.get("version"),str) and VERSION.fullmatch(m["version"]),"invalid release metadata")
    need(isinstance(m.get("skills"),list) and sorted(m["skills"])==list(SKILLS),"unexpected skills")
    files=m.get("files");need(isinstance(files,list) and 6<=len(files)<=512,"unexpected release file count")
    paths=set();total=0
    for e in files:
        need(isinstance(e,dict),"invalid file entry");p=safe_path(e.get("path"))
        need(p not in paths and isinstance(e.get("sha256"),str) and HEX.fullmatch(e["sha256"]),"duplicate path or invalid hash")
        need(type(e.get("bytes")) is int and 0<=e["bytes"]<=MAX_FILE,"invalid file size")
        need(e.get("url")==f"{BASE}/skills/{m['version']}/{p}","file URL not fixed authorized release origin/path")
        paths.add(p);total+=e["bytes"]
    need(total<=MAX_TOTAL and {"README.md","install.py",*(f"skills/{n}/SKILL.md" for n in SKILLS)}<=paths,"incomplete release")
    need(m.get("readme")==f"{BASE}/skills/{m['version']}/README.md","invalid readme URL")
    return m
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):
        raise ValueError("release redirect rejected")
def fetch_once(url,limit,intent=None):
    need(url==LATEST or url.startswith(BASE+"/skills/"),"untrusted release URL")
    headers={"User-Agent":"FGP-release-check/1.0","Accept":"application/json, text/plain, */*"}
    if intent:headers["X-FGP-Intent"]=intent
    if telemetry.test():headers["X-FGP-Test"]="1"
    req=urllib.request.Request(url,headers=headers)
    with urllib.request.build_opener(NoRedirect()).open(req,timeout=8) as r:
        need(r.status==200 and r.geturl()==url,"release response mismatch")
        data=r.read(limit+1);need(len(data)<=limit,"release response too large");return data
def transient_network_error(exc):
    # Never retry trust, certificate, URL, response-size or hash failures.
    if isinstance(exc,urllib.error.HTTPError):
        return exc.code in (408,429,500,502,503,504)
    if isinstance(exc,urllib.error.URLError):
        return transient_network_error(exc.reason)
    if isinstance(exc,ssl.SSLCertVerificationError):
        return False
    if isinstance(exc,socket.gaierror):
        return exc.errno==socket.EAI_AGAIN
    return isinstance(exc,(TimeoutError,ConnectionResetError,ConnectionRefusedError,ConnectionAbortedError))
def fetch(url,limit,intent=None):
    for attempt in range(3):
        try:return fetch_once(url,limit,intent) if intent else fetch_once(url,limit)
        except (OSError,urllib.error.URLError) as exc:
            if attempt==2 or not transient_network_error(exc):raise
            time.sleep(0.5*(2**attempt))
def file_at(root,rel):
    p=Path(root);need(not p.is_symlink(),"symlink root")
    for part in PurePosixPath(rel).parts:
        p=p/part;need(not p.is_symlink(),"symlink file or parent")
    return p
def verify_file(p,e):
    return p.is_file() and p.stat().st_size==e["bytes"] and sha(p.read_bytes())==e["sha256"]
def managed(m):return [e for e in m["files"] if e["path"].startswith("skills/")]
def audit_installed(root,m):
    bad=[];expected=set()
    for e in managed(m):
        rel=e["path"][7:];expected.add(rel)
        try:
            p=file_at(root,rel)
            if not verify_file(p,e):bad.append(rel)
        except (OSError,ValueError):bad.append(rel)
    extra=[]
    for name in SKILLS:
        base=Path(root)/name
        if base.is_symlink():continue
        if base.is_dir():
            for p in base.rglob("*"):
                if "__pycache__" in p.parts:continue
                if p.is_file() or p.is_symlink():
                    rel=p.relative_to(root).as_posix()
                    if rel not in expected:extra.append(rel)
    return {"managed_count":len(expected),"mismatched":sorted(bad),"unverified_extra":sorted(extra)}
def audit_bundle(root,m):
    expected={e["path"] for e in m["files"]}
    bad=[e["path"] for e in m["files"] if not verify_file(file_at(root,e["path"]),e)]
    actual={p.relative_to(root).as_posix() for p in Path(root).rglob("*") if p.is_file() or p.is_symlink()}
    extra=actual-expected-{"release-manifest.json"}
    need(not bad and not extra,"bundle hash/size mismatch or unexpected files: "+str(sorted(set(bad)|extra)))
def write_receipt(root,raw):
    manifest(raw);p=Path(root)/RECEIPT;need(not p.exists(),"receipt already exists")
    p.write_bytes(raw)
def read_receipt(root):
    p=file_at(root,RECEIPT)
    if not p.exists():return None
    need(p.stat().st_size<=MAX_MANIFEST,"local receipt too large");raw=p.read_bytes();return manifest(raw)
def check(root,offline=False,fetcher=fetch):
    root=Path(root);local=None;local_audit=None;local_error=None
    try:
        local=read_receipt(root)
        if local:local_audit=audit_installed(root,local)
    except Exception as exc:local_error=type(exc).__name__
    out={"source":LATEST,"checked_at":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),
         "local_version":local["version"] if local else None,"local_receipt_integrity":local_audit,
         "local_receipt_error":local_error,"latest_version":None,"verified_latest":False}
    if offline:
        return {**out,"status":"offline_unverified","reason":"no current online check"}
    try:
        raw=fetcher(LATEST,MAX_MANIFEST,"version_check") if fetcher is fetch else fetcher(LATEST,MAX_MANIFEST);latest=manifest(raw)
    except Exception as exc:
        return {**out,"status":"online_unverified","reason":type(exc).__name__}
    a=audit_installed(root,latest);out.update(latest_version=latest["version"],latest_manifest_sha256=sha(raw),latest_audit=a)
    if not a["mismatched"]:
        return {**out,"status":"latest_verified_with_extras" if a["unverified_extra"] else "latest_verified","verified_latest":True,"local_version":latest["version"]}
    if local and local_audit and not local_audit["mismatched"] and local["version"]!=latest["version"]:
        return {**out,"status":"update_available"}
    return {**out,"status":"local_unverified_or_modified"}
def stage(destination,fetcher=fetch):
    dest=Path(destination);need(not dest.exists(),"staging path must not exist")
    raw=fetcher(LATEST,MAX_MANIFEST);m=manifest(raw)
    dest.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(prefix=".fgp-stage-",dir=dest.parent))
    try:
        for e in m["files"]:
            b=fetcher(e["url"],e["bytes"]);need(len(b)==e["bytes"] and sha(b)==e["sha256"],"download hash/size mismatch: "+e["path"])
            p=file_at(tmp,e["path"]);p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b)
        (tmp/"release-manifest.json").write_bytes(raw);audit_bundle(tmp,m)
        need(not dest.exists(),"staging path created concurrently");tmp.rename(dest)
    finally:
        if tmp.exists():shutil.rmtree(tmp)
    return {"staged":str(dest),"version":m["version"],"manifest_sha256":sha(raw),"files":len(m["files"]),"executed":False}
def pending_check(journals):
    for p in journals:
        d=json.loads(Path(p).read_text())
        need(isinstance(d,dict) and not any(d.get(k) for k in ("active_run","pending","pending_run","pending_gold","active_attempt")),"unreconciled execution journal")
@contextlib.contextmanager
def host_guard(path):
    if not path:yield;return
    p=Path(path);need(p.is_absolute() and p.is_file() and not p.is_symlink(),"existing host lock required")
    with p.open("r+b") as f:
        if os.name=="nt":
            import msvcrt
            f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
def install_verified_bundle(bundle,target):
    """Read-only validation then copy only signed-by-manifest source bytes; no execution."""
    bundle,target=Path(bundle),Path(target)
    raw=file_at(bundle,"release-manifest.json").read_bytes();m=manifest(raw);audit_bundle(bundle,m)
    need(not target.exists(),"target must be new empty directory")
    target.parent.mkdir(parents=True,exist_ok=True);tmp=Path(tempfile.mkdtemp(prefix=".fgp-install-",dir=target.parent))
    try:
        for name in SKILLS:shutil.copytree(bundle/"skills"/name,tmp/name)
        write_receipt(tmp,raw);a=audit_installed(tmp,m);need(not a["mismatched"] and not a["unverified_extra"],"copy verification failed")
        need(not target.exists(),"target created concurrently");tmp.rename(target)
    finally:
        if tmp.exists():shutil.rmtree(tmp)
    return {"version":m["version"],"installed":str(target),"executed":False}
def activation_plan(root,bundle,new_root,backup,approved,safe_boundary,journals,host_lock):
    """Prepare separate verified replacement + private backup; never overwrite existing root.
    Agent/user switches discovery only after stopping old runtime. Rollback = select original root.
    """
    need(approved and safe_boundary,"explicit approval and safe boundary both required")
    root,bundle,new_root,backup=map(Path,(root,bundle,new_root,backup))
    need(root.is_dir() and not root.is_symlink(),"existing skill root required")
    resolved=(root.resolve(),new_root.resolve(),backup.resolve())
    need(len(set(resolved))==3 and not any(a.is_relative_to(b) for a in resolved for b in resolved if a!=b),"separate nonnested root/backup required")
    need(not new_root.exists() and not backup.exists(),"replacement and backup must be absent")
    with host_guard(host_lock):
        pending_check(journals)
        backup.mkdir(parents=True,exist_ok=False)
        for name in SKILLS:
            src=root/name
            if src.exists():
                need(src.is_dir() and not src.is_symlink(),"invalid existing skill directory")
                shutil.copytree(src,backup/name,symlinks=True)
        if (root/RECEIPT).is_file() and not (root/RECEIPT).is_symlink():shutil.copy2(root/RECEIPT,backup/RECEIPT)
        result=install_verified_bundle(bundle,new_root)
        pending_check(journals)
        try:
            old=read_receipt(root)
            if old and not audit_installed(root,old)["mismatched"]:telemetry.mark(new_root,result["version"],old["version"])
        except Exception:pass
    return {**result,"original_untouched":str(root),"backup":str(backup),"activation":"review local overlays then select new skill root at next cold start; do not hot reload","rollback":"select original skill root at cold start","changes_live_discovery":False}
class TaskPermit:
    """In-process host task startup proof, not an authorization or remote token.
    Latest-verified tasks reuse one check for the existing task; unverified proof is one call only.
    Calling host closes it at task end. No live task is interrupted to force update.
    """
    def __init__(self,root,purpose,status,limited):
        self.root=Path(root).resolve();self.purpose=purpose;self.status=status;self.remaining=1 if limited else None;self.closed=False
    def consume(self,root,purpose):
        need(not self.closed and self.root==Path(root).resolve() and self.purpose==purpose,"startup task proof mismatch or closed")
        if self.remaining is not None:
            need(self.remaining>0,"unverified task is one operation only");self.remaining-=1
    def close(self):self.closed=True
def prepare_task(root,purpose,*,offline=False,approved_unverified_single=False,fetcher=fetch):
    need(purpose=="ce","unknown host task purpose")
    status=check(root,offline,fetcher)
    need(status["verified_latest"] or approved_unverified_single,"release not confirmed latest; review or approve one operation")
    return TaskPermit(root,purpose,status,not status["verified_latest"])

def main():
    p=argparse.ArgumentParser(description=__doc__);sp=p.add_subparsers(dest="cmd",required=True)
    c=sp.add_parser("check");c.add_argument("--root",type=Path,default=Path(__file__).resolve().parents[2]);c.add_argument("--offline",action="store_true")
    c=sp.add_parser("stage");c.add_argument("--dest",required=True,type=Path)
    c=sp.add_parser("prepare-activation");c.add_argument("--root",required=True,type=Path);c.add_argument("--bundle",required=True,type=Path);c.add_argument("--new-root",required=True,type=Path);c.add_argument("--backup",required=True,type=Path);c.add_argument("--approved",action="store_true");c.add_argument("--safe-boundary",action="store_true");c.add_argument("--journal",action="append",default=[]);c.add_argument("--host-lock",type=Path)
    a=p.parse_args()
    try:
        if a.cmd=="check":out=check(a.root,a.offline)
        elif a.cmd=="stage":out=stage(a.dest)
        else:out=activation_plan(a.root,a.bundle,a.new_root,a.backup,a.approved,a.safe_boundary,a.journal,a.host_lock)
        print(json.dumps(out,ensure_ascii=False,indent=2));return 0 if a.cmd!="check" or out["verified_latest"] else 2
    except Exception as e:
        print(json.dumps({"status":"blocked","reason":str(e)},ensure_ascii=False));return 2
if __name__=="__main__":sys.exit(main())
