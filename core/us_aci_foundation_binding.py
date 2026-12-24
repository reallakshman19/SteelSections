"""Bounded named isolated square pad check; source declarations separate from legacy data."""
import math
from core.us_aci_foundation_limits import isolated_square_pad
from core.us_binding_basis import member_basis_sha
from core.us_aci_group_binding import nonseismic_case_provenance
from core.us_code_basis import US_CODE,jurisdiction_applicability
from core.workbench_schema import validate_solve_ready

NAMESPACE="us_aci_foundation_bindings"
SCHEMA="steel-sections/aci-square-pad/1"
def positive(v):return type(v) in (float,int) and math.isfinite(v) and v>0
def ref(v):return isinstance(v,str) and bool(v.strip())

def prepare_binding(model,foundation_id,uls_case,sls_case,*,fc_mpa,fy_mpa,concrete_gamma_kn_m3,dx_mm,dz_mm,asx_mm2_m,asz_mm2_m,
                    source_reference,reinforcement_reference,soil_reference,confirmed,manual_action_roles=None,manual_nonseismic_reference=None):
    if model.code_basis!=US_CODE or jurisdiction_applicability(model)["status"]=="EDITION_MISMATCH" or str(model.metadata.get("analysis_method","linear")).lower()!="linear":
        raise ValueError("Current linear ACI development profile required")
    if confirmed is not True or not all(map(ref,(source_reference,reinforcement_reference,soil_reference))):raise ValueError("Explicit actual reinforcement/geometry, gross soil allowance and sole concentric load-path sources required")
    validate_solve_ready(model)
    if uls_case not in model.load_combinations.get("ULS",{}) or sls_case not in model.load_combinations.get("SLS",{}):raise ValueError("Exact named ULS and SLS required")
    provenance=nonseismic_case_provenance(model,uls_case,manual_action_roles,manual_nonseismic_reference)
    f=next((x for x in model.foundations if x.id==foundation_id),None)
    if f is None or f.foundation_type!="isolated" or len(f.support_ids)!=1 or abs(f.B_m-f.L_m)>1e-8:raise ValueError("One concentric square isolated shallow foundation required")
    sp=next((x for x in model.supports if x.id==f.support_ids[0]),None)
    if sp is None or sp.foundation_id!=f.id or sp.orientation!="floor_post" or sp.sleeper_id is not None or sp.spring_stiffness_6dof or not sp.restraint_6dof[1]:
        raise ValueError("Actual sole floor support attached to this foundation")
    from core.published_supplement import is_elastic_reference
    if any(is_elastic_reference(m.section) and sp.port_id in (m.ni_port,m.nj_port) for m in model.members):raise ValueError("Elastic-only carrier cannot establish physical design path")
    if sum(s.port_id==sp.port_id for s in model.supports)!=1 or abs(sp.xyz_m[0]-f.center_xz_m[0])>1e-7 or abs(sp.xyz_m[2]-f.center_xz_m[1])>1e-7:
        raise ValueError("Eccentric/multiple support outside concentric foundation scope")
    if f.overburden_m!=0 or f.gwt_depth_m is not None or not all(positive(v) for v in (f.q_allow_kpa,f.uls_dead_factor)):
        raise ValueError("No overburden/water in this scope; explicitly declared gross SLS allowable and ULS foundation dead factor required")
    if not all(positive(v) for v in (fc_mpa,fy_mpa,concrete_gamma_kn_m3,dx_mm,dz_mm,asx_mm2_m,asz_mm2_m)):
        raise ValueError("Explicit ACI cylinder strength, steel grade, actual bar area/depth and unit weight")
    geom={"side_m":f.B_m,"thickness_m":f.h_m,"pedestal_side_m":f.pedestal_m,"pedestal_height_m":f.pedestal_h_m,
          "dead_factor":f.uls_dead_factor,"allowable_gross_kpa":f.q_allow_kpa}
    inp=dict(fc_mpa=fc_mpa,fy_mpa=fy_mpa,concrete_gamma_kn_m3=concrete_gamma_kn_m3,dx_mm=dx_mm,dz_mm=dz_mm,asx_mm2_m=asx_mm2_m,asz_mm2_m=asz_mm2_m)
    isolated_square_pad(**geom,**inp,uls_reaction_kn=1,sls_reaction_kn=1,confirmed=True)
    b={"schema":SCHEMA,"basis_sha256":member_basis_sha(model),"foundation_id":f.id,"support_id":sp.id,"port_id":sp.port_id,"uls_case":uls_case,"sls_case":sls_case,
       "geometry":geom,"inputs":inp,"source_reference":source_reference,"reinforcement_reference":reinforcement_reference,"soil_reference":soil_reference,"confirmed":True,"action_provenance":provenance}
    if manual_action_roles is not None:b.update(manual_action_roles=manual_action_roles,manual_nonseismic_reference=manual_nonseismic_reference)
    return b

def evaluate(model,f,reactions,physical_equilibrium):
    rec=model.design_opts.get(NAMESPACE,{});b=rec.get(f.id) if isinstance(rec,dict) else None
    if b is None:return None
    result={"status":"NOT_EVALUATED","code_basis":US_CODE,"screen_tier":"aci_isolated_square_pad","engineering_qualified":False}
    try:
        if not isinstance(b,dict):raise ValueError("Invalid source declaration")
        extra={k:b[k] for k in ("manual_action_roles","manual_nonseismic_reference") if k in b}
        if prepare_binding(model,f.id,b["uls_case"],b["sls_case"],**b["inputs"],**{k:b[k] for k in ("source_reference","reinforcement_reference","soil_reference","confirmed")},**extra)!=b:
            raise ValueError("Stale current foundation source/case binding")
        def react(group,case):
            r=reactions[b["port_id"]][group+"_combos"][case]
            ks=("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")
            if any(type(r.get(k)) not in (int,float) or not math.isfinite(r[k]) for k in ks):
                raise ValueError("Six actual named concurrent support components required")
            if max(abs(r[k]) for k in ks if k!="Fy_kn")>1e-6 or r["Fy_kn"]<=0:
                raise ValueError("Only axial compression; sliding/overturning/eccentric contact and uplift not evaluated")
            if (physical_equilibrium or {}).get(case,{}).get("status")!="PASS":raise ValueError("Independent named physical equilibrium not passed")
            return r
        ur=react("ULS",b["uls_case"]);sr=react("SLS",b["sls_case"])
        v=isolated_square_pad(**b["geometry"],**b["inputs"],uls_reaction_kn=ur["Fy_kn"],sls_reaction_kn=sr["Fy_kn"],confirmed=True)
        result.update(v,binding=b,uls_reaction=ur,sls_reaction=sr,gov_ur=max(x["ur"] for x in v["checks"].values()),
                      status="FAIL" if any(x["status"]=="FAIL" for x in v["checks"].values()) else "NOT_EVALUATED",
                      reason="Isolated concrete section and SLS soil pressure only; remaining foundation mechanisms not evaluated.")
    except (ValueError,KeyError,TypeError,ArithmeticError) as e:result["reason"]=str(e)
    return result
