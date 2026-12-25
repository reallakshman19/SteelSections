"""Opt-in U-trench shell with actual PyNite Quad3D assembly and nodal contact.

Separate from steel frame and analytical fixed strip. Global X transverse,
Y up, Z longitudinal. Length m, force kN, moment kN m. Input pressures kPa.
No load generation, RC detailing, implicit soil resistance or code approval.
"""
import hashlib
import json
import math

import numpy as np
from Pynite import FEModel3D

GEOMETRY_FIELDS=("length_m","clear_width_m","wall_height_m","left_thickness_m","right_thickness_m","base_thickness_m","concrete_E_mpa")
PRESSURE_FIELDS=("left_top_kpa","left_bottom_kpa","right_top_kpa","right_bottom_kpa")
MAX_QUADS=640
CASE="DECLARED"

def _number(v,name,positive=False):
    if type(v) not in (int,float) or not math.isfinite(v) or (positive and v<=0):
        raise ValueError(f"Explicit {'positive ' if positive else ''}finite {name} required")
    return float(v)

def _ref(v,name):
    if not isinstance(v,str) or not v.strip() or len(v)>2000:
        raise ValueError(f"Explicit {name} reference required")
    return v.strip()

def _mesh(n,name):
    if type(n) is not int or not 2<=n<=16:
        raise ValueError(f"{name} must be an integer from 2 to 16")
    return n

def _vec(values):
    return [float(v) for v in np.asarray(values).reshape(-1)]

def rc_flexure_capacity(t_m,rc):
    """Symmetric bars both faces and both axes, conservative inner-layer d.
    User-declared rectangular block and phi, tension yield must be proven.
    No inferred code factors, axial interaction or twisting/shear qualification.
    """
    basis=rc.get("design_basis") or "DECLARED_FACTORS"
    if basis not in ("DECLARED_FACTORS","ACI_318M_19_TC_SECTION"):
        raise ValueError("Select declared factors or explicit ACI 318M-19 tension-controlled section")
    fields=("fc_mpa","fy_mpa","Es_mpa","cover_mm","bar_dia_mm","spacing_mm")
    vals={k:_number(rc.get(k),k,True) for k in fields}
    _ref(rc.get("reference"),"RC material/reinforcement/stress-block/factor basis")
    if basis=="ACI_318M_19_TC_SECTION":
        if not 17<=vals["fc_mpa"]<=55 or vals["fy_mpa"]!=420 or vals["Es_mpa"]!=200000 or rc.get("material_basis")!="NORMAL_WEIGHT_GRADE420_DEFORMED":
            raise ValueError("ACI section scope requires explicit normal-weight f'c 17–55 MPa, Grade 420 deformed steel, Es=200000 MPa")
        fc=vals["fc_mpa"]
        from core.us_aci_foundation_limits import aci_beta1_metric
        code={"epsilon_cu":.003,"alpha":.85,"beta":aci_beta1_metric(fc),"phi":.9}
        for k,v in code.items():
            if rc.get(k) is not None and (type(rc[k]) not in (float,int) or not math.isclose(rc[k],v,rel_tol=1e-10,abs_tol=1e-10)):
                raise ValueError("ACI factors are code-derived; incompatible manual override refused")
        vals.update(code)
    else:
        vals.update({k:_number(rc.get(k),k,True) for k in ("epsilon_cu","alpha","beta","phi")})
        if any(vals[k]>1 for k in ("alpha","beta","phi")) or vals["epsilon_cu"]>.02:
            raise ValueError("Invalid declared stress-block or strain factors")
    dia,cover,spacing=(vals[k] for k in ("bar_dia_mm","cover_mm","spacing_mm"))
    t=t_m*1000
    if spacing<=dia or 2*(cover+2*dia)>=t:
        raise ValueError("Declared symmetric reinforcement layers do not fit section")
    d=t-cover-1.5*dia  # conservative depth for inner orthogonal layer
    As=1000/spacing*math.pi*dia**2/4
    a=As*vals["fy_mpa"]/(vals["alpha"]*vals["fc_mpa"]*1000)
    c=a/vals["beta"]
    strain=vals["epsilon_cu"]*(d-c)/c
    yield_strain=vals["fy_mpa"]/vals["Es_mpa"]
    result={"As_mm2_per_m":As,"effective_depth_mm":d,"block_depth_mm":a,"neutral_axis_mm":c,
            "tension_strain":strain,"yield_strain":yield_strain,"phi":vals["phi"],
            "reference":rc["reference"],"M_nom_knm_per_m":None,"M_screen_knm_per_m":None}
    result["design_basis"]=basis
    result["stress_block"]={k:vals[k] for k in ("epsilon_cu","alpha","beta","phi")}
    if basis=="ACI_318M_19_TC_SECTION":
        result.update(code_edition="ACI 318M-19",clauses=["22.2.2.1–22.2.2.4.3","22.3.1.1","Table 21.2.2(f) / 21.2.2.1"],source_sha256="306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e",source_pdf_pages=[393,394,395,400,401],tension_controlled_limit=yield_strain+.003,scope="Independent one-metre singly reinforced pure flexure resistance; compression reinforcement ignored; no axial/twist/shear, minimum steel or detailing qualification.")
        if strain<yield_strain+.003:return {**result,"status":"NOT_EVALUATED_NOT_TENSION_CONTROLLED"}
    if a>=d or c>=d or strain<yield_strain:
        return {**result,"status":"NOT_EVALUATED_TENSION_YIELD_NOT_ESTABLISHED"}
    mn=As*vals["fy_mpa"]*(d-a/2)/1e6
    return {**result,"M_nom_knm_per_m":mn,"M_screen_knm_per_m":vals["phi"]*mn,
            "status":"ACI_318M_19_TC_SECTION_REVIEW" if basis=="ACI_318M_19_TC_SECTION" else "DECLARED_FLEXURE_ONLY_CAPACITY"}

def solve_trench_shell(geometry,shell):
    """Actual coupled shell/contact FE solve with explicit source-bound inputs."""
    if not isinstance(geometry,dict) or not isinstance(shell,dict):
        raise ValueError("Trench geometry and shell inputs required")
    g={k:_number(geometry.get(k),k,True) for k in GEOMETRY_FIELDS}
    g.update({k:_number(geometry.get(k),k) for k in PRESSURE_FIELDS})
    g["source"]=_ref(geometry.get("source"),"geometry and pressure")
    g["case_name"]=_ref(geometry.get("case_name"),"pressure case")
    g["load_level"]=geometry.get("load_level")
    if g["load_level"] not in {"SERVICE","CHARACTERISTIC","STRENGTH","PROJECT_DEFINED"}:
        raise ValueError("Explicit load level required")
    # Never silently translate the analytical EI factor into shell E.
    nu=_number(shell.get("nu"),"Poisson ratio")
    factor=_number(shell.get("E_factor"),"effective shell E multiplier",True)
    if not 0<=nu<.5 or factor>1:
        raise ValueError("Require 0 <= nu < 0.5 and 0 < E multiplier <= 1")
    pbase=_number(shell.get("base_down_kpa"),"base downward pressure")
    source=_ref(shell.get("source"),"shell stiffness, support and vertical loading")
    mode=shell.get("support_mode")
    if mode not in {"FIXED_JUNCTION_LINES","WINKLER_COMPRESSION_ONLY"}:
        raise ValueError("Choose explicit fixed junction or compression-only Winkler support")
    ksoil=_number(shell.get("soil_k_kn_m3"),"Winkler subgrade modulus",True) if mode=="WINKLER_COMPRESSION_ONLY" else None
    if mode=="WINKLER_COMPRESSION_ONLY" and pbase<=0:
        raise ValueError("Compression-only base requires positive declared downward pressure; no other vertical load is generated")
    if mode=="WINKLER_COMPRESSION_ONLY" and shell.get("horizontal_restraint")!="THREE_DOF_REFERENCE_ANCHORS":
        raise ValueError("Explicit in-plane reference anchor idealization required; sliding not qualified")
    nz,nx,ny=(_mesh(shell.get(k),k) for k in ("mesh_longitudinal","mesh_transverse","mesh_height"))
    nquad=nz*(nx+2+2*(ny+1))
    if nquad>MAX_QUADS:
        raise ValueError(f"Trench shell mesh exceeds {MAX_QUADS} quads")
    L,Wc,H,tL,tR,tB,E=(g[k] for k in GEOMETRY_FIELDS)
    xL=-Wc/2-tL/2
    xR=Wc/2+tR/2
    e=tB/2
    rc=shell.get("rc_design")
    if rc is not None and not isinstance(rc,dict):raise ValueError("RC design declaration is invalid")
    caps={zone:rc_flexure_capacity(t,rc) for zone,t in (("left",tL),("right",tR),("base",tB))} if rc is not None else {}
    rc_combined=shell.get("rc_combined")
    combined_sections={}
    if rc_combined is not None:
        from core.trench_rc_combined import prepare_section
        combined_sections={zone:prepare_section(t,rc_combined) for zone,t in (("left",tL),("right",tR),("base",tB))}
    # Actual base midsurface; physical wall pressure begins at its top face.
    xs=[-Wc/2-tL,xL]+[xL+(xR-xL)*i/nx for i in range(1,nx)]+[xR,Wc/2+tR]
    zs=[L*i/nz for i in range(nz+1)]
    ys=[0.]+[e+H*i/ny for i in range(ny+1)]
    mesh_steps=[b-a for seq in (xs,ys,zs) for a,b in zip(seq,seq[1:])]
    if not all(math.isfinite(v) and v>0 for v in mesh_steps):raise ValueError("Invalid or unbounded shell mesh dimensions")
    max_aspect=max(max(a/b,b/a) for a in mesh_steps for b in mesh_steps)
    if not math.isfinite(max_aspect):raise ValueError("Unbounded shell mesh aspect ratio")
    fe=FEModel3D()
    Eeff=E*1000*factor
    fe.add_material("RC",Eeff,Eeff/(2*(1+nu)),nu,0.)
    positions={}
    base_area={}
    loads={}
    records=[]
    node_ids={}
    def node(x,y,z):
        key=(float(x),float(y),float(z))
        if key not in node_ids:
            name=f"N{len(node_ids)}"
            fe.add_node(name,*key)
            node_ids[key]=name
            positions[name]=np.array(key)
            loads[name]=np.zeros(3)
        return node_ids[key]
    def quad(region,nodes,t,area,p0,p1,axis,sign):
        q=f"Q{len(records)}"
        fe.add_quad(q,*nodes,t,"RC")
        # Linear pressure consistent nodal forces in local second direction.
        # i,j at lower edge; m,n at upper edge; rectangular exact integration.
        nodal=[area*(2*p0+p1)/12]*2+[area*(p0+2*p1)/12]*2
        for name,val in zip(nodes,nodal):
            loads[name][axis]+=sign*val
        records.append((q,region,nodes,t,area))
    for j in range(nz):
        za,zb=zs[j:j+2]
        for i in range(len(xs)-1):
            xa,xb=xs[i:i+2];area=(xb-xa)*(zb-za)
            names=[node(xa,0.,za),node(xa,0.,zb),node(xb,0.,zb),node(xb,0.,za)]
            quad("base",names,tB,area,pbase,pbase,1,-1.)
            for name in names:base_area[name]=base_area.get(name,0.)+area/4
        for region,x,t,sign in (("left",xL,tL,1.),("right",xR,tR,-1.)):
            for k in range(len(ys)-1):
                ya,yb=ys[k:k+2];area=(yb-ya)*(zb-za)
                names=[node(x,ya,za),node(x,ya,zb),node(x,yb,zb),node(x,yb,za)]
                if k==0:p0=p1=0.  # wall/slab midsurface offset, unloaded
                else:
                    pb,pt=(g[region+"_bottom_kpa"],g[region+"_top_kpa"])
                    p0=pb+(pt-pb)*(ya-e)/H
                    p1=pb+(pt-pb)*(yb-e)/H
                quad(region,names,t,area,p0,p1,0,sign)
    anchors=[]
    if mode=="FIXED_JUNCTION_LINES":
        for x in (xL,xR):
            for z in zs:
                n=node(x,0.,z);fe.def_support(n,True,True,True,True,True,True)
                anchors.append({"node":n,"dofs":["DX","DY","DZ","RX","RY","RZ"],"basis":"Explicit fully fixed wall/base junction line"})
    else:
        for n,a in base_area.items():fe.def_support_spring(n,"DY",ksoil*a,"-")
        # Explicit hard in-plane restraint idealization, no vertical restraint
        # from those anchors; retain horizontal reactions and hold sliding.
        a=node(xs[0],0.,zs[0]);b=node(xs[0],0.,zs[-1])
        fe.def_support(a,True,False,True,False,False,False)
        fe.def_support(b,True,False,False,False,False,False)
        anchors=[{"node":a,"dofs":["DX","DZ"]},{"node":b,"dofs":["DX"]}]
    for name,force in loads.items():
        for ax,f in zip(("FX","FY","FZ"),force):
            if f!=0:fe.add_node_load(name,ax,float(f),case=CASE)
    fe.add_load_combo(CASE,{CASE:1.})
    if mode=="FIXED_JUNCTION_LINES":
        fe.analyze_linear(check_stability=True,sparse=True)
    else:
        # Native active-set tension/compression spring iteration.
        fe.analyze(check_stability=True,max_iter=40,sparse=True)
    total_f=np.zeros(3);total_m=np.zeros(3);applied_f=np.zeros(3);applied_m=np.zeros(3)
    reactions=[];node_rows=[];contact=[]
    for name,p in positions.items():
        n=fe.nodes[name]
        u=np.array([n.DX[CASE],n.DY[CASE],n.DZ[CASE]])
        rot=np.array([n.RX[CASE],n.RY[CASE],n.RZ[CASE]])
        R=np.array([n.RxnFX[CASE],n.RxnFY[CASE],n.RxnFZ[CASE]])
        M=np.array([n.RxnMX[CASE],n.RxnMY[CASE],n.RxnMZ[CASE]])
        if not np.isfinite(np.r_[u,rot,R,M]).all():raise ValueError("Nonfinite shell response")
        applied_f+=loads[name];applied_m+=np.cross(p,loads[name])
        total_f+=loads[name]+R;total_m+=np.cross(p,loads[name]+R)+M
        node_rows.append({"id":name,"xyz_m":_vec(p),"displacement_m":_vec(u),"rotation_rad":_vec(rot),"applied_kn":_vec(loads[name])})
        if np.any(R) or np.any(M):
            reactions.append({"id":name,"xyz_m":_vec(p),"force_kn":_vec(R),"moment_knm":_vec(M)})
        if mode=="WINKLER_COMPRESSION_ONLY" and name in base_area:
            active=bool(n.spring_DY[2]);a=base_area[name]
            expected=-ksoil*a*u[1] if active else 0.
            contact.append({"node":name,"area_m2":a,"settlement_m":-float(u[1]),"active":active,
                            "reaction_kn":float(R[1]),"pressure_kpa":float(R[1]/a),"spring_residual_kn":float(R[1]-expected)})
    force_norm=float(np.linalg.norm(total_f));moment_norm=float(np.linalg.norm(total_m))
    fscale=max(1.,sum(float(np.linalg.norm(f)) for f in loads.values()))
    mscale=max(1.,fscale*max(L,Wc,H+tB))
    balanced=force_norm<=1e-6*fscale and moment_norm<=1e-6*mscale
    contact_ok=all(row["reaction_kn"]>=-1e-7 and abs(row["spring_residual_kn"])<=1e-7*max(1.,abs(row["reaction_kn"])) and (row["settlement_m"]>=-1e-8 if row["active"] else row["settlement_m"]<=1e-8) for row in contact)
    if not balanced or not contact_ok:
        raise ValueError("Shell equilibrium or compression-only contact complementarity failed; no qualified result")
    samples=[];gp=1/math.sqrt(3)
    for q,region,names,t,area in records:
        plate=fe.quads[q]
        for xi,eta in ((-gp,-gp),(gp,-gp),(gp,gp),(-gp,gp)):
            m=_vec(plate.moment(xi,eta,combo_name=CASE))
            v=_vec(plate.shear(xi,eta,combo_name=CASE))
            n=_vec(np.asarray(plate.membrane(xi,eta,combo_name=CASE))*t)
            if not all(math.isfinite(a) for a in m+v+n):raise ValueError("Nonfinite shell section recovery")
            point=(1-xi)*(1-eta)*positions[names[0]]/4+(1+xi)*(1-eta)*positions[names[1]]/4+(1+xi)*(1+eta)*positions[names[2]]/4+(1-xi)*(1+eta)*positions[names[3]]/4
            cap=caps.get(region,{}).get("M_screen_knm_per_m")
            ur=max(abs(m[0]),abs(m[1]))/cap if cap and g["load_level"]=="STRENGTH" else None
            samples.append({"quad":q,"region":region,"xi":xi,"eta":eta,"xyz_m":_vec(point),
                            "moments_knm_per_m":m,"shear_kn_per_m":v,"membrane_kn_per_m":n,
                            "individual_flexure_ur":ur})
            if combined_sections:
                from core.trench_rc_combined import assess_gauss_sample
                samples[-1]["combined_rc"]=assess_gauss_sample(combined_sections[region],samples[-1],g["load_level"])
    region_summaries={}
    for region in ("left","right","base"):
        rows=[r for r in samples if r["region"]==region]
        gov=max(rows,key=lambda p:max(abs(p["moments_knm_per_m"][0]),abs(p["moments_knm_per_m"][1])))
        ur=gov["individual_flexure_ur"]
        region_summaries[region]={"governing_moment_sample":gov,"rc_capacity":caps.get(region),
          "max_individual_flexure_ur":ur,"rc_status":("NOT_EVALUATED" if ur is None else "FAIL_FLEXURE_SCREEN" if ur>1 else "REVIEW_FLEXURE_ONLY"),"max_twist_knm_per_m":max(abs(r["moments_knm_per_m"][2]) for r in rows),"max_shear_kn_per_m":max(max(abs(a) for a in r["shear_kn_per_m"]) for r in rows)}
    if combined_sections:
        from core.trench_rc_combined import summarize_region
        for region,section in combined_sections.items():
            region_summaries[region]["combined_rc"]=summarize_region(section,[r for r in samples if r["region"]==region])
    def wall_response(x,sign):
        rows=[r for r in node_rows if abs(r["xyz_m"][0]-x)<1e-9 and abs(r["xyz_m"][1]-(e+H))<1e-9]
        # Pick largest absolute inward translation; report sign and midpoint too.
        row=max(rows,key=lambda r:abs(r["displacement_m"][0]))
        center=min(rows,key=lambda r:abs(r["xyz_m"][2]-L/2))
        return {"tip_max_abs_inward_m":sign*row["displacement_m"][0],"tip_center_inward_m":sign*center["displacement_m"][0],"tip_node":row["id"]}
    input_receipt={"geometry":geometry,"shell":shell}
    sha=hashlib.sha256(json.dumps(input_receipt,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    result={"schema":"steel-sections/trench-shell/v1","status":"REVIEW_ONLY_SHELL_FE_NOT_DESIGN_APPROVAL","method":"PyNite 3.3 Quad3D native membrane + DKMQ shear-flexible bending; shared midsurface nodes",
        "input_sha256":sha,"inputs":input_receipt,"source":{"geometry_pressure":g["source"],"shell":source},"axes":"X cross trench, Y up, Z longitudinal. Quad local x Z, local y X for base or Y for walls. Local z +Y base and -X walls.",
        "mesh":{"nodes":len(node_rows),"quads":len(records),"height_elements":ny,"longitudinal_elements":nz,"transverse_elements":nx,"wall_joint_offset_m":e,"max_axis_step_ratio":max_aspect,"sampling":"2x2 natural Gauss points, not extrapolated corners"},
        "load_basis":{"named_case":g["case_name"],"level":g["load_level"],"factors":{g["case_name"]:1.},"base_down_kpa":pbase,"self_weight":"Not automatically included. Explicit pressure basis must state gravity if included.","applied_force_kn":_vec(applied_f),"applied_moment_about_origin_knm":_vec(applied_m)},
        "equilibrium":{"status":"PASS","force_residual_kn":_vec(total_f),"moment_residual_knm":_vec(total_m),"force_norm_kn":force_norm,"moment_norm_knm":moment_norm},
        "supports":{"mode":mode,"anchors":anchors,"soil_k_kn_m3":ksoil,"contact_status":"PASS_DISCRETE_COMPRESSION_ONLY" if contact else "NOT_EVALUATED_FIXED_JUNCTION","base_area_m2":sum(base_area.values()),"contact_area_tributary_m2":sum(r["area_m2"] for r in contact if r["active"]),"contact_nodes":sum(r["active"] for r in contact),"lifted_nodes":sum(not r["active"] for r in contact),"max_pressure_kpa":max((r["pressure_kpa"] for r in contact),default=None)},
        "response":{"left":wall_response(xL,1),"right":wall_response(xR,-1),"max_vertical_settlement_m":max(-r["displacement_m"][1] for r in node_rows),"regions":region_summaries},
        "nodes":node_rows,"elements":[{"id":q,"region":r,"nodes":names,"thickness_m":t,"area_m2":a} for q,r,names,t,a in records],
        "signed_reactions":reactions,"soil_contact":contact,"section_samples":samples,
        "holds":["Scope: linear-elastic shell material; active-set compression-only vertical springs (when selected); no nonlinear concrete cracking, yielding, geometric instability or deformable ground continuum.",
          "Shell effective E factor applies all stiffness terms; independent of analytical EI multiplier. Midsurface idealization omits joint haunch reinforcement and local stress concentration.",
          "No induced earth pressure, water, surcharge, self-weight or load factors. User must provide explicit source and named case. No project combination completeness.",
          "Horizontal reference anchor reactions are idealized; sliding, lateral soil/friction, bearing limit, ground failure and adjacent structure transfer not qualified.",
          "RC pure-flexure screen remains separate. Optional explicit ACI combined directional P-M section assessment uses same-Gauss N/M only within complete tension-controlled intervals. Optional explicitly declared one-way wall concrete shear remains separate. Cross membrane, twist, base/orthogonal shear, P-M-Q interaction, wall/member compression eligibility, cracking, serviceability, reinforcement minimums, detailing, durability and all joint checks remain NOT_EVALUATED.",
          "Gauss-point results only, no corner/peak singularity or full envelope claim; compare mesh refinement before design. No coupling to steel-frame solver."]}
    if shell.get("foundation_resistance") is not None:
        from core.foundation_resistance import assess_trench_foundation
        result["foundation_resistance"]=assess_trench_foundation(result,shell["foundation_resistance"])
    if shell.get("foundation_stability") is not None:
        from core.foundation_stability import assess_trench_stability
        result["foundation_stability"]=assess_trench_stability(result,shell["foundation_stability"])
    if shell.get("rc_detailing") is not None:
        from core.trench_rc_detailing import assess_trench_detailing
        result["rc_detailing"]=assess_trench_detailing(result,shell["rc_detailing"])
    return result
