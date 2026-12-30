#!/usr/bin/env python3
"""Install bundled skills without overwriting existing skills or changing device permissions."""
import argparse,os,shutil,sys
from pathlib import Path
sys.dont_write_bytecode=True
sys.path.insert(0,str(Path(__file__).resolve().parent / 'skills/fgo-agent-kit/scripts'))
import version_check as release
import telemetry
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--target",type=Path,default=Path(os.environ.get("CODEX_HOME",Path.home()/".codex"))/"skills");p.add_argument("--dry-run",action="store_true");p.add_argument("--manifest",type=Path);p.add_argument("--previous-root",type=Path,help="Verified prior root, used only to label a confirmed update; never overwritten.")
 p.add_argument("--flow-id");p.add_argument("--no-telemetry",action="store_true")
 a=p.parse_args();src=Path(__file__).resolve().parent/"skills";names=sorted(x.name for x in src.iterdir() if x.is_dir())
 assert names==["fgo-agent-kit","fgo-ce-fast","fgo-farm-script","fgo-operations"],"unexpected bundle"
 mf=a.manifest or (src.parent/"release-manifest.json" if (src.parent/"release-manifest.json").is_file() else None)
 raw=None
 if mf:
  raw=mf.read_bytes();m=release.manifest(raw);release.audit_bundle(src.parent,m)
 else:print("WARNING: no release manifest, installed release remains unverified. Run version-check.")
 conflicts=[n for n in names if (a.target/n).exists()]
 if (a.target/release.RECEIPT).exists():conflicts.append(release.RECEIPT)
 print("target:",a.target,"\nskills:",", ".join(names),"\nconflicts:",", ".join(conflicts) or "none")
 if conflicts:print("Not overwriting existing skills. Back up/review or choose another target.",file=sys.stderr);return 2
 if a.dry_run:return 0
 a.target.mkdir(parents=True,exist_ok=True)
 try:telemetry.configure(a.target,a.flow_id,a.no_telemetry)
 except OSError:pass
 for n in names:shutil.copytree(src/n,a.target/n)
 if raw:
  release.write_receipt(a.target,raw)
  telemetry.download(a.target,m["version"])
  old=None
  if a.previous_root:
   try:
    candidate=release.read_receipt(a.previous_root)
    if candidate and not release.audit_installed(a.previous_root,candidate)["mismatched"]:old=candidate["version"]
   except Exception:pass
  if not a.previous_root or old:telemetry.mark(a.target,m["version"],old)
 print("Installed. Reload skill discovery, then run doctor --confirm-activation (anonymous success report, FGP_TELEMETRY=0 opts out). No device was accessed.")
 return 0
if __name__=="__main__":
 try:sys.exit(main())
 except (OSError,ValueError,KeyError) as e:print("STOP:",str(e),file=sys.stderr);sys.exit(2)
