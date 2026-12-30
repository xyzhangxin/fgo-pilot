#!/usr/bin/env python3
"""Read-only candidate selector. Never launches a script or accesses a device."""
import argparse,hashlib,json,math,os,re,statistics,sys,time
from pathlib import Path
STAGES=("support","loading","skills","attack_cards","np_transition","settlement")
CONTEXT_KEYS={"region","quest_id","phase","difficulty","mechanism_fingerprint","team_fingerprint","ce_fingerprint","support_policy","device_stream_profile","game_speed","resource_policy","boundary","turn_goal"}
HEX=re.compile(r"[0-9a-f]{64}")
def need(ok,msg):
 if not ok:raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def digest(obj):return sha(json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=False).encode())
def context(x):
 need(isinstance(x,dict) and set(x)==CONTEXT_KEYS,"exact comparison context required")
 need(x["region"] in ("CN","JP","NA","TW","KR"),"region required")
 need(x["boundary"] in ("support_list","support_confirm"),"same-node boundary required")
 need(type(x["turn_goal"]) is int and 1<=x["turn_goal"]<=30,"target turn count required")
 for k in CONTEXT_KEYS-{"turn_goal"}:need(isinstance(x[k],str) and x[k].strip(),"missing context "+k)
 return x
def local(root,rel):
 need(isinstance(rel,str) and rel and not Path(rel).is_absolute(),"local relative path required")
 p=Path(root).resolve();parts=Path(rel).parts;need(all(x not in (".","..") for x in parts),"path traversal")
 for part in parts:
  p=p/part;need(not p.is_symlink(),"symlink path rejected")
 need(p.is_file(),"missing local evidence/file "+rel)
 return p
def verified(root,ref,limit=32*1024*1024):
 need(isinstance(ref,dict) and isinstance(ref.get("sha256"),str) and HEX.fullmatch(ref["sha256"]),"reference hash missing")
 p=local(root,ref.get("path"));need(p.stat().st_size<=limit,"file too large")
 data=p.read_bytes();need(sha(data)==ref["sha256"],"hash mismatch "+ref["path"]);return p,data
def identity(root,c):
 need(isinstance(c.get("id"),str) and c["id"] and isinstance(c.get("version"),str) and c["version"],"candidate id and version required")
 path,_=verified(root,c["script"]);r={"id":c["id"],"version":c["version"],"script":str(path.resolve()),"script_sha256":c["script"]["sha256"]}
 if c.get("config") is not None:
  q,_=verified(root,c["config"]);r.update(config=str(q.resolve()),config_sha256=c["config"]["sha256"])
 else:r.update(config=None,config_sha256=None)
 return r
def stats(nums):
 return {"n":len(nums),"p50_s":round(statistics.median(nums),3),"p90_s":round(sorted(nums)[math.ceil(.9*len(nums))-1],3),"min_s":round(min(nums),3),"max_s":round(max(nums),3)}
def evaluate_attempt(raw,ctx,ident,index,synthetic=False):
 rows=[json.loads(x) for x in raw.decode().splitlines() if x.strip()]
 need(len(rows)>=2 and len(rows)<=50000,"invalid event count")
 a,z=rows[0],rows[-1]
 need(a.get("event")=="benchmark_start" and z.get("event") in ("benchmark_end","benchmark_stopped"),"start/end evidence missing")
 need(a.get("schema")=="fgp.benchmark.v1" and a.get("attempt")==index and type(a.get("attempt")) is int,"first-three attempt ordering missing")
 need(isinstance(a.get("run_id"),str) and a["run_id"] and z.get("run_id")==a["run_id"],"run identity mismatch")
 need(a.get("source_kind")==("synthetic" if synthetic else "actual"),"actual evidence required")
 need(a.get("context")==ctx and a.get("candidate_id")==ident["id"] and a.get("script_version")==ident["version"] and a.get("script_sha256")==ident["script_sha256"] and a.get("config_sha256")==ident["config_sha256"],"recorded context or script identity mismatch")
 need(all(type(r.get("monotonic_ns")) is int and r["monotonic_ns"]>=0 for r in rows),"monotonic event timestamps required")
 t=[r["monotonic_ns"] for r in rows];need(all(x<=y for x,y in zip(t,t[1:])) and t[-1]>t[0],"invalid event chronology")
 held=None;st={};notes=[];exception=False
 for e in rows[1:-1]:
  event=e.get("event")
  if event=="stage_begin":
   name=e.get("stage");need(name in STAGES and held is None,"unknown/overlapping stage");held=(name,e["monotonic_ns"])
  elif event=="stage_end":
   need(held is not None and held[0]==e.get("stage"),"stage mismatch")
   st[held[0]]=st.get(held[0],0)+(e["monotonic_ns"]-held[1])/1e9;held=None
  elif event in ("manual_wait","refill","exception","reconnect_failure","retry_uncertain"):notes.append(event)
  elif event in ("benchmark_start","benchmark_end","benchmark_stopped"):raise ValueError("duplicate boundary")
 need(held is None,"unfinished phase")
 whole=(t[-1]-t[0])/1e9
 complete=(a.get("boundary")==ctx["boundary"] and z.get("boundary")==ctx["boundary"] and a.get("boundary_verified") is True and z.get("boundary_verified") is True)
 success=z.get("event")=="benchmark_end" and z.get("clear_verified") is True and z.get("turns")==ctx["turn_goal"]
 if not complete:notes.append("incomplete_cycle")
 if not success:notes.append("not_verified_target_turn_clear")
 if set(st)!=set(STAGES):notes.append("missing_stage_evidence")
 # Require explicit separate waits, even zero. Exclude any run with manual/refill/abnormal wait rather than subtracting guesses.
 waits={}
 for k in ("manual_wait_ns","refill_ns","exception_ns"):
  v=z.get(k)
  if type(v) is not int or v<0 or v>t[-1]-t[0]:notes.append("missing_or_invalid_"+k)
  else:
   waits[k]=v/1e9
   if v:notes.append(k)
 return {"attempt":index,"run_id":a["run_id"],"whole_seconds":round(whole,3),"stages_s":{k:round(v,3) for k,v in st.items()},"waits_s":waits,
         "unassigned_s":round(max(0,whole-sum(st.values())),3),"complete":complete,"target_turn_verified":success,"comparable":not notes,"notes":sorted(set(notes))}
def compare(catalog_path,root,synthetic=False):
 raw=Path(catalog_path).read_bytes();need(len(raw)<=2*1024*1024,"catalog too large");cat=json.loads(raw)
 need(cat.get("schema")=="fgp.candidates.v1","invalid catalog schema");ctx=context(cat.get("context"))
 entries=cat.get("candidates");need(isinstance(entries,list) and 1<=len(entries)<=50,"invalid candidate count")
 seen=set();all_ids=set();rank=[];pending=[];incompatible=[];results=[]
 for c in entries:
  cid=c.get("id");need(isinstance(cid,str) and cid and cid not in seen,"duplicate candidate");seen.add(cid)
  try:
   if context(c.get("context"))!=ctx:
    incompatible.append({"id":cid,"reason":"context mismatch"});continue
   ident=identity(root,c);attempts=c.get("attempts",[]);need(isinstance(attempts,list),"attempts required")
   # Do not replace failed/incomplete initial samples with later successes.
   first=attempts[:3];summary=[];reasons=[]
   if len(first)<3:reasons.append("fewer_than_three_initial_attempts")
   for i,ref in enumerate(first,1):
    try:
     _,e=verified(root,ref);r=evaluate_attempt(e,ctx,ident,i,synthetic)
     need(r["run_id"] not in all_ids,"duplicate run evidence across candidates");all_ids.add(r["run_id"])
     summary.append(r)
     if not r["comparable"]:reasons.extend(r["notes"])
    except (OSError,ValueError,KeyError,TypeError,UnicodeError) as ex:
     summary.append({"attempt":i,"comparable":False,"notes":[str(ex)]});reasons.append("invalid_attempt_evidence")
   result={**ident,"attempts":summary,"reasons":sorted(set(reasons))};results.append(result)
   if not reasons and len(summary)==3 and all(x["comparable"] for x in summary):
    result["metrics"]={"whole":stats([x["whole_seconds"] for x in summary]),"stages":{k:stats([x["stages_s"][k] for x in summary]) for k in STAGES},"unassigned":stats([x["unassigned_s"] for x in summary])}
    rank.append(result)
   else:pending.append(result)
  except (OSError,ValueError,KeyError,TypeError) as ex:
   incompatible.append({"id":cid,"reason":str(ex)})
 rank.sort(key=lambda r:(r["metrics"]["whole"]["p50_s"],r["metrics"]["whole"]["p90_s"],r["id"]))
 winner=rank[0]["id"] if rank else None
 result={"schema":"fgp.selection.v1","context":ctx,"catalog_sha256":sha(raw),"mode":"simulation_only" if synthetic else "actual",
         "status":"ranked_pending_others" if winner and pending else "only_verified_candidate" if winner and len(rank)==1 else "ranked" if winner else "needs_approved_single_trial" if pending else "no_compatible_candidate",
         "winner":winner,"ranking":[r["id"] for r in rank],"pending":[r["id"] for r in pending],"incompatible":incompatible,"candidates":results}
 result["decision_digest"]=digest(result)
 return result
def verify_launch(catalog_path,root,candidate,script,version,config,decision_digest,cap,approved_single_trial=False,ack_pending=False):
 r=compare(catalog_path,root)
 need(r["decision_digest"]==decision_digest,"catalog/evidence changed; recompare")
 row=next((x for x in r["candidates"] if x["id"]==candidate),None);need(row is not None,"candidate incompatible or unavailable")
 need(Path(script).resolve()==Path(row["script"]) and version==row["version"] and sha(Path(script).read_bytes())==row["script_sha256"],"actual script path/version/hash mismatch")
 if row["config"] is not None:
  need(config and Path(config).resolve()==Path(row["config"]) and sha(Path(config).read_bytes())==row["config_sha256"],"actual config path/hash mismatch")
 else:need(config is None,"unreviewed actual config")
 need(type(cap) is int and cap>=1,"run cap required")
 if r["winner"] is None or candidate!=r["winner"]:
  need(approved_single_trial and cap==1 and candidate in r["pending"],"unranked or slower candidate; approved single trial only")
 else:
  need(not r["pending"] or cap==1 or ack_pending,"other compatible candidates pending; acknowledge provisional ranking before bulk")
 return {"verified":True,"candidate":candidate,"actual_script":row["script"],"actual_version":version,"actual_sha256":row["script_sha256"],"actual_config_sha256":row["config_sha256"],"run_cap":cap,"selection_status":r["status"],"decision_digest":r["decision_digest"],"executed":False}
class BenchmarkWriter:
 """Host calls these only when actual state evidence exists. Local append-only events;
 no game control. Keep one file per attempt; never overwrite or fabricate missing boundaries."""
 def __init__(self,path,ctx,ident,attempt,run_id,synthetic=False):
  self.path=Path(path);self.ctx=context(ctx);need(type(attempt) is int and attempt>=1 and isinstance(run_id,str) and run_id,"attempt identity required")
  self.run_id=run_id;self.done=False;self.last=-1
  self.path.parent.mkdir(parents=True,exist_ok=True)
  self.f=self.path.open("x",encoding="utf-8")
  self.meta={"schema":"fgp.benchmark.v1","source_kind":"synthetic" if synthetic else "actual","attempt":attempt,"run_id":run_id,"context":ctx,"candidate_id":ident["id"],"script_version":ident["version"],"script_sha256":ident["script_sha256"],"config_sha256":ident.get("config_sha256")}
 def _append(self,event,now_ns=None,**fields):
  need(not self.done,"attempt closed");t=time.monotonic_ns() if now_ns is None else now_ns
  need(type(t) is int and t>=self.last and t>=0,"invalid event time");self.last=t
  row={"event":event,"monotonic_ns":t,"run_id":self.run_id,**fields}
  self.f.write(json.dumps(row,ensure_ascii=False)+"\n");self.f.flush();os.fsync(self.f.fileno())
 def begin(self,boundary_verified,now_ns=None):
  need(self.last==-1,"duplicate attempt start")
  self._append("benchmark_start",now_ns,**self.meta,boundary=self.ctx["boundary"],boundary_verified=boundary_verified is True)
 def stage(self,name,begin,now_ns=None):
  need(self.last>=0 and name in STAGES,"invalid stage")
  self._append("stage_begin" if begin else "stage_end",now_ns,stage=name)
 def note(self,name,now_ns=None):
  need(self.last>=0 and name in ("manual_wait","refill","exception","reconnect_failure","retry_uncertain"),"invalid note")
  self._append(name,now_ns)
 def end(self,boundary_verified,clear_verified,turns,manual_wait_ns,refill_ns,exception_ns,stopped=False,now_ns=None):
  need(self.last>=0,"no attempt start")
  self._append("benchmark_stopped" if stopped else "benchmark_end",now_ns,boundary=self.ctx["boundary"] if boundary_verified else None,boundary_verified=boundary_verified is True,clear_verified=clear_verified is True,turns=turns,manual_wait_ns=manual_wait_ns,refill_ns=refill_ns,exception_ns=exception_ns)
  self.done=True;self.f.close()
  return {"path":str(self.path),"sha256":sha(self.path.read_bytes())}
 def close_partial(self):
  if not self.f.closed:self.f.close()
def main():
 p=argparse.ArgumentParser(description=__doc__);sp=p.add_subparsers(dest="cmd",required=True)
 c=sp.add_parser("compare");c.add_argument("catalog");c.add_argument("--root",required=True);c.add_argument("--synthetic",action="store_true")
 c=sp.add_parser("verify-launch");c.add_argument("catalog");c.add_argument("--root",required=True);c.add_argument("--candidate",required=True);c.add_argument("--script",required=True);c.add_argument("--version",required=True);c.add_argument("--config");c.add_argument("--decision-digest",required=True);c.add_argument("--cap",required=True,type=int);c.add_argument("--approved-single-trial",action="store_true");c.add_argument("--ack-pending",action="store_true")
 a=p.parse_args()
 try:
  out=compare(a.catalog,a.root,a.synthetic) if a.cmd=="compare" else verify_launch(a.catalog,a.root,a.candidate,a.script,a.version,a.config,a.decision_digest,a.cap,a.approved_single_trial,a.ack_pending)
  print(json.dumps(out,ensure_ascii=False,indent=2));return 0
 except Exception as e:
  print(json.dumps({"status":"blocked","reason":str(e)},ensure_ascii=False));return 2
if __name__=="__main__":sys.exit(main())
