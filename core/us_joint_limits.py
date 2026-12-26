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
    if spec.get("type") in ("us_eccentric_bearing_group","us_eccentric_fillet_group"):
        if not isinstance(spec.get("reference"),str) or not spec["reference"].strip():raise ValueError("Explicit physical reference required")
        return (eccentric_bearing_group if spec["type"]=="us_eccentric_bearing_group" else eccentric_fillet_group)(actions,spec)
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
    if case["kind"].startswith("ECCENTRIC_"):
        r=(eccentric_bearing_group if case["kind"]=="ECCENTRIC_BOLT" else eccentric_fillet_group)(v["actions"],v["spec"])
        group=r["elastic_group"];rows=r["clause_checks"]
        if case["kind"]=="ECCENTRIC_BOLT":
            values={"J_mm2":group["J_mm2"],"peak_shear_kn":max(b["shear_kn"] for b in group["bolts"]),"bolt_available_kn":rows["US.J3.GROUP.SHEAR"]["available_kn"],"bearing_available_kn":rows["US.J3.GROUP.BEARING"]["available_kn"],"tearout_available_lower_bound_kn":rows["US.J3.GROUP.TEAROUT"]["available_kn"]}
        else:
            values={k:group[k] if k in group else rows["US.J2.GROUP.WELD"]["steps"][k] for k in expected}
        return {"case_id":case_id,"method":method,"method_class":"ELASTIC_GROUP_AND_CODE_FORMULA_SCREEN","source":"AISC 360-22 equations, independent synthetic hand controls (not published project benchmark)","source_record":R22_SOURCE,"current":r,"comparison":[{"quantity":k,"expected":val,"actual":values[k],"error_pct":100*abs(values[k]/val-1)} for k,val in expected.items()],"engineering_qualified":False}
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
# R22: bounded planar paths; generic elastic distribution is reused only for demand.
R22_SOURCE={"edition":"AISC 360-22","spec_sha256":"c729ca85fe1d196177dd002631c009a12d80023e79ad3b3ba7c7fb353a6f744a","errata_sha256":["b2c8a9db622f583ebff013be1d1b4ffd3b992f7c7344d6cb815991ed400a1be6","d53ff5cc753cfcf6af70fd10355895b0120074527946f997084482fb626732e6"]}
R22_BOLT_SCOPE="Elastic in-plane bearing-type path, two explicit contacting flat steel plies, Group 120 N 3/4 inch standard holes, service deformation considered; isolated bolt shear and local plate bearing/tearout only. No full connection, prying, normal force, slip, block/net section, plate bending, fatigue or fabrication approval."
R22_WELD_SCOPE="Isolated in-plane elastic fillet weld group; conservative kds=1, equal legs, continuous effective lines, L/w 4 to 100. Parent plates, load transfer, fatigue, opening, fabrication and full joint not qualified."

def _r22_action(action,spec):
    a=_actions(action)
    if spec.get("sole_planar_path") is not True or spec.get("dimensional_basis")!="US_CUSTOMARY":
        raise ValueError("Confirm sole planar load path and US-customary dimensional basis")
    if max(abs(a[i]) for i in (0,4,5))>1e-7:
        raise ValueError("Normal/bending/contact/prying outside R22 planar scope")
    return a

def _r22_rect(bounds):
    if not isinstance(bounds,list) or len(bounds)!=4 or any(type(x) not in (int,float) or not math.isfinite(x) for x in bounds) or bounds[1]<=bounds[0] or bounds[3]<=bounds[2]:
        raise ValueError("Explicit physical rectangular plate bounds [umin,umax,vmin,vmax] required")
    return bounds

def _r22_distances(p,bounds):
    return [p[0]-bounds[0],bounds[1]-p[0],p[1]-bounds[2],bounds[3]-p[1]]

def _r22_row(clause,demand,capacity,scope,steps,**more):
    return {**_check(clause,demand,capacity,scope,steps),**more}

def _r22_result(checks,spec,basis,**more):
    rows=list(checks.values())
    return {"status":"FAIL" if any(r["status"]=="FAIL" for r in rows) else "NOT_EVALUATED" if any(r["status"]=="NOT_EVALUATED" for r in rows) else "REVIEW","ur":max((r["ur"] for r in rows if r.get("ur") is not None),default=None),
            "clause_checks":checks,"declared_inputs":{k:v for k,v in spec.items() if k not in ("connection_context","axis_xyz","member_id","port_id","section","end","rotation_deg","rotated_90","code_basis","plane","offset_nuv_mm")},"basis":basis,"engineering_qualified":False,"source_record":R22_SOURCE,**more}

def _r22_ligament(p,force,points,bounds,h):
    edge=_r22_distances(p,bounds)
    nearest=min([min(edge)-h/2]+[math.dist(p,q)-h for q in points if q!=p])
    if math.hypot(*force)<=1e-10:return None,"ZERO_FORCE"
    # Exact axis path only when no off-row forward hole intersects the longitudinal ligament strip.
    axis=0 if abs(force[1])<=1e-10 else 1 if abs(force[0])<=1e-10 else None
    if axis is not None:
        sign=1 if force[axis]>0 else -1
        forward=[q for q in points if sign*(q[axis]-p[axis])>1e-9]
        if all(abs(q[1-axis]-p[1-axis])<=1e-9 or abs(q[1-axis]-p[1-axis])>=h for q in forward):
            lc=min([edge[2*axis+(1 if sign>0 else 0)]-h/2]+[sign*(q[axis]-p[axis])-h for q in forward if abs(q[1-axis]-p[1-axis])<=1e-9])
            return lc,"EXACT_AXIS"
    return nearest,"CONSERVATIVE_ALL_DIRECTIONS"

def eccentric_bearing_group(action,spec):
    from core.workbench_joint_connections import bolt_group
    a=_r22_action(action,spec)
    if spec.get("group")!="120" or spec.get("threads")!="N" or spec.get("shear_planes")!=1 or spec.get("hole_type")!="STANDARD" or spec.get("service_deformation_considered") is not True or spec.get("firm_contact") is not True:
        raise ValueError("Explicit standard holes, one Group 120 N shear plane, firm two-ply contact and service hole deformation consideration required")
    d=_positive(spec.get("diameter_mm"));h=13/16*INCH
    if abs(d-.75*INCH)>1e-8:raise ValueError("Only 3/4 inch standard holes qualified")
    raw=spec.get("bolts_uv_mm")
    if not isinstance(raw,list) or not 2<=len(raw)<=200 or any(not isinstance(p,list) or len(p)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) for x in p) for p in raw):raise ValueError("2–200 explicit bolt coordinates required")
    points=[tuple(p) for p in raw]
    distances=[math.dist(p,q) for i,p in enumerate(points) for q in points[i+1:]]
    if min(distances)<8*d/3-1e-9 or min(distances)-h<d-1e-9:raise ValueError("J3.4 minimum center spacing or clear hole distance not met")
    if max(distances)>38*INCH:raise ValueError("Pattern longer than reviewed short-connection scope; Table J3.2(c) reduction held")
    plies=spec.get("plate_plies")
    if not isinstance(plies,list) or len(plies)!=2:raise ValueError("Two actual distinct connected plate plies required")
    if any(not isinstance(p,dict) or not isinstance(p.get("reference"),str) or not p["reference"].strip() for p in plies):raise ValueError("Both plate plies require a physical reference")
    if spec.get("detail_plate_bounds_uv_mm")!=plies[0].get("bounds_uv_mm") or spec.get("detail_plate_reference")!=plies[0].get("reference"):
        raise ValueError("Displayed ply 1 geometry must match actual declared physical plate")
    plate_records=[]
    for ply in plies:
        b=_r22_rect(ply.get("bounds_uv_mm"));t=_positive(ply.get("thickness_mm"));fu=_positive(ply.get("fu_mpa"))
        if any(min(_r22_distances(p,b))<INCH-1e-9 for p in points):raise ValueError("J3.5 minimum standard-hole edge distance outside reviewed table; special exception held")
        if any(min(_r22_distances(p,b))>min(12*t,6*INCH)+1e-9 for p in points):raise ValueError("J3.6 maximum nearest edge distance exceeded")
        plate_records.append((b,t,fu))
    # The generic mechanical group evaluates signed elastic forces; project capacity UR is not reused.
    area=math.pi*d*d/4; cap=.75*54*KSI*area/1000
    group=bolt_group(a,raw,cap,1.)
    if group["equilibrium_status"]!="PASS":raise ValueError("Elastic bolt group equilibrium not verified")
    bolts=group["bolts"];peak=max(bolts,key=lambda b:b["shear_kn"])
    checks={"US.J3.GROUP.SHEAR":_r22_row("J3-1 / Table J3.2",peak["shear_kn"],cap,R22_BOLT_SCOPE,{"bolt_area_mm2":area,"J_mm2":group["J_mm2"],"governing_u_mm":peak["uv_mm"][0],"governing_v_mm":peak["uv_mm"][1]})}
    bearing=[];tearout=[]
    for i,(b,t,fu) in enumerate(plate_records):
        part=[]
        for point,bolt in zip(points,bolts):
            force=[x*(1 if i==0 else -1) for x in bolt["shear_uv_kn"]];demand=bolt["shear_kn"];bc=.75*2.4*d*t*fu/1000
            lc,kind=_r22_ligament(point,force,points,b,h)
            tc=.75*1.2*lc*t*fu/1000 if lc is not None else None
            steps={"ply_index":i+1,"u_mm":point[0],"v_mm":point[1],"force_u_kn":force[0],"force_v_kn":force[1],"plate_t_mm":t,"plate_fu_mpa":fu}
            br=_r22_row("J3-6a",demand,bc,R22_BOLT_SCOPE,steps)
            tr=_r22_row("J3-6c",demand,tc,R22_BOLT_SCOPE,{**steps,"lc_mm":lc},ligament_basis=kind) if tc is not None else {"clause":"J3-6c","status":"REVIEW","ur":None,"demand_kn":0.,"available_kn":None,"steps":steps,"scope":R22_BOLT_SCOPE,"ligament_basis":kind,"engineering_qualified":False}
            if kind=="CONSERVATIVE_ALL_DIRECTIONS" and tr["status"]=="FAIL":
                tr.update(status="NOT_EVALUATED",conservative_screen_ur=tr["ur"],ur=None,reason="Conservative lower-bound capacity exceeded; actual directional tearout not established")
            elif kind=="CONSERVATIVE_ALL_DIRECTIONS":
                tr.update(conservative_screen_ur=tr["ur"],ur=None,reason="Lower-bound capacity satisfies screen; exact directional resistance held")
            bearing.append(br);tearout.append(tr);part.append({"uv_mm":list(point),"signed_force_uv_kn":force,"bearing":br,"tearout":tr})
        plies_record={"reference":plies[i]["reference"],"bounds_uv_mm":b,"thickness_mm":t,"fu_mpa":fu,"bolts":part}
        plate_records[i]=plies_record
    checks["US.J3.GROUP.BEARING"]=max(bearing,key=lambda r:r["ur"])
    checks["US.J3.GROUP.TEAROUT"]=max(tearout,key=lambda r:(r["status"]=="FAIL",r["status"]=="NOT_EVALUATED",r.get("ur") or r.get("conservative_screen_ur") or 0.))
    return _r22_result(checks,spec,R22_BOLT_SCOPE,elastic_group={"bolts":bolts,"centroid_uv_mm":group["centroid_uv_mm"],"J_mm2":group["J_mm2"],"shear_equilibrium_residual_kn_knm":group["shear_equilibrium_residual_kn_knm"]},plate_plies=plate_records,fit={"clauses":"J3.3 / J3.4 / J3.5 / J3.6 nearest edge","nominal_hole_mm":h,"minimum_spacing_mm":min(distances),"required_spacing_mm":8*d/3,"minimum_clear_hole_spacing_mm":min(distances)-h,"minimum_center_to_edge_mm":min(min(_r22_distances(p,b["bounds_uv_mm"])) for p in points for b in plate_records),"required_standard_edge_mm":INCH,"status":"BOUNDED_FIT_ACCEPTED"},
        held=["J3.6 longitudinal maximum spacing: corrosion/contact length and axis not qualified","J4 block/net section and plate yielding","Prying, slip, fatigue, weld/plate deformation and full connection"])

def eccentric_fillet_group(action,spec):
    from core.workbench_joint_connections import weld_group
    a=_r22_action(action,spec)
    w,t,edge,exx=map(_positive,(spec.get("leg_mm"),spec.get("plate_thickness_mm"),spec.get("edge_plate_mm"),spec.get("electrode_mpa")))
    if edge<t:raise ValueError("Thinnest joined plate cannot exceed welded edge plate")
    minimum=INCH*(1/8 if t<=INCH/4 else 3/16 if t<=INCH/2 else 1/4 if t<=INCH*3/4 else 5/16)
    maximum=edge if edge<INCH/4 else edge-INCH/16
    if not minimum-1e-9<=w<=maximum+1e-9:raise ValueError("Fillet leg outside Table J2.4 / J2.2b fit")
    b=_r22_rect(spec.get("detail_plate_bounds_uv_mm"))
    if not spec.get("detail_plate_reference"):raise ValueError("Actual welded plate rectangle reference required")
    lines=spec.get("segments_uv_mm")
    if not isinstance(lines,list) or not lines:raise ValueError("Explicit continuous effective weld lines required")
    for l in lines:
        if not isinstance(l,list) or len(l)!=4 or any(type(x) not in (int,float) or not math.isfinite(x) for x in l):raise ValueError("Invalid weld line")
        p,q=l[:2],l[2:];length=math.dist(p,q)
        if not 4*w-1e-9<=length<=100*w+1e-9:raise ValueError("Effective weld length outside 4 to 100 legs; short or long end-loaded path held")
        if min(_r22_distances(p,b)+_r22_distances(q,b))< -1e-9 or not any(abs(x)<1e-8 and abs(y)<1e-8 for x,y in zip(_r22_distances(p,b),_r22_distances(q,b))):
            raise ValueError("Effective line must lie on an actual declared rectangular plate edge")
    available=.75*.6*exx
    group=weld_group(a,lines,w/math.sqrt(2),available)
    if group["equilibrium_status"]!="PASS":raise ValueError("Elastic weld group equilibrium not verified")
    critical=max(group["endpoints"],key=lambda r:r["resultant_mpa"])
    # Governing elastic throat traction is a stress, not an applied group force.
    area=group["area_mm2"]
    row=_r22_row("J2-4 / Table J2.5",critical["resultant_mpa"],available,R22_WELD_SCOPE,
        {"area_mm2":area,"J_mm4":group["J_mm4"],"peak_mpa":critical["resultant_mpa"],"available_mpa":available,"governing_u_mm":critical["uv_mm"][0],"governing_v_mm":critical["uv_mm"][1],"kds":1.})
    row["demand_mpa"]=row.pop("demand_kn");row["available_mpa"]=row.pop("available_kn")
    return _r22_result({"US.J2.GROUP.WELD":row},spec,R22_WELD_SCOPE,elastic_group={k:v for k,v in group.items() if k not in ("ur","status","basis")},held=["J4 connected plate and base metal failure","Lap length/termination/deformation and actual welding process","Full joint, opening and fatigue"])
