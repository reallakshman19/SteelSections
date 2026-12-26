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
 "US_DEVELOPMENT":(("US.D2.YIELD","MEMBER.TENSION.GROSS_YIELDING","D2-1","AISC 360-22"),("US.D2.RUPTURE","MEMBER.TENSION.NET_RUPTURE","D2-2 / D3-1","AISC 360-22"),("US.H1","MEMBER.INTERACTION.AXIAL_BIAXIAL","H1","AISC 360-22"),("US.H1B16","MEMBER.INTERACTION.AXIAL_BIAXIAL_2016","H1 / E3 / E4 / F2 / F3 / F6","AISC 360-16 isolated comparison (unqualified)"),("US.G2.MAJOR","MEMBER.SHEAR.MAJOR_WEB","G2.1(a)/(b)","AISC 360-22"),("US.G6.MINOR","MEMBER.SHEAR.MINOR_FLANGE","G6-1","AISC 360-22"),("US.G5","MEMBER.SHEAR.ROUND_HSS","G5-1 / G5-2b","AISC 360-22"),("US.E3","MEMBER.COMPRESSION.FLEXURAL_BUCKLING","E3","AISC 360-22"),("US.WCOMP","MEMBER.COMPRESSION.W_AXIAL","B4.1 / E3 / E4(a) / E7","AISC 360-22 comparison (unqualified)"),("US.WCOMP16","MEMBER.COMPRESSION.W_AXIAL_2016","B4.1 / E3 / E4-2","AISC 360-16 isolated comparison (unqualified)"),("US.F2Y","MEMBER.FLEXURE.MAJOR_YIELDING","F2-1","AISC 360-22"),("US.F2LTB","MEMBER.FLEXURE.MAJOR_LTB_SEGMENTS","F2","AISC 360-22"),("US.F2LTB16","MEMBER.FLEXURE.MAJOR_LTB_SEGMENTS_2016","F1 / F2","AISC 360-16 isolated comparison (unqualified)"),("US.F3","MEMBER.FLEXURE.MAJOR_LOCAL_BUCKLING","F3-1","AISC 360-22"),("US.F6","MEMBER.FLEXURE.MINOR_YIELDING","F6-1","AISC 360-22"),("US.E4","MEMBER.COMPRESSION.TEE_TORSIONAL_FLEXURAL","E4-3","AISC 360-22"),("US.H3T","MEMBER.TORSION.ROUND_HSS","H3-1","AISC 360-22"),("US.H3C","MEMBER.INTERACTION.ROUND_HSS_COMBINED","H3-6","AISC 360-22"),("US.J2.WELD","CONNECTION.WELD.METAL_RUPTURE","J2-4 / J2-1","AISC 360-22"),("US.J2.BASE","CONNECTION.WELD.BASE_SHEAR_RUPTURE","J2-2","AISC 360-22"),("US.J3.SHEAR","CONNECTION.BOLT.SHEAR_RUPTURE","J3-1","AISC 360-22"),("US.J3.TENSION","CONNECTION.BOLT.COMBINED_TENSION","J3-2 / J3-3a","AISC 360-22"),("US.J2.GROUP.WELD","CONNECTION.WELD.ELASTIC_GROUP","J2-4","AISC 360-22"),("US.J3.GROUP.SHEAR","CONNECTION.BOLT.GROUP_SHEAR","J3-1","AISC 360-22"),("US.J3.GROUP.BEARING","CONNECTION.BOLT.PLATE_BEARING","J3-6a","AISC 360-22"),("US.J3.GROUP.TEAROUT","CONNECTION.BOLT.PLATE_TEAROUT","J3-6c","AISC 360-22"),("US.ACI.TENSION","ANCHOR.CONCRETE.TENSION_BREAKOUT","17.6.2","ACI 318M-19"),("US.ACI.SHEAR","ANCHOR.CONCRETE.SHEAR_BREAKOUT","17.7.2","ACI 318M-19"),("US.ACI.STEEL.TENSION","ANCHOR.STEEL.TENSION","17.6.1.2","ACI 318M-19"),("US.ACI.STEEL.SHEAR","ANCHOR.STEEL.SHEAR","17.7.1.2","ACI 318M-19"),("US.ACI.PRYOUT","ANCHOR.CONCRETE.PRYOUT","17.7.3.1b","ACI 318M-19"),("US.ACI.BEARING","CONCRETE.BEARING","22.8.3.2","ACI 318M-19"),("US.ACI.INTERACTION","ANCHOR.INTERACTION","17.8.2 / 17.8.3","ACI 318M-19"),("US.ACI.PAD.FLEXURE.X","FOUNDATION.BENDING.X","22.3 / 21.2.2","ACI 318M-19"),("US.ACI.PAD.FLEXURE.Z","FOUNDATION.BENDING.Z","22.3 / 21.2.2","ACI 318M-19"),("US.ACI.PAD.SHEAR.X","FOUNDATION.ONE_WAY_SHEAR.X","22.5.5.1(c)","ACI 318M-19"),("US.ACI.PAD.SHEAR.Z","FOUNDATION.ONE_WAY_SHEAR.Z","22.5.5.1(c)","ACI 318M-19"),("US.ACI.PAD.PUNCHING","FOUNDATION.PUNCHING","22.6.5.2","ACI 318M-19"),("US.ACI.PAD.BEARING","FOUNDATION.BEARING","13.2.6.1","ACI 318M-19"),("US.ACI.SLEEPER.FLEXURE","SLEEPER.BENDING","22.3 / 21.2.2","ACI 318M-19"),("US.ACI.SLEEPER.SHEAR","SLEEPER.SHEAR","22.5.5.1(c) / 9.6.3.1","ACI 318M-19"),("US.ACI.PULLOUT","ANCHOR.PULLOUT","17.6.3","ACI 318M-19"),("US.ACI.SPLITTING","ANCHOR.SPLITTING","17.9 / 17.6.2.6","ACI 318M-19")),
}
# These are broad outstanding mechanism families, not assertions of applicability.
MISSING={"UK_LEGACY":("MEMBER.COMPRESSION","MEMBER.FLEXURE","MEMBER.INTERACTION","MEMBER.TORSION"),
 "EUROCODE":("MEMBER.COMPRESSION","MEMBER.FLEXURE","MEMBER.INTERACTION","MEMBER.TORSION"),
 "US_DEVELOPMENT":("MEMBER.TENSION","MEMBER.COMPRESSION","MEMBER.FLEXURE","MEMBER.SHEAR","MEMBER.TORSION","MEMBER.INTERACTION","MEMBER.STABILITY","MEMBER.CONNECTION")}
# References to the actual independent source datasets already wired in the app.
# Other code packages add their own registered groups; never borrow US evidence.
_GROUPS={
 "tension":("us_tension_benchmarks_r01.json",("US.D2.YIELD","US.D2.RUPTURE")),
 "flexure":("us_flexure_benchmarks_r01.json",("US.F2Y","US.F2LTB")),
 "eg":("us_eg_benchmarks_r01.json",("US.G2.MAJOR","US.G6.MINOR","US.E3")),
 "h":("us_h_benchmarks_r01.json",("US.H1",)),
 "f3-f6-e4":("us_f3_f6_e4_benchmarks_r01.json",("US.F3","US.F6","US.E4")),
 "r21-shear":("us_r21_shear_benchmarks.json",("US.G2.MAJOR","US.G6.MINOR","US.G5")),
 "aci-breakout":("us_aci_breakout_benchmarks_r01.json",("US.ACI.TENSION","US.ACI.SHEAR")),
 "aci-product":("us_aci_product_limits_benchmarks_r01.json",("US.ACI.STEEL.TENSION","US.ACI.STEEL.SHEAR","US.ACI.PRYOUT")),
 "aci-esr-group":("us_aci_esr_group_benchmarks_r01.json",("US.ACI.TENSION","US.ACI.SHEAR","US.ACI.STEEL.TENSION","US.ACI.STEEL.SHEAR","US.ACI.PRYOUT","US.ACI.PULLOUT","US.ACI.SPLITTING","US.ACI.INTERACTION")),
 "asce-wind":("us_asce_wind_benchmarks_r01.json",()),
 "joint-limits":("us_joint_limits_benchmarks_r01.json",("US.J2.WELD","US.J2.BASE","US.J3.SHEAR","US.J3.TENSION","US.J2.GROUP.WELD","US.J3.GROUP.SHEAR","US.J3.GROUP.BEARING","US.J3.GROUP.TEAROUT")),
}
@lru_cache(maxsize=4)
def benchmark_groups(package):
    if package!="US_DEVELOPMENT":return ()
    out=[]
    for group,(name,checks) in _GROUPS.items():
        data=(Path(__file__).resolve().parents[1]/"data"/name).read_bytes()
        doc=json.loads(data)
        controls=[{"case_id":case["id"],"source_class":case.get("case_type","PUBLISHED_WORKED_EXAMPLE"),"methods":(["STATIC_STRENGTH_DIAGNOSTIC"] if group=="aci-breakout" and "expected_factored_kn" in case else ["SOURCE_PRODUCT_LIMIT_DIAGNOSTIC"] if group=="aci-product" and "expected_factored_kn" in case else ["SOURCE_GROUP_LRFD"] if group=="aci-esr-group" else ["PRESSURE_DIAGNOSTIC"] if group=="asce-wind" and "expected_psf" in case else [k for k in ("LRFD","ASD") if k in case.get("expected",{})])} for case in doc["cases"]]
        if group=="r21-shear":
            for control,case in zip(controls,doc["cases"]):
                control.update(source_class=case["source_class"],methods=list(case["methods"]),linked_check_ids=["US.G5"] if case["kind"]=="G5" else ["US.G6.MINOR"] if case["id"]=="G.6-regression" else ["US.G2.MAJOR"] if case["kind"]=="G2" else [])
        if group=="joint-limits":
            for control,case in zip(controls,doc["cases"]):
                control["linked_check_ids"]={"WELD":["US.J2.WELD","US.J2.BASE"],"BOLT":["US.J3.SHEAR","US.J3.TENSION"],"ECCENTRIC_BOLT":["US.J3.GROUP.SHEAR","US.J3.GROUP.BEARING","US.J3.GROUP.TEAROUT"],"ECCENTRIC_WELD":["US.J2.GROUP.WELD"]}[case["kind"]]
        if group=="f3-f6-e4":
            for control,case in zip(controls,doc["cases"]):
                control["linked_check_ids"]={"F3":["US.F3"],"F6":["US.F6"],"E4":["US.E4"]}.get(case["kind"],[])
        # Some existing source datasets spell the expectations differently:
        # no invented method coverage if the explicit expected map is absent.
        out.append({"group_id":group,"dataset":name,"dataset_sha256":hashlib.sha256(data).hexdigest(),"source":doc["source"],
                    "source_url":doc["source_url"],"scope":doc["scope"],"linked_check_ids":list(checks),"controls":controls,
                    "source_case_count":len(controls),"method_control_count":sum(len(c["methods"]) for c in controls),
                    "validation_status":"LOADABLE_REFERENCE_CONTROL_NOT_CURRENT_RUN"})
    from core.bentley_benchmark_register import linked_groups
    out.extend(linked_groups())
    return tuple(out)

@lru_cache(maxsize=4)
def evaluator_sources(package):
    files={"UK_LEGACY":("bs5950_check.py",),"EUROCODE":("eurocode_check.py",),
           "US_DEVELOPMENT":("us_code_basis.py","us_chapter_c.py","us_h_binding.py","us_h1b16.py","bentley_benchmark_register.py","us_h1_bounds.py","us_h3_round.py","us_h3_combined.py","us_joint_limits.py","workbench_joint_connections.py","us_interaction.py","us_source_intake.py","us_asce_combinations.py","us_asce_seismic.py","us_asce_directional.py","us_asce_wind.py","us_g2_binding.py","us_member_eg.py","us_member_binding.py","us_shear_extended.py","us_binding_basis.py","us_flexure.py","us_flexure_torsion.py","us_ltb_segments.py","us_aci_group_binding.py","us_aci_base_binding.py","us_aci_base_limits.py","us_aci_foundation_binding.py","us_aci_foundation_limits.py","us_aci_sleeper_binding.py","us_aci_support_actions.py","us_aci_breakout.py","us_aci_product_limits.py","us_aci_esr_group.py")}.get(package,())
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
             input_ids=(),steps=(),reason=None,lower=False,station=None,clause=None,validation="IMPLEMENTED_SCOPE_NOT_FULLY_QUALIFIED",source=None,entity_kind="members"):
        d=defmap[cid]
        receipts.append({**d,"receipt_id":_key(identity,cid,entity_kind,mid,cname),"entity_kind":entity_kind,"entity_id":mid,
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
                    emit(mid,cname,"US.H1",status=h["Status"],applicability="IN_SCOPE",ur=g["ur"],input_ids=ids,steps=steps,lower=True,station=station,clause=g["clause"],reason=h.get("scope"),source={"class":h["source_class"],"reference":h["capacity_reference"],"sample_count":h["station_count"],"continuous_enclosure":{**h["continuous_enclosure"],"physical_equilibrium_status":result.get("equilibrium_by_combo",{}).get(cname,{}).get("status","NOT_EVALUATED")} if h.get("continuous_enclosure") else None})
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
                    steps=(step("demand","Maximum absolute signed major-web shear",c["demand_kn"],"kN",lo,hi),step("web_limit_a","G2.1(a) slenderness limit",c["g21a_limit"],"1",e,fy,htw),step("web_limit_b","Cv1=1 slenderness limit",c["g21b_cv1_limit"],"1",e,fy,htw),step("shear_area","Web shear area",c["shear_area_mm2"],"mm²",d,t),step("cv1","Shear buckling coefficient Cv1",c["cv"],"1",fy,e,htw),step("nominal","Nominal shear resistance",c["nominal_kn"],"kN",d,t,fy,e,htw),step("resistance","LRFD available resistance",c["available_kn"],"kN",d,t,fy,e,htw,phi),step("ur","Demand / available resistance",c["ur"],"1",*ids))
                    emit(mid,cname,"US.G2.MAJOR",status=g["Status"],applicability="IN_SCOPE",ur=c["ur"],demand={"value":c["demand_kn"],"unit":"kN"},resistance={"value":c["available_kn"],"unit":"kN"},input_ids=ids,steps=steps,clause=c["clauses"][0],reason=g["scope"],source={"class":g["source_class"],"reference":b["section_reference"],"material_reference":b["material_reference"],"web_ratio_reference":b["clear_web_reference"]})
                else:emit(mid,cname,"US.G2.MAJOR",reason=g.get("reason") or "No current source-declared G2 major-web binding")
                added=design.get("additional_member_case_checks",{}).get(cname,{})
                pair=added.get("H1B16",{})
                if pair.get("method_comparisons"):
                    b=pair["source_binding"]
                    for method,rec in pair["method_comparisons"].items():
                        case=rec["case_id"];st=rec["governing_station"];c=st["check"];r=rec["resistance"];ids=[]
                        for k,v in st["section"].items():
                            ids.append(make_input(mid,"FEA_STATION","H1B16."+method+"."+k,k,v,"kN·m" if k.endswith("knm") else "kN","NATIVE_SIGNED_CONCURRENT_STATION",case))
                        for k,v in c["available"].items():
                            ids.append(make_input(mid,"MEMBER_SOURCE","H1B16."+method+"."+k,k,v,"kN·m" if k.endswith("knm") else "kN","SOURCE_FORMULA_2016",case,b["section_reference"]))
                        steps=[step("axial_ratio","Axial ratio",c["p_ratio"],"1",*ids),step("major_ratio","Major ratio",c["mx_ratio"],"1",*ids),step("minor_ratio","Minor ratio",c["my_ratio"],"1",*ids),step("ur",method+" "+c["clause"],c["ur"],"1",*ids)]
                        emit(mid,case,"US.H1B16",status=rec["status"],applicability="IN_SCOPE",ur=rec["ur"],input_ids=ids,steps=steps,station={"x_m":st["x_m"],"side":st.get("sample_side","native_quarter")},clause=c["clause"],reason=rec["scope"],source={"class":pair["source_class"],"reference":b["section_reference"],"method":method,"comparison":rec,"paired_method_comparisons":pair["method_comparisons"],"declared_cb_reference":b["declared_cb_reference"],"physical_equilibrium_status":result.get("equilibrium_by_combo",{}).get(case,{}).get("status","NOT_EVALUATED")})
                elif isinstance(model.design_opts.get("us_member_bindings",{}).get(mid,{}).get(cname,{}).get("H1B16"),dict):
                    emit(mid,cname,"US.H1B16",reason=pair.get("reason","No current verified H1.B binding"))

                for kind,cid in (("G6","US.G6.MINOR"),("G5","US.G5"),("E3","US.E3"),("WCOMP","US.WCOMP"),("WCOMP16","US.WCOMP16"),("F2Y","US.F2Y"),("F2LTB","US.F2LTB"),("F2LTB16","US.F2LTB16"),("F3","US.F3"),("F6","US.F6"),("E4","US.E4"),("H3T","US.H3T"),("H3C","US.H3C")):
                    a=added.get(kind,{})
                    if a.get("Gov. UR") is None:
                        emit(mid,cname,cid,reason=a.get("reason") or "No current source-declared "+kind+" binding");continue
                    if kind=="H3C":
                        c=a["check"];b=a["source_binding"];st=a["station"];bound=a["enclosure"];ids=[];act={};caps={}
                        for k,v in st["section"].items():
                            u="kN·m" if k.endswith("_knm") else "kN"
                            act[k]=make_input(mid,"FEA_STATION",_key("H3C."+k,st["x_m"],st["sample_side"]),k,v,u,"NATIVE_SIGNED_CONCURRENT_STATION",cname);ids.append(act[k])
                        from core.us_h3_combined import CAPACITY_KEYS
                        for k in CAPACITY_KEYS:
                            caps[k]=make_input(mid,"H3_CAPACITY","H3C."+k,k,b[k],"kN·m" if k.endswith("_knm") else "kN","SOURCE_FORMULA_H3_1" if k=="torsion_available_knm" else "PROJECT_DECLARED",cname,b["wall_thickness_reference"] if k=="torsion_available_knm" else b["h3_capacity_reference"]);ids.append(caps[k])
                        od=make_input(mid,"MEMBER_SOURCE","H3C.od_mm","Actual HSS diameter",a["actual_geometry"]["d_mm"],"mm","NATIVE_SECTION_GEOMETRY",cname,b["section_reference"])
                        wall=make_input(mid,"MEMBER_SOURCE","H3C.wall_mm","Actual design wall",a["actual_geometry"]["tw_mm"],"mm","NATIVE_SECTION_GEOMETRY",cname,b["wall_thickness_reference"])
                        length=make_input(mid,"MODEL","H3C.length_mm","Complete actual physical length",b["length_mm"],"mm","NATIVE_SECTION_GEOMETRY",cname)
                        fy=make_input(mid,"MEMBER_SOURCE","H3C.fy","Source yield strength",b["fy_mpa"],"MPa","PROJECT_DECLARED",cname,b["material_reference"])
                        e=make_input(mid,"MEMBER_SOURCE","H3C.e","Analysis E",b["e_mpa"],"MPa","PROJECT_DECLARED",cname,b["material_reference"])
                        ids.extend((od,wall,length,fy,e))
                        steps=[step("torsion_resistance","H3.1 torsional available strength",b["torsion_available_knm"],"kN·m",od,wall,length,fy,e,caps["torsion_available_knm"]),step("axial_ratio","Absolute axial / applicable strength",c["axial_ratio"],"1",act["N_compression_kn"],caps["axial_compression_kn"],caps["axial_tension_kn"]),step("major_ratio","Major moment ratio",c["major_ratio"],"1",act["M_major_knm"],caps["major_available_knm"]),step("minor_ratio","Minor moment ratio",c["minor_ratio"],"1",act["M_minor_knm"],caps["minor_available_knm"]),step("shear_ratio","Maximum concurrent directional shear ratio",c["shear_ratio"],"1",act["Vy_kn"],act["Vz_kn"],caps["major_shear_available_kn"],caps["minor_shear_available_kn"]),step("torsion_ratio","Torsion ratio and 0.2 branch",c["torsion_ratio"],"1",act["T_knm"],caps["torsion_available_knm"]),step("ur","Concurrent interaction governing screen",c["ur"],"1",*ids)]
                        high=bound["upper_bound_ur"];low=bound["lower_bound_ur"]
                        continuous={**bound,"threshold_status":"DEMONSTRATED_FAILURE" if low>1 else "BOUNDED_AT_OR_BELOW_UNITY" if high<=1 else "STRADDLES_UNITY","physical_equilibrium_status":result.get("equilibrium_by_combo",{}).get(cname,{}).get("status","NOT_EVALUATED")}
                        emit(mid,cname,cid,status=a["Status"],applicability="IN_SCOPE",ur=c["ur"],input_ids=ids,steps=steps,lower=True,station={"x_m":st["x_m"],"side":st["sample_side"]},clause=c["clause"],reason=a["scope"],source={"class":a["source_class"],"reference":b["h3_capacity_reference"],"chapter_c_reference":b["chapter_c_reference"],"wall_reference":b["wall_thickness_reference"],"branch":c["branch"],"continuous_enclosure":continuous})
                        continue
                    c=a["check"];b=a["source_binding"];unit="kN·m" if kind in ("F2Y","F2LTB","F2LTB16","F3","F6","H3T") else "kN"
                    ids=[]
                    d=make_input(mid,"FEA_ACTION",kind+"."+a["native_action_field"],"Exact native governing interval maximum moment" if kind in ("F2LTB","F2LTB16") else "Exact native section demand envelope",a["native_action_value"],unit,"NATIVE_MEMBER_ENVELOPE",cname);ids.append(d)
                    fy=make_input(mid,"MEMBER_SOURCE",kind+".fy","Yield strength",b["fy_mpa"],"MPa","PROJECT_DECLARED",cname,b["material_reference"]);ids.append(fy)
                    e=make_input(mid,"MEMBER_SOURCE",kind+".e","Analysis E",b["e_mpa"],"MPa","PROJECT_DECLARED",cname,b["material_reference"]);ids.append(e)
                    geo={}
                    for field,value in a["actual_geometry"].items():
                        u="mm³" if field in ("zx_mm3","sx_mm3","zy_mm3","sy_mm3") else "mm²" if field=="ag_mm2" else "mm⁴" if field in ("j_mm4","ix_mm4","iy_mm4") else "mm"
                        geo[field]=make_input(mid,"DERIVED_SECTION",kind+"."+field,"Actual solved "+field,value,u,"NATIVE_SECTION_GEOMETRY",cname,b["section_reference"]);ids.append(geo[field])
                    phi=make_input(mid,"CODE_FACTOR",kind+".phi","LRFD resistance factor",c["phi"],"1","EXISTING_CODE_FORMULA");ids.append(phi)
                    extras=[]
                    if kind=="G6":
                        tor=make_input(mid,"FEA_ACTION","G6.T_knm","Exact native torsion envelope",a["native_torsion_knm"],"kN·m","NATIVE_MEMBER_ENVELOPE",cname);ids.append(tor)
                        extras.extend((step("torsion_scope","Torsion scope check",a["native_torsion_knm"],"kN·m",tor),step("flange_ratio","Flange width / two thicknesses",c["flange_ratio"],"1",geo["bf_mm"],geo["tf_mm"]),step("cv2_limit","Cv2=1 slenderness limit",c["cv2_limit"],"1",e,fy),step("shear_area","Two flange shear areas",c["shear_area_mm2"],"mm²",geo["bf_mm"],geo["tf_mm"])))
                        nominal=c["nominal_kn"];available=c["available_kn"];clause="G6-1";nomids=(fy,geo["bf_mm"],geo["tf_mm"])
                    elif kind=="G5":
                        nt=make_input(mid,"MEMBER_SOURCE","G5.nominal_wall_mm","Declared A500 nominal wall",b["nominal_wall_mm"],"mm","PROJECT_DECLARED",cname,b["wall_thickness_reference"]);ids.append(nt)
                        signed=[]
                        for axis,row in a["native_signed_shear_extrema"].items():
                            for limit,value in row.items():signed.append(make_input(mid,"FEA_ACTION","G5."+axis+"."+limit,limit+" signed "+axis,value,"kN","NATIVE_SECTION_EXTREMA",cname))
                        ids.extend(signed);extras.extend((step("signed_demand","Governing exact signed uniaxial shear magnitude",c["demand_kn"],"kN",*signed),step("design_wall","Source B4.2 design wall",a["actual_geometry"]["tw_mm"],"mm",nt,geo["tw_mm"]),step("dt","Outer diameter/design wall",c["clear_ratio"],"1",geo["d_mm"],geo["tw_mm"]),step("fcr_b","G5-2b length-independent buckling stress",c["fcr_b_mpa"],"MPa",e,geo["d_mm"],geo["tw_mm"]),step("yield_cap","0.6 Fy; reached by G5-2b without inferred Lv",c["yield_cap_mpa"],"MPa",fy),step("shear_area","Half actual design gross area",c["shear_area_mm2"],"mm2",geo["ag_mm2"])))
                        nominal=c["nominal_kn"];available=c["available_kn"];clause=c["clause"];nomids=(fy,e,geo["d_mm"],geo["tw_mm"],geo["ag_mm2"])
                    elif kind=="H3T":
                        length=make_input(mid,"MODEL","H3T.length_mm","Actual complete physical member length",b["length_mm"],"mm","NATIVE_SECTION_GEOMETRY",cname);ids.append(length)
                        nt=make_input(mid,"MEMBER_SOURCE","H3T.nominal_wall_mm","Source nominal wall thickness",b["nominal_wall_mm"],"mm","PROJECT_DECLARED",cname,b["wall_thickness_reference"]);ids.append(nt)
                        extras.extend((step("design_wall","B4.2 design wall (source rounded)",a["actual_geometry"]["tw_mm"],"mm",nt,geo["tw_mm"]),step("dt","Diameter / design wall",c["dt"],"1",geo["d_mm"],geo["tw_mm"]),step("ld","Physical length / diameter",c["ld"],"1",length,geo["d_mm"]),step("fcr_a","H3-2a elastic torsional buckling",c["fcr_a_mpa"],"MPa",e,length,geo["d_mm"],geo["tw_mm"]),step("fcr_b","H3-2b elastic torsional buckling",c["fcr_b_mpa"],"MPa",e,geo["d_mm"],geo["tw_mm"]),step("yield_cap","0.6 Fy limit",c["yield_cap_mpa"],"MPa",fy),step("fcr","Critical stress, maximum elastic branches capped by yield",c["fcr_mpa"],"MPa",e,fy,length,geo["d_mm"],geo["tw_mm"]),step("C","Conservative H3 torsional constant C",c["C_mm3"],"mm³",geo["d_mm"],geo["tw_mm"])))
                        # B/tf confirm circular section; design I/J remain exact source geometry, not formula inputs.
                        extras.append(step("circle_scope","Actual circular geometry confirmed",1,"1",geo["bf_mm"],geo["tf_mm"],geo["ix_mm4"],geo["iy_mm4"],geo["j_mm4"]))
                        nominal=c["nominal_knm"];available=c["available_knm"];clause=c["clause"];nomids=(fy,e,length,geo["d_mm"],geo["tw_mm"])
                    elif kind in ("WCOMP","WCOMP16"):
                        lengths={}
                        for field in ("lx_eff_mm","ly_eff_mm","lz_eff_mm"):
                            lengths[field]=make_input(mid,"MEMBER_SOURCE",kind+"."+field,field,b[field],"mm","PROJECT_DECLARED",cname,b["restraint_reference"]);ids.append(lengths[field])
                        gg=make_input(mid,"MEMBER_SOURCE",kind+".g_mpa","Declared code calculation G",b["g_mpa"],"MPa","PROJECT_DECLARED",cname,b["material_reference"])
                        ga=make_input(mid,"MODEL",kind+".analysis_g_mpa","Actual analysis G (not substituted)",b["analysis_g_mpa"],"MPa","NATIVE_ANALYSIS",cname)
                        cw=make_input(mid,"MEMBER_SOURCE",kind+".cw_mm6","Source warping constant",b["cw_mm6"],"mm⁶","PROJECT_DECLARED",cname,b["w_property_reference"])
                        htw=make_input(mid,"MEMBER_SOURCE",kind+".h_tw","Source clear web ratio",b["clear_web_ratio"],"1","PROJECT_DECLARED",cname,b["clear_web_reference"])
                        scope=make_input(mid,"MEMBER_SOURCE",kind+".scope","Declared centered bracing and symmetry",b["w_scope_reference"],"1","PROJECT_DECLARED",cname,b["restraint_reference"])
                        ids.extend((gg,ga,cw,htw,scope))
                        extras.append(step("g_analysis","Actual elastic FEA G (separate from code G)",b["analysis_g_mpa"],"MPa",ga))
                        for field,row in c["classification"].items():
                            deps=(geo["bf_mm"],geo["tf_mm"]) if field.endswith("flange") else (htw,geo["tw_mm"])
                            extras.extend((step(field+"_ratio",field+" = "+row["class"],row["ratio"],"1",*deps),
                                           step(field+"_slender_limit",field+" slender limit",row["slender_limit"],"1",e,fy)))
                            if "compact_limit" in row:extras.append(step(field+"_compact_limit",field+" compact limit",row["compact_limit"],"1",e,fy))
                        nomids=(fy,e,gg,cw,htw,scope,*geo.values(),*lengths.values())
                        for mode,row in c["modes"].items():
                            deps=(e,lengths["lx_eff_mm"],geo["rx_mm"]) if mode=="FLEXURAL_X" else (e,lengths["ly_eff_mm"],geo["ry_mm"]) if mode=="FLEXURAL_Y" else (e,gg,cw,lengths["lz_eff_mm"],geo["j_mm4"],geo["ix_mm4"],geo["iy_mm4"])
                            extras.extend((step(mode+"_Fe",mode+" elastic stress",row["fe_mpa"],"MPa",*deps),
                                           step(mode+("_Fcr" if kind=="WCOMP16" else "_Fn"),mode+(" critical stress (2016)" if kind=="WCOMP16" else " nominal stress"),row["fn_mpa"],"MPa",fy,*deps)))
                            if kind=="WCOMP":
                                extras.extend((step(mode+"_be_f",mode+" effective flange outstand",row["flange"]["effective_width_mm"],"mm",fy,e,geo["bf_mm"],geo["tf_mm"],*deps),
                                               step(mode+"_be_w",mode+" effective clear web",row["web"]["effective_width_mm"],"mm",fy,e,htw,geo["tw_mm"],*deps)))
                            extras.extend((step(mode+"_Ae",mode+(" gross nonslender area" if kind=="WCOMP16" else " effective area"),row["effective_area_mm2"],"mm²",*nomids),
                                           step(mode+"_Pn",mode+" nominal resistance",row["nominal_kn"],"kN",*nomids),
                                           step(mode+"_LRFD",mode+" LRFD resistance",row["lrfd_kn"],"kN",phi,*nomids)))
                            if kind=="WCOMP16":extras.append(step(mode+"_UR",mode+" axial utilization",c["demand_kn"]/row["lrfd_kn"],"1",d,phi,*nomids))
                        if kind=="WCOMP":extras.append(step("pure_axial_h1_ratio","Pure axial H1 illustration only (not governing axial UR)",c["pure_axial_h1_ratio"],"1",d,phi,*nomids))
                        else:
                            physical=make_input(mid,"MODEL",kind+".physical_length_mm","Actual physical member length",b["physical_length_mm"],"mm","NATIVE_GEOMETRY",cname);ids.append(physical)
                            extras.append(step("physical_length","Physical member length; declared design lengths are NOT physical braces",b["physical_length_mm"],"mm",physical,*lengths.values()))
                        nominal=c["nominal_kn"];available=c["available_kn"];clause="B4.1 / E3 / E4-2 (360-16 comparison)" if kind=="WCOMP16" else "B4.1 / E3 / E4(a) / E7 (comparison)"
                    elif kind=="E4":
                        lengths={}
                        for f in ("lx_eff_mm","ly_eff_mm","lz_eff_mm"):
                            lengths[f]=make_input(mid,"MEMBER_SOURCE",kind+"."+f,f,b[f],"mm","PROJECT_DECLARED",cname,b["restraint_reference"]);ids.append(lengths[f])
                        gg=make_input(mid,"MEMBER_SOURCE","E4.g_mpa","Actual analysis shear modulus",b["g_mpa"],"MPa","PROJECT_DECLARED_MATCHED_ANALYSIS",cname,b["material_reference"])
                        cw=make_input(mid,"MEMBER_SOURCE","E4.cw_mm6","Source warping constant",b["cw_mm6"],"mm⁶","PROJECT_DECLARED",cname,b["tee_property_reference"])
                        yo=make_input(mid,"MEMBER_SOURCE","E4.y0_mm","Source shear-center offset from centroid",b["y0_mm"],"mm","PROJECT_DECLARED",cname,b["tee_property_reference"])
                        ids.extend((gg,cw,yo));le_x,le_y,le_z=(lengths[f] for f in ("lx_eff_mm","ly_eff_mm","lz_eff_mm"))
                        extras.extend((step("flange_ratio","Flange width / two thicknesses",c["flange_ratio"],"1",geo["bf_mm"],geo["tf_mm"]),step("flange_limit","Nonslender flange limit",c["flange_limit"],"1",e,fy),step("stem_ratio","Tee depth / stem thickness",c["stem_ratio"],"1",geo["d_mm"],geo["tw_mm"]),step("stem_limit","Nonslender stem limit",c["stem_limit"],"1",e,fy),step("polar_radius_sq","Polar radius squared",c["polar_radius_sq_mm2"],"mm²",geo["ix_mm4"],geo["iy_mm4"],geo["ag_mm2"],yo),step("H","Shear-center factor H",c["H"],"1",geo["ix_mm4"],geo["iy_mm4"],geo["ag_mm2"],yo),step("Fex","Elastic flexural buckling, source x-x",c["elastic_modes_mpa"]["FLEXURAL_X"],"MPa",e,le_x,geo["rx_mm"]),step("Fey","Elastic flexural buckling, source y-y",c["elastic_modes_mpa"]["FLEXURAL_Y"],"MPa",e,le_y,geo["ry_mm"]),step("Fez","Uncoupled elastic torsional stress",c["torsional_uncoupled_mpa"],"MPa",e,gg,cw,le_z,geo["j_mm4"],geo["ag_mm2"],geo["ix_mm4"],geo["iy_mm4"],yo),step("Fe_coupled","Flexural-torsional low root",c["elastic_modes_mpa"]["FLEXURAL_TORSIONAL_YZ"],"MPa",e,gg,cw,le_z,le_y,geo["ry_mm"],geo["j_mm4"],geo["ag_mm2"],geo["ix_mm4"],geo["iy_mm4"],yo)))
                        nomids=(fy,e,gg,cw,yo,le_x,le_y,le_z,geo["rx_mm"],geo["ry_mm"],geo["ag_mm2"],geo["ix_mm4"],geo["iy_mm4"],geo["j_mm4"])
                        extras.append(step("Fn","Governing nominal compression stress",c["fn_mpa"],"MPa",*nomids))
                        nominal=c["nominal_kn"];available=c["available_kn"];clause=c["clause"]
                    elif kind=="F6":
                        tor=make_input(mid,"FEA_ACTION","F6.T_knm","Exact native torsion envelope",a["native_torsion_knm"],"kN·m","NATIVE_MEMBER_ENVELOPE",cname);ids.append(tor)
                        extras.extend((step("torsion_scope","Torsion scope check",a["native_torsion_knm"],"kN·m",tor),step("flange_ratio","Flange width / two thicknesses",c["flange_ratio"],"1",geo["bf_mm"],geo["tf_mm"]),step("flange_limit","Compact flange limit",c["flange_limit"],"1",e,fy),step("plastic","Minor plastic moment",c["plastic_knm"],"kN·m",fy,geo["zy_mm3"]),step("elastic_cap","1.6 times minor elastic yield moment",c["elastic_cap_knm"],"kN·m",fy,geo["sy_mm3"])))
                        nominal=c["nominal_knm"];available=c["available_knm"];clause="F6-1";nomids=(fy,geo["zy_mm3"],geo["sy_mm3"])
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
                        elif kind in ("F2LTB","F2LTB16"):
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
                        elif kind=="F3":
                            restraint=make_input(mid,"MEMBER_SOURCE","F3.continuous_brace_coverage","Reviewed continuous flange/twist and end twist coverage",b["continuous_brace_coverage"],"1","PROJECT_DECLARED",cname,b["restraint_reference"]);ids.append(restraint)
                            tor=make_input(mid,"FEA_ACTION","F3.T_knm","Exact native torsion envelope",a["native_torsion_knm"],"kN·m","NATIVE_MEMBER_ENVELOPE",cname);ids.append(tor)
                            extras.extend((step("restraint_scope","Explicit continuous bracing scope (1 = declared)",1,"1",restraint),step("torsion_scope","Torsion scope check",a["native_torsion_knm"],"kN·m",tor),step("lambda_p","Compact flange boundary",c["lambda_p"],"1",e,fy),step("lambda_r","Slender flange boundary",c["lambda_r"],"1",e,fy),step("plastic","Major plastic moment",c["plastic_knm"],"kN·m",fy,geo["zx_mm3"])))
                            nominal=c["nominal_knm"];available=c["available_knm"];clause="F3-1";nomids=(fy,e,geo["zx_mm3"],geo["sx_mm3"],geo["bf_mm"],geo["tf_mm"])
                        else:
                            extras.append(step("lp","Maximum yielding-only unbraced length Lp",c["lp_mm"],"mm",e,fy,geo["ry_mm"]))
                            extras.append(step("lb_scope","Reviewed maximum unbraced length Lb",c["lb_mm"],"mm",lengths["lb_mm"]))
                            nominal=c["nominal_knm"];available=c["available_knm"];clause="F2-1 / F2-5";nomids=(fy,geo["zx_mm3"])
                    steps=tuple(extras)+(step("nominal","Nominal resistance",nominal,unit,*nomids),step("available","LRFD available resistance",available,unit,*nomids,phi),step("ur","Demand / available resistance",c["ur"],"1",*dict.fromkeys((d,*nomids,phi))))
                    source={"class":a["source_class"],"reference":b["section_reference"],"material_reference":b["material_reference"],"restraint_reference":b["restraint_reference"]}
                    station=None
                    if kind=="G5":source.update(wall_thickness_reference=b["wall_thickness_reference"],regime=c["regime"],source_formula_references=c["references"])
                    if kind=="H3T":source["wall_thickness_reference"]=b["wall_thickness_reference"];source["regime"]=c["regime"]
                    if kind=="WCOMP":source.update(classification=c["classification"],governing_mode=c["governing_mode"],compression_modes={k:{f:v[f] for f in ("fe_mpa","fn_mpa","effective_area_mm2","lrfd_kn","asd_kn")} for k,v in c["modes"].items()},pure_axial_h1_ratio=c["pure_axial_h1_ratio"],analysis_g_mpa=c["analysis_g_mpa"],code_calculation_g_mpa=c["code_calculation_g_mpa"],material_status=c["material_status"],w_property_reference=b["w_property_reference"],w_scope_reference=b["w_scope_reference"],formula_references=c["references"],engineering_qualified=False)
                    if kind=="WCOMP16":
                        source.update(classification=c["classification"],governing_mode=c["governing_mode"],
                                      compression_modes={k:{**{f:v[f] for f in ("fe_mpa","fcr_mpa","effective_area_mm2","lrfd_kn","asd_kn")},"ur":c["demand_kn"]/v["lrfd_kn"]} for k,v in c["modes"].items()},
                                      resistance_edition="360-16",physical_length_mm=b["physical_length_mm"],declared_effective_lengths_mm=c["declared_effective_lengths_mm"],
                                      analysis_g_mpa=c["analysis_g_mpa"],code_calculation_g_mpa=c["code_calculation_g_mpa"],material_status=c["material_status"],
                                      w_property_reference=b["w_property_reference"],w_scope_reference=b["w_scope_reference"],formula_references=c["references"],engineering_qualified=False)
                    if kind=="E4":source["tee_property_reference"]=b["tee_property_reference"];source["source_axis_basis"]="CENTROIDAL_X_X_Y_Y";source["governing_mode"]=c["governing_mode"]
                    if kind in ("F2LTB","F2LTB16"):
                        if kind=="F2LTB16":source.update(resistance_edition="360-16",declared_cb_comparison=c.get("declared_cb_comparison"),actual_cb_asd_available_knm=c["actual_cb_asd_available_knm"],engineering_qualified=False)
                        station={"kind":"NATIVE_EXACT_EXTREMUM","x_m":p["x_m"],"side":"native interval "+str(p["native_interval_m"])}
                        source["unbraced_intervals"]=[{"start_m":v["segment"]["start_m"],"end_m":v["segment"]["end_m"],"peak_x_m":v["segment"]["peak"]["x_m"],"demand_knm":v["check"]["demand_knm"],"capacity_knm":v["check"]["available_knm"],"cb":v["check"]["cb"],"ur":v["check"]["ur"],"status":v["check"]["status"],"regime":v["check"]["regime"], "governing":v["segment"]==a["governing_interval"],
                            "native_major_axis":v["segment"]["native_major_axis"],
                            "signed_min_knm":v["segment"]["signed_min"]["moment_knm"],
                            "signed_max_knm":v["segment"]["signed_max"]["moment_knm"],
                            "compression_flange_sides":v["segment"]["compression_flange_sides"],
                            "brace_side_status":v["brace_side_status"],"brace_start_coverage":v["brace_start_coverage"],
                            "brace_end_coverage":v["brace_end_coverage"]} for v in a["interval_checks"]]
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
    # Source-declared support clauses are separate from steel and combined anchor coverage.
    if package=="US_DEVELOPMENT":
        for sp in model.supports:
            component=result.get("component_design",{}).get("connections",{}).get(sp.id,{})
            cc=component.get("aci_breakout_cases")
            if not isinstance(cc,dict):continue
            for cname,a in cc.items():
                for mode,cid in (("TENSION","US.ACI.TENSION"),("SHEAR","US.ACI.SHEAR")):
                    if a.get("mode")!=mode or a.get("gov_ur") is None:
                        emit(sp.id,cname,cid,entity_kind="supports",reason=a.get("reason") or "No applicable isolated "+mode+" breakout case declaration");continue
                    b=a["binding"];g=b["geometry"];c=a["capacity"];action=a["action"];st=c["steps"];ids=[]
                    def inp(owner,field,label,value,unit,src,ref=None):
                        i=make_input(sp.id,owner,field,label,value,unit,src,cname,ref,entity_kind="supports");ids.append(i);return i
                    axis="Fy_kn" if mode=="TENSION" else "Fx_kn" if b["edge_direction"] in ("+X","-X") else "Fz_kn"
                    reaction=inp("FEA_REACTION","ACI."+axis,"Actual signed frame support reaction",action["native_frame_reaction"][axis],"kN","NATIVE_CONCURRENT_SUPPORT_REACTION",b["load_path_reference"])
                    demand=inp("DERIVED_LOAD","ACI.group_demand_kn","Structure-on-host isolated anchor-group demand",action["anchor_group_demand_kn"],"kN","EXPLICIT_SOLE_CONCENTRIC_PATH",b["load_path_reference"])
                    provenance=b["action_provenance"]
                    role_inputs=[inp("LOAD_SCOPE","ACI.action_scope."+k,"Factored action "+k+" ("+str(provenance["nonzero_factors"][k])+")",v,"—",provenance["origin"],provenance["reference"]) for k,v in provenance["action_roles"].items()]
                    edge=inp("ACI_HOST","ACI.edge_mm","Near concrete edge",g["edge_mm"],"mm","DERIVED_DECLARED_HOST_GEOMETRY",b["host_reference"])
                    space=inp("ACI_HOST","ACI.spacing_mm","Anchor spacing",g["spacing_mm"],"mm","DERIVED_DECLARED_HOST_GEOMETRY",b["host_reference"])
                    side=inp("ACI_HOST","ACI.side_edge_mm","Minimum remote side edge",g["side_edge_mm"],"mm","DERIVED_DECLARED_HOST_GEOMETRY",b["host_reference"])
                    opp=inp("ACI_HOST","ACI.opposite_edge_mm","Opposite edge",g["opposite_edge_mm"],"mm","DERIVED_DECLARED_HOST_GEOMETRY",b["host_reference"])
                    thick=inp("ACI_HOST","ACI.thickness_mm","Host thickness",g["thickness_mm"],"mm","DERIVED_DECLARED_HOST_GEOMETRY",b["host_reference"])
                    surface=inp("ACI_HOST","ACI.surface_y_m","Declared group transfer plane Y",g["surface_y_m"],"m","PROJECT_DECLARED",b["host_reference"])
                    support_y=inp("MODEL","ACI.support_y_m","Actual support resultant Y",g["support_y_m"],"m","PROJECT_MODEL")

                    hef=inp("ACI_SOURCE","ACI.hef_mm","Effective embedment",b["hef_mm"],"mm","PROJECT_DECLARED",b["product_reference"])
                    fc=inp("ACI_SOURCE","ACI.fc_mpa","Concrete cylinder strength",b["fc_mpa"],"MPa","PROJECT_DECLARED",b["source_reference"])
                    phi=inp("ACI_SOURCE","ACI.phi","Source resistance factor",b["phi"],"1","PROJECT_DECLARED",b["source_reference"])
                    lam=inp("ACI_SOURCE","ACI.lambda_a","Normal-weight modification factor",b["lambda_a"],"1","PROJECT_DECLARED",b["source_reference"])
                    product=inp("ACI_PRODUCT","ACI.product_id","Source-specific declared product",b["product_id"],"—","PROJECT_DECLARED",b["product_reference"])
                    common=[edge,space,side,opp,thick,hef]
                    steps=[step("nonseismic_scope","Source-declared nonseismic case gate (1 = confirmed)",1,"1",*role_inputs),step("group_action","Signed support reaction projected to isolated group demand",action["anchor_group_demand_kn"],"kN",reaction,demand),
                           step("min_spacing","ESR-2691 Table 4 coupled minimum spacing",g["min_product_spacing_mm"],"mm",product,edge,side,opp,space),
                           step("min_thickness","ESR-2691 minimum member thickness",g["min_product_thickness_mm"],"mm",product,thick),
                           step("plane_offset","Declared group plane minus support reaction Y",g["surface_y_m"]-g["support_y_m"],"m",surface,support_y),

                           step("projected_area","Clipped group projected concrete area",st["projected_area_mm2"],"mm²",*common),step("single_area","Single projected area",st["single_projected_area_mm2"],"mm²",hef if mode=="TENSION" else edge)]
                    if mode=="SHEAR":
                        da=inp("ACI_SOURCE","ACI.da_mm","Anchor diameter",b["da_mm"],"mm","PROJECT_DECLARED",b["product_reference"])
                        le=inp("ACI_SOURCE","ACI.le_mm","Effective bearing length",b["le_mm"],"mm","PROJECT_DECLARED",b["product_reference"])
                        steps.extend((step("basic_a","Basic shear branch A",st["basic_a_kn"],"kN",fc,da,le,edge,lam),step("basic_b","Basic shear branch B",st["basic_b_kn"],"kN",fc,edge,lam)))
                        basicids=(fc,da,le,edge,lam)
                    else:basicids=(fc,hef,lam)
                    steps.extend((step("basic","Basic breakout capacity",st["basic_kn"],"kN",*basicids),step("nominal","Scoped nominal concrete breakout",st["nominal_kn"],"kN",*dict.fromkeys((*common,*basicids))),step("resistance","Factored concrete breakout capacity",st["factored_kn"],"kN",*dict.fromkeys((*common,*basicids,phi))),step("ur","Isolated actual group demand / factored breakout",a["gov_ur"],"1",*dict.fromkeys((demand,*common,*basicids,phi)))))
                    emit(sp.id,cname,cid,entity_kind="supports",status=a["status"],applicability="IN_SCOPE",ur=a["gov_ur"],demand={"value":action["anchor_group_demand_kn"],"unit":"kN"},resistance={"value":st["factored_kn"],"unit":"kN"},input_ids=ids,steps=steps,clause=c["clause"],reason=a["scope"]+" SI errata not received; no complete anchorage or product qualification.",source={"class":b["source_class"],"reference":b["source_reference"],"product_reference":b["product_reference"],"host_reference":b["host_reference"],"load_path_reference":b["load_path_reference"],"action_provenance":b["action_provenance"],"source_correction_status":c["source_correction_status"],"url":c["reference"],"anchor_layout":{"host_rect":b["host_rect"],"anchor_points_xz_m":b["anchor_points_xz_m"],"edge_direction":b["edge_direction"],"support_xz_m":[sp.xyz_m[0],sp.xyz_m[2]],"geometry":g}})
                for kind,cid in (("STEEL_TENSION","US.ACI.STEEL.TENSION"),("STEEL_SHEAR","US.ACI.STEEL.SHEAR"),("PRYOUT","US.ACI.PRYOUT"),("PULLOUT","US.ACI.PULLOUT")):
                    acheck=a.get("product_limit_checks",{}).get(kind,{})
                    if acheck.get("ur") is None:
                        emit(sp.id,cname,cid,entity_kind="supports",reason=acheck.get("reason") or a.get("reason") or "Separate explicit reviewed product/equal participation declaration and applicable mode required");continue
                    b=a["binding"];g=b["geometry"];action=a["action"];ids=[]
                    def pi(owner,field,label,value,unit,src,ref=None):
                        i=make_input(sp.id,owner,field,label,value,unit,src,cname,ref,entity_kind="supports");ids.append(i);return i
                    d=pi("DERIVED_LOAD","ACI.group_demand_kn","Structure-on-host isolated anchor-group demand",action["anchor_group_demand_kn"],"kN","EXPLICIT_SOLE_CONCENTRIC_PATH",b["load_path_reference"])
                    provenance=b["action_provenance"]
                    role_inputs=[pi("LOAD_SCOPE","ACI.action_scope."+k,"Factored action "+k+" ("+str(provenance["nonzero_factors"][k])+")",v,"—",provenance["origin"],provenance["reference"]) for k,v in provenance["action_roles"].items()]
                    product=pi("ACI_PRODUCT","ACI.product_id","Source-specific declared product",b["product_id"],"—","PROJECT_DECLARED",b["product_reference"])
                    ph=pi("ACI_PRODUCT_LIMIT","ACI."+kind+".phi","Source product resistance factor",acheck["phi"],"1","SOURCE_PRODUCT_TABLE",b["product_limits_reference"])
                    es=acheck["steps"];steps=[step("nonseismic_scope","Source-declared nonseismic case gate (1 = confirmed)",1,"1",*role_inputs)]
                    if kind.startswith("STEEL"):
                        n=pi("ACI_PRODUCT_LIMIT","ACI."+kind+".n","Actual declared equal participating anchor count",es["anchor_count"],"1","EXPLICIT_GROUP_DECLARATION",b["product_limits_reference"])
                        per=pi("ACI_PRODUCT_LIMIT","ACI."+kind+".per_anchor_kn","Table 3 published per-anchor nominal steel resistance",es["published_per_anchor_kn"],"kN","ESR2691_TABLE_3",b["product_limits_reference"])
                        nomids=(product,n,per)
                        steps.append(step("group_nominal","Two-anchor group nominal steel strength",acheck["nominal_kn"],"kN",*nomids))
                    else:
                        fc=pi("ACI_SOURCE","ACI.fc_mpa","Concrete cylinder strength",b["fc_mpa"],"MPa","PROJECT_DECLARED",b["source_reference"])
                        hef=pi("ACI_SOURCE","ACI.hef_mm","Effective embedment",b["hef_mm"],"mm","PROJECT_DECLARED",b["product_reference"])
                        lam=pi("ACI_SOURCE","ACI.lambda_a","Normal-weight modification factor",b["lambda_a"],"1","PROJECT_DECLARED",b["source_reference"])
                        edge=pi("ACI_HOST","ACI.edge_mm","Near concrete edge",g["edge_mm"],"mm","DERIVED_DECLARED_HOST_GEOMETRY",b["host_reference"])
                        space=pi("ACI_HOST","ACI.spacing_mm","Anchor spacing",g["spacing_mm"],"mm","DERIVED_DECLARED_HOST_GEOMETRY",b["host_reference"])
                        side=pi("ACI_HOST","ACI.side_edge_mm","Minimum remote side edge",g["side_edge_mm"],"mm","DERIVED_DECLARED_HOST_GEOMETRY",b["host_reference"])
                        opp=pi("ACI_HOST","ACI.opposite_edge_mm","Opposite edge",g["opposite_edge_mm"],"mm","DERIVED_DECLARED_HOST_GEOMETRY",b["host_reference"])
                        thick=pi("ACI_HOST","ACI.thickness_mm","Host thickness",g["thickness_mm"],"mm","DERIVED_DECLARED_HOST_GEOMETRY",b["host_reference"])
                        kcp=pi("ACI_PRODUCT_LIMIT","ACI.PRYOUT.kcp","Source pryout coefficient kcp",es["kcp"],"1","ESR2691_TABLE_3",b["product_limits_reference"])
                        areaids=(edge,space,side,opp,thick,hef);basicids=(fc,hef,lam)
                        nt=tuple(dict.fromkeys((*areaids,*basicids)))
                        steps.extend((step("tension_area","Nominal tension group projected area",es["tension_projection_steps"]["projected_area_mm2"],"mm²",*areaids),step("tension_basic","Basic tension breakout resistance",es["tension_projection_steps"]["basic_kn"],"kN",*basicids),step("nominal_tension","Nominal tension group breakout, not factored tension strength",es["nominal_tension_group_kn"],"kN",*nt),step("kcp","Product pryout coefficient",es["kcp"],"1",hef,kcp,product),step("nominal_pryout","Nominal pryout resistance",acheck["nominal_kn"],"kN",*nt,kcp,product)))
                        nomids=(*nt,kcp,product)
                    steps.extend((step("resistance","Factored isolated product limit resistance",acheck["available_kn"],"kN",*nomids,ph),step("ur","Actual group demand / available resistance",acheck["ur"],"1",d,*nomids,ph)))
                    emit(sp.id,cname,cid,entity_kind="supports",status=acheck["status"],applicability="IN_SCOPE",ur=acheck["ur"],demand={"value":acheck["demand_kn"],"unit":"kN"},resistance={"value":acheck["available_kn"],"unit":"kN"},input_ids=ids,steps=steps,clause=acheck["clause"],reason=acheck["scope"],source={"class":"PROJECT_DECLARED_SOURCE_PRODUCT_TABLE","reference":acheck["source_reference"],"url":acheck["reference"],"source_correction_status":acheck["source_correction_status"],"action_provenance":b["action_provenance"]})
    if package=="US_DEVELOPMENT":
        for sl in model.sleepers:
            r=result.get("component_design",{}).get("sleepers",{}).get(sl.id,{})
            if r.get("screen_tier")!="aci_isolated_sleeper" or not r.get("binding"):continue
            b=r["binding"];cname=b["case_id"]
            for name,cid in (("flexure","US.ACI.SLEEPER.FLEXURE"),("shear","US.ACI.SLEEPER.SHEAR")):
                c=r["checks"][name];ids=[make_input(sl.id,"DERIVED_LOAD","ACI.sleeper.actions","Actual factored sleeper point loads",r["actual_loads"],"kN / m","CANONICAL_NAMED_INTERFACE",cname,b["source_reference"],entity_kind="sleepers")]
                ids.append(make_input(sl.id,"DERIVED_LOAD","ACI.sleeper.weight","Explicit factored sleeper weight",r["factored_weight_kn_m"],"kN/m","PROJECT_DECLARED",cname,b["source_reference"],entity_kind="sleepers"))
                for k,v in b["inputs"].items():
                    ids.append(make_input(sl.id,"ACI_SLEEPPER_DECLARATION",k,k.replace("_"," "),v,"MPa" if k.endswith("_mpa") else "mm²" if k.endswith("_mm2") else "mm","PROJECT_DECLARED",cname,b["reinforcement_reference"],entity_kind="sleepers"))
                steps=[step("demand","Actual simple-span sectional demand",c["demand"],c["unit"],*ids)]
                steps.extend(step(k,k.replace("_"," "),v,"—",*ids) for k,v in c["steps"].items() if _finite(v))
                steps.append(step("ur","Demand / available resistance",c["ur"],"1",*ids))
                emit(sl.id,cname,cid,entity_kind="sleepers",status=c["status"],applicability="IN_SCOPE",ur=c["ur"],demand={"value":c["demand"],"unit":c["unit"]},resistance={"value":c["resistance"],"unit":c["unit"]},input_ids=ids,steps=steps,clause=c["clause"],reason=r["scope"],source={"class":"PROJECT_DECLARED_ACI_SOURCE_SCOPE","reference":b["source_reference"],"action_provenance":b["action_provenance"]})
    if package=="US_DEVELOPMENT":
        pad_ids={"flexure_x":"US.ACI.PAD.FLEXURE.X","flexure_z":"US.ACI.PAD.FLEXURE.Z","shear_x":"US.ACI.PAD.SHEAR.X","shear_z":"US.ACI.PAD.SHEAR.Z","punching":"US.ACI.PAD.PUNCHING","bearing_sls":"US.ACI.PAD.BEARING"}
        for f in model.foundations:
            r=result.get("component_design",{}).get("foundations",{}).get(f.id,{})
            if r.get("screen_tier")!="aci_isolated_square_pad" or not r.get("binding"):continue
            b=r["binding"]
            for name,cid in pad_ids.items():
                c=r["checks"][name];cname=b["sls_case"] if name=="bearing_sls" else b["uls_case"];rr=r["sls_reaction"] if name=="bearing_sls" else r["uls_reaction"]
                ids=[make_input(f.id,"DERIVED_LOAD","ACI.pad.reaction","Actual named concentric support reaction",rr["Fy_kn"],"kN","NATIVE_NAMED_ACTION",cname,b["source_reference"],entity_kind="foundations")]
                for k,v in {**b["geometry"],**b["inputs"]}.items():
                    unit="mm²/m" if k.endswith("_mm2_m") else "m" if k.endswith("_m") else "mm" if k.endswith("_mm") else "MPa" if k.endswith("_mpa") else "kPa" if k.endswith("_kpa") else "kN/m³" if k.endswith("_kn_m3") else "1"
                    ids.append(make_input(f.id,"ACI_PAD_DECLARATION",k,k.replace("_"," "),v,unit,"PROJECT_DECLARED",cname,b["reinforcement_reference"],entity_kind="foundations"))
                steps=[step("soil_pressure","Actual uniform gross SLS soil pressure" if name=="bearing_sls" else "Net factored structural soil pressure",r["gross_sls_kpa"] if name=="bearing_sls" else r["net_structural_kpa"],"kPa",*ids)]
                steps.extend(step(k,k.replace("_"," "),v,"—",*ids) for k,v in c["steps"].items() if _finite(v))
                steps.extend((step("resistance","Available scoped resistance",c["resistance"],c["unit"],*ids),step("ur","Demand / resistance",c["ur"],"1",*ids)))
                emit(f.id,cname,cid,entity_kind="foundations",status=c["status"],applicability="IN_SCOPE",ur=c["ur"],demand={"value":c["demand"],"unit":c["unit"]},resistance={"value":c["resistance"],"unit":c["unit"]},input_ids=ids,steps=steps,clause=c["clause"],reason=r["scope"],source={"class":"PROJECT_DECLARED_ACI_SOURCE_SCOPE","reference":b["source_reference"],"action_provenance":b["action_provenance"]})
    if package=="US_DEVELOPMENT":
        for sp in model.supports:
            rows=result.get("component_design",{}).get("connections",{}).get(sp.id,{}).get("aci_base_limit_cases",{})
            for cname,c in rows.items():
                if not c.get("check_id"):continue
                cid=c["check_id"];
                if "binding" not in c:
                    emit(sp.id,cname,cid,entity_kind="supports",reason=c.get("reason") or "Current applicable base limit declaration required");continue
                b=c["binding"];ids=[]
                d=make_input(sp.id,"DERIVED_LOAD","ACI.signed_support_actions","Signed structure-on-host force [Fx,Fy,Fz]",c["structure_on_host_kn"],"kN","NATIVE_NAMED_ACTION",cname,b["load_path_reference"],entity_kind="supports");ids.append(d)
                for k,v in b["geometry"].items():
                    ids.append(make_input(sp.id,"ACI_HOST",k,k.replace("_"," "),v,"mm","PROJECT_DECLARED",cname,b["source_reference"],entity_kind="supports"))
                for k in ("fc_mpa","tension_available_kn","shear_available_kn","anchor_points_xz_m","edge_direction"):
                    if k in b:ids.append(make_input(sp.id,"ACI_SOURCE",k,k.replace("_"," "),b[k],"MPa" if k.endswith("_mpa") else "kN" if k.endswith("_kn") else "m" if k.endswith("_m") else "—","PROJECT_DECLARED",cname,b["source_reference"],entity_kind="supports"))
                ids.append(make_input(sp.id,"ACI_HOST","host_depth_mm","Host thickness",b["host_rect"]["thickness_mm"],"mm","PROJECT_DECLARED",cname,b["source_reference"],entity_kind="supports"))
                steps=[step(k,k.replace("_"," "),v,"mm²" if k.endswith("_mm2") else "mm" if k.endswith("_mm") else "1",*ids) for k,v in c["steps"].items() if _finite(v)]
                if "available_kn" in c:steps.append(step("bearing_resistance","Factored concrete bearing capacity",c["available_kn"],"kN",*ids))
                steps.append(step("ur","Isolated utilization",c.get("ur"),"1",*ids))
                emit(sp.id,cname,cid,entity_kind="supports",status=c["status"],applicability="IN_SCOPE",ur=c.get("ur"),input_ids=ids,steps=steps,demand={"value":c["demand_kn"],"unit":"kN"} if "demand_kn" in c else {"value":[c["tension_kn"],c["shear_kn"]],"unit":"kN"},resistance={"value":c["available_kn"],"unit":"kN"} if "available_kn" in c else {"value":[b["tension_available_kn"],b["shear_available_kn"]],"unit":"kN"},reason=c["scope"],source={"class":"PROJECT_DECLARED_ACI_SOURCE_SCOPE","reference":b["source_reference"],"action_provenance":b["action_provenance"]})
                if c.get("diagnostic_ur") is not None:receipts[-1].update(diagnostic_utilization=c["diagnostic_ur"],ratio_kind="DIAGNOSTIC_UNBALANCED",demand_integrity=c.get("demand_integrity"))
                if b.get("kind")=="ESR_GROUP" and c.get("source_product"):
                    product=c["source_product"]
                    ids.append(make_input(sp.id,"ACI_SOURCE","ACI.product_id","Exact ESR product",product["product_id"],"-","PROJECT_DECLARED",cname,b["product_reference"],entity_kind="supports"))
                    ids.append(make_input(sp.id,"ACI_SOURCE","ACI.cracked_state","Service concrete condition",product["cracked_state"],"-","PROJECT_DECLARED",cname,b["product_reference"],entity_kind="supports"))
                    link={"TENSION_BREAKOUT":"US.ACI.TENSION","STEEL_TENSION":"US.ACI.STEEL.TENSION","SHEAR_BREAKOUT":"US.ACI.SHEAR","STEEL_SHEAR":"US.ACI.STEEL.SHEAR","PRYOUT":"US.ACI.PRYOUT","PULLOUT":"US.ACI.PULLOUT","SPLITTING":"US.ACI.SPLITTING"}
                    src={"class":"PROJECT_DECLARED_ESR2691_TABLE_SOURCE","reference":b["product_reference"],"url":"https://cdn-v2.icc-es.org/wp-content/uploads/report-directory/ESR-2691.pdf","source_pdf_sha256":product["source_pdf_sha256"],"action_provenance":b["action_provenance"]}
                    for key,row in product["limit_states"].items():
                        ur=row.get("ur") if c.get("ur") is not None else None
                        rowsteps=[step(k,k.replace("_"," "),v,"mm²" if k.endswith("_mm2") else "mm" if k.endswith("_mm") else "kN" if k.endswith("_kn") else "1",*ids) for k,v in row.get("steps",{}).items() if _finite(v)]
                        if row.get("available_kn") is not None:rowsteps.extend((step("available","Factored source product resistance",row["available_kn"],"kN",*ids),step("demand","Actual current group demand",row["demand_kn"],"kN",*ids),step("ur","Demand / resistance",ur,"1",*ids)))
                        if not rowsteps:rowsteps.append(step("applicability","Source-specific disposition; no numeric resistance",None,"-",*ids))
                        status=row["status"] if c.get("ur") is not None or row["status"]=="FAIL" else "NOT_EVALUATED"
                        emit(sp.id,cname,link[key],entity_kind="supports",status=status,applicability="SOURCE_PRODUCT_NOT_APPLICABLE" if key=="PULLOUT" else "IN_SCOPE",ur=ur,input_ids=ids,steps=rowsteps,clause=row["clause"],demand={"value":row["demand_kn"],"unit":"kN"} if "demand_kn" in row else None,resistance={"value":row["available_kn"],"unit":"kN"} if row.get("available_kn") is not None else None,reason=row.get("reason") or product["scope"],source=src)
    if package=="US_DEVELOPMENT":
        for conn in result.get("component_design",{}).get("joint_connections",{}).get("checks",[]):
            if conn.get("end") not in ("i","j") or not conn.get("member_id"):continue
            mid=_key(conn["member_id"],conn["end"])
            check_ids={"us_longitudinal_fillet":("US.J2.WELD","US.J2.BASE"),"us_single_bearing_bolt":("US.J3.SHEAR","US.J3.TENSION"),"us_eccentric_bearing_group":("US.J3.GROUP.SHEAR","US.J3.GROUP.BEARING","US.J3.GROUP.TEAROUT"),"us_eccentric_fillet_group":("US.J2.GROUP.WELD",)}.get(conn.get("type"),())
            for cname in result.get("combination_factors",{}).get("ULS",{}):
                c=conn.get("cases",{}).get(cname,{})
                for cid in check_ids:
                    row=c.get("clause_checks",{}).get(cid,{})
                    if not row:
                        emit(mid,cname,cid,entity_kind="member_end",reason=c.get("reason") or conn.get("reason") or "Explicit applicable source-declared member-end path required")
                        continue
                    ids=[]
                    a=make_input(mid,"DERIVED_LOAD","face_actions","Signed member-on-connection face [N,u,v,Mn,Mu,Mv]",c["face_actions"],"kN / kNm","NATIVE_NAMED_ACTION",cname,conn.get("reference"),entity_kind="member_end");ids.append(a)
                    for k,v in c["declared_inputs"].items():
                        unit="mm" if k.endswith("_mm") else "MPa" if k.endswith("_mpa") else "—"
                        ids.append(make_input(mid,"JOINT_DECLARATION",k,k.replace("_"," "),v,unit,"PROJECT_DECLARED",cname,conn.get("reference"),entity_kind="member_end"))
                    steps=[step(k,k.replace("_"," "),v,"—",*ids) for k,v in row.get("steps",{}).items() if _finite(v)]
                    unit="MPa" if "demand_mpa" in row else "kN"
                    demand=row.get("demand_mpa",row.get("demand_kn"));available=row.get("available_mpa",row.get("available_kn"))
                    steps.append(step("resistance","Available isolated resistance",available,unit,*ids))
                    steps.append(step("ratio","Demand / available resistance",row.get("ur",row.get("diagnostic_ur")),"1",*ids))
                    emit(mid,cname,cid,entity_kind="member_end",status=row["status"],applicability="IN_SCOPE",ur=row.get("ur"),demand={"value":demand,"unit":unit},resistance={"value":available,"unit":unit},input_ids=ids,steps=steps,clause=row["clause"],reason=row.get("reason") or row["scope"],source={"class":"PROJECT_DECLARED_AISC_CHAPTER_J","reference":conn.get("reference"),"joint_balance":c.get("joint_balance"),"source_record":c.get("source_record")})
                    if row.get("conservative_screen_ur") is not None:
                        receipts[-1].update(conservative_screen_ur=row["conservative_screen_ur"],ratio_kind="CONSERVATIVE_CAPACITY_BOUND_NOT_EXACT",ligament_basis=row.get("ligament_basis"))
                    if row.get("diagnostic_ur") is not None:
                        receipts[-1].update(diagnostic_utilization=row["diagnostic_ur"],ratio_kind="DIAGNOSTIC_UNBALANCED",demand_integrity=c.get("demand_integrity"),demand_integrity_status="UNBALANCED_OR_UNVERIFIED")
    # Expose the project-specific normative/source gap independently of
    # existing code-specific aggregate status and preserve actual conflicts.
    adoption=result.get("us_code_receipt",{}).get("jurisdiction_applicability",{}) if package=="US_DEVELOPMENT" else {}
    for r in receipts:
        d=result.get("steel_design",{}).get("members",{}).get(r["entity_id"],{})
        if r["combo_id"] in d.get("basis_conflict_cases",[]) and r["check_id"] in ("US.D2.YIELD","US.D2.RUPTURE","US.H1"):
            r["basis_conflict"]=True
            r["reason"]=(r.get("reason") or "")+" Same-case D2/H1 capacity or sample basis requires reconciliation; neither method erases a known failure."
    for r in receipts:
        eq=result.get("equilibrium_by_combo",{}).get(r["combo_id"],{})
        if not eq or eq.get("status")=="PASS" or r["utilization"] is None:continue
        value=r["utilization"];r.update(diagnostic_utilization=value,diagnostic_original_status=r["status"],status="FAIL" if value>1 or r["status"]=="FAIL" else "NOT_EVALUATED",
                utilization=None,evaluation="NOT_EVALUATED",ratio_kind="DIAGNOSTIC_UNBALANCED" if eq.get("status")=="FAIL" else "DIAGNOSTIC_UNVERIFIED",demand_integrity_status="PHYSICAL_EQUILIBRIUM_FAIL" if eq.get("status")=="FAIL" else "PHYSICAL_EQUILIBRIUM_NOT_EVALUATED",demand_integrity=eq)
        r["reason"]=("Physical equilibrium FAILED" if eq.get("status")=="FAIL" else "Physical equilibrium NOT EVALUATED")+" for this named ULS; retained numeric screen is diagnostic only. "+(r.get("reason") or "")
    groups=benchmark_groups(package)
    for d in definitions:d["benchmark_group_ids"]=[g["group_id"] for g in groups if d["check_id"] in g["linked_check_ids"]]
    manifest={"profile":profile,"definitions":definitions,"benchmark_groups":groups,"evaluator_source_sha256":evaluator_sources(package),
              "source_intake":intake}

    from core.us_chapter_c import review as chapter_c_review
    chapter_c=chapter_c_review(model,result) if package=="US_DEVELOPMENT" else None
    return {"schema":SCHEMA,"input_sha256":identity,**manifest,**({"chapter_c_review":chapter_c} if chapter_c else {}),
            "manifest_sha256":hashlib.sha256(json.dumps(manifest,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest(),
            "inputs":inputs,"receipts":receipts,"scope_obligations":scope_obligations(model,result,profile,identity),"asce_basic_factor_receipt":(result.get("us_code_receipt") or {}).get("asce_basic_factor_receipt") if package=="US_DEVELOPMENT" else None,"asce_seismic_factor_receipt":(result.get("us_code_receipt") or {}).get("asce_seismic_factor_receipt") if package=="US_DEVELOPMENT" else None,"adoption_review":adoption,"analysis_method":result.get("analysis_method"),"coverage_complete":False,"reason":"Initial bounded member and component registry; load, stability, connection and foundation clause obligations incomplete. Not a design approval."}
