"""Repeat connected rack solve with isolated process peak RSS.
Linux ru_maxrss is KiB. Timing covers solve_json + JSON parse, not imports.
Warm repeats retain interpreter; peak RSS is cumulative within that process.
"""
import argparse,json,os,resource,statistics,subprocess,sys,time
from pathlib import Path
from ir05_connected_racks import connected_rack,verify,connected_axial_reference,verify_axial_reference

def run_worker(frames,count,dest):
    from core.solve_api import solve_json
    model=connected_rack(frames);raw=json.dumps(model)
    dest.mkdir(parents=True,exist_ok=True);(dest/"model.json").write_text(raw)
    rows=[]
    for i in range(count):
        start=time.monotonic()
        out=json.loads(solve_json(raw));elapsed=time.monotonic()-start
        row=verify(model,out["result"]);row.update(repetition=i+1,elapsed_seconds=elapsed,input_sha256=out["input_sha256"],process_peak_rss_kib=resource.getrusage(resource.RUSAGE_SELF).ru_maxrss)
        if rows:assert row["input_sha256"]==rows[0]["input_sha256"]
        rows.append(row)
        if i==0:(dest/"result.json").write_text(json.dumps(out))
        print(frames*6,i+1,elapsed,row["process_peak_rss_kib"],row["status"],flush=True)
    (dest/"receipt.json").write_text(json.dumps(rows,indent=2))

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--evidence",type=Path,required=True)
    p.add_argument("--frames",nargs="+",type=int,default=[17,50,167])
    p.add_argument("--cold-repetitions",type=int,default=2)
    p.add_argument("--warm-repetitions",type=int,default=2)
    p.add_argument("--worker",action="store_true");a=p.parse_args()
    assert sys.platform.startswith("linux"),"RSS units measured on Linux"
    assert a.cold_repetitions>=1 and a.warm_repetitions>=0
    if a.worker:run_worker(a.frames[0],a.warm_repetitions,a.evidence);return
    a.evidence.mkdir(parents=True,exist_ok=True);summary=[]
    env=dict(os.environ,OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1")
    for frames in a.frames:
        cold=[];warm=[]
        for i in range(a.cold_repetitions):
            dest=a.evidence/f"rack-{frames*6}"/f"cold-{i+1}"
            count=a.warm_repetitions+1 if i==0 else 1
            subprocess.run([sys.executable,__file__,"--worker","--frames",str(frames),"--warm-repetitions",str(count),"--evidence",str(dest)],env=env,check=True)
            rows=json.loads((dest/"receipt.json").read_text());cold.append(rows[0]);warm.extend(rows[1:])
        assert len({r["input_sha256"] for r in cold+warm})==1
        summary.append({"nodes":frames*6,"cold":cold,"warm":warm,"cold_median_seconds":statistics.median(r["elapsed_seconds"] for r in cold),"warm_median_seconds":statistics.median(r["elapsed_seconds"] for r in warm) if warm else None,"max_process_peak_rss_kib":max(r["process_peak_rss_kib"] for r in cold+warm)})
    from core.solve_api import solve_json
    axial=connected_axial_reference();out=json.loads(solve_json(json.dumps(axial)))
    (a.evidence/"axial-model.json").write_text(json.dumps(axial));(a.evidence/"axial-result.json").write_text(json.dumps(out))
    (a.evidence/"connected-native-receipt.json").write_text(json.dumps({"memory_basis":"Linux process peak RSS KiB; warm samples cumulative within process","timing_basis":"solve_json + JSON parse, Python imports excluded; not an SLA","results":summary,"axial_reference":verify_axial_reference(axial,out["result"]),"engineering_qualification":False},indent=2))
if __name__=="__main__":main()
