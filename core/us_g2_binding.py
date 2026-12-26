"""Bounded source-declared AISC 360-22 rolled W major-web shear on actual FE actions.

Only a specifically confirmed project custom section may be used, never an
elastic-reference carrier, catalogue alias, inferred grade or arbitrary UK shape.
This is a clause screen, not combined or whole-member resistance qualification.
"""
import math
from core.workbench_schema import validate_solve_ready
from core.us_binding_basis import member_basis_sha as model_basis_sha
from core.us_member_eg import g21_g6_yielding_shear,positive
from core.published_supplement import is_elastic_reference

BINDING_FIELDS=("mode","fy_mpa","e_mpa","depth_mm","web_mm","clear_web_ratio","clear_web_reference","section_reference","material_reference","confirmed")

def prepare_g2_binding(model,member_id,case_id,*,mode,fy_mpa,e_mpa,depth_mm,web_mm,clear_web_ratio,clear_web_reference,section_reference,material_reference,confirmed,sections=None,basis=None):
    from core.us_code_basis import jurisdiction_applicability
    if model.code_basis!="AISC360_ASCE7_ACI318" or model.grade not in ("ASTM A36","ASTM A992","ASTM A572 Gr.50"):
        raise ValueError("Declare a US rolled-W/channel project grade and profile first")
    if jurisdiction_applicability(model)["status"]=="EDITION_MISMATCH":
        raise ValueError("Declared adoption editions do not match this G2 development profile")
    if mode not in ("W_MAJOR_G2_1A","W_MAJOR_G2_1B_CV1","CHANNEL_MAJOR_CV1","CHANNEL_MAJOR_G2_1B") or confirmed is not True or any(not isinstance(v,str) or not v.strip() for v in (section_reference,material_reference)):
        raise ValueError("Confirm actual rolled W/channel product, grade, no openings or stiffener effects, source-derived G2 branch and channel shear-centre load path")
    if mode.startswith("CHANNEL_") and model.design_opts.get("us_code_basis",{}).get("aisc")!="360-22":raise ValueError("Exact source AISC 360-22 profile required")
    if case_id not in model.load_combinations.get("ULS",{}):
        raise ValueError("Select an exact current LRFD ULS combination")
    mem=next((m for m in model.members if m.id==member_id),None)
    if mem is None:raise ValueError("Select exact current model member")
    if is_elastic_reference(mem.section) or not any(c.get("name")==mem.section for c in model.custom_sections):
        raise ValueError("Use an explicitly source-declared project custom W or channel section; no elastic-reference or catalogue aliases")
    sec=(sections if sections is not None else validate_solve_ready(model)["sections"])[mem.section]
    if sec.section_type not in (("PFC",) if mode.startswith("CHANNEL_") else ("UB","UC")) or not positive(fy_mpa,e_mpa,depth_mm,web_mm):
        raise ValueError("Require matching explicit rolled W or channel geometry and material properties")
    if not math.isclose(depth_mm,sec.D*1000,rel_tol=.001,abs_tol=1e-6) or not math.isclose(web_mm,sec.t*1000,rel_tol=.001,abs_tol=1e-6):
        raise ValueError("Source dimensions disagree with exact solved section")
    if not math.isclose(e_mpa,model.analysis.elastic_modulus_mpa,rel_tol=1e-9):
        raise ValueError("Declared E differs from actual analysis E; no silent modulus substitution")
    g21_g6_yielding_shear(fy_mpa=fy_mpa,e_mpa=e_mpa,depth_or_flange_width_mm=sec.D*1000,thickness_mm=sec.t*1000,mode=mode,demand_kn=0,method="LRFD",confirmed=True,clear_web_ratio=clear_web_ratio,clear_web_reference=clear_web_reference)
    return {"schema":"steel-sections/us-g2-binding/1","model_basis_sha256":basis or model_basis_sha(model),"member_id":member_id,"case_id":case_id,"section":mem.section,"grade":model.grade,"method":"LRFD",
            "mode":mode,"fy_mpa":fy_mpa,"e_mpa":e_mpa,"depth_mm":depth_mm,"web_mm":web_mm,"clear_web_ratio":clear_web_ratio,"clear_web_reference":clear_web_reference,
            "section_reference":section_reference,"material_reference":material_reference,"confirmed":True,"source_class":"PROJECT_DECLARED_NOT_INDEPENDENTLY_VERIFIED"}

def bound_g2_member_review(model,member_id,member_result,sections,convergence,basis):
    records=model.design_opts.get("us_g2_bindings",{})
    records=records.get(member_id) if isinstance(records,dict) else None
    if not isinstance(records,dict):return None
    out={}
    for cname,c in member_result.get("combo_forces",{}).items():
        b=records.get(cname);hold={"Status":"NOT_EVALUATED","Gov. UR":None,"Gov. Combo":cname}
        if not isinstance(b,dict):
            out[cname]={**hold,"reason":"No explicit G2 capacity binding for this ULS case"};continue
        try:
            derived=prepare_g2_binding(model,member_id,cname,**{k:b.get(k) for k in BINDING_FIELDS},sections=sections,basis=basis)
            if b!=derived or b["section"]!=member_result.get("section"):
                raise ValueError("G2 model/case/section source binding stale or invalid")
            if str(model.metadata.get("analysis_method","linear")).lower() in ("p_delta","p_delta_second_order","p-delta") and convergence.get(cname,{}).get("status")!="CONVERGED":
                raise ValueError("Second-order case has no converged native result")
            bounds=c.get("section_major_shear_extrema")
            if not isinstance(bounds,dict):raise ValueError("No actual signed section shear envelope")
            lo,hi=bounds.get("min_kn"),bounds.get("max_kn")
            if any(type(x) not in (int,float) or not math.isfinite(x) for x in (lo,hi)) or lo>hi:
                raise ValueError("Invalid signed section-axis extrema")
            demand=max(abs(lo),abs(hi))
            if not math.isclose(demand,c["Vy_kn"],rel_tol=1e-8,abs_tol=1e-7):
                raise ValueError("Signed extrema disagree with existing exact shear envelope")
            if b["mode"].startswith("CHANNEL_") and (c["T_knm"]>1e-6 or c["Vz_kn"]>1e-6):
                raise ValueError("Channel major-web source scope excludes actual torsion and concurrent orthogonal shear; shear-centre loading confirmation required")
            sec=sections[b["section"]]
            check=g21_g6_yielding_shear(fy_mpa=b["fy_mpa"],e_mpa=b["e_mpa"],depth_or_flange_width_mm=sec.D*1000,thickness_mm=sec.t*1000,mode=b["mode"],demand_kn=demand,method="LRFD",confirmed=True,clear_web_ratio=b["clear_web_ratio"],clear_web_reference=b["clear_web_reference"])
            out[cname]={"Status":check["status"],"Gov. UR":check["ur"],"Gov. Combo":cname,"G2 Major Shear UR":check["ur"],
                "source_class":b["source_class"],"channel_scope":b["mode"].startswith("CHANNEL_"),"native_torsion_knm":c["T_knm"],"native_minor_shear_kn":c["Vz_kn"],"source_binding":b,"solved_depth_mm":sec.D*1000,"solved_web_mm":sec.t*1000,"signed_major_shear_kn":{"min":lo,"max":hi},"check":check,
                "scope":"Separate section major-web shear envelope only; no minor shear, combined actions, torsion, openings, connection or whole-member design."}
        except (ValueError,TypeError,KeyError) as exc:out[cname]={**hold,"reason":str(exc)}
    return out
