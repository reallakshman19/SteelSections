"""Explicit current named support case for isolated ACI 22.8 / 17.8."""
import math
from core.us_aci_base_limits import concrete_bearing,anchor_interaction
from core.us_aci_support_actions import DIRECTIONS
from core.us_aci_group_binding import nonseismic_case_provenance
from core.us_binding_basis import member_basis_sha
from core.workbench_schema import validate_solve_ready
from core.us_code_basis import US_CODE,jurisdiction_applicability
from core.published_supplement import is_elastic_reference
SCHEMA="steel-sections/aci-base-limits/1"
NAMESPACE="us_aci_base_bindings"
EPS=1e-6

def _num(x):return type(x) in (int,float) and math.isfinite(x)
def _ref(x):return isinstance(x,str) and bool(x.strip())
def _close(a,b):return abs(a-b)<=EPS

def prepare_binding(model,support_id,case_id,*,kind,host_rect,source_reference,load_path_reference,confirmed,fc_mpa=None,
                    anchor_points_xz_m=None,edge_direction=None,tension_available_kn=None,shear_available_kn=None,product_reference=None,
                    manual_action_roles=None,manual_nonseismic_reference=None):
    if model.code_basis!=US_CODE or jurisdiction_applicability(model)["status"]=="EDITION_MISMATCH":raise ValueError("Current ACI 318-19 development profile required")
    if kind not in ("BEARING","INTERACTION") or confirmed is not True or not all(map(_ref,(source_reference,load_path_reference))):raise ValueError("Explicit isolated case/source/load-path confirmation")
    if str(model.metadata.get("analysis_method","linear")).lower()!="linear":raise ValueError("Only current linear static support reaction scope")
    if case_id not in model.load_combinations.get("ULS",{}):raise ValueError("Exact named ULS required")
    validate_solve_ready(model)
    provenance=nonseismic_case_provenance(model,case_id,manual_action_roles,manual_nonseismic_reference)
    sp=next((x for x in model.supports if x.id==support_id),None)
    if sp is None or sp.orientation!="floor_post" or sp.foundation_id is not None or sp.sleeper_id is not None:raise ValueError("Independent floor concrete host; no automatic foundation or sleeper substitution")
    if sum(s.port_id==sp.port_id for s in model.supports)!=1 or sp.spring_stiffness_6dof:raise ValueError("Sole independent support restraint required")
    if any(is_elastic_reference(m.section) and sp.port_id in (m.ni_port,m.nj_port) for m in model.members):raise ValueError("Elastic-only carrier cannot establish physical design path")
    if not isinstance(host_rect,dict) or set(host_rect)!={"xmin_m","xmax_m","zmin_m","zmax_m","thickness_mm","surface_y_m"} or not all(map(_num,host_rect.values())):raise ValueError("Independent prismatic concrete host geometry required")
    x,y,z=sp.xyz_m
    if not _close(y,host_rect["surface_y_m"]):raise ValueError("Reaction and declared loaded host plane differ")
    distances=[1000*(x-host_rect["xmin_m"]),1000*(host_rect["xmax_m"]-x),1000*(z-host_rect["zmin_m"]),1000*(host_rect["zmax_m"]-z)]
    if min(distances)<=0 or host_rect["thickness_mm"]<=0:raise ValueError("Invalid host rectangle")
    B,L=sp.baseplate.get("plate_B_mm"),sp.baseplate.get("plate_L_mm")
    if not all(_num(v) and v>0 for v in (B,L)) or min(distances[:2])<B/2-EPS or min(distances[2:])<L/2-EPS:
        raise ValueError("Actual declared plate rectangle outside concrete host or missing")
    if not sp.restraint_6dof[1]:raise ValueError("Vertical translation must be explicitly restrained")
    row={"schema":SCHEMA,"basis_sha256":member_basis_sha(model),"support_id":support_id,"case_id":case_id,"port_id":sp.port_id,
         "kind":kind,"host_rect":host_rect,"source_reference":source_reference,"load_path_reference":load_path_reference,"confirmed":True,
         "geometry":{"plate_B_mm":B,"plate_L_mm":L,"host_distances_mm":distances},"action_provenance":provenance}
    if kind=="BEARING":
        if not _close(B,L):raise ValueError("Only square fully contacting bearing plate; no equivalent rectangle")
        concrete_bearing(side_mm=B,host_distances_mm=distances,host_depth_mm=host_rect["thickness_mm"],fc_mpa=fc_mpa,demand_kn=0,confirmed=True)
        if any(v is not None for v in (anchor_points_xz_m,edge_direction,tension_available_kn,shear_available_kn,product_reference)):raise ValueError("Do not mix bearing and anchor declarations")
        row["fc_mpa"]=fc_mpa
    else:
        if fc_mpa is not None or not _ref(product_reference) or edge_direction not in DIRECTIONS:raise ValueError("Explicit governing anchor group product and directional strength reference")
        dof=0 if edge_direction in ("+X","-X") else 2
        if not sp.restraint_6dof[dof]:raise ValueError("Relevant lateral DOF must be explicitly restrained")
        n=sp.baseplate.get("n_bolts")
        if type(n) is not int or not isinstance(anchor_points_xz_m,list) or n<1 or len(anchor_points_xz_m)!=n or n>500 or any(not isinstance(p,list) or len(p)!=2 or not all(map(_num,p)) for p in anchor_points_xz_m):
            raise ValueError("Exact anchor count and coordinates required")
        if len(set(map(tuple,anchor_points_xz_m)))!=n or not _close(sum(p[0] for p in anchor_points_xz_m)/n,x) or not _close(sum(p[1] for p in anchor_points_xz_m)/n,z):
            raise ValueError("Anchor group must be unique and concentric with reaction datum")
        if any(abs(p[0]-x)>=B/2000 or abs(p[1]-z)>=L/2000 for p in anchor_points_xz_m):raise ValueError("Anchor outside actual plate")
        anchor_interaction(tension_kn=0,shear_kn=0,tension_available_kn=tension_available_kn,shear_available_kn=shear_available_kn,confirmed=True)
        row.update(anchor_points_xz_m=anchor_points_xz_m,edge_direction=edge_direction,tension_available_kn=tension_available_kn,shear_available_kn=shear_available_kn,product_reference=product_reference)
    if manual_action_roles is not None:row.update(manual_action_roles=manual_action_roles,manual_nonseismic_reference=manual_nonseismic_reference)
    return row

def evaluate(model,sp,reactions,*,physical_equilibrium=None):
    records=model.design_opts.get(NAMESPACE,{});records=records.get(sp.id) if isinstance(records,dict) else None
    if not isinstance(records,dict):return None
    cases={}
    for case in model.load_combinations.get("ULS",{}):
        b=records.get(case)
        if not b:continue
        result={"status":"NOT_EVALUATED","ur":None,"check_id":{"BEARING":"US.ACI.BEARING","INTERACTION":"US.ACI.INTERACTION"}.get(b.get("kind")) if isinstance(b,dict) else None};cases[case]=result
        try:
            params={k:b[k] for k in ("kind","host_rect","source_reference","load_path_reference","confirmed","fc_mpa","anchor_points_xz_m","edge_direction","tension_available_kn","shear_available_kn","product_reference","manual_action_roles","manual_nonseismic_reference") if k in b}
            if prepare_binding(model,sp.id,case,**params)!=b:raise ValueError("Stale source declaration; rebind current model and named case")
            r=reactions[sp.port_id]["ULS_combos"][case]
            keys=("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")
            if not all(_num(r.get(k)) for k in keys):raise ValueError("Six exact signed concurrent support reactions required")
            x,y,z,mx,my,mz=(-r[k] for k in keys)
            if max(abs(mx),abs(my),abs(mz))>EPS:raise ValueError("Nonconcentric action or moment requires explicit contact/anchor force distribution")
            if b["kind"]=="BEARING":
                if y>=-EPS or max(abs(x),abs(z))>EPS:raise ValueError("Bearing only: compression with no concurrent lateral demand")
                check=concrete_bearing(side_mm=sp.baseplate["plate_B_mm"],host_distances_mm=b["geometry"]["host_distances_mm"],host_depth_mm=b["host_rect"]["thickness_mm"],fc_mpa=b["fc_mpa"],demand_kn=-y,confirmed=True)
            else:
                ex,ez=DIRECTIONS[b["edge_direction"]];v=x*ex+z*ez;orth=-x*ez+z*ex
                if y<=EPS or v<=EPS or abs(orth)>EPS:raise ValueError("Combined positive concentric uplift and shear toward declared edge only")
                check=anchor_interaction(tension_kn=y,shear_kn=v,tension_available_kn=b["tension_available_kn"],shear_available_kn=b["shear_available_kn"],confirmed=True)
                check["tension_kn"]=y;check["shear_kn"]=v
            result.update(check,binding=b,reaction=r,structure_on_host_kn=[x,y,z],check_id="US.ACI.BEARING" if b["kind"]=="BEARING" else "US.ACI.INTERACTION")
            eq=(physical_equilibrium or {}).get(case,{})
            if eq.get("status")!="PASS":result.update(diagnostic_ur=result["ur"],ur=None,status="FAIL" if result["status"]=="FAIL" else "NOT_EVALUATED",demand_integrity=eq)
        except (ValueError,KeyError,TypeError,ArithmeticError) as e:result["reason"]=str(e)
    assessed=[c for c in cases.values() if c["ur"] is not None]
    return {"status":"FAIL" if any(c["status"]=="FAIL" for c in cases.values()) else "NOT_EVALUATED","gov_ur":max((c["ur"] for c in assessed),default=None),"aci_base_limit_cases":cases,"screen_tier":"aci_source_declared_base_limits","engineering_qualified":False,"reason":"Isolated bearing or interaction only; full support NOT_EVALUATED."}
