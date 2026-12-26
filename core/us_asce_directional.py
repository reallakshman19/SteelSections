"""ASCE 7-22 signed equivalent-static orthogonal and accidental-torsion review.

No site hazard, diaphragm stiffness, building applicability or source effects
are inferred. Actual user-supplied point action patterns must reconcile at
reviewed levels; torsion rows remain actual signed forces/moments. Source
PDF is owner supplied; only clause locators, formula and digest retained.
"""
from __future__ import annotations
import math,json,hashlib
from dataclasses import asdict
from core.us_asce_seismic import generate_seismic_strength,EXCLUDED
from core.us_asce_combinations import TYPES,SOURCE_SHA
from core.workbench_schema import ProjectModel,compute_model_hashes,_numeric_canonical
from core.workbench_actions import actions_at_target
from core.us_code_basis import US_CODE,jurisdiction_applicability,PROFILE

SCHEMA="steel-sections/asce-orthogonal-lrfd/1"
DIRECTIONS=("X+","X-","Z+","Z-")
TOL=1e-8


def num(x,name,low=None,strict=False):
    if type(x) not in (int,float) or not math.isfinite(x) or (low is not None and (x<low or (strict and x==low))):raise ValueError(f"Explicit finite {name} required")
    return float(x)

def text(x,name):
    if not isinstance(x,str) or not x.strip() or len(x)>2000:raise ValueError(f"Explicit {name} source/reference required")
    return x.strip()

def digest(x):return hashlib.sha256(json.dumps(_numeric_canonical(x),sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def close(a,b,scale=1.):return abs(a-b)<=1e-7*max(1.,scale)

def _groups(m,keys,label):
    if not isinstance(m,dict) or set(m)!=set(keys):raise ValueError(f"Explicit {label} groups required for every direction")
    for k in keys:
        if not isinstance(m[k],list) or not m[k] or any(not isinstance(c,str) or not c.strip() for c in m[k]) or len(set(m[k]))!=len(m[k]):raise ValueError(f"Invalid {label} case pattern {k}")
    return [c for k in keys for c in m[k]]


def action_basis(model):
    """Exact geometry/stiffness/direct action scope; ULS deliberately excluded
    because this receipt is the preview subsequently applied to ULS.
    """
    h=compute_model_hashes(model)
    p=model.design_opts.get("us_code_basis",{})
    return digest({"geometry_sha256":h["geometry_sha256"],"stiffness_sha256":h["stiffness_sha256"],"actions":[asdict(x) for x in model.interface_loads],"line_actions":[asdict(x) for x in model.member_line_loads],"self_weight":model.metadata.get("include_self_weight",True),"gravity":model.analysis.gravity_m_s2,"method":model.metadata.get("analysis_method","linear"),"code_basis":model.code_basis,"profile":{k:p.get(k) for k in ("aisc","asce","aci","method","jurisdiction","adoption_reference")},"service":model.load_combinations.get("SLS")})


def _current_model(model):
    p=model.design_opts.get("us_code_basis",{})
    if model.code_basis!=US_CODE or any(p.get(k)!=PROFILE[k] for k in ("aisc","asce","aci")) or p.get("method")!="LRFD" or jurisdiction_applicability(model)["status"]=="EDITION_MISMATCH":raise ValueError("Declare matching US 360-22 / ASCE 7-22 / ACI 318-19 LRFD project profile")
    if model.metadata.get("analysis_method","linear") not in ("linear","linear_elastic") or model.analysis.combinations_json.strip() or p.get("independent_action_sets_reference") is not None:raise ValueError("Directional factor preview requires explicit ordinary linear static register, no conflicting legacy/independent action sets")
    if any(model.metadata.get(k) for k in ("environmental_wind_receipts","environmental_seismic_receipts","environmental_external_receipts")):raise ValueError("Existing separately held environmental-generation contracts do not authorize this multi-direction factor replay; use independently reviewed manual port action patterns")
    all_ids=[l.id for l in (*model.interface_loads,*model.member_line_loads)]
    if len(set(all_ids))!=len(all_ids):raise ValueError("Ambiguous actual action IDs")
    active={c for l in (*model.interface_loads,*model.member_line_loads) for c in l.actions_by_case}
    active.update(["D"] if model.metadata.get("include_self_weight",True) else [])
    if any(c.startswith(("ENVW_","ENVS_","ENVR_","PCD_")) for c in active) or any(l.id.startswith(("ENVW_","ENVS_","ENVR_","PCD-")) or l.interface_kind.startswith("environmental") for l in model.interface_loads):raise ValueError("No automatic reclassification of imported/generated environmental or pipe receipts")
    if any(l.target_type=="sleeper" for l in model.interface_loads):raise ValueError("Separate directional action paths into sleepers not qualified by this factor preview")
    return active


def _level_wrench(model,ids,levels):
    """Actual signed joint-port force/moment loads per explicitly reviewed
    elevation/level. Do not silently approximate distributed seismic actions.
    """
    known={p.id:p for p in model.joint_ports};out={l["id"]:{"force":[0.,0.,0.],"moment_about_level_origin":[0.,0.,0.],"load_ids":[],"terms":[]} for l in levels}
    used=set()
    if any(c in l.actions_by_case for l in model.member_line_loads for c in ids):raise ValueError("Directional seismic effect must use exact named-level joint-port actions, not distributed loads")
    for ld in model.interface_loads:
        for c in ids:
            if c not in ld.actions_by_case:continue
            a=actions_at_target(ld,c);f=[a[k] for k in ("FX","FY","FZ")];m=[a[k] for k in ("MX","MY","MZ")]
            if not any(v!=0 for v in f+m):continue
            if ld.target_type!="port" or ld.target_id not in known or any(not close(a,b) for a,b in zip(ld.xyz_m,known[ld.target_id].xyz_m)):raise ValueError("Directional effect requires exact current joint port/datum")
            hit=[l for l in levels if ld.target_id in l["port_ids"]]
            if len(hit)!=1:raise ValueError("Every directional load must be assigned to one exact reviewed level port")
            lev=hit[0];r=out[lev["id"]];x,y,z=ld.xyz_m;dy=y-lev["elevation_m"]
            M=[m[0]+dy*f[2]-z*f[1],m[1]+z*f[0]-x*f[2],m[2]+x*f[1]-dy*f[0]]
            r["force"]=[a+b for a,b in zip(r["force"],f)];r["moment_about_level_origin"]=[a+b for a,b in zip(r["moment_about_level_origin"],M)];r["load_ids"].append(ld.id);r["terms"].append({"load_id":ld.id,"case_id":c,"port_id":ld.target_id,"xyz_m":list(ld.xyz_m),"force_kn":f,"moment_at_target_knm":m});used.add(c)
    if used!=set(ids):raise ValueError("A declared signed directional/effect case has no nonzero exact physical action")
    return out


def _levels(model,level_records):
    if not isinstance(level_records,list) or not level_records or len(level_records)>32:raise ValueError("Explicit reviewed level register (1–32 levels) required")
    ports={p.id:p for p in model.joint_ports};used=set();names=set();eps=[]
    for l in level_records:
        if not isinstance(l,dict):raise ValueError("Invalid named level record")
        name=text(l.get("id"),"level ID");elev=num(l.get("elevation_m"),"level elevation");ps=l.get("port_ids")
        if name in names or not isinstance(ps,list) or not ps or len(set(ps))!=len(ps) or any(k not in ports or k in used for k in ps) or any(not close(ports[k].xyz_m[1],elev) for k in ps):raise ValueError("Unique current same-elevation level ports required")
        if any(close(x,elev) for x in eps):raise ValueError("Each reviewed elevation must be assigned exactly once")
        text(l.get("reference"),"level/diaphragm load path");used.update(ps);names.add(name);eps.append(elev)
    return level_records


def _ax(l,d,sdc,type1):
    raw=l.get("amplification",{}).get(d)
    if not isinstance(raw,dict):raise ValueError("Explicit per-level/per-axis accidental amplification basis required")
    ref=text(raw.get("reference"),"Ax applicability/displacement basis")
    if type1 and sdc in ("C","D","E","F"):
        if raw.get("mode")!="SOURCE_DISPLACEMENTS":raise ValueError("Type 1 SDC C–F accidental torsion requires source displacement-based Ax")
        a=num(raw.get("delta_max"),"maximum drift displacement",0,True);b=num(raw.get("delta_avg"),"average extreme displacement",0,True)
        if a+TOL<b:raise ValueError("Maximum displacement less than average")
        ax=max(1.,min(3.,(a/(1.2*b))**2));return {"Ax":ax,"mode":raw["mode"],"reference":ref,"delta_max":a,"delta_avg":b}
    if raw.get("mode")!="EXPLICIT_AX1_NOT_REQUIRED" or raw.get("delta_max") is not None or raw.get("delta_avg") is not None:raise ValueError("Explicit unamplified applicability review required; no default Ax")
    return {"Ax":1.,"mode":raw["mode"],"reference":ref}


def _verify_accidental_path(level,axis,idx,av,scale):
    method=level.get("accidental_application",{}).get(axis)
    terms=av["terms"];force_scale=sum(math.hypot(*t["force_kn"]) for t in terms);moment_scale=max((math.hypot(*t["moment_at_target_knm"]) for t in terms),default=0.)
    if method=="EXPLICIT_PORT_FORCE_COUPLE":
        if len(terms)!=2 or len({t["port_id"] for t in terms})!=2 or any(any(not close(t["force_kn"][j],0.,force_scale) for j in range(3) if j!=idx) or abs(t["force_kn"][idx])<=TOL or any(not close(x,0.,moment_scale) for x in t["moment_at_target_knm"]) for t in terms):raise ValueError("Accidental pair must be exactly two distinct reviewed ports, opposite primary-axis horizontal forces only, no additional local self-equilibrated action")
    elif method=="EXPLICIT_NODAL_TORQUE":
        if len(terms)!=1 or any(not close(x,0.,force_scale) for x in terms[0]["force_kn"]) or any(not close(x,0.,moment_scale) for x in [terms[0]["moment_at_target_knm"][0],terms[0]["moment_at_target_knm"][2]]):raise ValueError("Accidental nodal torque branch requires exactly one pure reviewed port My action")
    else:raise ValueError("Explicit accidental application path required: two reviewed port force couple or reviewed pure nodal torque")
    return method


def _source_rows(active,typed,case_sources):
    if not isinstance(case_sources,dict) or set(case_sources)!=active:raise ValueError("Explicit source and level basis required for every actual action ID")
    for case,role in typed.items():
        s=case_sources[case];text(s.get("reference"),f"case {case}")
        if role in ("W","WT"):expected="ASCE_STRENGTH_HAZARD"
        elif role in ("HORIZ","ACCIDENTAL"):expected="ASCE_HORIZONTAL_EFFECT"
        elif role=="EV_DOWN":expected="ASCE_DOWNWARD_EV"
        else:expected="PROJECT_CHARACTERISTIC"
        if s.get("basis")!=expected:raise ValueError(f"Case {case}: scope {role} needs explicit {expected}, not service-only or implicit load factors")


def _service(model,active,typed,policy,refs):
    sls=model.load_combinations.get("SLS")
    if not isinstance(sls,dict) or not sls or not isinstance(refs,dict) or set(refs)!=set(sls):raise ValueError("Keep an explicit named service register and independent source reference for EVERY SLS combination")
    for n,r in refs.items():text(r,f"SLS {n}")
    if not isinstance(policy,dict) or set(policy)!=active:raise ValueError("Explicit named service participation/strength-only policy for every action")
    used=set()
    for n,factors in sls.items():
        if not isinstance(n,str) or not n.strip() or not isinstance(factors,dict) or not factors or not set(factors)<=active or not any(v!=0 for v in factors.values()):raise ValueError(f"Invalid or unmatched explicit service combination {n}")
        for c,x in factors.items():
            v=num(x,f"service {n}/{c} factor")
            if v!=0:
                if typed[c] in ("HORIZ","ACCIDENTAL") and v<0:raise ValueError("Signed seismic service effect must not infer reversal by negative factor")
                used.add(c)
    excluded=[]
    for c,r in policy.items():
        text(r.get("reference"),f"service participation {c}")
        if r.get("mode")=="REQUIRED_SERVICE":
            if c not in used:raise ValueError(f"Explicit service combinations omit reviewed service action {c}")
        elif r.get("mode")=="STRENGTH_ONLY":
            if typed[c] not in ("HORIZ","ACCIDENTAL","EV_DOWN","W","WT") or c in used:raise ValueError(f"Invalid or contradicted strength-only service exclusion {c}")
            excluded.append(c)
        else:raise ValueError("Service participation must be explicitly reviewed, no silent zero")
    return {"status":"PROJECT_DECLARED_SERVICE_REGISTER_ONLY","combinations":sls,"sources":refs,"strength_only_cases":sorted(excluded),"service_sha256":digest(sls)}


def generate_project_directional(model,inp):
    if isinstance(model,dict):model=ProjectModel.from_dict(model)
    active=_current_model(model)
    if not isinstance(inp,dict) or inp.get("confirmed") is not True or inp.get("principal_axes_confirmed") is not True or inp.get("primary_excludes_accidental") is not True:raise ValueError("Confirm current global X/Z principal axes, actual effect sources and no duplicate accidental torsion in primary effects")
    project=text(inp.get("project_reference"),"project load/operating source");text(inp.get("operating_state"),"concurrent permanent/operating state");text(inp.get("directional_reference"),"§12.5 procedure applicability")
    if inp.get("directional_procedure")!="ORTHOGONAL_100_30_ELF":raise ValueError("Only explicitly reviewed equivalent-static 100/30 procedure; modal independently signed component effects or response-history combinations withheld")
    if inp.get("horizontal_basis") not in ("RAW_QE_ORDINARY","FACTORED_EH","RAW_QE_OVERSTRENGTH","FACTORED_EMH"):raise ValueError("Capacity-limited Ecl cannot be factored by independent orthogonal superposition; explicit component review only")
    primary=inp.get("direction_patterns");pids=_groups(primary,DIRECTIONS,"signed primary")
    levels=_levels(model,inp.get("levels"));mode=inp.get("accidental_mode");text(inp.get("accidental_reference"),"§12.8.4.2 / 12.8.4.3 diaphragm/irregularity applicability")
    t1=inp.get("type1_irregularity");tir=inp.get("type1_tir");sdc=inp.get("sdc")
    if type(t1) is not bool or sdc not in ("B","C","D","E","F"):raise ValueError("Explicit Type 1 irregularity and SDC B-F classification required")
    if t1:
        n=num(tir,"source TIR",1,True)
        if n<=1.2:raise ValueError("Declared Type 1 and source TIR inconsistent")
    elif tir is not None:raise ValueError("No Type 1 TIR when irregularity absent")
    required=t1 and (sdc in ("C","D","E","F") or tir>1.4)
    if mode not in ("EXPLICIT_MTA_REQUIRED","NOT_REQUIRED_REVIEWED") or (mode=="EXPLICIT_MTA_REQUIRED")!=required:raise ValueError("Accidental design torsion applicability contradicts declared SDC/Type 1/TIR; investigation of irregularity remains separate")
    acc=inp.get("accidental_patterns");aids=[]
    if required:
        if not isinstance(acc,dict) or set(acc)!=set(DIRECTIONS):raise ValueError("Explicit plus/minus accidental torsion patterns required in every primary direction")
        for direction in DIRECTIONS:aids.extend(_groups(acc[direction],("PLUS_MY","MINUS_MY"),f"accidental {direction}"))
    elif acc not in ({},None):raise ValueError("Do not provide accidental effects in reviewed not-required branch")
    basic=inp.get("basic_patterns");vertical=inp.get("vertical_cases")
    if not isinstance(basic,dict) or set(basic)!=set(TYPES) or not isinstance(vertical,list):raise ValueError("Explicit basic action alternatives and vertical case register required")
    typed={}
    def add(c,role):
        if c in typed or c not in active:raise ValueError(f"Duplicate or non-current action ID {c}")
        typed[c]=role
    for typ,pat in basic.items():
        if not isinstance(pat,list):raise ValueError("Invalid basic pattern register")
        for group in pat:
            if not isinstance(group,list):raise ValueError("Invalid basic concurrent group")
            for c in group:add(c,typ)
    for c in pids:add(c,"HORIZ")
    for c in aids:add(c,"ACCIDENTAL")
    for c in vertical:add(c,"EV_DOWN")
    if set(typed)!=active:raise ValueError("Every actual action ID must be classified once; missing/zero-assumed action refused")
    _source_rows(active,typed,inp.get("case_sources"));service=_service(model,active,typed,inp.get("service_policy"),inp.get("service_references"))
    # Verify downward explicit Ev from exact point or global-line action rows.
    # Other validated basic and vertical formulas remain in the existing source module.
    for c in vertical:
        rows=[actions_at_target(l,c) for l in model.interface_loads if c in l.actions_by_case]
        if any(c in l.actions_by_case for l in model.member_line_loads) or not rows or any(v["FY"]>TOL or any(abs(v[k])>TOL for k in ("FX","FZ","MX","MY","MZ")) for v in rows) or not sum(v["FY"] for v in rows)<-TOL:raise ValueError("Explicit downward Ev needs actual downward vertical-only point forces (no unreviewed line/other effects)")
    direction_rows={};torsion_rows=[]
    for direction in DIRECTIONS:
        i,sign=(0 if direction[0]=="X" else 2),(1 if direction[1]=="+" else -1)
        wr=_level_wrench(model,primary[direction],levels);direction_rows[direction]=wr
        av_by_tag={tag:_level_wrench(model,acc[direction][tag],levels) for tag in ("PLUS_MY","MINUS_MY")} if required else {}
        for lev in levels:
            name=lev["id"];v=wr[name];F=v["force"]
            if sign*F[i]<=TOL or any(abs(F[k])>TOL for k in range(3) if k!=i):raise ValueError(f"{direction}/{name}: primary level resultant must have explicit matching signed horizontal force with no cross-axis/vertical force")
            if not required:continue
            width=num(lev.get("perpendicular_dimensions_m",{}).get(direction[0]),"source perpendicular structure dimension",0,True)
            text(lev.get("dimension_reference"),"actual plan dimension source (not port-span inference)")
            ax=_ax(lev,direction[0],sdc,t1);required_my=abs(F[i])*.05*width*ax["Ax"]
            for sgn,tag in ((1,"PLUS_MY"),(-1,"MINUS_MY")):
                av=av_by_tag[tag][name];am=av["moment_about_level_origin"]
                method=_verify_accidental_path(lev,direction[0],i,av,required_my)
                fscale=sum(math.hypot(*t["force_kn"]) for t in av["terms"])
                if any(not close(x,0.,fscale) for x in av["force"]) or any(not close(x,0.,required_my) for x in (am[0],am[2])) or not close(am[1],sgn*required_my,required_my):raise ValueError(f"{direction}/{name}/{tag}: actual separate accidental wrench must be zero net force, pure signed My={sgn*required_my:.6g} kNm")
                torsion_rows.append({"direction":direction,"level":name,"variant":tag,"primary_axis_force_kn":F[i],"perpendicular_dimension_m":width,"eccentricity_m":.05*width,"amplification":ax,"required_My_knm":sgn*required_my,"actual_wrench":av,"application_path":method,"source_clause":"12.8.4.2.2 + 12.8.4.3"})
    existing_keys=("basic_patterns","absent_types","special_absent","confirmed","project_reference","horizontal_basis","horizontal_reference","vertical_basis","vertical_cases","vertical_reference","sdc","rho","omega0","sds","sav","live_reduction","live_lo_psf","garage_or_public_assembly","live_reference","capacity_limited_required")
    sub={k:inp[k] for k in existing_keys if k in inp};sub.update(active_case_ids=sorted(active-set(aids)),horizontal_patterns=[primary[k] for k in DIRECTIONS]);base=generate_seismic_strength(**sub)
    rows=[dict(r) for r in base["rows"] if r["stage"]=="BASIC_NON_SEISMIC"];hs=base["horizontal_multiplier"]
    unique={}
    for r in base["rows"]:
        if r["stage"]=="BASIC_NON_SEISMIC":continue
        for o in r["origins"]:
            major=DIRECTIONS[o["horizontal_pattern"]-1];perp=("Z+","Z-") if major.startswith("X") else ("X+","X-")
            for minor in perp:
                factors=dict(r["factors"]);factors.update({k:round(.3*hs,12) for k in primary[minor]})
                variants=[(None,None)] if not required else [(direction,tag) for direction in (major,minor) for tag in ("PLUS_MY","MINUS_MY")]
                for direction,tag in variants:
                    fs=dict(factors)
                    if direction:fs.update({k:round(hs*(1. if direction==major else .3),12) for k in acc[direction][tag]})
                    key=tuple(sorted(fs.items()));origin={**o,"primary_direction":major,"secondary_direction":minor,"secondary_factor":.3,"accidental_direction":direction,"accidental_variant":tag,"direction_clause":"12.5.1.2(a)","accidental_clause":"12.8.4.2.2(3)" if required else None}
                    if key not in unique:unique[key]={"factors":dict(key),"origins":[],"stage":r["stage"]}
                    unique[key]["origins"].append(origin)
                    if len(rows)+len(unique)>512:raise ValueError("More than 512 named strength combinations; reduce explicit pattern grouping")
    for i,v in enumerate(unique.values(),1):rows.append({"case_id":f"ASCE22-{'ORTH' if base['ordinary_apply_eligible'] else 'ORTH-EM'}-{i:03d}",**v})
    combos={r["case_id"]:r["factors"] for r in rows}
    if set(x for f in combos.values() for x in f)!=active or set(combos)&set(service["combinations"]):raise ValueError("Lost actual action or conflicting service combination name")
    normalized={**inp,"horizontal_patterns":[primary[k] for k in DIRECTIONS]+([acc[k][s] for k in DIRECTIONS for s in ("PLUS_MY","MINUS_MY")] if required else [])}
    return {"schema":SCHEMA,"status":"REVIEW_SOURCE_BOUND_DIRECTIONAL_FACTORS_ONLY","engineering_qualified":False,"ordinary_apply_eligible":base["ordinary_apply_eligible"],"source_pdf_sha256":SOURCE_SHA,"source_locator":"ASCE/SEI 7-22 §2.3.1/2.3.6 (owner PDF pp69-70), §12.4.2/3 and §12.5.1.2(a), §12.5.3/4 (pp183-185), §12.8.4.2.2/12.8.4.3 (p188)","project_reference":project,"input":normalized,"source_basis_sha256":action_basis(model),"input_sha256":digest(normalized),"factors_sha256":digest(combos),"combinations":combos,"rows":rows,"typed_cases":typed,"directional_wrenches":direction_rows,"accidental_witnesses":torsion_rows,"service_review":service,"horizontal_multiplier":hs,"vertical_D_multiplier":base["vertical_D_multiplier"],"warnings":base["warnings"]+["Orthogonal equivalent-static factors and separate accidental torsion verified only for the exact source-declared level patterns. One accidental direction at a time; both signs and both candidate directions retained. Required irregularity determination, diaphragm behavior, ELF eligibility, drift, overstrength component assignment, local codes and site hazard remain unqualified.","Service factors are the explicitly retained user register, not ASCE-generated service factors."],"scope":"Exact source-bound linear static directional factor and actual signed level wrench diagnostics; not seismic hazard, diaphragm or project compliance."}


def assess_applied_directional(model,record):
    try:
        if record.get("schema")!=SCHEMA:raise ValueError("Unrecognized directional receipt")
        g=generate_project_directional(model,record["input"])
        if not g["ordinary_apply_eligible"] or g["combinations"]!=model.load_combinations.get("ULS") or any(g[k]!=record.get(k) for k in ("source_basis_sha256","input_sha256","factors_sha256")):raise ValueError("Current exact source, geometry/actions, input, service or strength factor binding changed")
        return {**g,"status":"EXACT_ORDINARY_SEISMIC_FACTOR_REPLAY","directional_status":"EXACT_SOURCE_BOUND_ORTHOGONAL_FACTOR_REPLAY"}
    except (ValueError,KeyError,TypeError,AttributeError,ArithmeticError) as e:return {"status":"STALE_ASCE_SEISMIC_FACTOR_REFERENCE","directional_status":"STALE_OR_UNVERIFIED_R23_SOURCE","reason":str(e),"engineering_qualified":False}
