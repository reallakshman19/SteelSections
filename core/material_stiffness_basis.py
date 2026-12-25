"""Explicit, non-mutating material stiffness provenance for Workbench."""
from pathlib import Path
import json
import math
import hashlib

DATA=json.loads((Path(__file__).resolve().parent.parent/"data"/"material_stiffness_reference.json").read_text())
KEY="elastic_modulus_basis"

def stiffness_receipt(model):
    actual=model.analysis.elastic_modulus_mpa
    ref=DATA["references"].get(model.code_basis)
    nominal=None if ref is None else ref["E_mpa"]
    source=model.metadata.get(KEY)
    mode=source.get("mode") if isinstance(source,dict) else None
    current=(isinstance(source,dict) and source.get("code_basis")==model.code_basis and
             type(source.get("E_mpa")) in (int,float) and math.isclose(source["E_mpa"],actual,rel_tol=1e-12) and
             mode in ("ACCEPTED_REFERENCE","PROJECT_OVERRIDE","RETAINED_EXISTING"))
    if current and mode=="ACCEPTED_REFERENCE":
        current=ref is not None and math.isclose(actual,nominal,rel_tol=1e-12) and source.get("source")==ref["source"]
    status="REVIEW_REFERENCE_ACCEPTED" if current and mode=="ACCEPTED_REFERENCE" else "REVIEW_PROJECT_OVERRIDE" if current and mode=="PROJECT_OVERRIDE" else "REVIEW_RETAINED_EXISTING" if current else "NOT_EVALUATED_STALE" if source is not None else "NOT_EVALUATED_UNDECLARED"
    reference_sha256=hashlib.sha256(json.dumps(ref,sort_keys=True,separators=(",",":")).encode()).hexdigest() if ref else None
    return {"status":status,"actual_E_mpa":actual,"code_basis":model.code_basis,"reference":ref,"reference_sha256":reference_sha256,
            "matches_reference":nominal is not None and math.isclose(actual,nominal,rel_tol=1e-12),
            "declared":source,"basis":"Actual solved E retained. Reference acceptance or project override is not design-code qualification."}
