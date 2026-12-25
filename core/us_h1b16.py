"""AISC 360-16 H1.B source comparison; first-order isolated end-loaded W only.

No Chapter C design, no physical twist restraint or actual LTB qualification.
The declared Cb comparison is separate from the native moment-gradient
diagnostic. Do not reinterpret an ASD load set as a factored LRFD demand.
"""
import math
from core.us_member_eg import w_axial_compression, positive
from core.us_interaction import h1_interaction

GEOMETRY=("bf_mm","tf_mm","d_mm","tw_mm","ag_mm2","rx_mm","ry_mm","ix_mm4","iy_mm4","j_mm4","sx_mm3","zx_mm3","sy_mm3","zy_mm3")
SOURCE="https://www.aisc.org/globalassets/aisc/publications/standards/a360-16-spec-and-commentary_march-2021.pdf"
SCOPE=("First-order AISC 360-16 H1.B comparison with source-declared effective lengths and Cb=1.0. "
       "No Chapter C, installed bracing, shear resistance, torsional buckling FEA or whole-member approval. "
       "Native moment-gradient Cb is diagnostic only; end twist restraint not independently established. "
       "LRFD and ASD use separate actual source action sets.")

def resistance(b, method, gradient_cb):
    g=b["geometry"];fy=b["fy_mpa"];e=b["e_mpa"];root=math.sqrt(e/fy)
    axial=w_axial_compression(fy_mpa=fy,e_mpa=e,g_mpa=b["g_mpa"],geometry=g,
        clear_web_ratio=b["clear_web_ratio"],cw_mm6=b["cw_mm6"],lx_eff_mm=b["lx_eff_mm"],
        ly_eff_mm=b["ly_eff_mm"],lz_eff_mm=b["lz_eff_mm"],demand_kn=0,method=method,confirmed=True,edition="360-16")
    lf=g["bf_mm"]/(2*g["tf_mm"]);lp_f=.38*root;lr_f=root
    if not lp_f<lf<=lr_f or b["clear_web_ratio"]>3.76*root:
        raise ValueError("H1.B requires noncompact nonslender rolled W flanges and compact web")
    if not (g["zx_mm3"]>=g["sx_mm3"] and g["zy_mm3"]>=g["sy_mm3"]):
        raise ValueError("Plastic moduli must not be smaller than elastic moduli")
    f=(lf-lp_f)/(lr_f-lp_f)
    mp=fy*g["zx_mm3"]; minor_yield=min(fy*g["zy_mm3"],1.6*fy*g["sy_mm3"])
    major_local=mp-(mp-.7*fy*g["sx_mm3"])*f
    minor_local=minor_yield-(minor_yield-.7*fy*g["sy_mm3"])*f
    ho=g["d_mm"]-g["tf_mm"];rts=math.sqrt(math.sqrt(g["iy_mm4"]*b["cw_mm6"])/g["sx_mm3"])
    lp=1.76*g["ry_mm"]*root
    k=g["j_mm4"]/(g["sx_mm3"]*ho)
    lr=1.95*rts*e/(.7*fy)*math.sqrt(k+math.sqrt(k*k+6.76*(.7*fy/e)**2));lb=b["lb_mm"]
    if not lr>lp:raise ValueError("Inconsistent LTB limits")
    def ltb(cb):
        if lb<=lp:return mp,"F2-1"
        if lb<=lr:return min(mp,cb*(mp-(mp-.7*fy*g["sx_mm3"])*(lb-lp)/(lr-lp))),"F2-2"
        slender=lb/rts
        return min(mp,cb*math.pi**2*e/slender**2*math.sqrt(1+.078*k*slender**2)*g["sx_mm3"]),"F2-3/F2-4"
    declared,clause=ltb(1.0);gradient,_=ltb(gradient_cb);factor=.9 if method=="LRFD" else 1/1.67
    convert=lambda n:n*factor/1e6
    return {"axial":axial,"flange_ratio":lf,"flange_compact_limit":lp_f,"flange_noncompact_limit":lr_f,
            "lp_mm":lp,"lr_mm":lr,"lb_mm":lb,"rts_mm":rts,"ho_mm":ho,"cb_declared":1.0,
            "cb_gradient_diagnostic":gradient_cb,"ltb_clause":clause,
            "major_ltb_available_knm":convert(declared),"major_local_available_knm":convert(major_local),
            "major_available_knm":convert(min(declared,major_local)),
            "major_governing":clause if declared<major_local else "F3-1",
            "major_gradient_diagnostic_available_knm":convert(min(gradient,major_local)),
            "minor_yield_available_knm":convert(minor_yield),"minor_available_knm":convert(minor_local),
            "minor_governing":"F6-2","factor":factor}

def validate_scope(model,mem):
    # Deliberate end-load-only physical scope: actual affine moment and constant
    # axial/shear, with endpoint maxima. No interpolation of arbitrary member loads.
    if len(model.members)!=1 or len(model.joint_ports)!=2 or mem.is_cantilever or mem.pinned or any(mem.releases_i) or any(mem.releases_j):
        raise ValueError("H1.B comparison requires one complete unsplit non-cantilever member without releases")
    if any(any(p.releases_6dof) or p.stiffness_6dof or any(p.eccentric_offset_xyz_m) for p in model.joint_ports):
        raise ValueError("H1.B requires unoffset continuous joint ports")
    ports={mem.ni_port,mem.nj_port}
    if len(model.supports)!=2 or {s.port_id for s in model.supports}!=ports or any(s.spring_stiffness_6dof or s.spring_directions for s in model.supports):
        raise ValueError("H1.B comparison requires explicit bilateral end restraints, no spring idealization")
    if model.metadata.get("include_self_weight",True) or model.metadata.get("uniform_member_loads") or model.metadata.get("physical_stubs") or model.array_instances or model.foundations or model.sleepers:
        raise ValueError("H1.B comparison requires end actions only, no other physical load mechanisms")
    if any(l.target_type!="port" or l.target_id not in ports or any(l.eccentricity_xyz_m) for l in model.interface_loads):
        raise ValueError("H1.B comparison requires concentric direct joint actions")
    if not model.design_opts.get("us_code_basis",{}).get("independent_action_sets_reference"):
        raise ValueError("Explicit independent source action sets reference required")

def evaluate_case(b,c,method):
    stations=c.get("signed_station_actions")
    if not isinstance(stations,list) or len(stations)!=5:raise ValueError("Exact five native stations required")
    fields=("N_compression_kn","M_major_knm","M_minor_knm","Vy_kn","Vz_kn","T_knm")
    vals=[s["section"] for s in stations]
    length=b["physical_length_mm"]/1000
    for j,s in enumerate(stations):
        if not math.isclose(s["x_m"],j*length/4,abs_tol=1e-8):raise ValueError("Unexpected native stations")
        for field in fields:
            v=s["section"][field];expected=vals[0][field]+(vals[-1][field]-vals[0][field])*j/4
            if not math.isfinite(v) or not math.isclose(v,expected,rel_tol=1e-8,abs_tol=1e-6):raise ValueError("Native actions are not affine")
    if any(s["N_compression_kn"]<-1e-6 or abs(s["T_knm"])>1e-6 for s in vals) or not math.isclose(vals[0]["N_compression_kn"],vals[-1]["N_compression_kn"],abs_tol=1e-6):
        raise ValueError("Scope requires uniform compression and negligible torsion")
    moments=[abs(s["M_major_knm"]) for s in vals];peak=max(moments)
    if not math.isclose(peak,c["Mx_knm"],rel_tol=1e-9,abs_tol=1e-6) or not math.isclose(max(abs(s["M_minor_knm"]) for s in vals),c["My_knm"],rel_tol=1e-9,abs_tol=1e-6) or not math.isclose(max(s["N_compression_kn"] for s in vals),c["F_comp_kn"],rel_tol=1e-9,abs_tol=1e-6):
        raise ValueError("Native exact endpoint envelope differs from recovered actions")
    gradient=12.5/(2.5+sum(w*m/peak for w,m in zip((3,4,3),moments[1:4]))) if peak>1e-8 else 1.
    r=resistance(b,method,gradient)
    def check(s,major):
        result=h1_interaction(axial_kn=max(0.,s["N_compression_kn"]),m_major_knm=s["M_major_knm"],m_minor_knm=s["M_minor_knm"],
            axial_available_kn=r["axial"]["available_kn"],major_available_knm=major,minor_available_knm=r["minor_available_knm"],
            axial_kind="compression",method=method,confirmed=True)
        result.update(code="AISC 360-16",scope=SCOPE,reference=SOURCE)
        return result
    # Constant axial ratio chooses the same branch everywhere; absolute affine
    # moments make each branch convex, hence maximum lies at one endpoint.
    rows=[{**st,"check":check(st["section"],r["major_available_knm"]),"gradient_diagnostic":check(st["section"],r["major_gradient_diagnostic_available_knm"])} for st in stations]
    gov=max(rows,key=lambda s:s["check"]["ur"])
    gradient_gov=max(rows,key=lambda s:s["gradient_diagnostic"]["ur"])
    return {"method":method,"resistance":r,"station_checks":rows,"governing_station":gov,
            "gradient_diagnostic_governing_station":gradient_gov,"status":gov["check"]["status"],
            "ur":gov["check"]["ur"],"coverage":"EXACT_AFFINE_END_ACTION_ENVELOPE",
            "gradient_status":"DIAGNOSTIC_ONLY_NOT_PHYSICAL_LTB","scope":SCOPE}
