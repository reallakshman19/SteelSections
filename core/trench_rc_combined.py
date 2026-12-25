"""Explicit ACI 318M-19 tension-controlled directional P-M section screen.

Uses concurrent native shell Gauss-point force/moment resultants per metre.
A necessary one-direction sectional assessment, never a shell/RC design PASS.
Twist, in-plane cross shear, transverse shear, detailing, biaxial interaction,
and wall/member axial compression eligibility are held. No code text copied.
"""
import math

SOURCE_SHA256="306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e"
SOURCE={"edition":"ACI 318M-19","source_sha256":SOURCE_SHA256,
        "pdf_pages":[393,394,395,399,400,401,402,403],
        "clauses":["21.2.1","Table 21.2.2(e)/(f)","22.2.1.1-22.2.1.4","22.2.2.1-22.2.2.4.3","22.2.3","22.4.1.1","22.4.2.1-22.4.2.2 (eligibility held)","22.4.3.1"]}
BASIS="ACI_318M_19_TC_DIRECTIONAL_PM"
PHI=.90
EPS_CU=.003
ALPHA=.85
WIDTH_MM=1000.
FACES=("positive","negative")
DIRS=("x","y")

def _n(x,label,positive=False):
    if type(x) not in (int,float) or not math.isfinite(x) or (positive and x<=0):
        raise ValueError(f"Explicit {'positive ' if positive else ''}finite {label} required")
    return float(x)

def prepare_section(t_m,decl):
    """Validate one uniform, explicitly declared four-layer layout at this panel thickness.
    Every axis and face is defined separately; no inferred cover/effective depth.
    """
    if not isinstance(decl,dict) or decl.get("design_basis")!=BASIS:
        raise ValueError("Select explicit ACI 318M-19 tension-controlled directional P-M basis")
    required={"design_basis","material_basis","fc_mpa","fy_mpa","Es_mpa","reference","reinforcement"}
    if not required<=set(decl) or set(decl)-required-{"wall_shear"}:
        raise ValueError("Combined section declaration requires exact explicit material and layer fields; manual factor overrides are not accepted")
    if decl.get("material_basis")!="NORMAL_WEIGHT_GRADE420_DEFORMED":
        raise ValueError("ACI P-M scope requires explicitly declared normal-weight Grade 420 deformed reinforcement")
    fc,fy,Es=(_n(decl.get(k),k,True) for k in ("fc_mpa","fy_mpa","Es_mpa"))
    if not 17<=fc<=55 or fy!=420 or Es!=200000:
        raise ValueError("ACI P-M scope requires fc 17-55 MPa, fy=420 MPa and Es=200000 MPa")
    source=decl.get("reference")
    if not isinstance(source,str) or not source.strip() or len(source)>2000:
        raise ValueError("Explicit reinforcement/material and section design reference required")
    t=_n(t_m,"panel thickness",True)*1000
    reinf=decl.get("reinforcement")
    if not isinstance(reinf,dict) or set(reinf)!=set(DIRS):
        raise ValueError("Explicit reinforcement in both local shell directions required")
    layers={};all_layers=[]
    for axis in DIRS:
        faced=reinf[axis]
        if not isinstance(faced,dict) or set(faced)!=set(FACES):
            raise ValueError(f"Both actual {axis} reinforcement face layers required")
        layers[axis]={}
        for face in FACES:
            row=faced[face]
            if not isinstance(row,dict) or set(row)!={"dia_mm","spacing_mm","centroid_depth_mm"}:
                raise ValueError(f"Explicit {axis}/{face} reinforcement layer required")
            dia,spacing,depth=(_n(row.get(k),axis+" "+face+" "+k,True) for k in ("dia_mm","spacing_mm","centroid_depth_mm"))
            if spacing<=dia or depth<=dia/2 or depth>=t-dia/2:
                raise ValueError(f"{axis} {face} layer spacing/depth does not fit panel")
            z=t/2-depth if face=="positive" else -t/2+depth
            # Each declared face-layer centroid must really lie on its own half.
            if (face=="positive" and z<=0) or (face=="negative" and z>=0):
                raise ValueError(f"{axis} {face} centroid must lie on its declared local face half")
            area=WIDTH_MM/spacing*math.pi*dia*dia/4
            layer={"axis":axis,"face":face,"dia_mm":dia,"spacing_mm":spacing,
                   "centroid_depth_mm":depth,"local_z_mm":z,"As_mm2_per_m":area}
            layers[axis][face]=layer;all_layers.append(layer)
    for i,a in enumerate(all_layers):
        for b in all_layers[i+1:]:
            if abs(a["local_z_mm"]-b["local_z_mm"])<(a["dia_mm"]+b["dia_mm"])/2-1e-8:
                raise ValueError("Declared reinforcement layer centroids overlap through panel thickness; enter actual orthogonal layer depths")
    # ACI metric beta1 in Table 22.2.2.4.3, explicitly bound to material above.
    from core.us_aci_foundation_limits import aci_beta1_metric
    beta=aci_beta1_metric(fc)
    extra={}
    if "wall_shear" in decl:
        from core.trench_rc_shear import prepare_wall_shear
        extra["wall_shear"]=prepare_wall_shear(decl["wall_shear"])
    return {"section_width_mm":WIDTH_MM,"thickness_mm":t,"fc_mpa":fc,"fy_mpa":fy,"Es_mpa":Es,
            "epsilon_cu":EPS_CU,"alpha":ALPHA,"beta":beta,"phi":PHI,
            "epsilon_y":fy/Es,"epsilon_t_min":fy/Es+.003,"layers":layers,
            "reference":source.strip(),"source":dict(SOURCE),"design_basis":BASIS,
            "layer_assumption":"Same explicit four-layer arrangement on all shell regions; no implicit steel amount/depth. One-direction conventional strip: transverse reinforcement is not credited in that direction and its volume is not subtracted from the stress block.",**extra}

def _immersed_bar(layer,y,a):
    """Concrete displaced by the actual circular bars inside the rectangular block.
    Return area and first moment about compression-face datum for one metre.
    """
    r=layer["dia_mm"]/2
    u=(a-y)/r
    if u<=-1:return 0.,0.
    if u>=1:return layer["As_mm2_per_m"],layer["As_mm2_per_m"]*y
    count=WIDTH_MM/layer["spacing_mm"]
    h=math.sqrt(max(0.,1-u*u))
    area=count*r*r*(math.asin(u)+math.pi/2+u*h)
    first=area*y-count*(2/3)*r**3*h**3
    return area,first

def section_response(section,axis,compression_face,c_mm):
    """Nominal resultant at a specified positive neutral-axis depth.
    Compression-positive N; positive native M means local +z tension.
    Steel strains/stresses evaluated at stated layer centroids; concrete tension ignored.
    """
    if axis not in DIRS or compression_face not in FACES:
        raise ValueError("Invalid section axis or compression face")
    c=_n(c_mm,"neutral-axis depth",True);t=section["thickness_mm"]
    a=min(section["beta"]*c,t);sigma=section["alpha"]*section["fc_mpa"]
    Cc=sigma*WIDTH_MM*a
    P=Cc;M=Cc*(t/2-a/2);records=[]
    for l in section["layers"][axis].values():
        y=t/2-l["local_z_mm"] if compression_face=="positive" else t/2+l["local_z_mm"]
        strain=EPS_CU*(1-y/c)
        stress=max(-section["fy_mpa"],min(section["fy_mpa"],section["Es_mpa"]*strain))
        Arem,Qrem=_immersed_bar(l,y,a)
        Fsteel=l["As_mm2_per_m"]*stress
        Frem=sigma*Arem
        P+=Fsteel-Frem
        M+=Fsteel*(t/2-y)-sigma*(t/2*Arem-Qrem)
        records.append({"face":l["face"],"compression_face_depth_mm":y,"As_mm2_per_m":l["As_mm2_per_m"],
                        "strain_compression_positive":strain,"stress_mpa":stress,
                        "steel_force_kn":Fsteel/1000,"displaced_concrete_area_mm2":Arem,
                        "displaced_concrete_force_kn":Frem/1000})
    # For compression on local negative face, positive native moment
    # corresponds to positive-face tension. Reverse moment for opposite face.
    sign=1 if compression_face=="negative" else -1
    et=max(0.,-min(r["strain_compression_positive"] for r in records))
    return {"compression_face":compression_face,"c_mm":c,"a_mm":a,
            "extreme_tension_strain":et,"P_nom_kn_per_m":P/1000,"M_nom_knm_per_m":sign*M/1e6,
            "gross_concrete_force_kn":Cc/1000,"layers":records}

def _branch(section,axis,face,Pu):
    layers=section["layers"][axis].values()
    t=section["thickness_mm"]
    d=max(t/2-l["local_z_mm"] if face=="positive" else t/2+l["local_z_mm"] for l in layers)
    cmax=EPS_CU*d/(EPS_CU+section["epsilon_t_min"])
    end=section_response(section,axis,face,cmax)
    pmax=PHI*end["P_nom_kn_per_m"]
    pmin=-PHI*section["fy_mpa"]*sum(l["As_mm2_per_m"] for l in layers)/1000
    tolerance=max(1e-8,abs(pmin)*1e-10)
    base={"compression_face":face,"TC_axial_interval_kn_per_m":[pmin,pmax],
          "TC_boundary_c_mm":cmax,"phi":PHI,"M_screen_knm_per_m":None}
    if Pu<=pmin+tolerance:
        return {**base,"status":"NOT_EVALUATED_PURE_TENSION_BOUNDARY"}
    if Pu>pmax+tolerance:
        return {**base,"status":"NOT_EVALUATED_OUTSIDE_TENSION_CONTROLLED_BRANCH"}
    # Monotone axial force from tension yield limit at c->0 to TC boundary.
    lo=0.;hi=cmax
    for _ in range(60):
        c=(lo+hi)/2
        if PHI*section_response(section,axis,face,c)["P_nom_kn_per_m"]<Pu:lo=c
        else:hi=c
    r=section_response(section,axis,face,(lo+hi)/2)
    axial_residual=PHI*r["P_nom_kn_per_m"]-Pu
    if abs(axial_residual)>max(1e-7,abs(Pu)*1e-9) or r["extreme_tension_strain"]+1e-10<section["epsilon_t_min"]:
        return {**base,"status":"NOT_EVALUATED_SECTION_EQUILIBRIUM_OR_TC"}
    As=sum(l["As_mm2_per_m"] for l in layers)
    Po=(ALPHA*section["fc_mpa"]*(WIDTH_MM*t-As)+section["fy_mpa"]*As)/1000
    # This is a conservative guard only; 22.4.2.1 tied-member applicability
    # has not been established for this shell wall/slab. Never claim that cap.
    if r["P_nom_kn_per_m"]>.8*Po+1e-8:
        return {**base,"status":"NOT_EVALUATED_MEMBER_COMPRESSION_LIMIT"}
    return {**base,**r,"status":"ACI_TC_DIRECTIONAL_SECTION_REVIEW",
            "P_screen_kn_per_m":PHI*r["P_nom_kn_per_m"],"M_screen_knm_per_m":PHI*r["M_nom_knm_per_m"],
            "axial_residual_kn_per_m":axial_residual,
            "member_compression_entitlement":"NOT_EVALUATED_TIES_WALL_SYSTEM"}

def assess_direction(section,axis,Pu,M):
    """Both TC compression-face branches at the SAME signed axial demand.
    The fixed-Pu moment interval must be complete; no interpolating held branches.
    """
    Pu=_n(Pu,"signed section compression force")
    M=_n(M,"signed native moment")
    As=sum(l["As_mm2_per_m"] for l in section["layers"][axis].values())
    tension_limit=PHI*section["fy_mpa"]*As/1000
    base={"axis":axis,"Pu_compression_positive_kn_per_m":Pu,"M_native_knm_per_m":M,
          "tension_limit_kn_per_m":tension_limit,"interval_knm_per_m":None,
          "individual_PM_ratio":None,"ratio_basis":None,"branches":{},"tension_face_for_moment":"positive" if M>0 else "negative" if M<0 else None}
    if Pu < -tension_limit-max(1e-8,tension_limit*1e-10):
        return {**base,"status":"FAIL_AXIAL_TENSION_LIMIT","individual_PM_ratio":abs(Pu)/tension_limit,"ratio_basis":"AXIAL_TENSION_LIMIT"}
    branches={face:_branch(section,axis,face,Pu) for face in FACES}
    base["branches"]=branches
    if any(r["status"]!="ACI_TC_DIRECTIONAL_SECTION_REVIEW" for r in branches.values()):
        return {**base,"status":"NOT_EVALUATED_INCOMPLETE_TC_MOMENT_INTERVAL"}
    lower=branches["positive"]["M_screen_knm_per_m"]
    upper=branches["negative"]["M_screen_knm_per_m"]
    if lower>upper:
        return {**base,"status":"NOT_EVALUATED_INVERTED_MOMENT_INTERVAL"}
    tol=max(1e-8,max(abs(lower),abs(upper))*1e-9)
    inside=lower-tol<=M<=upper+tol
    ratio=None
    # Only a zero-bracketing interval permits ordinary directional M/capacity.
    if lower<0<upper:
        ratio=M/upper if M>=0 else M/lower
    return {**base,"interval_knm_per_m":[lower,upper],"individual_PM_ratio":ratio,"ratio_basis":"ABS_M_OVER_DIRECTIONAL_CAPACITY_AT_PU" if ratio is not None else None,
            "outside_interval_by_knm_per_m":max(0.,lower-M,M-upper),
            "status":"REVIEW_DIRECTIONAL_P_M_ONLY" if inside else "FAIL_DIRECTIONAL_P_M"}

def assess_gauss_sample(section,sample,load_level):
    """Never assemble independent extrema. Use the exact one Gauss vector."""
    n=sample.get("membrane_kn_per_m");m=sample.get("moments_knm_per_m");q=sample.get("shear_kn_per_m")
    for vec,count,name in ((n,3,"membrane"),(m,3,"moment"),(q,2,"shear")):
        if not isinstance(vec,(list,tuple)) or len(vec)!=count:
            raise ValueError(f"Exact concurrent native {name} vector required")
        for v in vec:_n(v,name)
    r={"sample_id":{"quad":sample["quad"],"region":sample["region"],"xi":sample["xi"],"eta":sample["eta"],"xyz_m":sample["xyz_m"]},
       "concurrent_native":{"membrane_tension_positive_kn_per_m":list(n),"moments_knm_per_m":list(m),"shear_kn_per_m":list(q)},
       "sign_basis":"Native Quad3D extension is tension-positive N; positive Mx/My gives +local-z face tension (independent prescribed-curvature patch).",
       "directions":{},"max_individual_PM_ratio":None,"direction_counts":{"reviewed":0,"held":2,"failed":0},
       "holds":["Cross membrane Nxy, twist Mxy, transverse Qx/Qy and orthogonal/biaxial interaction NOT_EVALUATED; original concurrent components retained.",
                "Wall/slab compression-member and confinement entitlement, minimum reinforcement, crack/serviceability, detailing, cover, development, durability and overall code compliance NOT_EVALUATED."]}
    if load_level!="STRENGTH":
        out={**r,"status":"NOT_EVALUATED_NOT_STRENGTH_LEVEL"}
        if "wall_shear" in section:
            from core.trench_rc_shear import assess_wall_shear
            out["wall_shear"]=assess_wall_shear(section,sample,out,load_level)
        return out
    directions={axis:assess_direction(section,axis,-n[i],m[i]) for i,axis in enumerate(DIRS)}
    statuses=[a["status"] for a in directions.values()]
    ratios=[v["individual_PM_ratio"] for v in directions.values() if v["individual_PM_ratio"] is not None]
    status="FAIL_DIRECTIONAL_P_M_SCREEN" if any(s.startswith("FAIL") for s in statuses) else "REVIEW_DIRECTIONAL_P_M_ONLY" if all(s=="REVIEW_DIRECTIONAL_P_M_ONLY" for s in statuses) else "NOT_EVALUATED_PARTIAL_DIRECTIONAL_SCOPE"
    out={**r,"directions":directions,"status":status,"max_individual_PM_ratio":max(ratios,default=None),
            "direction_counts":{"reviewed":sum(s=="REVIEW_DIRECTIONAL_P_M_ONLY" for s in statuses),"held":sum(s.startswith("NOT_EVALUATED") for s in statuses),"failed":sum(s.startswith("FAIL") for s in statuses)}}
    if "wall_shear" in section:
        from core.trench_rc_shear import assess_wall_shear
        out["wall_shear"]=assess_wall_shear(section,sample,out,load_level)
        out["holds"][0]="Cross membrane Nxy, twist Mxy, orthogonal shear and P-M-Q interaction NOT_EVALUATED; independently declared one-way wall shear screen retained separately."
    return out

def summarize_region(section,samples):
    assessed=[s["combined_rc"] for s in samples]
    statuses=[r["status"] for r in assessed]
    ratios=[r["max_individual_PM_ratio"] for r in assessed if r["max_individual_PM_ratio"] is not None]
    gov=max((r for r in assessed if r["max_individual_PM_ratio"] is not None),key=lambda r:r["max_individual_PM_ratio"],default=None)
    failures=[r for r in assessed if r["status"].startswith("FAIL")]
    held=[r for r in assessed if r["status"].startswith("NOT_EVALUATED")]
    status="FAIL_DIRECTIONAL_P_M_SCREEN" if failures else "NOT_EVALUATED_PARTIAL_DIRECTIONAL_SCOPE" if held else "REVIEW_DIRECTIONAL_P_M_ONLY"
    held_axes=[r for r in assessed if r["direction_counts"]["held"]>0]
    out={"section":section,"status":status,"sample_count":len(assessed),"failed_samples":len(failures),
            "held_samples":len(held),"reviewed_samples":sum(s=="REVIEW_DIRECTIONAL_P_M_ONLY" for s in statuses),
            "direction_counts":{k:sum(r["direction_counts"][k] for r in assessed) for k in ("reviewed","held","failed")},
            "max_individual_PM_ratio":max(ratios,default=None),"governing_numeric_sample":gov,
            "first_failure_sample_id":failures[0]["sample_id"] if failures else None,
            "first_held_sample_id":held[0]["sample_id"] if held else None,
            "failure_witness":failures[0] if failures else None,
            "held_witness":held_axes[0] if held_axes else None,
            "scope":"Independent TC directional P-M intervals at exact concurrent sample. A failed interval is a failed bounded TC section screen, not a conclusion about a transition/compression-controlled alternative; not full shell design or approval."}
    if "wall_shear" in section:
        from core.trench_rc_shear import summarize_wall_shear
        out["wall_shear"]=summarize_wall_shear(section,assessed)
    return out
