"""Compare normalized external STAAD exports against the independent reference.

CSV: kind,case,id,end,component,value; kind=reaction/displacement/member_end,
end=i/j only for member_end, IDs from .std. Force kN, moment kNm, translation m,
rotation rad; reaction support-on-structure, ends nodal resisting actions
in deck local axes. A separate metadata JSON binds deck, raw report and CSV
identity. Normalization is not a licensed execution or a STAAD parser.
"""
import argparse
import csv
import hashlib
import json
import math
from pathlib import Path

COMP={"reaction":("FX","FY","FZ","MX","MY","MZ"),"displacement":("DX","DY","DZ","RX","RY","RZ"),"member_end":("FX","FY","FZ","MX","MY","MZ")}
def sha(path):return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def flatten(reference):
    expected={}
    for case,obj in reference["expected_independent"].items():
        for kind,name,ids in (("reaction","reactions",reference["node_ids"]),("displacement","displacements_m_rad",reference["node_ids"]),("member_end","member_end_actions_local",reference["member_ids"])):
            for key,values in obj[name].items():
                for i,value in enumerate(values):
                    expected[(kind,str(case),str(ids[key]),("i" if i<6 else "j") if kind=="member_end" else "",COMP[kind][i%6])]=value
    return expected

def compare(reference,csv_path,tol,rtol):
    if not all(math.isfinite(x) and x>=0 for x in (rtol,*tol.values())):raise ValueError("Invalid comparison tolerance")
    expected=flatten(reference);observed={}
    with open(csv_path,newline="") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=["kind","case","id","end","component","value"]:raise ValueError("Unexpected export CSV schema")
        for row in reader:
            k=tuple(row[x] for x in reader.fieldnames[:-1])
            if k in observed:raise ValueError("Duplicate action: "+str(k))
            v=float(row["value"])
            if not math.isfinite(v):raise ValueError("Nonfinite action: "+str(k))
            observed[k]=v
    missing=sorted(set(expected)-set(observed));extra=sorted(set(observed)-set(expected))
    errors=[];maxima={k:0. for k in tol};counts={k:0 for k in tol}
    for k in expected.keys()&observed.keys():
        kind,_,_,_,component=k
        unit=("m" if component[0]=="D" else "rad") if kind=="displacement" else ("kN" if component[0]=="F" else "kNm")
        a,b=expected[k],observed[k];d=abs(a-b);maxima[unit]=max(maxima[unit],d);counts[unit]+=1
        if d>max(tol[unit],rtol*abs(a)):errors.append({"key":k,"expected":a,"observed":b,"abs_delta":d,"unit":unit})
    return {"status":"PASS" if not (missing or extra or errors) else "FAIL","expected_rows":len(expected),
            "actual_rows":len(observed),"missing":missing,"extra":extra,"differences":errors,"counts_by_unit":counts,"max_absolute_by_unit":maxima,
            "absolute_tolerance":tol,"relative_tolerance":rtol}

def run(deck,oracle,normalized,raw,metadata,tol,rtol):
    meta=json.loads(Path(metadata).read_text())
    if meta.get("solver")!="STAAD.Pro" or not meta.get("solver_version") or not meta.get("export_basis")=="kN,kNm,m,rad;support_on_structure;local_nodal_end_i_j":
        raise ValueError("Explicit licensed solver/version and normalized basis required")
    for key,path in (("deck_sha256",deck),("normalized_sha256",normalized),("raw_report_sha256",raw)):
        if meta.get(key)!=sha(path):raise ValueError("Export identity mismatch: "+key)
    ref=json.loads(Path(oracle).read_text())
    if ref.get("deck_sha256")!=sha(deck):raise ValueError("Reference does not belong to deck")
    return {"comparison":compare(ref,normalized,tol,rtol),"metadata":meta,
            "verification":"Normalized action comparison only; verify raw report provenance, actual solver execution and axes independently."}
if __name__=="__main__":
    p=argparse.ArgumentParser()
    for k in ("deck","oracle","normalized","raw","metadata","out"):p.add_argument("--"+k,required=True)
    for k in ("kn","knm","m","rad","relative"):p.add_argument("--"+k,type=float,required=True)
    a=p.parse_args();result=run(a.deck,a.oracle,a.normalized,a.raw,a.metadata,{"kN":a.kn,"kNm":a.knm,"m":a.m,"rad":a.rad},a.relative)
    Path(a.out).write_text(json.dumps(result,indent=2))
    raise SystemExit(0 if result["comparison"]["status"]=="PASS" else 1)
