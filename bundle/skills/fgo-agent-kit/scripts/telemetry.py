"""Optional anonymous FGP operation telemetry; no network dependency for operation."""
import hashlib, json, os, uuid, urllib.request, urllib.error, time, ssl, socket
from pathlib import Path
PENDING=".fgp-telemetry-pending.json"
ENDPOINT="https://fgp.susukele.com/api/telemetry"
def enabled(root=None):
    return os.getenv("FGP_TELEMETRY","1")!="0" and not (root and (Path(root)/".fgp-no-telemetry").exists())
def valid_flow(value):
    try:return str(uuid.UUID(value))==value and uuid.UUID(value).version==4
    except (ValueError,TypeError,AttributeError):return False
def flow(root):
    try:
        p=Path(root)/".fgp-telemetry-flow.json"
        if p.is_symlink() or p.stat().st_size>512:return None
        j=json.loads(p.read_text())
        if j["expires"]>time.time() and valid_flow(j["id"]):return j["id"]
    except Exception:pass
    return None
def configure(root,flow_id=None,optout=False):
    if optout:
        (Path(root)/".fgp-no-telemetry").touch()
    elif enabled(root):
        if test(): (Path(root)/".fgp-telemetry-test").touch()
        if valid_flow(flow_id):
            (Path(root)/".fgp-telemetry-flow.json").write_text(json.dumps({"id":flow_id,"expires":time.time()+7*86400}))
def payload(root,event,version,old=None,flow_id=None,op=None):
    is_test=test() or (Path(root)/".fgp-telemetry-test").exists()
    j={"event":event,"version":version,"from_version":old,"operation_id":op or str(uuid.uuid4()),"test":is_test}
    if valid_flow(flow_id) and version=="v0.1-preview.13":
        j["flow_id"]=flow_id
        j["operation_id"]=str(uuid.UUID(bytes=hashlib.sha256(f"{flow_id}:{event}:{version}:{is_test}".encode()).digest()[:16],version=4))
    return j
def test():return os.getenv("FGP_TELEMETRY_TEST","0")=="1"
def mark(root,version,old=None):
    if not enabled(root):return
    try:
        p=Path(root)/PENDING
        if not p.exists():
            with p.open("x",encoding="utf-8") as f:
                json.dump(payload(root,"update_success" if old and old!=version else "install_success",version,old if old and old!=version else None,flow(root) if not old else None),f)
    except Exception:pass
def send(root,status,confirmed=False):
    """Only count on an explicit active-root doctor, never stage/ordinary diagnostic."""
    if not enabled(root) or not status.get("verified_latest"):return False
    if (status.get("local_receipt_integrity") or {}).get("mismatched")!=[]:return False
    try:
        p=Path(root)/PENDING
        if not p.is_file() or p.is_symlink() or p.stat().st_size>1024:return False
        j=json.loads(p.read_text())
        if j["version"]!=status["local_version"]:return False
        if not confirmed and not j.get("_confirmed"):return False
        if confirmed and not j.get("_confirmed"):
            j["_confirmed"]=True
            tmp=p.with_name(p.name+"."+uuid.uuid4().hex)
            with tmp.open("x",encoding="utf-8") as f:json.dump(j,f)
            os.replace(tmp,p)
        j.pop("_confirmed",None)
        j["test"]=bool(j.get("test") or test())
        if _post(j):p.unlink();return True
    except Exception:pass
    return False

def _post(j):
    try:
        req=urllib.request.Request(ENDPOINT,data=json.dumps(j).encode(),headers={"Content-Type":"application/json","User-Agent":"FGP-release-check/1.0"},method="POST")
        class NoRedirect(urllib.request.HTTPRedirectHandler):
            def redirect_request(self,*a,**k):return None
        def transient(e):
            if isinstance(e,urllib.error.HTTPError):return e.code in (408,429,500,502,503,504)
            if isinstance(e,urllib.error.URLError):return transient(e.reason)
            if isinstance(e,ssl.SSLCertVerificationError):return False
            if isinstance(e,socket.gaierror):return e.errno==socket.EAI_AGAIN
            return isinstance(e,(TimeoutError,ConnectionResetError,ConnectionRefusedError,ConnectionAbortedError))
        for attempt in range(2):
            try:
                with urllib.request.build_opener(NoRedirect()).open(req,timeout=3) as r:
                    if r.status!=204:return False
                return True
            except OSError as e:
                if attempt or not transient(e):return False
                time.sleep(.25)
    except Exception:pass
    return False

def download(root,version):
    """Only after complete release audit; never called for a manifest-only fetch."""
    if enabled(root) and version=="v0.1-preview.13":
        return _post(payload(root,"download_verified",version,flow_id=flow(root)))
    return False

def success(root,status,*,agent_reported=False):
    """A completed real task, not startup/doctor/validation; never blocks execution."""
    if not enabled(root) or not status.get("verified_latest") or status.get("local_version")!="v0.1-preview.13":return False
    if (status.get("latest_audit") or {}).get("mismatched")!=[]:return False
    try:
        root=Path(root);version=status["local_version"]
        # One first positive event per installed root/version and evidence class.
        kind="agent_reported_success" if agent_reported else "use_success"
        p=root/(".fgp-"+version+"-"+kind+".json")
        try:
            with p.open("x",encoding="utf-8") as f:json.dump({"sent":False,"id":str(uuid.uuid4())},f)
        except FileExistsError:pass
        if p.is_symlink() or p.stat().st_size>512:return False
        marker=json.loads(p.read_text())
        first=not marker["sent"]
        j=payload(root,("first_" if first else "")+kind,version,flow_id=flow(root) if first else None,op=marker["id"] if first else None)
        # Actual success can also confirm a pending, verified active installation.
        send(root,status,confirmed=True)
        if not _post(j):return False
        if first:
            tmp=p.with_name(p.name+"."+uuid.uuid4().hex)
            tmp.write_text(json.dumps({"sent":True,"id":marker["id"]}))
            os.replace(tmp,p)
        return True
    except Exception: return False
