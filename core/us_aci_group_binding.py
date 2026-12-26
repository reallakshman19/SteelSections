"""Source-declared independent concrete host / two-anchor static support screen.

Actual frame reactions are transferred only through explicit reviewed concentric
sole group paths. No model stiffness change or generic anchorage qualification.
"""
import math
from core.us_aci_support_actions import isolated_group_action,DIRECTIONS
from core.us_aci_breakout import two_anchor_static_breakout
from core.us_binding_basis import member_basis_sha
from core.published_supplement import is_elastic_reference
from core.workbench_schema import validate_solve_ready
from core.us_member_eg import positive
SCHEMA="steel-sections/aci-two-anchor-binding/1"
PRODUCT="ESR2691_FHII12S_M8"
PARAMS=("mode","edge_direction","host_rect","anchor_points_xz_m","product_id","fc_mpa","hef_mm","phi","lambda_a","da_mm","le_mm","host_reference","product_reference","source_reference","load_path_reference","confirmed_sole_concentric_path","confirmed")
TOL=1e-7

def _ref(x):return isinstance(x,str) and bool(x.strip())
def _number(x):return type(x) in (int,float) and math.isfinite(x)
def _same(a,b):return math.isclose(a,b,abs_tol=TOL,rel_tol=1e-9)

def geometry_from_group(sp,rect,points,edge,mode,hef):
    if not isinstance(rect,dict) or set(rect)!={"xmin_m","xmax_m","zmin_m","zmax_m","thickness_mm","surface_y_m"} or not all(_number(x) for x in rect.values()):
        raise ValueError("Explicit independent rectangular concrete-host extent and thickness required")
    xmin,xmax,zmin,zmax,th=(rect[k] for k in ("xmin_m","xmax_m","zmin_m","zmax_m","thickness_mm"))
    if xmax<=xmin or zmax<=zmin or th<=0:raise ValueError("Invalid concrete host rectangle")
    if not _same(rect["surface_y_m"],sp.xyz_m[1]):
        raise ValueError("Declared anchor-group transfer plane does not coincide with actual support reaction Y; eccentric moment transfer outside scope")

    if not isinstance(points,list) or len(points)!=2 or any(not isinstance(p,list) or len(p)!=2 or not all(_number(x) for x in p) for p in points):
        raise ValueError("Explicit two global XZ anchor centres required")
    a,b=points;cx,cz=sp.xyz_m[0],sp.xyz_m[2]
    if not _same((a[0]+b[0])/2,cx) or not _same((a[1]+b[1])/2,cz):raise ValueError("Anchor centroid does not match actual support reaction point")
    if any(not (xmin<p[0]<xmax and zmin<p[1]<zmax) for p in points):raise ValueError("Anchor lies outside concrete host")
    plate=sp.baseplate
    if type(plate.get("n_bolts")) is not int or plate["n_bolts"]!=2 or not positive(plate.get("plate_B_mm"),plate.get("plate_L_mm")):
        raise ValueError("Explicit two-anchor plate count and global X/Z plate dimensions required; no legacy defaults")
    if any(abs(p[0]-cx)>=plate["plate_B_mm"]/2000 or abs(p[1]-cz)>=plate["plate_L_mm"]/2000 for p in points):
        raise ValueError("Anchor centre lies outside declared actual plate rectangle")
    if edge not in DIRECTIONS:raise ValueError("Explicit free-edge direction required")
    if edge in ("+X","-X"):
        if not _same(a[0],b[0]):raise ValueError("Both anchors must be aligned parallel to the same edge")
        spacing=abs(a[1]-b[1]);near=(xmax-cx) if edge=="+X" else (cx-xmin);opp=(cx-xmin) if edge=="+X" else (xmax-cx)
        side=min(p[1]-zmin for p in points);side=min(side,min(zmax-p[1] for p in points))
    else:
        if not _same(a[1],b[1]):raise ValueError("Both anchors must be aligned parallel to the same edge")
        spacing=abs(a[0]-b[0]);near=(zmax-cz) if edge=="+Z" else (cz-zmin);opp=(cz-zmin) if edge=="+Z" else (zmax-cz)
        side=min(p[0]-xmin for p in points);side=min(side,min(xmax-p[0] for p in points))
    near*=1000;opp*=1000;side*=1000;spacing*=1000
    if not positive(near,opp,side,spacing,hef):raise ValueError("Invalid concrete anchor edge geometry")
    remote=1.5*(hef if mode=="TENSION" else near)
    if opp<remote-1e-6 or side<remote-1e-6:raise ValueError("Opposite or side edge affects projected breakout; outside one-edge scope")
    return {"edge_mm":near,"spacing_mm":spacing,"side_edge_mm":side,"opposite_edge_mm":opp,"thickness_mm":th,"surface_y_m":rect["surface_y_m"],"support_y_m":sp.xyz_m[1]}

def nonseismic_case_provenance(model,case_id,manual_roles=None,manual_reference=None):
    """Reject ambiguous action scope without changing the FEA load matrix."""
    from core.us_asce_combinations import assess_applied_basic
    from core.us_asce_seismic import assess_applied_seismic
    factors=model.load_combinations["ULS"][case_id]
    active={k:v for k,v in factors.items() if v!=0}
    if not active:raise ValueError("No nonzero case actions for static-only ACI scope")
    # Existing guards remain conservative safeguards, not positive proof.
    if "E" in active or case_id.startswith(("ASCE22-EQ-","ASCE22-EM-","ASCE22-ORTH-")):
        raise ValueError("Known seismic action case outside static-only ACI breakout scope")
    declared=[k for k in ("us_asce_basic_receipt","us_asce_seismic_receipt") if k in model.design_opts]
    if len(declared)>1:raise ValueError("Contradictory ASCE factor provenance; static-only ACI scope not established")
    if declared:
        if manual_roles is not None or manual_reference is not None:
            raise ValueError("Do not override retained ASCE typed action provenance with a manual declaration")
        key=declared[0];is_seismic=key=="us_asce_seismic_receipt"
        assessment=assess_applied_seismic(model) if is_seismic else assess_applied_basic(model)
        expected="EXACT_ORDINARY_SEISMIC_FACTOR_REPLAY" if is_seismic else "EXACT_BASIC_LRFD_FACTOR_REPLAY"
        if not assessment or assessment.get("status")!=expected:
            raise ValueError("Stale or invalid ASCE factor provenance; static-only ACI scope not established")
        inp=model.design_opts[key]["input"]
        if is_seismic:
            seismic_ids={k for group in inp["horizontal_patterns"] for k in group}|set(inp["vertical_cases"])
            rows=[r for r in assessment["rows"] if r["case_id"]==case_id]
            if len(rows)!=1 or rows[0].get("stage")!="BASIC_NON_SEISMIC" or seismic_ids&set(active):
                raise ValueError("ASCE typed seismic action/effect outside static-only ACI scope")
        patterns=inp["basic_patterns"] if is_seismic else inp["patterns"]
        roles={k:role for role,groups in patterns.items() for group in groups for k in group}
        if not set(active)<=set(roles):raise ValueError("Unclassified ASCE action; static-only ACI scope not established")
        return {"origin":expected,"case_id":case_id,"action_roles":{k:roles[k] for k in active},"nonzero_factors":active,
                "reference":inp["project_reference"],"factor_matrix_sha256":assessment["factors_sha256"]}
    # No inference from action ID names, static solver or free-text load labels.
    if not isinstance(manual_roles,dict) or set(manual_roles)!=set(active) or not _ref(manual_reference):
        raise ValueError("Explicit exact case-scoped nonseismic action classification and source required; unknown scope held")
    if any(v not in ("NONSEISMIC","SEISMIC","UNKNOWN") for v in manual_roles.values()):
        raise ValueError("Invalid action classification")
    if any(v=="SEISMIC" for v in manual_roles.values()):
        raise ValueError("Declared seismic action outside static-only ACI breakout scope")
    if any(v!="NONSEISMIC" for v in manual_roles.values()):
        raise ValueError("Unknown action classification; static-only ACI scope not established")
    return {"origin":"PROJECT_DECLARED_NONSEISMIC_ACTIONS","case_id":case_id,"action_roles":manual_roles,"nonzero_factors":active,"reference":manual_reference}

def prepare_group_binding(model,support_id,case_id,*,mode,edge_direction,host_rect,anchor_points_xz_m,product_id,fc_mpa,hef_mm,phi,lambda_a,da_mm=None,le_mm=None,host_reference,product_reference,source_reference,load_path_reference,confirmed_sole_concentric_path,confirmed,product_limits_confirmed=False,product_limits_reference=None,manual_action_roles=None,manual_nonseismic_reference=None):
    from core.us_code_basis import jurisdiction_applicability
    if model.design_opts.get("us_aci_base_bindings",{}).get(support_id,{}).get(case_id,{}).get("kind")=="ESR_GROUP":raise ValueError("Remove same-case combined product declaration before binding legacy isolated breakout")
    if model.code_basis!="AISC360_ASCE7_ACI318" or jurisdiction_applicability(model)["status"]=="EDITION_MISMATCH":raise ValueError("Declare matching US code edition profile")
    if mode not in ("TENSION","SHEAR") or confirmed is not True or confirmed_sole_concentric_path is not True or not all(_ref(x) for x in (host_reference,product_reference,source_reference,load_path_reference)):
        raise ValueError("Explicit static product, independent host, source geometry and sole load path confirmations required")
    if product_id!=PRODUCT or not _number(hef_mm) or not math.isclose(hef_mm,60,abs_tol=1e-9) or (mode=="SHEAR" and (not _number(da_mm) or not _number(le_mm) or not math.isclose(da_mm,12,abs_tol=1e-9) or not math.isclose(le_mm,24,abs_tol=1e-9))):
        raise ValueError("Only source-specific ESR2691 FH II 12 S (M8), hef=60 mm and shear da/le=12/24 mm supported")
    if not _number(phi) or not math.isclose(phi,.65 if mode=="TENSION" else .7,abs_tol=1e-12) or type(lambda_a) not in (int,float) or lambda_a!=1:
        raise ValueError("Only separately source-checked ESR2691 factors (tension .65, shear .70, normal-weight 1) are supported")
    if str(model.metadata.get("analysis_method","linear")).lower()!="linear":raise ValueError("Scoped ACI support transfer currently limited to linear static results")
    if case_id not in model.load_combinations.get("ULS",{}):raise ValueError("Select exact current ULS case")
    action_provenance=nonseismic_case_provenance(model,case_id,manual_action_roles,manual_nonseismic_reference)
    validate_solve_ready(model)
    sp=next((s for s in model.supports if s.id==support_id),None)
    if sp is None:raise ValueError("Select exact support")
    if sp.orientation!="floor_post" or sp.foundation_id is not None or sp.sleeper_id is not None:
        raise ValueError("Explicit independent concrete host only; existing footing/pedestal/sleeper cannot be silently substituted")
    if sum(s.port_id==sp.port_id for s in model.supports)!=1:
        raise ValueError("Multiple supports share a port; sole group path unresolved")
    if any(is_elastic_reference(m.section) and sp.port_id in (m.ni_port,m.nj_port) for m in model.members):
        raise ValueError("Elastic-only connected carrier cannot establish a design load path")
    if edge_direction not in DIRECTIONS:raise ValueError("Explicit edge direction required")
    dof=1 if mode=="TENSION" else 0 if edge_direction in ("+X","-X") else 2
    if not sp.restraint_6dof[dof]:raise ValueError("Actual relevant support translational restraint not fixed")
    g=geometry_from_group(sp,host_rect,anchor_points_xz_m,edge_direction,mode,hef_mm)
    from core.us_aci_esr_group import installation_geometry
    install=installation_geometry(**{k:g[k] for k in ("edge_mm","opposite_edge_mm","side_edge_mm","spacing_mm","thickness_mm")})
    g.update(min_product_thickness_mm=install["minimum_product_thickness_mm"],min_product_edge_mm=install["minimum_product_edge_mm"],min_product_spacing_mm=install["minimum_required_spacing_mm"])

    c=two_anchor_static_breakout(mode=mode,fc_mpa=fc_mpa,hef_mm=hef_mm,spacing_mm=g["spacing_mm"],edge_mm=g["edge_mm"],thickness_mm=g["thickness_mm"],side_edge_mm=g["side_edge_mm"],phi=phi,lambda_a=lambda_a,source_reference=source_reference,confirmed=True,da_mm=da_mm,le_mm=le_mm)
    result={"schema":SCHEMA,"model_basis_sha256":member_basis_sha(model),"support_id":support_id,"case_id":case_id,"port_id":sp.port_id,"method":"LRFD","host_kind":"INDEPENDENT_PROJECT_DECLARED_CONCRETE_HOST",
        "mode":mode,"edge_direction":edge_direction,"host_rect":host_rect,"anchor_points_xz_m":anchor_points_xz_m,"product_id":product_id,"fc_mpa":fc_mpa,"hef_mm":hef_mm,"phi":phi,"lambda_a":lambda_a,"da_mm":da_mm,"le_mm":le_mm,
        "host_reference":host_reference,"product_reference":product_reference,"source_reference":source_reference,"load_path_reference":load_path_reference,"confirmed_sole_concentric_path":True,"confirmed":True,
        "geometry":g,"action_provenance":action_provenance,"source_class":"PROJECT_DECLARED_NOT_INDEPENDENTLY_VERIFIED","source_correction_status":c["source_correction_status"]}
    if manual_action_roles is not None:
        result.update(manual_action_roles=manual_action_roles,manual_nonseismic_reference=manual_nonseismic_reference)
    if product_limits_confirmed is True:
        if not _ref(product_limits_reference):raise ValueError("Explicit reviewed product-limit source and equal participation reference required")
        result.update(product_limits_confirmed=True,product_limits_reference=product_limits_reference)
    elif product_limits_confirmed is not False or product_limits_reference is not None:
        raise ValueError("Product additional limit states need separate explicit confirmation")
    return result


def evaluate_aci_support_group(model,sp,reactions):
    records=model.design_opts.get("us_aci_breakout_bindings",{});records=records.get(sp.id) if isinstance(records,dict) else None
    if not isinstance(records,dict):return None
    cases={}
    for name in model.load_combinations.get("ULS",{}):
        b=records.get(name);hold={"status":"NOT_EVALUATED","gov_ur":None,"combo":name}
        if not isinstance(b,dict):cases[name]={**hold,"reason":"No scoped ACI anchor group declaration"};continue
        try:
            extra={k:b[k] for k in ("product_limits_confirmed","product_limits_reference","manual_action_roles","manual_nonseismic_reference") if k in b}
            derived=prepare_group_binding(model,sp.id,name,**{k:b.get(k) for k in PARAMS},**extra)
            if derived!=b:raise ValueError("ACI anchor geometry, model, case or source binding stale or invalid")
            r=reactions.get(sp.port_id,{}).get("ULS_combos",{}).get(name)
            action=isolated_group_action(r,mode=b["mode"],edge_direction=b["edge_direction"],confirmed_sole_concentric_path=True)
            g=b["geometry"]
            c=two_anchor_static_breakout(mode=b["mode"],fc_mpa=b["fc_mpa"],hef_mm=b["hef_mm"],spacing_mm=g["spacing_mm"],edge_mm=g["edge_mm"],thickness_mm=g["thickness_mm"],side_edge_mm=g["side_edge_mm"],phi=b["phi"],lambda_a=b["lambda_a"],source_reference=b["source_reference"],confirmed=True,da_mm=b["da_mm"],le_mm=b["le_mm"])
            cap=c["steps"]["factored_kn"];demand=action["anchor_group_demand_kn"];ur=demand/cap
            limits={}
            if b.get("product_limits_confirmed") is True:
                from core.us_aci_product_limits import product_limits
                limits=product_limits(product_id=b["product_id"],mode=b["mode"],demand_kn=demand,fc_mpa=b["fc_mpa"],geometry=g,hef_mm=b["hef_mm"],lambda_a=b["lambda_a"],confirmed_equal_participation=True,source_reference=b["product_limits_reference"])
            cases[name]={"status":"FAIL" if ur>1 else "REVIEW","gov_ur":ur,"combo":name,"mode":b["mode"],"binding":b,"action":action,"capacity":c,
                         "product_limit_checks":limits,"source_correction_status":c["source_correction_status"],"scope":"Isolated source-declared two-anchor static breakout only; overall anchorage NOT_EVALUATED."}
        except (ValueError,TypeError,KeyError,ArithmeticError) as exc:cases[name]={**hold,"reason":str(exc)}
    assessed=[x for x in cases.values() if x.get("gov_ur") is not None]
    worst=max(assessed,key=lambda x:x["gov_ur"],default=None)
    other=[v for a in assessed for v in a.get("product_limit_checks",{}).values() if v.get("ur") is not None]
    combined=max([x["gov_ur"] for x in assessed]+[x["ur"] for x in other],default=None)
    return {"status":"FAIL" if any(x["status"]=="FAIL" for x in cases.values()) or any(x["status"]=="FAIL" for x in other) else "NOT_EVALUATED","gov_ur":combined,"screen_tier":"aci_source_declared_static_breakout","code_basis":model.code_basis,
            "aci_breakout_cases":cases,"overall_anchor_status":"NOT_EVALUATED","engineering_qualified":False,
            "reason":"Individual source-declared breakout UR only, unresolved ACI SI errata and all other anchorage/component checks. No whole component approval."}
