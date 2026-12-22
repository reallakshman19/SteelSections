"""Produce measured independent force-balance and cross-runtime fixture receipts."""
import json, pathlib, time
from dataclasses import asdict
from test_ps01_contract import case,equilibrium_rows
from core.frame_solver import SUPPORT_TYPES,build_and_solve
from core.solve_api import solve_json
out=pathlib.Path("../evidence")
rows=[]
for typ in SUPPORT_TYPES:
 for rot in (False,True):
  for v in (0,1,2):
   inp=case(typ,rot,v)
   rows.extend(equilibrium_rows(inp,build_and_solve(inp)))
(out/"equilibrium-results.json").write_text(json.dumps(rows,indent=2))
cases=[case(t,i%2==1,i%3) for i,t in enumerate(SUPPORT_TYPES)]+[case("L-Type",True,1)]
payloads=[{"schema":"steel-sections/analysis-v1","input":asdict(i)} for i in cases]
(out/"worker-inputs.json").write_text(json.dumps(payloads,indent=2))
native=[]
for p in payloads:
 t=time.perf_counter(); result=json.loads(solve_json(json.dumps(p)))
 native.append({"elapsed_s":time.perf_counter()-t,"answer":result})
(out/"native-results.json").write_text(json.dumps(native))
print("equilibrium",len(rows),"max force",max(r["force_residual_max"] for r in rows),"max moment",max(r["moment_residual_max"] for r in rows))
