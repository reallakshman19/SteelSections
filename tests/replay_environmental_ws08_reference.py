"""Emit evidence of two actual native scalar witness calculations, no code approval."""
import argparse,json
from pathlib import Path
from test_environmental_ws08_reference_preflight import generate,verify_case,CASE_ROWS
p=argparse.ArgumentParser();p.add_argument("--evidence",type=Path,required=True);args=p.parse_args()
args.evidence.mkdir(parents=True,exist_ok=True)
witnesses=generate();summary=[]
for row in CASE_ROWS:
    witness=witnesses[row[0]];payload,receipt=verify_case(witnesses,*row)
    dest=args.evidence/witness["id"];dest.mkdir(exist_ok=True)
    (dest/"model.json").write_text(json.dumps(witness["model"],indent=2))
    (dest/"actual-result.json").write_text(json.dumps(payload,indent=2))
    (dest/"receipt.json").write_text(json.dumps(receipt,indent=2))
    summary.append(receipt)
(args.evidence/"reference-receipt.json").write_text(json.dumps(summary,indent=2))
print(json.dumps(summary,indent=2))
