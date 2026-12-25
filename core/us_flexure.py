"""AISC 360-22 F1/F2 compact doubly symmetric I-member major-axis flexure.

Explicit engineering inputs; no catalogue classification, brace verification,
secondary-axis, axial interaction, shear, connection or overall code claim.
"""
import math
from core.us_code_basis import SOURCE
def compact_i_major_flexure(*,fy_mpa,e_mpa,ry_mm,sx_mm3,zx_mm3,j_mm4,rts_mm,ho_mm,lb_mm,
                            ma_ratio,mb_ratio,mc_ratio,demand_knm,method,compact_doubly_symmetric_verified,edition="360-22",declared_cb=None):
    if edition not in ("360-16","360-22") or (declared_cb is not None and (edition!="360-16" or type(declared_cb) not in (float,int) or not math.isfinite(declared_cb) or declared_cb<=0)):
        raise ValueError("Unsupported flexure edition or comparison Cb")
    if compact_doubly_symmetric_verified is not True:
        raise ValueError("Explicitly verify compact doubly symmetric I-section, major-axis bending and brace idealization")
    positive=(fy_mpa,e_mpa,ry_mm,sx_mm3,zx_mm3,j_mm4,rts_mm,ho_mm)
    other=(lb_mm,ma_ratio,mb_ratio,mc_ratio,demand_knm)
    if any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in positive) or any(type(v) not in (int,float) or not math.isfinite(v) or v<0 for v in other):
        raise ValueError("Positive section/material values and nonnegative unbraced length, moment fractions and demand required")
    if zx_mm3<sx_mm3 or e_mpa<=fy_mpa or max(ma_ratio,mb_ratio,mc_ratio)>1 or method not in ("LRFD","ASD"):
        raise ValueError("Invalid section/material proportions, moment fractions or design method")
    cb=12.5/(2.5+3*ma_ratio+4*mb_ratio+3*mc_ratio)
    actual_cb=cb
    if declared_cb is not None:cb=declared_cb
    k=j_mm4/(sx_mm3*ho_mm)
    lp=1.76*ry_mm*math.sqrt(e_mpa/fy_mpa)
    lr=1.95*rts_mm*e_mpa/(.7*fy_mpa)*math.sqrt(k+math.sqrt(k*k+6.76*(.7*fy_mpa/e_mpa)**2))
    if not lr>lp:raise ValueError("Section inputs yield inconsistent F2 bracing limits")
    mp=fy_mpa*zx_mm3
    fcr=None
    if lb_mm<=lp:
        trial=mp;regime="YIELDING";clause="F2-1"
    elif lb_mm<=lr:
        trial=cb*(mp-(mp-.7*fy_mpa*sx_mm3)*(lb_mm-lp)/(lr-lp));regime="INELASTIC_LTB";clause="F2-2"
    else:
        slender=lb_mm/rts_mm
        fcr=cb*math.pi**2*e_mpa/slender**2*math.sqrt(1+.078*k*slender**2)
        trial=fcr*sx_mm3;regime="ELASTIC_LTB";clause="F2-3/F2-4"
    mn=min(mp,trial)/1e6
    if mn<=0 or not math.isfinite(mn):raise ValueError("Nonphysical calculated resistance")
    available=mn*.9 if method=="LRFD" else mn/1.67
    return {"code":"AISC "+edition,"method":method,"clauses":["F1-1",clause,"F2-5","F2-6","F2-8a"],
            "scope":"Compact doubly symmetric I-shape strong-axis flexure only; no brace resistance, shear, axial interaction, connection or overall design approval",
            "engineering_qualified":False,"regime":regime,"governing":"YIELDING" if trial>=mp else regime,
            "cb":cb,"lp_mm":lp,"lr_mm":lr,"lb_mm":lb_mm,"mp_knm":mp/1e6,"fcr_mpa":fcr,
            "nominal_knm":mn,"available_knm":available,"demand_knm":demand_knm,"ur":demand_knm/available,
            "status":"FAIL" if demand_knm>available else "REVIEW","reference":SOURCE if edition=="360-22" else "https://www.aisc.org/globalassets/aisc/publications/standards/a360-16-spec-and-commentary_march-2021.pdf",**({"cb_basis":"NATIVE_MOMENT" if declared_cb is None else "DECLARED_COMPARISON_ONLY","actual_cb":actual_cb} if edition=="360-16" else {})}
