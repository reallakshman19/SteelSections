"""Additional independent source-declared AISC member checks; no overall design.

G6 minor shear (Cv2=1, torsion absent), E3 flexural compression (E4/Chapter C
not qualified), F2 yielding (compact, reviewed Lb<=Lp; no LTB branch inferred).
All are source-bound to exact actual FE section and case.
"""
import math
from core.workbench_schema import validate_solve_ready
from core.us_binding_basis import member_basis_sha
from core.published_supplement import is_elastic_reference
from core.us_member_eg import positive,g21_g6_yielding_shear,e3_flexural_compression

KINDS=("G6","E3","F2Y")
FIELDS={"G6":("bf_mm","tf_mm"),"E3":("bf_mm","tf_mm","d_mm","tw_mm","ag_mm2","rx_mm","ry_mm"),"F2Y":("bf_mm","tf_mm","d_mm","tw_mm","ry_mm","zx_mm3")}
SCHEMA="steel-sections/us-member-binding/1"

def actual_geometry(sec):
    return {"bf_mm":sec.B*1000,"tf_mm":sec.T*1000,"d_mm":sec.D*1000,"tw_mm":sec.t*1000,"ag_mm2":sec.A*1e6,
            "rx_mm":sec.rxx*1000,"ry_mm":sec.ryy*1000,"zx_mm3":sec.Sxx*1e9 if sec.Sxx is not None else None}

def _reference(s):return isinstance(s,str) and bool(s.strip())

def prepare_member_binding(model,member_id,case_id,*,kind,fy_mpa,e_mpa,geometry,section_reference,material_reference,clear_web_ratio=None,clear_web_reference=None,lx_eff_mm=None,ly_eff_mm=None,lb_mm=None,restraint_reference=None,confirmed,sections=None,basis=None):
    from core.us_code_basis import jurisdiction_applicability
    if model.code_basis!="AISC360_ASCE7_ACI318" or model.grade not in ("ASTM A36","ASTM A992","ASTM A572 Gr.50"):
        raise ValueError("Explicit US rolled-W project grade and profile required")
    if jurisdiction_applicability(model)["status"]=="EDITION_MISMATCH":
        raise ValueError("Declared adoption editions do not match this development profile")
    if confirmed is not True or not all(_reference(x) for x in (section_reference,material_reference)) or kind not in KINDS:
        raise ValueError("Explicit source and scoped rolled-W applicability confirmation required")
    if case_id not in model.load_combinations.get("ULS",{}):raise ValueError("Select an exact current ULS")
    mem=next((m for m in model.members if m.id==member_id),None)
    if mem is None:raise ValueError("Select exact current member")
    if is_elastic_reference(mem.section) or not any(c.get("name")==mem.section for c in model.custom_sections):
        raise ValueError("Use explicitly source-declared project custom W section; no elastic-reference or catalogue aliases")
    sec=(sections if sections is not None else validate_solve_ready(model)["sections"])[mem.section]
    if sec.section_type not in ("UB","UC") or not positive(fy_mpa,e_mpa) or e_mpa<=fy_mpa:raise ValueError("Explicit rolled-I material and geometry required")
    if not math.isclose(e_mpa,model.analysis.elastic_modulus_mpa,rel_tol=1e-9):raise ValueError("Source E differs from solved analysis E")
    g=actual_geometry(sec)
    if not isinstance(geometry,dict) or set(geometry)!=set(FIELDS[kind]):raise ValueError("Exact required source section properties missing or ambiguous")
    if any(not positive(geometry[k],g[k]) or not math.isclose(geometry[k],g[k],rel_tol=.001,abs_tol=1e-6) for k in FIELDS[kind]):
        raise ValueError("Source section properties disagree with actual solved geometry")
    r={"schema":SCHEMA,"model_basis_sha256":basis or member_basis_sha(model),"member_id":member_id,"case_id":case_id,"section":mem.section,"grade":model.grade,"method":"LRFD","kind":kind,"fy_mpa":fy_mpa,"e_mpa":e_mpa,"geometry":geometry,
       "section_reference":section_reference,"material_reference":material_reference,"clear_web_ratio":clear_web_ratio,"clear_web_reference":clear_web_reference,"lx_eff_mm":lx_eff_mm,"ly_eff_mm":ly_eff_mm,"lb_mm":lb_mm,
       "restraint_reference":restraint_reference,"confirmed":True,"source_class":"PROJECT_DECLARED_NOT_INDEPENDENTLY_VERIFIED"}
    # Evaluate only the explicitly intended geometry/capacity branch; no demand assumed.
    _evaluate(r,g,0.0,0.0)
    return r

def _evaluate(b,g,demand,torsion):
    kind=b["kind"];fy=b["fy_mpa"];e=b["e_mpa"];ref=b["clear_web_reference"];ratio=b["clear_web_ratio"]
    lx,ly,lb=b["lx_eff_mm"],b["ly_eff_mm"],b["lb_mm"]
    if kind=="G6":
        if any(x is not None for x in (ratio,ref,lx,ly,lb,b["restraint_reference"])):raise ValueError("G6 excludes web slenderness and bracing inputs")
        if abs(torsion)>1e-6:raise ValueError("G6 minor-axis shear excludes torsion; combined forces outside scope")
        return g21_g6_yielding_shear(fy_mpa=fy,e_mpa=e,depth_or_flange_width_mm=g["bf_mm"],thickness_mm=g["tf_mm"],mode="W_MINOR_G6",demand_kn=demand,method="LRFD",confirmed=True)
    gross=g["d_mm"]/g["tw_mm"]
    if ratio is None:
        if ref is not None:raise ValueError("Clear-web reference requires a ratio")
        ratio=gross;ratio_basis="CONSERVATIVE_GROSS_DEPTH_UPPER_BOUND"
    elif not positive(ratio) or not _reference(ref) or ratio>gross:raise ValueError("Clear web ratio must be source-linked and no greater than gross depth ratio")
    else:ratio_basis="EXPLICIT_SOURCE_LINKED_CLEAR_WEB_RATIO"
    flange=g["bf_mm"]/(2*g["tf_mm"])
    if not _reference(b["restraint_reference"]):raise ValueError("Explicit effective-length or bracing source required")
    if kind=="E3":
        if not positive(lx,ly) or lb is not None:raise ValueError("Explicit two effective lengths; no F2 bracing input")
        result=e3_flexural_compression(fy_mpa=fy,e_mpa=e,ag_mm2=g["ag_mm2"],rx_mm=g["rx_mm"],ry_mm=g["ry_mm"],lx_eff_mm=lx,ly_eff_mm=ly,flange_ratio=flange,web_ratio=ratio,demand_kn=demand,method="LRFD",confirmed=True)
    elif kind=="F2Y":
        if lx is not None or ly is not None or type(lb) not in (int,float) or not math.isfinite(lb) or lb<0:raise ValueError("Explicit reviewed maximum unbraced length; no E3 lengths")
        root=math.sqrt(e/fy);flimit=.38*root;wlimit=3.76*root;lp=1.76*g["ry_mm"]*root
        if flange>flimit or ratio>wlimit:raise ValueError("Compact width-to-thickness limits not established")
        if lb>lp:raise ValueError("Lb exceeds Lp; F2 lateral-torsional buckling requires separate segment-specific evaluation")
        nominal=fy*g["zx_mm3"]/1e6;available=.9*nominal
        result={"code":"AISC 360-22","method":"LRFD","clauses":["B4.1b","F2-1","F2-5"],"scope":"Compact doubly symmetric major-axis yielding only, independently reviewed Lb<=Lp; no lateral-torsional buckling, secondary bending, interaction or whole design.","engineering_qualified":False,
                "flange_limit":flimit,"web_limit":wlimit,"lp_mm":lp,"lb_mm":lb,"phi":.9,"nominal_knm":nominal,"available_knm":available,"demand_knm":demand,"ur":demand/available,"status":"FAIL" if demand>available else "REVIEW"}
    else:raise ValueError("Unsupported scoped check")
    return {**result,"flange_ratio":flange,"web_ratio":ratio,"web_ratio_basis":ratio_basis}

METRIC={"G6":"G6 Minor Shear UR","E3":"E3 Flexural Compression UR","F2Y":"F2 Major Yielding UR"}
DEMAND={"G6":"Vz_kn","E3":"F_comp_kn","F2Y":"Mx_knm"}
KEYS=("kind","fy_mpa","e_mpa","geometry","section_reference","material_reference","clear_web_ratio","clear_web_reference","lx_eff_mm","ly_eff_mm","lb_mm","restraint_reference","confirmed")

def review_additional_members(model,member_id,actual,sections,convergence,basis):
    records=model.design_opts.get("us_member_bindings",{});records=records.get(member_id) if isinstance(records,dict) else None
    if not isinstance(records,dict):return None
    out={}
    for cname,c in actual.get("combo_forces",{}).items():
        declared=records.get(cname,{})
        if not isinstance(declared,dict):declared={}
        out[cname]={}
        for kind in KINDS:
            b=declared.get(kind);hold={"Status":"NOT_EVALUATED","Gov. UR":None,"Gov. Combo":cname}
            if not isinstance(b,dict):out[cname][kind]={**hold,"reason":"No explicit source-declared "+kind+" case binding"};continue
            try:
                derived=prepare_member_binding(model,member_id,cname,**{k:b.get(k) for k in KEYS},sections=sections,basis=basis)
                if b!=derived or b.get("kind")!=kind or b["section"]!=actual.get("section"):raise ValueError("Member source binding stale or invalid")
                if str(model.metadata.get("analysis_method","linear")).lower() in ("p_delta","p_delta_second_order","p-delta") and convergence.get(cname,{}).get("status")!="CONVERGED":raise ValueError("Second-order case has no converged native result")
                demand=c[DEMAND[kind]];torsion=c["T_knm"]
                if any(type(x) not in (int,float) or not math.isfinite(x) or x<0 for x in (demand,torsion)):raise ValueError("Invalid native action envelope")
                g=actual_geometry(sections[b["section"]]);check=_evaluate(b,g,demand,torsion)
                out[cname][kind]={"Status":check["status"],"Gov. UR":check["ur"],"Gov. Combo":cname,METRIC[kind]:check["ur"],"check":check,"source_binding":b,
                    "actual_geometry":{k:g[k] for k in FIELDS[kind]},"native_action_field":DEMAND[kind],"native_action_value":demand,"native_torsion_knm":torsion,"scope":check["scope"],"source_class":b["source_class"]}
            except (TypeError,ValueError,KeyError,ZeroDivisionError) as exc:out[cname][kind]={**hold,"reason":str(exc)}
    return out
