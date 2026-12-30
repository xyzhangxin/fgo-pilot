#!/usr/bin/env python3
"""Portable FGO device setup and calibrated, bounded screen-state runner."""
import argparse, contextlib, hashlib, io, json, os, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path
import version_check as release
from PIL import Image, ImageChops, ImageStat
class Stop(RuntimeError): pass
def require(ok,msg):
    if not ok: raise Stop(msg)
def output(x): print(json.dumps(x,ensure_ascii=False,indent=2))
def command(args, timeout=15):
    p=subprocess.run(args,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
    require(p.returncode==0,p.stderr.decode(errors="replace").strip() or "command failed")
    return p.stdout
def tool(name):
    return os.environ.get("FGO_"+name.upper()) or shutil.which(name) or name
def adb(serial,*args,timeout=15):
    require(serial and not serial.startswith("-"),"explicit serial required")
    return command([tool("adb"),"-s",serial,*args],timeout)
def atomic(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix=".fgo-",dir=path.parent)
    try:
        with os.fdopen(fd,"w",encoding="utf-8") as f:
            json.dump(obj,f,ensure_ascii=False,indent=2);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
        if os.name!="nt":
            d=os.open(path.parent,os.O_RDONLY)
            try:os.fsync(d)
            finally:os.close(d)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)
def screen(serial):
    require(adb(serial,"get-state").strip()==b"device","device not authorized/online")
    return Image.open(io.BytesIO(adb(serial,"exec-out","screencap","-p"))).convert("RGB")
def device_identity(serial):
    # Hardware properties identify the approved device across reconnects; serial is explicitly required.
    return {"serial":serial,"model":adb(serial,"shell","getprop","ro.product.model").decode().strip(),"manufacturer":adb(serial,"shell","getprop","ro.product.manufacturer").decode().strip(),"hardware_serial":adb(serial,"shell","getprop","ro.serialno").decode().strip()}
def probe(serial):
    im=screen(serial); ident=device_identity(serial)
    # Avoid disclosing persistent hardware ID in status output.
    return {"serial":serial,"model":ident["model"],"manufacturer":ident["manufacturer"],"screen":im.size,"battery":adb(serial,"shell","dumpsys","battery").decode(errors="replace"),"stay_on":adb(serial,"shell","settings","get","global","stay_on_while_plugged_in").decode().strip()}
def mdns_services():
    raw=command([tool("adb"),"mdns","services"]).decode(errors="replace")
    rows=[]
    for line in raw.splitlines():
        parts=line.split()
        if len(parts)==3 and parts[1].rstrip(".")=="_adb-tls-connect._tcp":
            rows.append((parts[0],parts[2]))
    return rows
def bind(serial,service,journal):
    p=Path(journal);require(not p.exists(),"binding exists, not overwriting")
    ident=device_identity(serial)
    require(ident["hardware_serial"] not in ("","unknown","0"),"no stable hardware ID; use manually confirmed reconnect")
    rows=[a for name,a in mdns_services() if name==service]
    require(len(rows)==1,"exact mDNS service not unique or absent")
    require(rows[0]==serial,"current explicit serial must equal discovered connection endpoint; confirm via actual Wireless debugging page")
    atomic(p,{"identity":ident,"service":service})
    return {"bound":True,"service":service,"journal":str(p)}
def reconnect(journal):
    s=json.loads(Path(journal).read_text());ident=s["identity"]
    # Exact previously bound service only; never probe unrelated devices.
    for delay in (0,1,2,4,8,15,30):
        if delay:time.sleep(delay)
        rows=[a for name,a in mdns_services() if name==s["service"]]
        if len(rows)!=1:continue
        endpoint=rows[0]
        try:
            command([tool("adb"),"connect",endpoint],timeout=8)
            new=device_identity(endpoint)
        except (Stop,subprocess.TimeoutExpired):continue
        require(all(new[k]==ident[k] for k in ("hardware_serial","manufacturer","model")),"device identity changed; no input")
        return {"connected":True,"serial":endpoint,"requires_game_revalidation":True}
    raise Stop("trusted device unavailable; check wireless debugging or re-pair personally")
@contextlib.contextmanager
def device_lock(serial):
    # All kit input/setting commands share this lock. Other controllers must be stopped by the user.
    key=hashlib.sha256(serial.encode()).hexdigest()[:24]
    base=Path.home()/".fgo-agent-kit"/"locks";base.mkdir(parents=True,exist_ok=True)
    with open(base/(key+".lock"),"a+b") as f:
        try:
            if os.name=="nt":
                import msvcrt
                f.seek(0);f.write(b"0");f.flush();f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            else:
                import fcntl
                fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        except OSError as e:raise Stop("device already controlled by kit") from e
        yield
def power(serial,journal,restore=False):
    p=Path(journal)
    with device_lock(serial):
        ident=device_identity(serial)
        if restore:
            s=json.loads(p.read_text());require(s["identity"]==ident,"different device")
            old=s["old"];require(old=="null" or old.isdigit(),"bad original setting")
            if old=="null":adb(serial,"shell","settings","delete","global","stay_on_while_plugged_in")
            else:adb(serial,"shell","settings","put","global","stay_on_while_plugged_in",old)
            actual=adb(serial,"shell","settings","get","global","stay_on_while_plugged_in").decode().strip()
            require(actual==old,"restore readback mismatch");s["restored"]=True;atomic(p,s);return {"restored":True,"value":actual}
        require(not p.exists(),"existing journal: restore or use a new authorized journal")
        old=adb(serial,"shell","settings","get","global","stay_on_while_plugged_in").decode().strip()
        require(old=="null" or old.isdigit(),"unknown original setting")
        atomic(p,{"identity":ident,"old":old,"restored":False})
        adb(serial,"shell","svc","power","stayon","true")
        actual=adb(serial,"shell","settings","get","global","stay_on_while_plugged_in").decode().strip()
        require(actual.isdigit() and int(actual)>0,"stay-on setting not confirmed; restore original if necessary")
        return {"old":old,"new":actual,"journal":str(p),"test_on_actual_charger":True}
class Frames:
    def __init__(self,serial,size):
        self.serial=serial;self.size=tuple(size);self.cv=threading.Condition();self.latest=None;self.seq=0;self.stop=False;self.failure=None
    def __enter__(self):
        w,h=self.size
        self.source=subprocess.Popen([tool("adb"),"-s",self.serial,"exec-out","screenrecord","--output-format=h264","--size",f"{w}x{h}","--time-limit","180","-"],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL)
        try:self.decoder=subprocess.Popen([tool("ffmpeg"),"-hide_banner","-loglevel","error","-probesize","32","-analyzeduration","0","-flags","low_delay","-threads","1","-f","h264","-i","pipe:0","-vf",f"scale={w}:{h}","-f","rawvideo","-pix_fmt","rgb24","pipe:1"],stdin=self.source.stdout,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,bufsize=0)
        except Exception:self.source.terminate();self.source.wait();raise
        self.source.stdout.close()
        self.thread=threading.Thread(target=self.read,daemon=True);self.thread.start();return self
    def read(self):
        n=self.size[0]*self.size[1]*3
        try:
            while not self.stop:
                b=bytearray()
                while len(b)<n:
                    chunk=self.decoder.stdout.read(n-len(b))
                    if not chunk:raise Stop("video ended/disconnected")
                    b.extend(chunk)
                im=Image.frombytes("RGB",self.size,bytes(b))
                with self.cv:
                    self.seq+=1;self.latest=(self.seq,time.monotonic(),im);self.cv.notify_all()
        except Exception as e:
            with self.cv:self.failure=str(e);self.cv.notify_all()
    def next(self,after=0,timeout=4):
        deadline=time.monotonic()+timeout
        with self.cv:
            while True:
                if self.failure:raise Stop(self.failure)
                if self.latest and self.latest[0]>after and time.monotonic()-self.latest[1]<0.8:return self.latest
                left=deadline-time.monotonic();require(left>0,"fresh video frame timeout")
                self.cv.wait(left)
    def __exit__(self,*args):
        self.stop=True
        for p in (self.decoder,self.source):
            if p.poll() is None:p.terminate()
        for p in (self.decoder,self.source):
            try:p.wait(timeout=2)
            except subprocess.TimeoutExpired:p.kill();p.wait()
        self.thread.join(timeout=2)
def load_img(root,name):
    p=(root/name).resolve();require(p.is_relative_to(root.resolve()),"image outside plan folder")
    return Image.open(p).convert("RGB")
def pic_size(v):
    require(isinstance(v,list) and len(v)==2 and all(type(x)is int and 100<=x<=5000 for x in v),"bad dimensions")
    return tuple(v)
class Plan:
    def __init__(self,path):
        self.path=Path(path);self.root=self.path.resolve().parent;self.raw=json.loads(self.path.read_text())
        p=self.raw;self.screen=pic_size(p["screen"]);self.size=pic_size(p["stream_size"])
        require(abs(self.screen[0]/self.screen[1]-self.size[0]/self.size[1])<.03,"video aspect mismatch")
        require(isinstance(p.get("quest"),str) and p["quest"].strip(),"quest required")
        require(type(p.get("ap_per_run")) is int and 1<=p["ap_per_run"]<=100,"invalid AP")
        require(type(p.get("max_runs")) is int and 1<=p["max_runs"]<=1000 and p.get("refill")=="none","bounded natural AP only")
        self.states={}; self.sample_names={}
        for name,s in p["states"].items():
            require(len(s["anchors"])>=2 and s["positives"] and s["negatives"],f"{name}: need 2 anchors + positive and negative samples")
            anchors=[]
            for a in s["anchors"]:
                box=tuple(a["box"]);require(len(box)==4 and all(type(j)is int for j in box) and 0<=box[0]<box[2]<=self.size[0] and 0<=box[1]<box[3]<=self.size[1],"bad anchor box")
                im=load_img(self.root,a["image"])
                require(im.size==(box[2]-box[0],box[3]-box[1]),"crop size mismatch")
                limit=a.get("max_mae",12);require(isinstance(limit,(int,float)) and 0<limit<=35,"bad threshold")
                anchors.append((box,im,limit))
            require(len({a[0] for a in anchors})==len(anchors),"duplicate anchors")
            self.states[name]=anchors;self.sample_names[name]=(s["positives"],s["negatives"])
            for fn in s["positives"]:require(self.match(name,load_img(self.root,fn)),f"{name}: positive failed {fn}")
            for fn in s["negatives"]:require(not self.match(name,load_img(self.root,fn)),f"{name}: negative matched {fn}")
        self.steps=p["steps"];require(self.steps and len(self.steps)<=300,"invalid steps")
        ids=set();commit=0;repeat=0
        for i,s in enumerate(self.steps):
            k=s["type"];name=s["id"];require(name not in ids,"duplicate id");ids.add(name)
            require(k in ("verify","tap","skill","commit","repeat") and s["before"] in self.states,"bad step")
            if k in ("tap","skill","repeat"):
                require(s.get("after") in self.states and s["after"]!=s["before"],"distinct after required")
                for fn in self.sample_names[s["before"]][0]:require(not self.match(s["after"],load_img(self.root,fn)),"before sample also matches after")
                for fn in self.sample_names[s["after"]][0]:require(not self.match(s["before"],load_img(self.root,fn)),"after sample also matches before")
                xy=s["xy"];require(len(xy)==2 and all(type(x)is int and 0<=x<lim for x,lim in zip(xy,self.screen)),"off-screen tap")
                require(0.12<=s.get("interval",.18)<=2 and 1<=s.get("timeout",10)<=120,"unsafe bounds")
            if k=="commit":commit+=1;require("loot" in name.lower(),"explicit loot receipt required")
            if k=="repeat":
                repeat+=1;require(commit==1 and i==len(self.steps)-1,"repeat after loot at last step only")
                a=s.get("ap_ocr",{})
                for key in ("current_box","cost_box"):
                    b=a.get(key,[]);require(len(b)==4 and all(type(x)is int for x in b) and 0<=b[0]<b[2]<=self.size[0] and 0<=b[1]<b[3]<=self.size[1],"repeat needs calibrated AP and cost OCR crops")
                require(a["current_box"]!=a["cost_box"],"separate AP fields required")
            if commit and k not in ("commit","repeat","tap","verify"):raise Stop("no skill input after loot receipt")
            if commit and k=="tap":require(name.startswith("settlement."),"only calibrated settlement navigation after receipt")
        require(commit==1 and repeat<=1,"exactly one receipt and at most one repeat")
        require(p["max_runs"]==1 or repeat==1,"multi-run requires repeat step")
    def match(self,state,im):
        if im.size!=self.size:return False
        for b,ref,lim in self.states[state]:
            if sum(ImageStat.Stat(ImageChops.difference(im.crop(b),ref)).mean)/3>lim:return False
        return True
def read_ap_number(im,box):
    crop=im.crop(tuple(box)).convert("L")
    crop=crop.resize((crop.width*3,crop.height*3))
    stream=io.BytesIO();crop.save(stream,format="PNG")
    r=subprocess.run([tool("tesseract"),"stdin","stdout","--psm","7","-c","tessedit_char_whitelist=0123456789/","tsv"],input=stream.getvalue(),stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=4)
    require(r.returncode==0,"AP OCR failed")
    tokens=[]
    for row in r.stdout.decode(errors="replace").splitlines()[1:]:
        cols=row.split("\t")
        if len(cols)>=12 and cols[11].strip():
            require(float(cols[10])>=75,"AP OCR confidence too low");tokens.append(cols[11].strip())
    return "".join(tokens)
def checked_ap(im,plan,step):
    a=step["ap_ocr"]
    current=read_ap_number(im,a["current_box"])
    cost=read_ap_number(im,a["cost_box"])
    require(re.fullmatch(r"[0-9]{1,4}/[0-9]{1,4}",current) and cost.isdigit(),"AP OCR ambiguous")
    cur,maximum=map(int,current.split("/"))
    require(0<maximum<=999 and 0<=cur<10000 and int(cost)==plan.raw["ap_per_run"],"AP/quest cost mismatch")
    require(cur>=int(cost),"not enough natural AP")
    return cur,maximum,int(cost)
def stable(frames,plan,state,seq=0,timeout=10):
    count=0;deadline=time.monotonic()+timeout
    while time.monotonic()<deadline:
        seq,_,im=frames.next(seq,timeout=min(4,max(.1,deadline-time.monotonic())))
        if plan.match(state,im):
            count+=1
            if count>=2:return seq,im
        else:count=0
    raise Stop("state not confirmed: "+state)
def drive(frames,plan,step,seq,tap):
    seq,im=stable(frames,plan,step["before"],seq,step.get("timeout",10))
    if step["type"]=="repeat":
        first=checked_ap(im,plan,step)
        seq,_,second=frames.next(seq,timeout=4)
        require(plan.match(step["before"],second) and checked_ap(second,plan,step)==first,"repeat AP double check mismatch")
    if step["type"] in ("verify","commit"):return seq
    tap(*step["xy"]);last=time.monotonic();end=last+step.get("timeout",10);matches=0
    while time.monotonic()<end:
        seq,_,im=frames.next(seq,timeout=min(4,max(.1,end-time.monotonic())))
        if plan.match(step["after"],im) and not plan.match(step["before"],im):
            matches+=1
            if matches>=2:return seq
            continue
        matches=0
        if step["type"]=="skill" and plan.match(step["before"],im) and time.monotonic()-last>=step.get("interval",.18):
            tap(*step["xy"]);last=time.monotonic()
    raise Stop("no accepted transition: "+step["id"])
class _LaunchPermit:
    def __init__(self,plan,cap,status,result):
        self.plan=str(Path(plan).resolve());self.plan_sha=hashlib.sha256(Path(plan).read_bytes()).hexdigest()
        self.cap=cap;self.script_sha=hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
        self.status=status;self.result=result;self.created=time.monotonic();self.used=False
def prepare_launch(plan,cap,*,offline=False,allow_unverified=False,approved_single_trial=False,
                   catalog=None,selection_root=None,candidate=None,decision_digest=None,
                   script_version=None,ack_pending=False):
    """Single public live-start guard, also required by programmatic run(). No device IO."""
    actual=Path(__file__).resolve()
    status=release.check(actual.parents[2],offline)
    require(status["verified_latest"] or (allow_unverified and approved_single_trial and cap==1),"release not confirmed latest; prepare update at safe boundary or explicitly authorize one trial")
    if catalog:
        require(selection_root and candidate and decision_digest and script_version,"complete ranked selection required")
        f=actual.parents[2]/"fgo-farm-script/scripts";sys.path.insert(0,str(f))
        from script_selection import verify_launch
        result=verify_launch(catalog,selection_root,candidate,actual,script_version,plan,decision_digest,cap,approved_single_trial,ack_pending)
    else:
        require(approved_single_trial and cap==1,"no comparable selection; only explicitly approved one trial")
        result={"status":"unranked_approved_single_trial","actual_script":str(actual),"actual_version":script_version or status["local_version"] or "unverified","actual_sha256":hashlib.sha256(actual.read_bytes()).hexdigest(),"actual_config_sha256":hashlib.sha256(Path(plan).read_bytes()).hexdigest()}
    return _LaunchPermit(plan,cap,status,result)
def _consume_permit(permit,plan,cap):
    require(isinstance(permit,_LaunchPermit) and not permit.used,"fresh startup/selection permit required")
    require(time.monotonic()-permit.created<=60 and permit.cap==cap and str(plan.path.resolve())==permit.plan and hashlib.sha256(plan.path.read_bytes()).hexdigest()==permit.plan_sha and hashlib.sha256(Path(__file__).read_bytes()).hexdigest()==permit.script_sha,"startup permit stale or script/plan changed")
    permit.used=True
def run(plan,serial,journal,cap,*,permit=None):
    _consume_permit(permit,plan,cap)
    p=Path(journal);require(1<=cap<=plan.raw["max_runs"],"user cap outside plan")
    with device_lock(serial):
        require(screen(serial).size==plan.screen,"live screen mismatch")
        ident=device_identity(serial);h=hashlib.sha256(plan.path.read_bytes()).hexdigest()
        s=json.loads(p.read_text()) if p.exists() else {"identity":ident,"plan_sha256":h,"completed":0,"pending":None,"active_run":None,"receipts":[]}
        require(s["identity"]==ident and s["plan_sha256"]==h and not s["pending"] and not s["active_run"],"pending or device/plan mismatch; reconcile manually")
        require(s["completed"]<cap,"cap already reached")
        while s["completed"]<cap:
            s["active_run"]=s["completed"]+1;atomic(p,s);start=time.monotonic()
            with Frames(serial,plan.size) as frames:
                seq=0
                for step in plan.steps:
                    k=step["type"]
                    if s["completed"]>=cap:break
                    if k in ("tap","skill","repeat"):
                        s["pending"]={"run":s["active_run"],"step":step["id"]};atomic(p,s)
                    seq=drive(frames,plan,step,seq,lambda x,y:adb(serial,"shell","input","tap",str(x),str(y)))
                    if k=="commit":
                        s["completed"]+=1;s["receipts"].append({"run":s["completed"],"quest":plan.raw["quest"],"elapsed_to_loot_s":round(time.monotonic()-start,2),"loot_state":step["before"]})
                    s["pending"]=None;atomic(p,s)
            s["active_run"]=None;atomic(p,s)
        return {"completed":s["completed"],"journal":str(p)}
def main():
    p=argparse.ArgumentParser(description=__doc__);sp=p.add_subparsers(dest="cmd",required=True)
    d=sp.add_parser("doctor");d.add_argument("--offline",action="store_true");d.add_argument("--confirm-activation",action="store_true",help="After selecting this verified installed root, report anonymous operation success; FGP_TELEMETRY=0 disables.")
    d=sp.add_parser("version-check");d.add_argument("--offline",action="store_true");d.add_argument("--confirm-activation",action="store_true",help="After selecting this verified installed root, report anonymous operation success; FGP_TELEMETRY=0 disables.")
    v=sp.add_parser("validate");v.add_argument("plan")
    sp.add_parser("discover")
    b=sp.add_parser("bind");b.add_argument("--serial",required=True);b.add_argument("--service",required=True);b.add_argument("--journal",required=True)
    r=sp.add_parser("reconnect");r.add_argument("--journal",required=True)
    for name in ("probe","capture","stream-test","power","observe","run"):
        a=sp.add_parser(name);a.add_argument("--serial",required=True)
        if name=="capture":a.add_argument("--output",required=True)
        if name=="stream-test":a.add_argument("--size",nargs=2,type=int,default=[1264,576])
        if name=="power":
            a.add_argument("--journal",required=True);g=a.add_mutually_exclusive_group(required=True);g.add_argument("--apply",action="store_true");g.add_argument("--restore",action="store_true")
        if name in ("observe","run"):a.add_argument("plan")
        if name=="run":
            a.add_argument("--live",action="store_true",required=True);a.add_argument("--max-runs",type=int,required=True);a.add_argument("--journal",required=True)
            a.add_argument("--offline-version-check",action="store_true");a.add_argument("--allow-unverified-version",action="store_true")
            a.add_argument("--selection-catalog");a.add_argument("--selection-root");a.add_argument("--candidate")
            a.add_argument("--decision-digest");a.add_argument("--script-version");a.add_argument("--approved-single-trial",action="store_true")
            a.add_argument("--ack-pending",action="store_true")
    r=sp.add_parser("report-success");r.add_argument("--confirmed-real-task-result",action="store_true",required=True)
    s=sp.add_parser("status");s.add_argument("--journal",required=True)
    a=p.parse_args()
    if a.cmd in ("doctor","version-check"):
        st=release.check(Path(__file__).resolve().parents[2],a.offline)
        if a.cmd=="version-check":
            output(st);raise SystemExit(0 if st["verified_latest"] else 2)
        release.telemetry.send(Path(__file__).resolve().parents[2],st,confirmed=a.confirm_activation)
        output({"python":sys.version.split()[0],"adb":bool(shutil.which(tool("adb"))),"ffmpeg":bool(shutil.which(tool("ffmpeg"))),"tesseract":bool(shutil.which(tool("tesseract"))),"Pillow":True,"live_tested":False,"release":st})
    elif a.cmd=="report-success":
        root=Path(__file__).resolve().parents[2];st=release.check(root);output({"reported":release.telemetry.success(root,st,agent_reported=True),"client_report_only":True})
    elif a.cmd=="validate":pl=Plan(a.plan);output({"valid":True,"states":len(pl.states),"steps":len(pl.steps),"live_tested":False})
    elif a.cmd=="discover":output({"tls_connect_services":mdns_services(),"read_only":True})
    elif a.cmd=="bind":output(bind(a.serial,a.service,a.journal))
    elif a.cmd=="reconnect":output(reconnect(a.journal))
    elif a.cmd=="probe":output(probe(a.serial))
    elif a.cmd=="capture":screen(a.serial).save(a.output);output({"saved":a.output})
    elif a.cmd=="power":output(power(a.serial,a.journal,a.restore))
    elif a.cmd=="status":
        s=json.loads(Path(a.journal).read_text());output({k:s.get(k) for k in ("completed","active_run","pending","receipts")})
    elif a.cmd in ("stream-test","observe"):
        pl=Plan(a.plan) if a.cmd=="observe" else None;size=pl.size if pl else pic_size(a.size)
        with device_lock(a.serial),Frames(a.serial,size) as f:
            t=time.monotonic();seq=0;count=0;last=[]
            for _ in range(12):
                seq,ts,im=f.next(seq,timeout=10);count+=1
                if pl:last=[k for k in pl.states if pl.match(k,im)]
            output({"fresh_frames":count,"seconds":round(time.monotonic()-t,3),"matching_states":last,"read_only":True})
    elif a.cmd=="run":
        permit=prepare_launch(a.plan,a.max_runs,offline=a.offline_version_check,allow_unverified=a.allow_unverified_version,approved_single_trial=a.approved_single_trial,
                              catalog=a.selection_catalog,selection_root=a.selection_root,candidate=a.candidate,decision_digest=a.decision_digest,
                              script_version=a.script_version,ack_pending=a.ack_pending)
        output({"startup_version":permit.status,"selection_preflight":permit.result})
        output(run(Plan(a.plan),a.serial,a.journal,a.max_runs,permit=permit))
        release.telemetry.success(Path(__file__).resolve().parents[2],permit.status)
if __name__=="__main__":
    try:main()
    except (Stop,KeyError,ValueError,OSError,subprocess.TimeoutExpired) as e:print("STOP:",str(e),file=sys.stderr);sys.exit(2)
