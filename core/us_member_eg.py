"""Bounded AISC 360-22 E3 and G2/G6 numerical checks, not code certification."""
import math
from core.us_code_basis import SOURCE

def positive(*numbers):
    return all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in numbers)

def demand_ok(demand,method,confirmed):
    if type(demand) not in (float,int) or not math.isfinite(demand) or demand<0 or method not in ("LRFD","ASD") or confirmed is not True:
        raise ValueError("Explicit scope confirmation, nonnegative demand and LRFD/ASD method required")

def e3_flexural_compression(*,fy_mpa,e_mpa,ag_mm2,rx_mm,ry_mm,lx_eff_mm,ly_eff_mm,flange_ratio,web_ratio,demand_kn,method,confirmed):
    demand_ok(demand_kn,method,confirmed)
    if not positive(fy_mpa,e_mpa,ag_mm2,rx_mm,ry_mm,lx_eff_mm,ly_eff_mm,flange_ratio,web_ratio) or e_mpa<=fy_mpa:
        raise ValueError("Explicit positive material, section, effective axis lengths and width/thickness ratios required")
    root=math.sqrt(e_mpa/fy_mpa);limits=[.56*root,1.49*root]
    if flange_ratio>limits[0] or web_ratio>limits[1]:
        raise ValueError("Slender flange/web: E7 is outside this hot-rolled I-section E3 screen")
    rows={}
    for axis,length,radius in [('x',lx_eff_mm,rx_mm),('y',ly_eff_mm,ry_mm)]:
        slender=length/radius;fe=math.pi**2*e_mpa/slender**2
        fn=.658**(fy_mpa/fe)*fy_mpa if fy_mpa/fe<=2.25 else .877*fe
        pn=fn*ag_mm2/1000
        rows[axis]={"slenderness":slender,"fe_mpa":fe,"fn_mpa":fn,"nominal_kn":pn,"regime":"INELASTIC_FLEXURAL" if fy_mpa/fe<=2.25 else "ELASTIC_FLEXURAL"}
    axis=min(rows,key=lambda x:rows[x]["nominal_kn"]);nom=rows[axis]["nominal_kn"]
    cap=nom*.9 if method=="LRFD" else nom/1.67
    return {"code":"AISC 360-22","method":method,"clauses":["B4.1a","E3-1","E3-2","E3-3","E3-4"],"scope":"Flexural buckling only, rolled symmetric non-slender I-section. Effective lengths are inputs; E4 torsional/flexural-torsional buckling, Chapter C stability and interaction not evaluated.","engineering_qualified":False,"axes":rows,"governing_axis":axis,"flange_limit":limits[0],"web_limit":limits[1],"phi":.9,"omega":1.67,"nominal_kn":nom,"available_kn":cap,"demand_kn":demand_kn,"ur":demand_kn/cap,"status":"FAIL" if demand_kn>cap else "REVIEW","reference":SOURCE}

def g21_g6_yielding_shear(*,fy_mpa,e_mpa,depth_or_flange_width_mm,thickness_mm,mode,demand_kn,method,confirmed,clear_web_ratio=None,clear_web_reference=None):
    demand_ok(demand_kn,method,confirmed)
    if not positive(fy_mpa,e_mpa,depth_or_flange_width_mm,thickness_mm) or e_mpa<=fy_mpa:
        raise ValueError("Explicit positive material and physical section dimensions required")
    d=depth_or_flange_width_mm;t=thickness_mm
    if d<=t:raise ValueError("Invalid section thickness")
    evidence={}
    if mode in ("W_MAJOR_G2_1A","W_MAJOR_G2_1B_CV1","CHANNEL_MAJOR_CV1"):
        gross=d/t
        if clear_web_ratio is None:
            if clear_web_reference:raise ValueError("Clear web reference requires a numerical ratio")
            ratio=gross;source="CONSERVATIVE_GROSS_DEPTH_UPPER_BOUND"
        else:
            if not positive(clear_web_ratio) or clear_web_ratio>gross or not isinstance(clear_web_reference,str) or not clear_web_reference.strip():
                raise ValueError("Provide a positive source-linked clear web h/tw no greater than gross d/tw")
            ratio=clear_web_ratio;source="EXPLICIT_SOURCE_LINKED_CLEAR_WEB_RATIO"
        limit_a=2.24*math.sqrt(e_mpa/fy_mpa)
        limit_b=1.10*math.sqrt(5.34*e_mpa/fy_mpa)
        evidence={"web_ratio":ratio,"web_ratio_basis":source,"clear_web_reference":clear_web_reference,"gross_depth_ratio":gross,"g21a_limit":limit_a,"g21b_cv1_limit":limit_b}
        if mode=="W_MAJOR_G2_1A":
            if ratio>limit_a:raise ValueError("G2.1(a) clear-web limit exceeded or not established; supply verified h/tw or evaluate applicable G2.1(b) branch")
            area=d*t;phi,omega=1.0,1.5;clause="G2.1(a)";basis="Rolled I-shape G2.1(a) clear-web condition established, no holes or stiffener effects"
        else:
            if mode=="W_MAJOR_G2_1B_CV1" and (clear_web_ratio is None or ratio<=limit_a):
                raise ValueError("G2.1(b) rolled-I branch requires explicit clear web h/tw above G2.1(a) limit")
            if ratio>limit_b:raise ValueError("Unstiffened Cv1=1 clear-web limit exceeded or not established; other shear regimes not evaluated")
            area=d*t;phi,omega=.9,1.67;clause="G2.1(b)";basis="Unstiffened clear-web yielding branch; kv=5.34, Cv1=1"
    elif mode=="W_MINOR_G6":
        if clear_web_ratio is not None or clear_web_reference:raise ValueError("Clear web ratio does not apply to minor-axis flange shear")
        ratio=d/(2*t);limit=1.1*math.sqrt(1.2*e_mpa/fy_mpa)
        if ratio>limit:raise ValueError("Minor-axis Cv2=1 branch not qualified")
        evidence={"flange_ratio":ratio,"cv2_limit":limit}
        area=2*d*t;phi,omega=.9,1.67;clause="G6-1";basis="Doubly symmetric two-flange weak-axis shear, Cv2=1, no other shear mode combined"
    else:raise ValueError("Unsupported shear mode")
    nom=.6*fy_mpa*area/1000;cap=nom*phi if method=="LRFD" else nom/omega
    return {"code":"AISC 360-22","method":method,"clauses":[clause],"scope":basis+"; no joint, interaction, web openings or postbuckling strength evaluated","engineering_qualified":False,"mode":mode,**evidence,"shear_area_mm2":area,"cv":1.0,"phi":phi,"omega":omega,"nominal_kn":nom,"available_kn":cap,"demand_kn":demand_kn,"ur":demand_kn/cap,"status":"FAIL" if demand_kn>cap else "REVIEW","reference":SOURCE}
