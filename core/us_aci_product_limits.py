"""Source-specific static anchor limit-state diagnostics for ESR-2691 FH II 12 S M8.

No generic anchor table, no installed product qualification, no combined
interaction or missing pullout reconstruction. Explicit reviewed equal group
participation is required for the tabulated two-anchor steel resistance.
"""
import math
from core.us_aci_breakout import two_anchor_static_breakout,SOURCE,SOURCE_SHA
PRODUCT="ESR2691_FHII12S_M8"

def product_limits(*,product_id,mode,demand_kn,fc_mpa,geometry,hef_mm,lambda_a,confirmed_equal_participation,source_reference):
    if product_id!=PRODUCT or confirmed_equal_participation is not True or not isinstance(source_reference,str) or not source_reference.strip():
        raise ValueError("Explicit reviewed ESR-2691 product and equal group participation required")
    if mode not in ("TENSION","SHEAR") or type(demand_kn) not in (float,int) or not math.isfinite(demand_kn) or demand_kn<0:
        raise ValueError("Explicit nonnegative static isolated group demand required")
    if type(hef_mm) not in (float,int) or not math.isclose(hef_mm,60,abs_tol=1e-9) or type(lambda_a) not in (float,int) or lambda_a!=1:
        raise ValueError("Source FH II 12 S M8 hef60 normal-weight scope only")
    def outcome(kind,clause,nominal,phi,steps,note):
        cap=nominal*phi;ur=demand_kn/cap
        return {"kind":kind,"clause":clause,"status":"FAIL" if ur>1 else "REVIEW","demand_kn":demand_kn,"nominal_kn":nominal,"phi":phi,"available_kn":cap,"ur":ur,"steps":steps,
            "source_reference":source_reference,"source_pdf_sha256":SOURCE_SHA,"reference":SOURCE,"source_correction_status":"ACI_318M_19_SI_ERRATA_NOT_RECEIVED","engineering_qualified":False,"scope":note}
    k="STEEL_TENSION" if mode=="TENSION" else "STEEL_SHEAR"
    per=29.0 if mode=="TENSION" else 33.0;phi=.75 if mode=="TENSION" else .65
    steel=outcome(k,"17.6.1.2" if mode=="TENSION" else "17.7.1.2",2*per,phi,{"anchor_count":2,"published_per_anchor_kn":per,"group_nominal_kn":2*per},
       "ESR-2691 Table 3 source-rated static steel group sum for two explicitly reviewed equal participating FH II 12 S M8 anchors, no combined or installed product qualification."
       +(" Figure 7 line multiplies 68, inconsistent with Table 3 and reported 66 kN nominal / 42.9 kN available; use Table 3 2x33 kN." if mode=="SHEAR" else " Figure 5 source 2x29 kN nominal."))
    out={k:steel}
    if mode=="TENSION":
        out["PULLOUT"]={"status":"NOT_EVALUATED","ur":None,"reason":"ESR-2691 Table 3 and section 4.1.5 describe pullout as not decisive in specified scope, but no independent numeric available resistance is supplied. Do not invent one."}
    else:
        try:
            # Pryout is defined from nominal group tension concrete breakout, not
            # the tension design strength and never the shear breakout nominal.
            base=two_anchor_static_breakout(mode="TENSION",fc_mpa=fc_mpa,hef_mm=hef_mm,spacing_mm=geometry["spacing_mm"],edge_mm=geometry["edge_mm"],thickness_mm=geometry["thickness_mm"],side_edge_mm=geometry["side_edge_mm"],phi=1.,lambda_a=lambda_a,source_reference=source_reference,confirmed=True)
            n=base["steps"]["nominal_kn"];kcp=1.0
            out["PRYOUT"]=outcome("PRYOUT","17.7.3.1b / 17.7.3.1.2",kcp*n,.7,{"nominal_tension_group_kn":n,"kcp":kcp,"tension_projection_steps":base["steps"]},
                "Source group pryout using nominal tension concrete breakout, kcp=1 for hef60, and shear concrete phi .70. Only existing qualified one-edge tension projection; no combined or full anchorage qualification.")
        except (ValueError,KeyError,TypeError,ArithmeticError) as exc:
            out["PRYOUT"]={"status":"NOT_EVALUATED","ur":None,"reason":"Source nominal tension projection not within implemented pryout closure: "+str(exc)}
    return out
