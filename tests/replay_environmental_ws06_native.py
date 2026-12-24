"""Actual connected rack generation and independent native static resultants."""
import argparse,json,time,resource,hashlib
from pathlib import Path
from ws06_connected_environmental import generate,verify
from core.solve_api import solve_json
p=argparse.ArgumentParser();p.add_argument("--frames",type=int,nargs="+",default=[17,50,167]);p.add_argument("--evidence",type=Path,required=True);p.add_argument("--repeat",type=int,default=1);a=p.parse_args()
summary=[]
for frames in a.frames:
 dest=a.evidence/f"rack-{frames*6}";m,g=generate(frames,dest);runs=[]
 for i in range(a.repeat):
  t=time.monotonic();raw=solve_json(json.dumps(m));elapsed=time.monotonic()-t;payload=json.loads(raw);r=verify(m,payload);r.update(solve_elapsed_seconds=elapsed,peak_process_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss,full_json_sha256=hashlib.sha256(raw.encode()).hexdigest(),full_json_bytes=len(raw.encode()),repetition=i+1)
  if runs:assert r["input_sha256"]==runs[0]["input_sha256"]
  runs.append(r);(dest/f"actual-result-{i+1}.json").write_text(raw);print(frames*6,i+1,elapsed,len(raw),r["status"],flush=True)
 summary.append({"generation":g,"samples":runs});(dest/"receipt.json").write_text(json.dumps(summary[-1],indent=2))
(a.evidence/"environmental-connected-native-receipt.json").write_text(json.dumps({"results":summary,"memory_basis":"Linux process peak RSS KiB, cumulative in this single interpreter; no SLA","qualification":"synthetic connected static only"},indent=2))
