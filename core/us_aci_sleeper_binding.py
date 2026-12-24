"""Uncoupled, explicitly simply supported RC sleeper with downward-only actual loads."""
import math
from core.us_aci_foundation_limits import rc_strip
from core.us_binding_basis import member_basis_sha
from core.us_aci_group_binding import nonseismic_case_provenance
from core.us_code_basis import US_CODE,jurisdiction_applicability
from core.workbench_schema import validate_solve_ready
from core.workbench_sleeper import simple_span_demands,_extract_interface_actions
NAMESPACE="us_aci_sleeper_bindings"
def prepare_binding(model,sleeper_id,case_id,*,fc_mpa,fy_mpa,effective_depth_mm,steel_area_mm2,dead_factor,source_reference,reinforcement_reference,confirmed,manual_action_roles=None,manual_nonseismic_reference=None):
    if model.code_basis!=US_CODE or jurisdiction_applicability(model)["status"]=="EDITION_MISMATCH" or str(model.metadata.get("analysis_method","linear")).lower()!="linear":raise ValueError("Current ACI linear profile required")
    if confirmed is not True or not all(isinstance(v,str) and v.strip() for v in (source_reference,reinforcement_reference)):
        raise ValueError("Actual independent simple span and installed tension bars must be explicitly reviewed")
    validate_solve_ready(model)
    if case_id not in model.load_combinations.get("ULS",{}):raise ValueError("Exact ULS case required")
    provenance=nonseismic_case_provenance(model,case_id,manual_action_roles,manual_nonseismic_reference)
    s=next((x for x in model.sleepers if x.id==sleeper_id),None)
    if s is None or s.sleeper_type!="pedestal_rc" or s.coupled_tie_ids or s.foundation_ids or any(sp.sleeper_id==s.id for sp in model.supports):raise ValueError("Only uncoupled simple span pedestal RC sleeper; no ground/pedestal coupling")
    L=math.dist(s.p1_xyz_m,s.p2_xyz_m)
    if L<=0 or abs(s.p1_xyz_m[1]-s.p2_xyz_m[1])>1e-7 or len(s.pedestal_stations_m)!=2 or abs(min(s.pedestal_stations_m))>1e-7 or abs(max(s.pedestal_stations_m)-L)>1e-7:
        raise ValueError("Two exact end pedestals on horizontal span required")
    if not all(type(v) in (int,float) and math.isfinite(v) and v>0 for v in (s.width_m,s.depth_m,s.unit_weight_kn_m3,dead_factor)):
        raise ValueError("Explicit sleeper geometry, concrete unit weight and factored sleeper weight required")
    input=dict(fc_mpa=fc_mpa,fy_mpa=fy_mpa,effective_depth_mm=effective_depth_mm,steel_area_mm2=steel_area_mm2)
    rc_strip(width_mm=s.width_m*1000,depth_mm=s.depth_m*1000,**input,mu_knm=0,vu_kn=0,confirmed=True,member_kind="BEAM")
    b={"schema":"steel-sections/aci-sleeper/1","basis_sha256":member_basis_sha(model),"sleeper_id":s.id,"case_id":case_id,"inputs":input,"dead_factor":dead_factor,"span_m":L,"source_reference":source_reference,"reinforcement_reference":reinforcement_reference,"confirmed":True,"action_provenance":provenance}
    if manual_action_roles is not None:b.update(manual_action_roles=manual_action_roles,manual_nonseismic_reference=manual_nonseismic_reference)
    return b

def evaluate(model,s):
    records=model.design_opts.get(NAMESPACE,{});b=records.get(s.id) if isinstance(records,dict) else None
    if b is None:return None
    r={"status":"NOT_EVALUATED","screen_tier":"aci_isolated_sleeper","engineering_qualified":False}
    try:
        extra={k:b[k] for k in ("manual_action_roles","manual_nonseismic_reference") if k in b}
        if prepare_binding(model,s.id,b["case_id"],**b["inputs"],**{k:b[k] for k in ("dead_factor","source_reference","reinforcement_reference","confirmed")},**extra)!=b:raise ValueError("Current sleeper source case stale")
        L=b["span_m"];loads=[l for l in model.interface_loads if l.target_type=="sleeper" and l.target_id==s.id]
        if not loads:raise ValueError("Explicit sleeper interface loads required")
        pts=[];actual=[]
        for l in loads:
            a,_,notes=_extract_interface_actions(l,model.load_combinations["ULS"][b["case_id"]])
            if not all(math.isfinite(v) for v in a.values()) or a["FY"]>1e-8 or any(abs(v)>1e-7 for k,v in a.items() if k!="FY") or notes or l.station_ratio is None or not 0<=l.station_ratio<=1:
                raise ValueError("Only actual downward vertical point loads at explicit stations; no uplift, eccentricity, axial/lateral, moments or torsion")
            pts.append((L*l.station_ratio,-a["FY"]));actual.append({"load_id":l.id,"station_m":L*l.station_ratio,"force_kn":-a["FY"]})
        w=s.width_m*s.depth_m*s.unit_weight_kn_m3*b["dead_factor"]
        a=simple_span_demands(L,pts,w)
        if max(abs(a["force_residual_kn"]),abs(a["moment_residual_knm"]))>1e-7 or a["moment_min_knm"]< -1e-7:raise ValueError("Actual simply supported action balance/tension face not established")
        c=rc_strip(width_mm=s.width_m*1000,depth_mm=s.depth_m*1000,**b["inputs"],mu_knm=a["max_abs_moment_knm"],vu_kn=a["max_abs_shear_kn"],confirmed=True,member_kind="BEAM")
        r.update(binding=b,actual_loads=actual,factored_weight_kn_m=w,action=a,checks=c,gov_ur=max(v["ur"] for v in c.values()),
                 status="FAIL" if any(v["status"]=="FAIL" for v in c.values()) else "NOT_EVALUATED",
                 scope="Isolated simple-span RC sleeper vertical bending/shear only; no service deflection, contact, bearing, anchorage, coupled support or full detailing approval.")
    except (ValueError,TypeError,KeyError,ArithmeticError) as e:r["reason"]=str(e)
    return r
