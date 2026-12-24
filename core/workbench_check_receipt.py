"""Compact review record for already computed concurrent member checks.

No new stress calculation or capacity selection. Existing scalar source fields,
including source-rounded family terms and status, are copied verbatim. The
existing workbench exhausted bending-resistance guard also applies to each
case rather than only the reported governing row.
"""
import math

_FIELDS=("Gov. Combo","Status","Gov. UR","Gov. UR is lower bound","Shear UR","Torsion UR",
         "Local UR","Buckling UR","Amplified interaction UR","Amplified interaction status",
         "Pc_x (kN)","Pc_y (kN)","Mcx (kNm)","Mcy (kNm)","Mb (kNm)")
def compact_case_check(check):
    out={k:check[k] for k in _FIELDS if k in check}
    for k,v in list(out.items()):
        if type(v) in (int,float) and not math.isfinite(v):out[k]=None
    zero=[axis for axis,k in (("major","Mcx (kNm)"),("minor","Mcy (kNm)")) if type(check.get(k)) in (float,int) and check[k]<=1e-9]
    if check.get("Status")=="FAIL" and zero:
        out["resistance_limit"]={"kind":"NO_RESIDUAL_BENDING_CAPACITY","axes":zero,"reason":"Reported high-shear screening has no residual bending resistance; denominator floor is not a meaningful combined utilization ratio."}
        for k in ("Gov. UR","Local UR","Buckling UR","Amplified interaction UR"):
            if k in out:out[k]=None
        if "Gov. UR is lower bound" in out:out["Gov. UR is lower bound"]=False
        if "Amplified interaction status" in out:out["Amplified interaction status"]="NOT_EVALUATED_NO_RESIDUAL_CAPACITY"
        if "major" in zero:
            out["Mcx (kNm)"]=0.0
            if "Mb (kNm)" in out:out["Mb (kNm)"]=0.0
        if "minor" in zero:out["Mcy (kNm)"]=0.0
    return out
