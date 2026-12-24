"""Versioned clause receipt projection. Never substitute or re-evaluate code capacities.

Initial member scope: exact D2/D3 tension and H1 sampled evaluation receipts,
and exact legacy shear trace captured at the original calculation sites.
Unimplemented obligations are explicit UNKNOWN/NOT_EVALUATED.
"""
from __future__ import annotations
import hashlib
import json
import math
from pathlib import Path
from functools import lru_cache
from core.us_source_intake import source_register

SCHEMA="steel-sections/clauses/1"
PROFILES={
 "BS5950_BS8110_LEGACY":{"id":"UK_LEGACY","version":1,"editions":{"steel":"BS 5950-1:2000","concrete":"BS 8110 legacy (edition not independently confirmed)"},"adoption":"PROJECT_REVIEW_REQUIRED"},
 "EUROCODE_EN1993_EN1992":{"id":"EUROCODE","version":1,"editions":{"steel":"EN 1993-1-1 (existing screening; edition/annex not independently verified)","concrete":"EN 1992 (existing screening)"},"adoption":"NATIONAL_ANNEX_REVIEW_REQUIRED"},
 "AISC360_ASCE7_ACI318":{"id":"US_DEVELOPMENT","version":1,"editions":{"steel":"AISC 360-22","loads":"ASCE 7-22","concrete":"ACI 318-19"},"adoption":"PROJECT_REVIEW_REQUIRED"},
}
# Fixed source adapter definitions, not a generic expression interpreter.
DEFINITIONS={
 "UK_LEGACY":(("BS.SHEAR","MEMBER.SHEAR","4.2.3","BS 5950-1:2000"),),
 "EUROCODE":(("EC.SHEAR","MEMBER.SHEAR","6.2.6","EN 1993-1-1"),),
 "US_DEVELOPMENT":(("US.D2.YIELD","MEMBER.TENSION.GROSS_YIELDING","D2-1","AISC 360-22"),("US.D2.RUPTURE","MEMBER.TENSION.NET_RUPTURE","D2-2 / D3-1","AISC 360-22"),("US.H1","MEMBER.INTERACTION.AXIAL_BIAXIAL","H1","AISC 360-22"),("US.G2.MAJOR","MEMBER.SHEAR.MAJOR_WEB","G2.1(a)/(b)","AISC 360-22"),("US.G6.MINOR","MEMBER.SHEAR.MINOR_FLANGE","G6-1","AISC 360-22"),("US.E3","MEMBER.COMPRESSION.FLEXURAL_BUCKLING","E3","AISC 360-22"),("US.F2Y","MEMBER.FLEXURE.MAJOR_YIELDING","F2-1","AISC 360-22"),("US.F2LTB","MEMBER.FLEXURE.MAJOR_LTB_SEGMENTS","F2","AISC 360-22")),
}
# These are broad outstanding mechanism families, not assertions of applicability.
MISSING={"UK_LEGACY":("MEMBER.COMPRESSION","MEMBER.FLEXURE","MEMBER.INTERACTION","MEMBER.TORSION"),
 "EUROCODE":("MEMBER.COMPRESSION","MEMBER.FLEXURE","MEMBER.INTERACTION","MEMBER.TORSION"),
 "US_DEVELOPMENT":("MEMBER.COMPRESSION","MEMBER.FLEXURE","MEMBER.SHEAR","MEMBER.TORSION","MEMBER.STABILITY","MEMBER.CONNECTION")}
# References to the actual independent source datasets already wired in the app.
# Other code packages add their own registered groups; never borrow US evidence.
_GROUPS={
 "tension":("us_tension_benchmarks_r01.json",("US.D2.YIELD","US.D2.RUPTURE")),
 "flexure":("us_flexure_benchmarks_r01.json",("US.F2Y","US.F2LTB")),
 "eg":("us_eg_benchmarks_r01.json",("US.G2.MAJOR","US.G6.MINOR","US.E3")),
 "h":("us_h_benchmarks_r01.json",("US.H1",)),
 "f3-f6-e4":("us_f3_f6_e4_benchmarks_r01.json",()),
 "aci-breakout":("us_aci_breakout_benchmarks_r01.json",()),
 "asce-wind":("us_asce_wind_benchmarks_r01.json",()),
}
@lru_cache(maxsize=4)
def benchmark_groups(package):
    if package!="US_DEVELOPMENT":return ()
    out=[]
    for group,(name,checks) in _GROUPS.items():
        data=(Path(__file__).resolve().parents[1]/"data"/name).read_bytes()
        doc=json.loads(data)
        controls=[{"case_id":case["id"],"source_class":case.get("case_type","PUBLISHED_WORKED_EXAMPLE"),"methods":(["STATIC_STRENGTH_DIAGNOSTIC"] if group=="aci-breakout" and "expected_factored_kn" in case else ["PRESSURE_DIAGNOSTIC"] if group=="asce-wind" and "expected_psf" in case else [k for k in ("LRFD","ASD") if k in case.get("expected",{})])} for case in doc["cases"]]
        # Some existing source datasets spell the expectations differently:
        # no invented method coverage if the explicit expected map is absent.
        out.append({"group_id":group,"dataset":name,"dataset_sha256":hashlib.sha256(data).hexdigest(),"source":doc["source"],
                    "source_url":doc["source_url"],"scope":doc["scope"],"linked_check_ids":list(checks),"controls":controls,
                    "source_case_count":len(controls),"method_control_count":sum(len(c["methods"]) for c in controls),
                    "validation_status":"LOADABLE_REFERENCE_CONTROL_NOT_CURRENT_RUN"})
    return tuple(out)

@lru_cache(maxsize=4)
def evaluator_sources(package):
    files={"UK_LEGACY":("bs5950_check.py",),"EUROCODE":("eurocode_check.py",),
           "US_DEVELOPMENT":("us_code_basis.py","us_h_binding.py","us_interaction.py","us_source_intake.py","us_asce_combinations.py","us_asce_seismic.py","us_asce_wind.py","us_g2_binding.py","us_member_eg.py","us_member_binding.py","us_binding_basis.py","us_flexure.py","us_ltb_segments.py")}.get(package,())
    root=Path(__file__).resolve().parent
    return {name:hashlib.sha256((root/name).read_bytes()).hexdigest() for name in ("clause_registry.py",*files)}

def _key(*parts):
    return json.dumps(parts,separators=(",",":"),ensure_ascii=True)

def _finite(value):
    return isinstance(value,(int,float)) and not isinstance(value,bool) and math.isfinite(value)

def _number(value):
    return float(value) if _finite(value) else None

# Coverage obligations are independent of whether the existing solver emits
# a component result. These mechanism families are not code clause mappings
# until the source and applicability conditions are reviewed.
_SCOPE_FAMILIES={
 "supports":("CONNECTION.BASEPLATE","CONNECTION.WELD","ANCHOR.STEEL","ANCHOR.CONCRETE.BREAKOUT","ANCHOR.PULLOUT","ANCHOR.PRYOUT","ANCHOR.INTERACTION","CONCRETE.BEARING"),
 "foundations":("FOUNDATION.BENDING","FOUNDATION.ONE_WAY_SHEAR","FOUNDATION.PUNCHING","FOUNDATION.BEARING","FOUNDATION.SLIDING_OVERTURNING"),
 "sleepers":("SLEEPER.BENDING","SLEEPER.SHEAR","SLEEPER.BEARING"),
 "project":("LOAD.COMBINATIONS","LOAD.WIND","LOAD.SEISMIC","FRAME.STABILITY"),
}
def scope_obligations(model,result,profile,identity):
    component=result.get("component_design",{})
    out=[]
    groups={"supports":"connections","foundations":"foundations","sleepers":"sleepers"}
    def append(kind,id,mechanisms,existing):
        # Group unresolved mechanism families per entity instead of duplicating
        # the same screen/source metadata for every family on large models.
        summary={k:existing[k] for k in ("status","code_basis","screen_tier","basis","reason") if isinstance(existing.get(k),str)}
        # Existing scoped aggregate only; not invented component-clause UR.
        if _finite(existing.get("gov_ur")):summary["reported_gov_ur"]=_number(existing["gov_ur"])
        case=existing.get("detail",{}).get("Gov. Combo") if isinstance(existing.get("detail"),dict) else None
        if isinstance(case,str):summary["reported_gov_combo"]=case
        out.append({"obligation_id":_key(identity,profile["id"],kind,id),"entity_kind":kind,"entity_id":id,
                    "mechanism_ids":list(mechanisms),"applicability":"UNKNOWN","evaluation":"NOT_EVALUATED","status":"NOT_EVALUATED",
                    "source_status":"CLAUSE_MAPPING_AND_APPLICABILITY_PENDING","existing_screen":summary,
                    "reason":"Existing engineering screen, if reported, is separately retained. No source-qualified clause obligation has been resolved."})
    for member in model.members:
        existing=result.get("steel_design",{}).get("members",{}).get(member.id,{})
        append("members",member.id,MISSING[profile["id"]],{"status":existing.get("Status","NOT_EVALUATED"),"code_basis":model.code_basis})
    for kind,group in groups.items():
        for entity in getattr(model,kind):
            append(kind,entity.id,_SCOPE_FAMILIES[kind],component.get(group,{}).get(entity.id,{}))
    for j in component.get("joint_connections",{}).get("checks",[]):
        if j.get("member_id") and j.get("end") in ("i","j"):
            append("member_end",_key(j["member_id"],j["end"]),("CONNECTION.JOINT_MEMBER_END",),j)
    project_screen={"status":result.get("frame_analysis_status","NOT_EVALUATED")}
    applied=((result.get("us_code_receipt") or {}).get("asce_seismic_factor_receipt") or (result.get("us_code_receipt") or {}).get("asce_basic_factor_receipt")) if profile["id"]=="US_DEVELOPMENT" else None
    if applied:
        project_screen["basis"]=applied.get("status","NOT_EVALUATED")
        project_screen["reason"]="Basic ASCE factor receipt only; special combinations, load generation and adoption remain unqualified."
    append("project",model.project_id,_SCOPE_FAMILIES["project"],project_screen)
    return out

def build_clause_registry(model,result,legacy_trace,d2_trace,identity):
    profile=PROFILES.get(model.code_basis)
    if not profile:
        z={"schema":SCHEMA,"input_sha256":identity,"profile":None,"definitions":[],"inputs":{},"receipts":[],
           "coverage_complete":False,"reason":"Unsupported profile: no cross-code fallback."}
        return z
    package=profile["id"]
    intake=source_register(package)
    definitions=[{"check_id":i,"mechanism_id":m,"clause":c,"code":code,"method":"CODE_FORMULA_SCREEN",
                  "validation":"IMPLEMENTED_SCOPE_NOT_FULLY_QUALIFIED","source_status":"FORMULA_REVIEWED_BOUNDED" if i in intake["reviewed_formulae"] else "EXISTING_IMPLEMENTATION_SOURCE_REVIEW_REQUIRED"}
                 for i,m,c,code in DEFINITIONS[package]]
    definitions.extend({"check_id":package+".GAP."+m,"mechanism_id":m,"clause":None,
                        "code":profile["editions"]["steel"],"method":"NOT_EVALUATED","validation":"UNVERIFIED_SCOPE","source_status":"SOURCE_OR_ADAPTER_PENDING"} for m in MISSING[package])
    defmap={d["check_id"]:d for d in definitions}
    inputs={};receipts=[]
    def make_input(mid,owner,field,label,value,unit,source,case=None,ref=None,entity_kind="members"):
        # Shared physical or declared fields have the same ID across exact cases;
        # case-scoped actions and H1 bindings have different IDs.
        iid=_key(entity_kind,owner,mid,field,case)
        val={"input_id":iid,"entity_kind":entity_kind,"owner_kind":owner,"owner_id":mid,"field":field,"label":label,"value":value,
             "unit":unit,"source_class":source,"case_id":case,"source_ref":ref,"editable":False}
        if iid in inputs and inputs[iid]!=val:
            raise ValueError("Clause input identity collision: "+iid)
        inputs[iid]=val
        return iid
    def emit(mid,cname,cid,*,status="NOT_EVALUATED",applicability="UNKNOWN",ur=None,demand=None,resistance=None,
             input_ids=(),steps=(),reason=None,lower=False,station=None,clause=None,validation="IMPLEMENTED_SCOPE_NOT_FULLY_QUALIFIED",source=None):
        d=defmap[cid]
        receipts.append({**d,"receipt_id":_key(identity,cid,"members",mid,cname),"entity_kind":"members","entity_id":mid,
                         "combo_id":cname,"station":station,"clause":clause or d["clause"],
                         "status":status,"applicability":applicability,
                         "evaluation":"EVALUATED" if ur is not None else "NOT_EVALUATED",
                         "validation":validation,"method":"CODE_FORMULA_SCREEN" if ur is not None else "NOT_EVALUATED","utilization":_number(ur),"ratio_kind":"SAMPLED_LOWER_BOUND" if lower else ("SCOPED" if ur is not None else "UNAVAILABLE"),
                         "demand":demand,"resistance":resistance,"input_ids":list(input_ids),"steps":list(steps),
                         "dependencies":[{"input_id":i,"kind":"UPSTREAM_DERIVED" if inputs[i]["owner_kind"]=="MODEL" else "DIRECT","step_ids":[s["id"] for s in steps if i in s["input_ids"]]} for i in input_ids],
                         "reason":reason,"source":source})
    def step(sid,label,value,unit,*ids):
        return {"id":sid,"label":label,"value":_number(value),"unit":unit,"input_ids":list(ids)}
    for member in model.members:
        mid=member.id
        actual=result.get("members",{}).get(mid,{})
        design=result.get("steel_design",{}).get("members",{}).get(mid,{})
        combos=actual.get("combo_forces",{})
        # An expected member check cannot vanish because an action/case is missing.
        declared=result.get("combination_factors",{}).get("ULS",{})
        for cname in dict.fromkeys([*declared,*combos]):
            if package=="US_DEVELOPMENT":
                raw=d2_trace.get(mid,{}).get(cname)
                if raw:
                    b=model.design_opts["us_tension_bindings"][mid]
                    d=make_input(mid,"FEA_ACTION","F_tens_kn","Tension demand",raw["demand_kn"],"kN","NATIVE_MEMBER_ENVELOPE",cname)
                    ag=make_input(mid,"D2_BINDING","ag_mm2","Gross area Ag",raw["Ag_mm2"],"mm²","PROJECT_DECLARED",ref=b["section_reference"])
                    fy=make_input(mid,"D2_BINDING","fy_mpa","Yield strength Fy",raw["Fy_mpa"],"MPa","PROJECT_DECLARED",ref=b["material_reference"])
                    an=make_input(mid,"D2_BINDING","an_mm2","Net area An",raw["An_mm2"],"mm²","PROJECT_DECLARED",ref=b["net_area_reference"])
                    lag=make_input(mid,"D2_BINDING","U","Shear lag U",raw["U"],"1","PROJECT_DECLARED",ref=b["net_area_reference"])
                    fu=make_input(mid,"D2_BINDING","fu_mpa","Tensile strength Fu",raw["Fu_mpa"],"MPa","PROJECT_DECLARED",ref=b["material_reference"])
                    y=make_input(mid,"CODE_FACTOR","D2-1.phi","Yielding resistance factor",raw["yielding_factor"],"1","EXISTING_CODE_FORMULA")
                    r=make_input(mid,"CODE_FACTOR","D2-2.phi","Rupture resistance factor",raw["rupture_factor"],"1","EXISTING_CODE_FORMULA")
                    source={"url":raw["reference"],"class":"PUBLISHED_WORKED_EXAMPLE_REFERENCE_NOT_NORMATIVE_CUSTODY"}
                    emit(mid,cname,"US.D2.YIELD",status=raw["yielding_status"],applicability="IN_SCOPE",ur=raw["yielding_ur"],demand={"value":raw["demand_kn"],"unit":"kN"},resistance={"value":raw["yielding_available_kn"],"unit":"kN"},input_ids=(ag,fy,y,d),steps=(step("nominal","Ag × Fy / 1000",raw["yielding_nominal_kn"],"kN",ag,fy),step("resistance","Nominal × factor",raw["yielding_available_kn"],"kN",ag,fy,y),step("ur","Demand / available resistance",raw["yielding_ur"],"1",ag,fy,y,d)),source=source)
                    emit(mid,cname,"US.D2.RUPTURE",status=raw["rupture_status"],applicability="IN_SCOPE",ur=raw["rupture_ur"],demand={"value":raw["demand_kn"],"unit":"kN"},resistance={"value":raw["rupture_available_kn"],"unit":"kN"},input_ids=(an,lag,fu,r,d),steps=(step("effective_area","An × U",raw["Ae_mm2"],"mm²",an,lag),step("nominal","Ae × Fu / 1000",raw["rupture_nominal_kn"],"kN",an,lag,fu),step("resistance","Nominal × factor",raw["rupture_available_kn"],"kN",an,lag,fu,r),step("ur","Demand / available resistance",raw["rupture_ur"],"1",an,lag,fu,r,d)),source=source)
                else:
                    reason=design.get("combo_checks",{}).get(cname,{}).get("reason") or design.get("reason") or "No valid D2-only case receipt"
                    for cid in ("US.D2.YIELD","US.D2.RUPTURE"):
                        emit(mid,cname,cid,reason=reason)
                h=design.get("h1_case_checks",{}).get(cname) or design.get("case_checks",{}).get(cname,{}).get("method_checks",{}).get("H1") or design.get("case_checks",{}).get(cname,{})
                rows=h.get("station_checks") or []
                if rows and h.get("H1 Interaction UR") is not None:
                    gov=max(rows,key=lambda row:row["check"]["ur"])
                    g=gov["check"];station={"x_m":gov["x_m"],"side":gov["sample_side"]}
                    ids=[]
                    for field,label,value,unit in (("axial_magnitude_kn","Axial magnitude",g["signed_demands"]["axial_magnitude_kn"],"kN"),("m_major_knm","Major signed moment",g["signed_demands"]["m_major_knm"],"kN·m"),("m_minor_knm","Minor signed moment",g["signed_demands"]["m_minor_knm"],"kN·m")):
                        ids.append(make_input(mid,"FEA_STATION",_key(field,station["x_m"],station["side"]),label,value,unit,"NATIVE_SIGNED_STATION",cname))
                    for field,label,value,unit in (("axial_"+g["axial_kind"]+"_kn","Available "+g["axial_kind"],g["available"]["axial_kn"],"kN"),("major_knm","Available major moment",g["available"]["major_knm"],"kN·m"),("minor_knm","Available minor moment",g["available"]["minor_knm"],"kN·m")):
                        ids.append(make_input(mid,"H1_BINDING",field,label,value,unit,"PROJECT_DECLARED",cname,h["capacity_reference"]))
                    steps=(step("axial_ratio","Axial demand / available",g["p_ratio"],"1",ids[0],ids[3]),step("major_ratio","Major moment / available",g["mx_ratio"],"1",ids[1],ids[4]),step("minor_ratio","Minor moment / available",g["my_ratio"],"1",ids[2],ids[5]),step("ur","Concurrent H1 interaction",g["ur"],"1",*ids))
                    emit(mid,cname,"US.H1",status=h["Status"],applicability="IN_SCOPE",ur=g["ur"],input_ids=ids,steps=steps,lower=True,station=station,clause=g["clause"],reason=h.get("scope"),source={"class":h["source_class"],"reference":h["capacity_reference"],"sample_count":h["station_count"]})
                else:emit(mid,cname,"US.H1",reason=h.get("reason") or "No converged case-specific H1 receipt")
                g=design.get("g2_case_checks",{}).get(cname,{})
                if g.get("G2 Major Shear UR") is not None:
                    c=g["check"];b=g["source_binding"];bounds=g["signed_major_shear_kn"]
                    lo=make_input(mid,"FEA_ACTION","G2.min_Vy_kn","Minimum signed major-web section shear",bounds["min"],"kN","NATIVE_SECTION_EXTREMA",cname)
                    hi=make_input(mid,"FEA_ACTION","G2.max_Vy_kn","Maximum signed major-web section shear",bounds["max"],"kN","NATIVE_SECTION_EXTREMA",cname)
                    d=make_input(mid,"DERIVED_SECTION","G2.solved_d_mm","Actual solved depth (declared source matched)",g["solved_depth_mm"],"mm","NATIVE_SECTION_GEOMETRY",cname,b["section_reference"])
                    t=make_input(mid,"DERIVED_SECTION","G2.solved_tw_mm","Actual solved web thickness (declared source matched)",g["solved_web_mm"],"mm","NATIVE_SECTION_GEOMETRY",cname,b["section_reference"])
                    fy=make_input(mid,"G2_BINDING","fy_mpa","Yield strength",b["fy_mpa"],"MPa","PROJECT_DECLARED",cname,b["material_reference"])
                    e=make_input(mid,"G2_BINDING","e_mpa","Analysis elastic modulus",b["e_mpa"],"MPa","PROJECT_DECLARED",cname,b["material_reference"])
                    htw=make_input(mid,"G2_BINDING","h_tw","Web slenderness used",c["web_ratio"],"1",c["web_ratio_basis"],cname,b["clear_web_reference"])
                    phi=make_input(mid,"CODE_FACTOR","G2.phi."+c["clauses"][0],"LRFD resistance factor",c["phi"],"1","EXISTING_CODE_FORMULA")
                    ids=(lo,hi,d,t,fy,e,htw,phi)
                    steps=(step("demand","Maximum absolute signed major-web shear",c["demand_kn"],"kN",lo,hi),step("web_limit_a","G2.1(a) slenderness limit",c["g21a_limit"],"1",e,fy,htw),step("web_limit_b","Cv1=1 slenderness limit",c["g21b_cv1_limit"],"1",e,fy,htw),step("shear_area","Web shear area",c["shear_area_mm2"],"mm²",d,t),step("nominal","Nominal shear resistance",c["nominal_kn"],"kN",d,t,fy),step("resistance","LRFD available resistance",c["available_kn"],"kN",d,t,fy,phi),step("ur","Demand / available resistance",c["ur"],"1",*ids))
                    emit(mid,cname,"US.G2.MAJOR",status=g["Status"],applicability="IN_SCOPE",ur=c["ur"],demand={"value":c["demand_kn"],"unit":"kN"},resistance={"value":c["available_kn"],"unit":"kN"},input_ids=ids,steps=steps,clause=c["clauses"][0],reason=g["scope"],source={"class":g["source_class"],"reference":b["section_reference"],"material_reference":b["material_reference"],"web_ratio_reference":b["clear_web_reference"]})
                else:emit(mid,cname,"US.G2.MAJOR",reason=g.get("reason") or "No current source-declared G2 major-web binding")
                added=design.get("additional_member_case_checks",{}).get(cname,{})
                for kind,cid in (("G6","US.G6.MINOR"),("E3","US.E3"),("F2Y","US.F2Y"),("F2LTB","US.F2LTB")):
                    a=added.get(kind,{})
                    if a.get("Gov. UR") is None:
                        emit(mid,cname,cid,reason=a.get("reason") or "No current source-declared "+kind+" binding");continue
                    c=a["check"];b=a["source_binding"];unit="kN·m" if kind in ("F2Y","F2LTB") else "kN"
                    ids=[]
                    d=make_input(mid,"FEA_ACTION",kind+"."+a["native_action_field"],"Exact native governing interval maximum moment" if kind=="F2LTB" else "Exact native section demand envelope",a["native_action_value"],unit,"NATIVE_MEMBER_ENVELOPE",cname);ids.append(d)
                    fy=make_input(mid,"MEMBER_SOURCE",kind+".fy","Yield strength",b["fy_mpa"],"MPa","PROJECT_DECLARED",cname,b["material_reference"]);ids.append(fy)
                    e=make_input(mid,"MEMBER_SOURCE",kind+".e","Analysis E",b["e_mpa"],"MPa","PROJECT_DECLARED",cname,b["material_reference"]);ids.append(e)
                    geo={}
                    for field,value in a["actual_geometry"].items():
                        u="mm³" if field in ("zx_mm3","sx_mm3") else "mm²" if field=="ag_mm2" else "mm⁴" if field=="j_mm4" else "mm"
                        geo[field]=make_input(mid,"DERIVED_SECTION",kind+"."+field,"Actual solved "+field,value,u,"NATIVE_SECTION_GEOMETRY",cname,b["section_reference"]);ids.append(geo[field])
                    phi=make_input(mid,"CODE_FACTOR",kind+".phi","LRFD resistance factor",c["phi"],"1","EXISTING_CODE_FORMULA");ids.append(phi)
                    extras=[]
                    if kind=="G6":
                        tor=make_input(mid,"FEA_ACTION","G6.T_knm","Exact native torsion envelope",a["native_torsion_knm"],"kN·m","NATIVE_MEMBER_ENVELOPE",cname);ids.append(tor)
                        extras.extend((step("torsion_scope","Torsion scope check",a["native_torsion_knm"],"kN·m",tor),step("flange_ratio","Flange width / two thicknesses",c["flange_ratio"],"1",geo["bf_mm"],geo["tf_mm"]),step("cv2_limit","Cv2=1 slenderness limit",c["cv2_limit"],"1",e,fy),step("shear_area","Two flange shear areas",c["shear_area_mm2"],"mm²",geo["bf_mm"],geo["tf_mm"])))
                        nominal=c["nominal_kn"];available=c["available_kn"];clause="G6-1";nomids=(fy,geo["bf_mm"],geo["tf_mm"])
                    else:
                        htw=make_input(mid,"MEMBER_SOURCE",kind+".h_tw","Web ratio used",c["web_ratio"],"1",c["web_ratio_basis"],cname,b["clear_web_reference"]);ids.append(htw)
                        lengths={}
                        for field in ("lx_eff_mm","ly_eff_mm") if kind=="E3" else ("lb_mm",) if kind=="F2Y" else ():
                            lengths[field]=make_input(mid,"MEMBER_SOURCE",kind+"."+field,field,b[field],"mm","PROJECT_DECLARED",cname,b["restraint_reference"]);ids.append(lengths[field])
                        extras.extend((step("flange_ratio","Flange width/thickness",c["flange_ratio"],"1",geo["bf_mm"],geo["tf_mm"]),step("flange_limit","Applicable flange limit",c["flange_limit"],"1",e,fy),step("web_ratio","Web width/thickness and gross bound",c["web_ratio"],"1",htw,geo["d_mm"],geo["tw_mm"]),step("web_limit","Applicable web limit",c["web_limit"],"1",e,fy)))
                        if kind=="E3":
                            for axis,ax in c["axes"].items():
                                rad=geo["r"+axis+"_mm"];length=lengths["l"+axis+"_eff_mm"]
                                extras.extend((step("slenderness_"+axis,"Effective length/r "+axis,ax["slenderness"],"1",length,rad),step("Fe_"+axis,"Elastic buckling stress "+axis,ax["fe_mpa"],"MPa",e,length,rad),step("Fn_"+axis,"Nominal buckling stress "+axis,ax["fn_mpa"],"MPa",fy,e,length,rad),step("Pn_"+axis,"Nominal compression "+axis,ax["nominal_kn"],"kN",fy,e,length,rad,geo["ag_mm2"])))
                            nominal=c["nominal_kn"];available=c["available_kn"];clause="E3-1 / E3-2 / E3-3 / E3-4";nomids=(fy,e,geo["ag_mm2"],geo["rx_mm"],geo["ry_mm"],lengths["lx_eff_mm"],lengths["ly_eff_mm"])
                        elif kind=="F2LTB":
                            seg=a["governing_interval"];p=seg["peak"]
                            start=make_input(mid,"MEMBER_SOURCE","F2LTB.brace_start_m","Reviewed interval start",seg["start_m"],"m","PROJECT_DECLARED",cname,b["restraint_reference"])
                            end=make_input(mid,"MEMBER_SOURCE","F2LTB.brace_end_m","Reviewed interval end",seg["end_m"],"m","PROJECT_DECLARED",cname,b["restraint_reference"])
                            rts=make_input(mid,"MEMBER_SOURCE","F2LTB.rts_mm","Source rts",b["rts_mm"],"mm","PROJECT_DECLARED",cname,b["section_reference"])
                            ho=make_input(mid,"MEMBER_SOURCE","F2LTB.ho_mm","Source ho",b["ho_mm"],"mm","PROJECT_DECLARED",cname,b["section_reference"])
                            ids.extend((start,end,rts,ho));quarterids=[]
                            for j,q in enumerate(seg["quarters"]):
                                qi=make_input(mid,"FEA_STATION","F2LTB.M"+str(j+1),"Exact interval quarter moment at "+str(round(q["x_m"],5))+" m",q["moment_knm"],"kN·m","NATIVE_SIGNED_STATION",cname)
                                ids.append(qi);quarterids.append(qi)
                                extras.append(step("quarter_ratio_"+str(j+1),"Absolute quarter / exact segment maximum",c["quarter_ratios"][j],"1",d,qi))
                            extras.extend((step("lb","Unbraced interval length",c["lb_mm"],"mm",start,end),step("cb","Actual unbraced interval Cb",c["cb"],"1",d,*quarterids),step("lp","Yielding-only limit Lp",c["lp_mm"],"mm",e,fy,geo["ry_mm"]),step("lr","Inelastic LTB limit Lr",c["lr_mm"],"mm",e,fy,rts,ho,geo["sx_mm3"],geo["j_mm4"])))
                            if c["fcr_mpa"] is not None:extras.append(step("fcr","Elastic LTB critical stress",c["fcr_mpa"],"MPa",d,*quarterids,e,rts,start,end,ho,geo["sx_mm3"],geo["j_mm4"]))
                            nominal=c["nominal_knm"];available=c["available_knm"];clause=c["clauses"][1]
                            nomids=(fy,e,geo["zx_mm3"],geo["sx_mm3"],geo["ry_mm"],geo["j_mm4"],rts,ho,start,end,d,*quarterids)
                        else:
                            extras.append(step("lp","Maximum yielding-only unbraced length Lp",c["lp_mm"],"mm",e,fy,geo["ry_mm"]))
                            extras.append(step("lb_scope","Reviewed maximum unbraced length Lb",c["lb_mm"],"mm",lengths["lb_mm"]))
                            nominal=c["nominal_knm"];available=c["available_knm"];clause="F2-1 / F2-5";nomids=(fy,geo["zx_mm3"])
                    steps=tuple(extras)+(step("nominal","Nominal resistance",nominal,unit,*nomids),step("available","LRFD available resistance",available,unit,*nomids,phi),step("ur","Demand / available resistance",c["ur"],"1",*dict.fromkeys((d,*nomids,phi))))
                    source={"class":a["source_class"],"reference":b["section_reference"],"material_reference":b["material_reference"],"restraint_reference":b["restraint_reference"]}
                    station=None
                    if kind=="F2LTB":
                        station={"kind":"NATIVE_EXACT_EXTREMUM","x_m":p["x_m"],"side":"native interval "+str(p["native_interval_m"])}
                        source["unbraced_intervals"]=[{"start_m":v["segment"]["start_m"],"end_m":v["segment"]["end_m"],"peak_x_m":v["segment"]["peak"]["x_m"],"demand_knm":v["check"]["demand_knm"],"capacity_knm":v["check"]["available_knm"],"cb":v["check"]["cb"],"ur":v["check"]["ur"],"status":v["check"]["status"],"regime":v["check"]["regime"],"governing":v["segment"]==a["governing_interval"]} for v in a["interval_checks"]]
                    emit(mid,cname,cid,status=a["Status"],applicability="IN_SCOPE",ur=c["ur"],demand={"value":a["native_action_value"],"unit":unit},resistance={"value":available,"unit":unit},input_ids=ids,steps=steps,clause=clause,station=station,reason=a["scope"],source=source)

            else:
                raw=legacy_trace.get(mid,{}).get(cname)
                cid=DEFINITIONS[package][0][0]
                if raw:
                    # Actual exact source evaluator trace, not parsed rounded display text.
                    y=make_input(mid,"FEA_ACTION","Vy_kn","Shear Vy",raw["Vy_kn"],"kN","NATIVE_MEMBER_ENVELOPE",cname)
                    z=make_input(mid,"FEA_ACTION","Vz_kn","Shear Vz",raw["Vz_kn"],"kN","NATIVE_MEMBER_ENVELOPE",cname)
                    grade=make_input(mid,"MODEL","grade","Declared steel grade",model.grade,"—","PROJECT_MODEL")
                    area_y=make_input(mid,"DERIVED_SECTION","Av_y","Effective shear area y",raw["Av_y_m2"],"m²","EXISTING_EVALUATOR_DERIVED")
                    area_z=make_input(mid,"DERIVED_SECTION","Av_z","Effective shear area z",raw["Av_z_m2"],"m²","EXISTING_EVALUATOR_DERIVED")
                    steel=make_input(mid,"DERIVED_STRENGTH","fy","Nominal design strength",raw["strength_mpa"],"MPa","EXISTING_EVALUATOR_DERIVED")
                    section=make_input(mid,"MODEL","section","Member section",member.section,"—","PROJECT_MODEL")
                    ids=(y,z,grade,area_y,area_z,steel,section)
                    steps=(step("resistance_y","Reported y shear resistance",raw["resistance_y_kn"],"kN",grade,area_y,steel,section),step("resistance_z","Reported z shear resistance",raw["resistance_z_kn"],"kN",grade,area_z,steel,section),step("ur_y","Vy / resistance y",raw["ur_y"],"1",y,grade,area_y,steel,section),step("ur_z","Vz / resistance z",raw["ur_z"],"1",z,grade,area_z,steel,section),step("ur","Maximum reported biaxial shear ratio",raw["ur"],"1",*ids))
                    emit(mid,cname,cid,status="FAIL" if raw["ur"]>1 else "REVIEW",applicability="IN_SCOPE",ur=raw["ur"],input_ids=ids,steps=steps,source={"class":"EXISTING_SCREENING_EVALUATOR","note":"Derived areas and strength retained; upstream catalogue relationship not independently qualified."})
                else:emit(mid,cname,cid,reason=design.get("reason") or "No exact shear trace returned")
    # Expose the project-specific normative/source gap independently of
    # existing code-specific aggregate status and preserve actual conflicts.
    adoption=result.get("us_code_receipt",{}).get("jurisdiction_applicability",{}) if package=="US_DEVELOPMENT" else {}
    for r in receipts:
        d=result.get("steel_design",{}).get("members",{}).get(r["entity_id"],{})
        if r["combo_id"] in d.get("basis_conflict_cases",[]) and r["check_id"] in ("US.D2.YIELD","US.D2.RUPTURE","US.H1"):
            r["basis_conflict"]=True
            r["reason"]=(r.get("reason") or "")+" Same-case D2/H1 capacity or sample basis requires reconciliation; neither method erases a known failure."
    groups=benchmark_groups(package)
    for d in definitions:d["benchmark_group_ids"]=[g["group_id"] for g in groups if d["check_id"] in g["linked_check_ids"]]
    manifest={"profile":profile,"definitions":definitions,"benchmark_groups":groups,"evaluator_source_sha256":evaluator_sources(package),
              "source_intake":intake}

    return {"schema":SCHEMA,"input_sha256":identity,**manifest,
            "manifest_sha256":hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest(),
            "inputs":inputs,"receipts":receipts,"scope_obligations":scope_obligations(model,result,profile,identity),"asce_basic_factor_receipt":(result.get("us_code_receipt") or {}).get("asce_basic_factor_receipt") if package=="US_DEVELOPMENT" else None,"asce_seismic_factor_receipt":(result.get("us_code_receipt") or {}).get("asce_seismic_factor_receipt") if package=="US_DEVELOPMENT" else None,"adoption_review":adoption,"analysis_method":result.get("analysis_method"),"coverage_complete":False,"reason":"Initial bounded member registry; load, stability, connection and foundation clause obligations incomplete. Not a design approval."}
