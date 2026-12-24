"""Bounded AISC 360-22 J2/J3 formulae for source-declared isolated connection paths.

Never infer connection geometry, electrode, shear plane or full joint adequacy
from a frame section. Inputs use mm, MPa, kN, kNm; the declared edition's
US-customary weld dimensional limits are converted exactly, not mixed with SI.
"""
import math

KSI=6.894757293168361
INCH=25.4
SCOPE_WELD="Two equal continuous longitudinal end-loaded fillet welds, concentric in-plane force only; isolated weld and connected-plate shear rupture for the declared common plate Fu; no full connection, block shear, plate yielding, fatigue, detailing or execution qualification."
SCOPE_BOLT="Single centred 3/4-inch Group 120 bearing-type bolt, one shear plane with threads included, no prying/contact, eccentricity, plate bearing, tearout, block shear or slip qualification."

def _positive(value):
    if type(value) not in (int,float) or not math.isfinite(value) or value<=0:
        raise ValueError("Explicit positive finite material/geometry required")
    return value

def _actions(action):
    if len(action)!=6 or not all(math.isfinite(float(v)) for v in action):
        raise ValueError("Six finite concurrent face actions required")
    return tuple(map(float,action))

def _factor(method):
    if method not in ("LRFD","ASD"):
        raise ValueError("Explicit LRFD or ASD required")
    return .75 if method=="LRFD" else 1/2

def _check(clause,demand,available,scope,steps):
    ur=demand/available if available>0 else None
    return {"clause":clause,"demand_kn":demand,"available_kn":available,"ur":ur,
            "status":"FAIL" if demand>available else "REVIEW" if ur is not None else "NOT_EVALUATED",
            "scope":scope,"steps":steps,"engineering_qualified":False}

def fillet_longitudinal(action,*,leg_mm,length_mm,plate_thickness_mm,edge_plate_mm,plate_fu_mpa,electrode_mpa,method,confirmed,dimensional_basis):
    if confirmed is not True or dimensional_basis!="US_CUSTOMARY":
        raise ValueError("Explicit longitudinal concentric path and US-customary dimensional basis required")
    n,u,v,mn,mu,mv=_actions(action)
    if max(abs(n),abs(u),abs(mn),abs(mu),abs(mv))>1e-7:
        raise ValueError("Only longitudinal force along face v through the weld centroid; no other force or moment")
    w,L,t,edge,fu,exx=map(_positive,(leg_mm,length_mm,plate_thickness_mm,edge_plate_mm,plate_fu_mpa,electrode_mpa))
    # Table J2.4 thickness of thinner connected part, J2.2b edge limit.
    if edge<t:raise ValueError("Thinner part thickness cannot exceed edge plate thickness")
    minimum=INCH*(1/8 if t<=INCH/4 else 3/16 if t<=INCH/2 else 1/4 if t<=INCH*3/4 else 5/16)
    maximum=edge if edge<INCH/4 else edge-INCH/16
    if w<minimum-1e-9 or w>maximum+1e-9:
        raise ValueError("Declared fillet leg outside Table J2.4 / J2.2b bounds; no special buildout assumed")
    if L<4*w:raise ValueError("Fillet shorter than four legs; outside qualified scope")
    ratio=L/w
    beta=1. if ratio<=100 else 1.2-.002*ratio if ratio<=300 else 180/ratio
    A=2*L*beta*w/math.sqrt(2)
    base_area=2*L*t
    factor=_factor(method)
    weld= _check("J2-4 / J2-1",abs(v),factor*.60*exx*A/1000,SCOPE_WELD,{"length_leg_ratio":ratio,"beta":beta,"effective_throat_area_mm2":A,"nominal_kn":.60*exx*A/1000,"factor":factor,"kds":1.})
    base= _check("J2-2 / Table J2.5",abs(v),factor*.60*fu*base_area/1000,SCOPE_WELD,{"base_shear_area_mm2":base_area,"nominal_kn":.60*fu*base_area/1000,"factor":factor})
    return {"US.J2.WELD":weld,"US.J2.BASE":base}

def bearing_bolt(action,*,diameter_mm,group,threads,shear_planes,method,confirmed):
    if confirmed is not True or group!="120" or threads!="N" or type(shear_planes) is not int or shear_planes!=1:
        raise ValueError("Only explicit single concentric Group 120 bolt, one thread-included shear plane")
    n,u,v,mn,mu,mv=_actions(action)
    if n< -1e-7 or max(abs(mn),abs(mu),abs(mv))>1e-7:
        raise ValueError("Compression/contact or eccentric bolt load outside scope")
    d=_positive(diameter_mm)
    if not math.isclose(d,.75*INCH,rel_tol=0,abs_tol=1e-8):
        raise ValueError("Only reviewed 3/4 inch Group 120 bolt size")
    a=math.pi*d*d/4;fnt=90*KSI;fnv=54*KSI;f=_factor(method)
    shear=math.hypot(u,v);tension=max(0,n)
    shear_cap=f*fnv*a/1000;frv=shear*1000/a
    shear_row=_check("J3-1 / Table J3.2",shear,shear_cap,SCOPE_BOLT,{"area_mm2":a,"fnv_mpa":fnv,"frv_mpa":frv,"factor":f})
    # J3.8 user note: interaction need not be investigated if either component
    # is <=30% of corresponding unmodified available strength.
    simple_t=f*fnt*a/1000
    exemption=shear<=.30*shear_cap or tension<=.30*simple_t
    fmod=fnt if exemption else min(fnt,max(0.,1.3*fnt-fnt*frv/(f*fnv)))
    tensile=_check("J3-2 / J3-3a" if method=="LRFD" else "J3-2 / J3-3b",tension,f*fmod*a/1000,SCOPE_BOLT,
        {"area_mm2":a,"fnt_mpa":fnt,"fnv_mpa":fnv,"frv_mpa":frv,"fnt_modified_mpa":fmod,"factor":f,"interaction_exempt":exemption})
    if shear_row["status"]=="FAIL" and tensile["ur"] is None:
        tensile["reason"]="No positive modified tensile strength; bolt shear already failed"
    return {"US.J3.SHEAR":shear_row,"US.J3.TENSION":tensile}

def joint_limits(spec,actions):
    """Native face action adapter, not an alternative solver."""
    if spec.get("sole_concentric_path") is not True or not isinstance(spec.get("reference"),str) or not spec["reference"].strip():
        raise ValueError("Declare and reference sole concentric connection load path")
    common={"method":"LRFD","confirmed":True}
    if spec.get("type")=="us_longitudinal_fillet":
        lines=spec.get("segments_uv_mm")
        if not isinstance(lines,list) or len(lines)!=2 or any(not isinstance(l,list) or len(l)!=4 or not all(type(x) in (int,float) and math.isfinite(x) for x in l) for l in lines):
            raise ValueError("Two explicit longitudinal effective weld lines required")
        lengths=[abs(l[3]-l[1]) for l in lines]
        if (any(abs(l[0]-l[2])>1e-8 for l in lines) or abs(lines[0][0]+lines[1][0])>1e-8 or abs(lines[0][0]-lines[1][0])<1e-8
            or any(abs(l[1]+l[3])>1e-8 for l in lines) or not math.isclose(lengths[0],lengths[1],rel_tol=0,abs_tol=1e-8)):
            raise ValueError("Two equal parallel v-axis welds centred about the declared face datum")
        keys=("leg_mm","plate_thickness_mm","edge_plate_mm","plate_fu_mpa","electrode_mpa","dimensional_basis")
        checks=fillet_longitudinal(actions,length_mm=lengths[0],**common,**{k:spec.get(k) for k in keys})
        spec={**spec,"length_mm":lengths[0]};keys=(*keys,"length_mm","segments_uv_mm")
    elif spec.get("type")=="us_single_bearing_bolt":
        if spec.get("bolts_uv_mm")!=[[0,0]]:raise ValueError("Exactly one explicit bolt centre at the declared face datum")
        keys=("diameter_mm","group","threads","shear_planes")
        checks=bearing_bolt(actions,**common,**{k:spec.get(k) for k in keys})
        keys=(*keys,"bolts_uv_mm")
    else:raise ValueError("No supported source-declared AISC Chapter J component path")
    rows=list(checks.values())
    ur=max((r["ur"] for r in rows if r["ur"] is not None),default=None)
    return {"status":"FAIL" if any(r["status"]=="FAIL" for r in rows) else "REVIEW","ur":ur,
            "clause_checks":checks,"declared_inputs":{k:spec.get(k) for k in keys},
            "basis":rows[0]["scope"],"engineering_qualified":False}

def source_control(case_id,method):
    """Independent printed source values compared with actual shared evaluator."""
    import json
    from pathlib import Path
    doc=json.loads((Path(__file__).resolve().parents[1]/"data/us_joint_limits_benchmarks_r01.json").read_text())
    case=next((c for c in doc["cases"] if c["id"]==case_id),None)
    if case is None or method not in case["expected"]:raise ValueError("Unknown source control/method")
    v=case["input"];expected=case["expected"][method];kip=4.4482216152605
    if case["kind"]=="WELD":
        rows=fillet_longitudinal([0,0,expected["demand_kip"]*kip,0,0,0],leg_mm=v["leg_in"]*INCH,length_mm=v["length_in"]*INCH,
            plate_thickness_mm=v["plate_in"]*INCH,edge_plate_mm=v["edge_in"]*INCH,plate_fu_mpa=v["fu_ksi"]*KSI,electrode_mpa=v["electrode_ksi"]*KSI,
            method=method,confirmed=True,dimensional_basis="US_CUSTOMARY")
        targets={"US.J2.WELD":expected["weld_kip"],"US.J2.BASE":expected["base_kip"]}
    else:
        rows=bearing_bolt([expected["tension_kip"]*kip,expected["shear_kip"]*kip,0,0,0,0],diameter_mm=v["diameter_in"]*INCH,
            group=v["group"],threads=v["threads"],shear_planes=v["shear_planes"],method=method,confirmed=True)
        targets={"US.J3.TENSION":expected["available_tension_kip"]}
    comparison=[{"check_id":cid,"source_available_kip":value,"actual_available_kip":rows[cid]["available_kn"]/kip,
                 "error_pct":100*abs(rows[cid]["available_kn"]/kip/value-1)} for cid,value in targets.items()]
    return {"case_id":case_id,"method":method,"method_class":"CODE_FORMULA_SCREEN","source":doc["source"],"source_url":doc["source_url"],
            "current":rows,"comparison":comparison,"engineering_qualified":False}
