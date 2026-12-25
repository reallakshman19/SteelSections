"""Immutable source-derived benchmark models and reviewed recipe metadata."""
from pathlib import Path
import hashlib,json

DATA=Path(__file__).resolve().parents[1]/"data"
def catalogue():
    return json.loads((DATA/"industrial_benchmarks_r01.json").read_bytes())

def model_download(case_id):
    case=next((c for c in catalogue()["cases"] if c["id"]==case_id),None)
    if case is None:raise ValueError("Unknown industrial benchmark")
    # Fixed bundled path only. Check source identity and explicitly excluded civil records.
    src=(DATA/case["source"]).read_bytes()
    if hashlib.sha256(src).hexdigest()!=case["source_sha256"]:raise ValueError("Industrial source checksum mismatch")
    source=json.loads(src);expected=[f["id"] for f in source["foundations"]]
    if expected!=case["excluded_foundations"]:raise ValueError("Industrial foundation exclusion mismatch")
    source["foundations"]=[]
    for support in source["supports"]:support["foundation_id"]=None
    raw=(DATA/case["model_path"]).read_bytes()
    digest=hashlib.sha256(raw).hexdigest()
    if digest!=case["model_sha256"] or json.loads(raw)!=source:raise ValueError("Industrial frame-only model checksum/projection mismatch")
    return {"case_id":case_id,"filename":Path(case["model_path"]).name,"sha256":digest,"model_json":raw.decode("utf-8"),"scope":case["scope"],
            "status":"PUBLIC_REVIEW_FIXTURE_NOT_CURRENT_PROJECT"}
