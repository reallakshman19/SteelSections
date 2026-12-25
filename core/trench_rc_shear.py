"""Bounded ACI 318M-19 out-of-plane one-way wall shear section diagnostic.

A shell Q_i crosses the local i-normal strip cut; Qx and Qy are not mapped
to beam-section biaxial shear or torsion. Only one declared wall strip axis
and no dedicated transverse reinforcement. No base/slab, detailing, critical
section, seismic, cross/twist or overall design PASS.
"""
import math

BASIS="ACI_318M_19_WALL_ONE_WAY_NO_AV"
SHA="306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e"
SOURCE={"edition":"ACI 318M-19","source_sha256":SHA,"pdf_pages":[172,359,393,403,404,405,406,407,423],
        "clauses":["11.5.5.1","19.2.4.3","Table 21.2.1(b)","22.5.1.1-22.5.1.3","22.5.1.5","22.5.1.7-22.5.1.8","22.5.3.1",
                   "Table 22.5.5.1(c)","22.5.5.1.1-22.5.5.1.3","R22.5.5.1","22.5.1.10-22.5.1.11 (mapping held)","22.7.1.1 (member torsion mapping held)"]}
PHI=.75
WIDTH=1000.
SIGN_AMBIGUITY=1e-8  # numerical face-sign guard only; demand retained

def _num(v,name,positive=False):
    if type(v) not in (int,float) or not math.isfinite(v) or (positive and v<=0):
        raise ValueError(f"Explicit {'positive ' if positive else ''}finite {name} required")
    return float(v)

def prepare_wall_shear(d):
    required={"design_basis","strip_direction","transverse_reinforcement","seismic_scope","axial_tension_basis","reference"}
    if not isinstance(d,dict) or set(d)!=required or d["design_basis"]!=BASIS:
        raise ValueError("Explicit ACI out-of-plane one-way wall shear source declaration required")
    if d["strip_direction"] not in ("x","y"):
        raise ValueError("Select one explicit local wall one-way strip direction")
    if d["transverse_reinforcement"]!="NO_DEDICATED_AV_DECLARED":
        raise ValueError("Declare no dedicated one-way transverse shear reinforcement; this scope cannot credit Vs")
    if d["seismic_scope"]!="NONSEISMIC_DECLARED":
        raise ValueError("Explicit nonseismic shear scope required; seismic shear qualification held")
    if d["axial_tension_basis"]!="VOLUME_CHANGE_TENSION_INCLUDED_OR_NOT_APPLICABLE":
        raise ValueError("Explicit volume-change axial tension basis required by ACI 22.5.1.8")
    if not isinstance(d["reference"],str) or not d["reference"].strip() or len(d["reference"])>2000:
        raise ValueError("Explicit wall strip/shear reinforcement/load source required")
    return {**d,"source":dict(SOURCE),"scope":"Local out-of-plane wall section, one explicitly declared directional cut. Base and orthogonal shear held; no overall design approval."}

def wall_vc_capacity(fc,t_mm,d_mm,As_mm2,Pu_kn):
    """Per-metre one-way concrete-only Vc. Source equation and conservative
    screen without beneficial positive axial compression credit are separate.
    All dimensions mm, stresses MPa, loads kN/m. No shear steel credit.
    """
    fc,t,d,As=(_num(x,n,True) for x,n in ((fc,"fc"),(t_mm,"thickness"),(d_mm,"effective depth"),(As_mm2,"As")))
    Pu=_num(Pu_kn,"signed compression-positive axial demand")
    if not 17<=fc<=55 or not (2*t/3<d<t) or As>=WIDTH*d:
        raise ValueError("Bounded normal-weight wall strip requires fc 17-55 MPa, longitudinal tension steel beyond 2h/3, and valid d/As")
    rho=As/(WIDTH*d)
    size=min(1.,math.sqrt(2/(1+.004*d)))
    # Normal-weight lambda=1 explicitly inherited. sqrt(fc)<8.3 in scope.
    sqrt_fc=math.sqrt(fc)
    base=.66*size*rho**(1/3)*sqrt_fc
    axial_raw=Pu*1000/(6*WIDTH*t)
    axial_code=min(axial_raw,.05*fc)
    axial_screen=min(axial_code,0.) # no favorable compression credit
    cap=.42*sqrt_fc
    code_stress=max(0.,min(cap,base+axial_code))
    screen_stress=max(0.,min(cap,base+axial_screen))
    code_vc=code_stress*WIDTH*d/1000
    vc=screen_stress*WIDTH*d/1000
    return {"fc_mpa":fc,"width_mm":WIDTH,"thickness_mm":t,"effective_depth_mm":d,"As_tension_mm2_per_m":As,
            "rho_w":rho,"lambda_normal_weight":1.,"lambda_size":size,"sqrt_fc_mpa_basis":sqrt_fc,
            "phi":PHI,"Pu_compression_positive_kn_per_m":Pu,"Ag_mm2":WIDTH*t,
            "longitudinal_term_mpa":base,"axial_term_raw_mpa":axial_raw,
            "axial_term_code_capped_mpa":axial_code,"axial_term_screen_mpa":axial_screen,
            "Vc_stress_cap_mpa":cap,"Vc_code_reference_kn_per_m":code_vc,
            "phiVc_code_reference_kn_per_m":PHI*code_vc,
            "Vc_screen_kn_per_m":vc,"Vs_screen_kn_per_m":0.,"phiVn_screen_kn_per_m":PHI*vc,
            "phi_diagonal_dimension_screen_kn_per_m":PHI*(vc+.66*sqrt_fc*WIDTH*d/1000),
            "compression_credit_status":"WITHHELD_BENEFICIAL_COMPRESSION" if axial_code>0 else "NO_BENEFICIAL_COMPRESSION",
            "source":dict(SOURCE)}

def assess_wall_shear(section,sample,pm,load_level):
    """Same native Gauss vector. Never combine independent extrema or switch to
    a favorable steel face; ambiguous/unsupported face and P-M scope held."""
    cfg=section["wall_shear"]
    axis=cfg["strip_direction"];i=0 if axis=="x" else 1
    n,m,q=(sample[k] for k in ("membrane_kn_per_m","moments_knm_per_m","shear_kn_per_m"))
    for vector,count in ((n,3),(m,3),(q,2)):
        if len(vector)!=count or any(type(v) not in (int,float) or not math.isfinite(v) for v in vector):
            raise ValueError("Complete finite concurrent native N/M/Q vector required")
    Pu=-n[i];M=m[i];Q=q[i]
    base={"sample_id":pm["sample_id"],"concurrent_native":pm["concurrent_native"],"strip_direction":axis,
          "Pu_compression_positive_kn_per_m":Pu,"M_native_knm_per_m":M,"Q_native_signed_kn_per_m":Q,
          "Q_orthogonal_signed_kn_per_m":q[1-i],"tension_face":None,"capacity":None,"individual_shear_ratio":None,
          "interaction_status":"NOT_EVALUATED_P_M_Q_TWIST_INTERACTION",
          "holds":["Opposite directional cut, cross-membrane Nxy, twisting Mxy, in-plane shear and combined P-M-Q response NOT_EVALUATED.",
                   "ACI orthogonal shear interaction 22.5.1.10-11 is not applied: these shell Qx/Qy act across different local cuts, not a verified common beam cross-section.",
                   "No wall/member compression eligibility, openings, critical-section selection, development, minimum steel, detailing, seismic, or overall code compliance claimed."]}
    if sample["region"] not in ("left","right"):
        return {**base,"status":"NOT_EVALUATED_BASE_SLAB_SCOPE"}
    if load_level!="STRENGTH":
        return {**base,"status":"NOT_EVALUATED_NOT_STRENGTH_LEVEL"}
    if abs(M)<=SIGN_AMBIGUITY:
        return {**base,"status":"NOT_EVALUATED_AMBIGUOUS_TENSION_FACE"}
    pm_axis=pm.get("directions",{}).get(axis,{})
    if pm_axis.get("status")!="REVIEW_DIRECTIONAL_P_M_ONLY":
        return {**base,"status":"NOT_EVALUATED_P_M_DIRECTION_NOT_REVIEWED"}
    face="positive" if M>0 else "negative"
    base["tension_face"]=face
    layer=section["layers"][axis][face]
    d=section["thickness_mm"]-layer["centroid_depth_mm"]
    if d<=2*section["thickness_mm"]/3:
        return {**base,"status":"NOT_EVALUATED_LONGITUDINAL_STEEL_DEPTH"}
    cap=wall_vc_capacity(section["fc_mpa"],section["thickness_mm"],d,layer["As_mm2_per_m"],Pu)
    V=abs(Q);res=cap["phiVn_screen_kn_per_m"]
    ratio=V/res if res>0 else None
    dim=cap["phi_diagonal_dimension_screen_kn_per_m"]
    status="FAIL_WALL_SHEAR_DIMENSION_GUARD" if V>dim+max(1e-8,dim*1e-9) else (
        "FAIL_WALL_SHEAR_ZERO_CONCRETE_CAPACITY" if res==0 and V>0 else (
        "FAIL_WALL_ONE_WAY_VC_SCREEN" if ratio is not None and ratio>1+1e-9 else "REVIEW_WALL_ONE_WAY_VC_ONLY"))
    return {**base,"status":status,"capacity":cap,"individual_shear_ratio":ratio,
            "ratio_basis":"ABS_NATIVE_Q_OVER_CONSERVATIVE_PHI_VC" if ratio is not None else None}

def summarize_wall_shear(section,assessed):
    rows=[s["wall_shear"] for s in assessed]
    failure=[r for r in rows if r["status"].startswith("FAIL")]
    held=[r for r in rows if r["status"].startswith("NOT_EVALUATED")]
    nums=[r for r in rows if r["individual_shear_ratio"] is not None]
    numeric=max(nums,key=lambda r:r["individual_shear_ratio"],default=None)
    status="FAIL_WALL_ONE_WAY_SHEAR_SCREEN" if failure else "NOT_EVALUATED_PARTIAL_WALL_SHEAR_SCOPE" if held else "REVIEW_WALL_ONE_WAY_VC_ONLY"
    return {"declaration":section["wall_shear"],"status":status,"sample_count":len(rows),"failed_samples":len(failure),
            "held_samples":len(held),"reviewed_samples":len(rows)-len(failure)-len(held),
            "max_numeric_ratio":numeric["individual_shear_ratio"] if numeric else None,
            "numeric_witness":numeric,"failure_witness":failure[0] if failure else None,"held_witness":held[0] if held else None,
            "scope":"Independent local one-way wall concrete shear screen; P-M, orthogonal interaction and twist are not combined."}
