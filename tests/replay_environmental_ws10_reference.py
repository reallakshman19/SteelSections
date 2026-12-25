"""Emit actual bounded source reference transfer receipts; no code qualification."""
import argparse,json
from pathlib import Path
from test_environmental_ws10_reference_preflight import generate,verify_case,IDS
p=argparse.ArgumentParser();p.add_argument("--evidence",type=Path,required=True);args=p.parse_args()
args.evidence.mkdir(parents=True,exist_ok=True);ws=generate();summary=[]
for i,id in enumerate(IDS):
    payload,receipt=verify_case(ws,i);d=args.evidence/id;d.mkdir(exist_ok=True)
    (d/"model.json").write_text(json.dumps(ws[i]["model"],indent=2))
    (d/"actual-result.json").write_text(json.dumps(payload,indent=2))
    (d/"receipt.json").write_text(json.dumps(receipt,indent=2))
    summary.append(receipt)
(args.evidence/"reference-receipt.json").write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
