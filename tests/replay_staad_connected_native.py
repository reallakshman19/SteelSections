"""Actual source solver + independent STAAD subset parser/same-engine reassembly."""
import argparse,json,time
from pathlib import Path
from ws06_connected_environmental import generate,verify
from core.staad_export import export_staad
from core.solve_api import solve_json
from staad_reference_parser import compare_parsed
p=argparse.ArgumentParser();p.add_argument("--frames",type=int,nargs="+",default=[17,50,167]);p.add_argument("--evidence",type=Path,required=True);a=p.parse_args();a.evidence.mkdir(parents=True,exist_ok=True)
summary=[]
for frames in a.frames:
    d=a.evidence/f"rack-{frames*6}";m,g=generate(frames,d);start=time.monotonic();reply=export_staad(m);export_s=time.monotonic()-start
    (d/"model.std").write_bytes(reply["std_text"].encode("ascii"));(d/"mapping.json").write_text(json.dumps(reply["mapping"],indent=2))
    start=time.monotonic();native=json.loads(solve_json(json.dumps(m)));source_s=time.monotonic()-start
    (d/"source-result.json").write_text(json.dumps(native))
    physical=verify(m,native);start=time.monotonic();receipt=compare_parsed(reply,native);parsed_s=time.monotonic()-start
    receipt.update(export_seconds=export_s,source_solve_seconds=source_s,parsed_reassembly_seconds=parsed_s,source_independent_equilibrium=physical)
    (d/"reconciliation.json").write_text(json.dumps(receipt,indent=2));summary.append(receipt)
    print(frames*6,receipt["scalar_comparisons"],receipt["maximum_absolute_differences"],export_s,source_s,parsed_s,flush=True)
(a.evidence/"summary.json").write_text(json.dumps(summary,indent=2))
