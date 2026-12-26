"""R21 isolated source formula checks. Exact AISC 360-22, no overall member approval."""
from __future__ import annotations
import math
from core.us_member_eg import positive,demand_ok,W_COMPRESSION_REFERENCES
REF={**W_COMPRESSION_REFERENCES,"locators":"AISC 360-22 printed 16.1-75–81, B4.2, G1/G2.1/G2.2/G3/G4/G5"}


def cv2(ratio,kv,e,fy):
    root=math.sqrt(kv*e/fy)
    if ratio<=1.10*root:return 1.,"G2-9"
    if ratio<=1.37*root:return 1.10*root/ratio,"G2-10"
    return 1.51*kv*e/fy/ratio**2,"G2-11"


def isolated_shear(*,kind,fy_mpa,e_mpa,depth_mm,thickness_mm,demand_kn,method,confirmed,area_mm2=None,lv_mm=None,clear_width_mm=None):
    """G3 explicit one leg; G4 explicit wall direction; G5 exact length or proved yielding.

    G5 with no Lv reports exact yielding only if its independent G5-2b term
    itself reaches the cap. No invented zero-shear station, no false FAIL
    from a lower bound to actual resistance.
    """
    demand_ok(demand_kn,method,confirmed)
    e,fy,d,t=e_mpa,fy_mpa,depth_mm,thickness_mm
    if not positive(e,fy,d,t) or not e>fy or not d>t:raise ValueError("Explicit physical section dimensions and material required")
    rows={};scope="Independent AISC 360-22 shear limit state only; no interaction, connection, openings, load path or whole-member approval. "
    if kind=="G3":
        if any(x is not None for x in (area_mm2,lv_mm,clear_width_mm)):raise ValueError("G3 requires only actual leg/stem width and thickness parallel to shear")
        ratio=d/t;kv=1.2;cv,branch=cv2(ratio,kv,e,fy);area=d*t;fcr=.6*fy*cv;clause="G3-1 / "+branch
        scope+="Single angle leg or tee stem directional formula only; geometric/principal-axis transformation and shear-centre torsion not qualified in live frame."
        rows={"clear_ratio":ratio,"kv":kv,"cv":cv,"shear_area_mm2":area}
    elif kind=="G4":
        if area_mm2 is not None or lv_mm is not None or d<=3*t:raise ValueError("G4 requires actual rectangular HSS outer direction and B4.2 design wall")
        h=d-3*t if clear_width_mm is None else clear_width_mm
        if not positive(h) or h>=d-2*t:raise ValueError("Explicit physical clear width required, below inside flange spacing")
        ratio=h/t;kv=5.;cv,branch=cv2(ratio,kv,e,fy);area=2*h*t;fcr=.6*fy*cv;clause="G4-1 / "+branch
        scope+="Two HSS webs only, explicitly defined design-wall basis; no combined shear directions or frame binding until complete source geometry."
        rows={"clear_width_mm":h,"clear_width_basis":"AISC_G4_D_MINUS_3T" if clear_width_mm is None else "EXPLICIT_SOURCE_CLEAR_WIDTH","clear_ratio":ratio,"kv":kv,"cv":cv,"shear_area_mm2":area}
    elif kind=="G5":
        if clear_width_mm is not None or not positive(area_mm2) or d<=2*t or not math.isclose(area_mm2,math.pi*t*(d-t),rel_tol=.02):raise ValueError("Round HSS requires actual source design-wall gross area, within 2% of physical circle")
        ratio=d/t; cap=.6*fy; fb=.78*e/ratio**1.5
        if lv_mm is None:
            if fb<cap:raise ValueError("G5-2b does not independently reach shear yield; exact maximum-to-zero shear distance Lv required. No member capacity established.")
            fa=None;fcr=cap;branch="YIELDING_PROVEN_BY_G5_2B"
        else:
            if not positive(lv_mm):raise ValueError("Explicit positive maximum-to-zero shear distance Lv required")
            fa=1.60*e/(math.sqrt(lv_mm/d)*ratio**1.25);fcr=min(cap,max(fa,fb));branch="YIELDING" if fcr==cap else "G5-2a" if fa>=fb else "G5-2b"
        area=area_mm2/2;clause="G5-1 / G5-2a,b";scope+="Uniaxial round HSS shear only; no biaxial shear, torsion or axial/flexural interaction."
        rows={"clear_ratio":ratio,"shear_area_mm2":area,"design_gross_area_mm2":area_mm2,"lv_mm":lv_mm,"fcr_a_mpa":fa,"fcr_b_mpa":fb,"yield_cap_mpa":cap,"regime":branch}
    else:raise ValueError("Unsupported isolated shear kind")
    nom=fcr*area/1000;cap=.9*nom if method=="LRFD" else nom/1.67
    return {"code":"AISC 360-22","kind":kind,"method":method,"clause":clause,"scope":scope,**rows,"fcr_mpa":fcr,"phi":.9,"omega":1.67,"nominal_kn":nom,"available_kn":cap,"demand_kn":demand_kn,"ur":demand_kn/cap,"status":"FAIL" if demand_kn>cap else "REVIEW","engineering_qualified":False,"references":REF}
