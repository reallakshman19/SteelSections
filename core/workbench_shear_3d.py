"""Opt-in spatial elastic shear-flexible and finite two-update reference.
All 6 global DOFs, two effective shear areas, explicit local end releases.
No production solver change, 3D finite-rotation equilibrium or design claim.
"""
from __future__ import annotations
import math
import numpy as np
from scipy.linalg import cho_factor, cho_solve
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import splu
from core.spatial_axes import member_axes
from core.frame_stability import require_positive_stiffness
from core.workbench_shear_frame import beam_stiffness, shape, geometric, GAUSS
from core.workbench_schema import ProjectModel,validate_solve_ready,compute_model_hashes
from core.workbench_actions import actions_at_target, gravity_uses_distributed
from core.aisc_benchmark_sections import is_aisc_reference

DOFS=("DX","DY","DZ","RX","RY","RZ")
COMP=("FX","FY","FZ","MX","MY","MZ")
METHODS=("linear_shear_3d","two_step_reference_3d")
Y=np.array([1,5,7,11]);Z=np.array([2,4,8,10])
SIGN=np.diag([1.,-1.,1.,-1.])
BEND=np.array([1,2,4,5])

def matrices(L,E,G,A,J,Iy,Iz,Ay,Az):
    """St Venant torsion and both principal Timoshenko flexural blocks."""
    K=np.zeros((12,12))
    for ix,v in (([0,6],E*A/L),([3,9],G*J/L)):
        K[np.ix_(ix,ix)]=v*np.array([[1.,-1.],[-1.,1.]])
    K[np.ix_(Y,Y)]=beam_stiffness(L,E,G,A,Iz,Ay)[np.ix_(BEND,BEND)]
    K[np.ix_(Z,Z)]=SIGN@beam_stiffness(L,E,G,A,Iy,Az)[np.ix_(BEND,BEND)]@SIGN
    return K

def geometric_3d(L,N):
    g=geometric(L,N)[np.ix_(BEND,BEND)];H=np.zeros((12,12))
    H[np.ix_(Y,Y)]=g;H[np.ix_(Z,Z)]=SIGN@g@SIGN
    return H

def shape_3d(L,E,G,Iy,Iz,Ay,Az,t):
    H=np.zeros((6,12));H[0,[0,6]]=H[3,[3,9]]=[1-t,t]
    hy=shape(L,12*E*Iz/(G*Ay*L**2) if Ay is not None else 0.,t)
    hz=shape(L,12*E*Iy/(G*Az*L**2) if Az is not None else 0.,t)
    H[1,Y]=hy[1,BEND];H[5,Y]=hy[2,BEND]
    H[2,Z]=hz[1,BEND]@SIGN;H[4,Z]=-hz[2,BEND]@SIGN
    return H

def condense(K,f,rel):
    """Eliminate only explicitly released member-end coordinates, not nodes."""
    r=np.flatnonzero(rel);a=np.flatnonzero(~np.asarray(rel,dtype=bool))
    if not len(r):return K.copy(),f.copy(),a,r,None
    Kr=K[np.ix_(r,r)]
    try:
        # Scale the release block before the SPD check: force and moment
        # coordinates have different units. Refuse singular released mechanisms.
        d=np.diag(Kr)
        if np.any(d<=0):raise ValueError("nonpositive release block")
        s=1/np.sqrt(d);fac=cho_factor(s[:,None]*Kr*s[None,:])
        solve=lambda b:s[:,None]*cho_solve(fac,s[:,None]*b) if b.ndim==2 else s*cho_solve(fac,s*b)
        coupling=solve(K[np.ix_(r,a)]);fr=solve(f[r])
    except (ValueError,np.linalg.LinAlgError) as ex:raise ValueError("3D SHEAR RELEASE: singular or nonpositive released member stiffness") from ex
    out=np.zeros_like(K);rhs=np.zeros(12)
    out[np.ix_(a,a)]=K[np.ix_(a,a)]-K[np.ix_(a,r)]@coupling
    out=(out+out.T)/2
    rhs[a]=f[a]-K[np.ix_(a,r)]@fr
    return out,rhs,a,r,(coupling,fr)

def recover(d,a,r,data):
    v=d.copy()
    if len(r):v[r]=data[1]-data[0]@v[a]
    return v

def assemble(size,pieces,spring):
    rows=[];cols=[];vals=[]
    for idx,k in pieces:
        rows.extend(np.repeat(idx,12));cols.extend(np.tile(idx,12));vals.extend(k.ravel())
    return coo_matrix((vals,(rows,cols)),shape=(size,size)).tocsr()+diags(spring)

def gauges(n,fixed,spring,elems):
    """Remove provably disconnected, unloaded rotation gauges only.
    All unconstrained translations remain; stiffness positivity catches actual
    mechanisms. Free rotation subspaces use retained local axes, not thresholds
    on assembled stiffness values. The gauge is an arbitrary zero convention.
    """
    rows=[];cols=[];data=[];inactive=[];col=0
    incident=[[] for _ in range(n)]
    for e in elems:
        if e.get("axial_only"):
            continue
        for i,rel in ((e["i"],e["rel"][:6]),(e["j"],e["rel"][6:])):
            incident[i].extend(e["axes"][k] for k in range(3) if not rel[k+3] and not (k==0 and (e["rel"][3] or e["rel"][9])))
    for i in range(n):
        for k in range(3):
            q=6*i+k
            if q not in fixed:rows.append(q);cols.append(col);data.append(1.);col+=1
        idx=[k for k in range(3) if 6*i+3+k not in fixed]
        if not idx:continue
        directions=list(incident[i])+[np.eye(3)[k] for k in idx if spring[6*i+3+k]>0]
        B=np.asarray(directions).reshape(-1,3)[:,idx]
        _,sv,Vt=np.linalg.svd(B,full_matrices=True)
        rank=int(np.count_nonzero(sv>1e-12))
        for vec in Vt[:rank]:
            for k,v in zip(idx,vec):rows.append(6*i+3+k);cols.append(col);data.append(v)
            col+=1
        for vec in Vt[rank:]:
            full=np.zeros(3);full[idx]=vec;inactive.append((i,full))
    return coo_matrix((data,(rows,cols)),shape=(6*n,col)).tocsr(),inactive

def solve_partition(K,F,P,inactive,linear_context=None):
    for node,vector in inactive:
        if abs(vector@F[6*node+3:6*node+6])>1e-8:raise ValueError("3D SHEAR: moment applied on disconnected rotational gauge")
    if linear_context is not None and "lu" in linear_context:
        lu=linear_context["lu"]
    else:
        free=(P.T@K@P).tocsc()
        require_positive_stiffness(free,"3D SHEAR STIFFNESS")
        lu=splu(free) if free.shape[0] else None
        if linear_context is not None:
            linear_context["lu"]=lu
    u=np.asarray(P@lu.solve(P.T@F)).ravel() if lu is not None else np.zeros(len(F))
    if not np.isfinite(u).all():raise ValueError("3D SHEAR nonfinite solution")
    return u

def prepare(raw,options,*,euler_bernoulli=False):
    if not isinstance(options,dict) or set(options)-{"method","combination","shear_areas","use_aisc_gross_web","subdivisions"}:raise ValueError("Invalid shear 3D options")
    if options.get("method") not in METHODS:raise ValueError("Select a spatial shear method")
    model=ProjectModel.from_dict(raw)
    if model.member_line_loads:raise ValueError("Member line loads are not qualified for this optional comparison; use production frame solver")
    if model.foundations or model.sleepers or any(model.metadata.get(k) for k in ("environmental_wind_receipts","environmental_seismic_receipts","environmental_external_receipts","pipe_reaction_imports","physical_stubs")):
        raise ValueError("3D SHEAR: coupled/imported source domains not qualified; use explicit standalone frame")
    sections=validate_solve_ready(model)["sections"]
    combos={n:f for g in model.load_combinations.values() for n,f in g.items()}
    name=options.get("combination")
    if name not in combos:raise ValueError("Choose named explicit Workbench combination")
    factors=combos[name]
    ref={p for m in model.members for p in (m.ni_port,m.nj_port)}
    if ref!={p.id for p in model.joint_ports}:raise ValueError("3D SHEAR: every joint must be in explicit member graph")
    ids=[p.id for p in model.joint_ports];points=np.array([p.xyz_m for p in model.joint_ports])
    if len(ids)>800:raise ValueError("3D SHEAR: 800 node candidate limit")
    index={p:i for i,p in enumerate(ids)}
    fixed=set();spring=np.zeros(6*len(ids));supports={}
    for sp in model.supports:
        if any(v is not None for v in sp.spring_directions.values()):raise ValueError("Directional springs unsupported")
        i=index[sp.port_id];supports[sp.id]=i
        fixed.update(6*i+k for k,v in enumerate(sp.restraint_6dof) if v)
        for d,v in (sp.spring_stiffness_6dof or {}).items():spring[6*i+DOFS.index(d)]=v
    rows=options.get("shear_areas",{})
    if not isinstance(rows,dict) or set(rows)-{m.section for m in model.members}:raise ValueError("Invalid section effective area map")
    use_w=options.get("use_aisc_gross_web",False)
    if type(use_w) is not bool:raise ValueError("AISC source selection must be Boolean")
    if euler_bernoulli and (rows or use_w):raise ValueError("3D Euler–Bernoulli comparison omits shear deformation; remove shear area inputs")
    E=model.analysis.elastic_modulus_mpa*1000.;G=E/(2*(1+model.analysis.poisson_ratio))
    elems=[];props={}
    aisc={c["name"]:c for c in model.custom_sections if is_aisc_reference(c.get("name"))}
    for m in model.members:
        sec=sections[m.section];row=rows.get(m.section)
        if euler_bernoulli:
            ay=az=None;source="Explicit spatial Euler–Bernoulli hypothesis; no equivalent shear areas inferred"
        elif row is not None:
            if not isinstance(row,dict) or set(row)!={"major_mm2","minor_mm2","source"} or not isinstance(row["source"],str) or not row["source"].strip():raise ValueError(f"{m.section}: provide both effective areas with source")
            vals=[row["major_mm2"],row["minor_mm2"]]
            if any(type(v) not in (int,float) or not math.isfinite(v) or not 0<v<=sec.A*1e6 for v in vals):raise ValueError(f"{m.section}: both effective areas must be positive and ≤ gross area")
            ay,az=(v*1e-6 for v in vals);source=row["source"]
        elif use_w and m.section in aisc:
            ay=sec.D*sec.t;az=(2/3)*2*sec.B*sec.T
            source="Bentley KB0028354 wide flange: d×tw, (2/3)×2×bf×tf; AISC source geometry, not original STAAD table"
        else:raise ValueError(f"{m.section}: both principal effective shear areas required")
        if not euler_bernoulli and (not 0<ay<=sec.A or not 0<az<=sec.A):raise ValueError(f"{m.section}: invalid derived effective area")
        Iy,Iz=sec.Iyy,sec.Ixx
        if m.rotated_90: Iy,Iz=Iz,Iy;ay,az=az,ay
        i,j=index[m.ni_port],index[m.nj_port];L=float(np.linalg.norm(points[j]-points[i]))
        axes=member_axes(points[i],points[j],m.rotation_deg);T=np.kron(np.eye(4),axes)
        rel=np.array([False,False,False,True,True,True,False,False,False,False,True,True] if m.pinned else [*m.releases_i,*m.releases_j],bool)
        k=matrices(L,E,G,sec.A,sec.J,Iy,Iz,ay,az)
        prop={"section":m.section,"A_m2":sec.A,"J_m4":sec.J,"Iy_m4":Iy,"Iz_m4":Iz,"Ay_m2":ay,"Az_m2":az,"source":source,"axes_rows":axes.tolist(),"release_start":rel[:6].tolist(),"release_end":rel[6:].tolist()}
        if m.section in aisc:prop["source_row_sha256"]=aisc[m.section]["source_row_sha256"]
        props[m.id]=prop
        elems.append({"id":m.id,"i":i,"j":j,"L":L,"axes":axes,"T":T,"idx":np.r_[6*i+np.arange(6),6*j+np.arange(6)],"rel":rel,"k":k,"A":sec.A,"E":E,"G":G,"Iy":Iy,"Iz":Iz,"Ay":ay,"Az":az,"loads":[],"weight":0.})
    lookup={e["id"]:e for e in elems};nodal=[]
    for ld in model.interface_loads:
        # EB finite rotation transports a declared interface offset using the
        # current material director, not an undeformed equivalent couple.
        # Keep the original explicit couples here; the nonlinear solver
        # supplies the rotating offset contribution separately.
        offset=bool(euler_bernoulli and ld.action_reference=="interface" and any(ld.eccentricity_xyz_m))
        f=np.array([sum(factors.get(c,0.)*(ld.actions_by_case[c].get(k,0.) if offset else actions_at_target(ld,c)[k]) for c in ld.actions_by_case) for k in COMP])
        if ld.target_type=="port":nodal.append((index[ld.target_id],f))
        elif ld.target_type=="member":lookup[ld.target_id]["loads"].append((float(ld.station_ratio),f))
        else:raise ValueError("Unsupported load target")
    active={c for ld in model.interface_loads for c in ld.actions_by_case}
    sw=(factors.get("D",0.)+(factors.get("H",0.) if "H" in active else 0.)) if model.metadata.get("include_self_weight",True) else 0.
    # Match existing canonical vertical/pinned nodal weight convention.
    for m,e in zip(model.members,elems):
        w=sections[m.section].mass_kg_m*model.analysis.gravity_m_s2/1000*sw
        vertical=abs(points[e["j"],0]-points[e["i"],0])<1e-6 and abs(points[e["j"],2]-points[e["i"],2])<1e-6
        horizontal=abs(points[e["j"],1]-points[e["i"],1])<1e-6
        if euler_bernoulli or horizontal or (not m.pinned and not vertical):e["weight"]=w
        elif w:
            f=np.array([0,-w*e["L"]/2,0,0,0,0]);nodal.extend([(e["i"],f),(e["j"],f)])
    return model,ids,points,elems,props,nodal,fixed,spring,supports,factors

def H(e,t):
    if e.get("axial_only"):
        interpolation = np.zeros((6, 12))
        interpolation[:3, :3] = (1 - t) * np.eye(3)
        interpolation[:3, 6:9] = t * np.eye(3)
        return interpolation
    return shape_3d(e["L"],e["E"],e["G"],e["Iy"],e["Iz"],e["Ay"],e["Az"],t)

def balance(points,u,forces,R,deformed):
    origin=points[0];terms=[]
    for p,f,d in forces:
        x=p-origin+(d if deformed else 0)
        terms.append(np.r_[f[:3],f[3:]+np.cross(x,f[:3])])
    for i,p in enumerate(points):
        r=R[6*i:6*i+6];x=p-origin+(u[6*i:6*i+3] if deformed else 0)
        terms.append(np.r_[r[:3],r[3:]+np.cross(x,r[:3])])
    terms=np.array(terms);res=terms.sum(axis=0);tol=np.maximum(1e-7,1e-8*np.abs(terms).sum(axis=0))
    return {"status":"PASS" if np.all(abs(res)<=tol) else "FAIL","residual_fx_fy_fz_mx_my_mz":res.tolist(),"tolerance_fx_fy_fz_mx_my_mz":tol.tolist(),"basis":"small-rotation interpolated deformed load stations; diagnostic" if deformed else "undeformed spatial statics","moment_datum_xyz_m":origin.tolist()}

def solve_prepared(prep,options,*,input_sha256=None,linear_context=None):
    model,ids,points,elems,props,nodal,fixed,spring,supports,factors=prep
    if linear_context is not None and options["method"]!="linear_shear_3d":
        raise ValueError("Reusable spatial stiffness requires linear analysis")
    size=len(ids)*6;Fnode=np.zeros(size)
    for i,f in nodal:Fnode[6*i:6*i+6]+=f
    if linear_context is not None and "partition" in linear_context:
        P,inactive=linear_context["partition"]
    else:
        P,inactive=gauges(len(ids),fixed,spring,elems)
        if linear_context is not None:
            linear_context["partition"]=(P,inactive)
    for e in elems:
        loads=list(e["loads"])
        if e["weight"]:
            loads.extend(((x+1)/2,np.array([0,-e["weight"]*e["L"]*w/2,0,0,0,0])) for x,w in zip(*GAUSS))
        e["all_loads"]=loads
        e["fl"]=e.get("local_equivalent")
        if e["fl"] is None:
            e["fl"]=sum((H(e,t).T@(e["T"][:6,:6]@f) for t,f in loads),np.zeros(12))
        e["eff"]=e["fl"].copy()
    histories=[]
    for iteration in range(3 if options["method"]=="two_step_reference_3d" else 1):
        pieces=[];F=Fnode.copy();tangent=[]
        for e in elems:
            if iteration:
                d=e["d"];N=e["E"]*e["A"]/e["L"]*(d[6]-d[0]);kg=geometric_3d(e["L"],N)
                e["eff"]=e["fl"]-kg@d
                kt,_,*_=condense(e["k"]+kg,np.zeros(12),e["rel"]);tangent.append((e["idx"],e["T"].T@kt@e["T"]))
            k,f,a,r,data=condense(e["k"],e["eff"],e["rel"])
            e["recovery"]=(a,r,data);T=e["T"];idx=e["idx"]
            if linear_context is None or "K" not in linear_context:
                pieces.append((idx,T.T@k@T))
            F[idx]+=T.T@f
        if linear_context is not None and "K" in linear_context:
            K=linear_context["K"]
        else:
            K=assemble(size,pieces,spring)
            if linear_context is not None:
                linear_context["K"]=K
        if iteration:
            kt=assemble(size,tangent,spring)
            require_positive_stiffness((P.T@kt@P).tocsc(),"3D SHEAR REFERENCE TANGENT")
        u=solve_partition(K,F,P,inactive,linear_context)
        for e in elems:e["d"]=recover(e["T"]@u[e["idx"]],*e["recovery"])
        histories.append(float(np.max(np.linalg.norm(u.reshape(-1,6)[:,:3],axis=1))))
    resid=K@u-F;R=-spring*u
    for i in fixed:R[i]+=resid[i]
    proj=np.asarray(P.T@resid).ravel()
    if np.max(abs(proj),initial=0)>max(1e-7,1e-8*np.max(abs(F),initial=0)):raise ValueError("3D SHEAR algebraic residual gate failed")
    forces=[(points[i],f,u[6*i:6*i+3]) for i,f in nodal];actions={}
    for e in elems:
        d=e["d"];end=e["k"]@d-e["eff"]
        r=e["rel"];maxrel=float(np.max(abs(end[r]),initial=0))
        if maxrel>max(1e-7,1e-8*np.max(abs(end),initial=0)):raise ValueError("3D SHEAR release force recovery failed")
        actions[e["id"]]={"local_end_actions":end.tolist(),"local_member_end_displacements":d.tolist(),"released_force_residual_max":maxrel,"basis":"member end forces on element in local axes; finite reference includes prior secondary load" if len(histories)>1 else "elastic member end actions in local axes"}
        for t,f in e["all_loads"]:
            p=(1-t)*points[e["i"]]+t*points[e["j"]]
            disp=e["axes"].T@(H(e,t)@d)[:3] if len(histories)>1 else None
            forces.append((p,f,disp))
    eq=balance(points,u,forces,R,len(histories)>1)
    if len(histories)==1 and eq["status"]!="PASS":raise ValueError("3D SHEAR linear physical balance failed")
    return {"schema":"steel-sections/shear-frame-candidate/v2","status":"REVIEW_ONLY","method":options["method"],"input_sha256":input_sha256 if input_sha256 is not None else compute_model_hashes(model)["canonical_sha256"],"options":options,"combination_factors":factors,
            "scope":"Spatial centroidal shear-flexible elastic frame; finite two-update reference only, no 3D corotational or design qualification",
            "node_displacements_m_rad":{name:u[6*i:6*i+6].tolist() for i,name in enumerate(ids)},
            "support_reactions_kn_knm":{name:R[6*i:6*i+6].tolist() for name,i in supports.items()},
            "section_properties":props,"member_actions":actions,"equilibrium":eq,
            "convergence":{"status":"LINEAR" if len(histories)==1 else "FINITE_REFERENCE_NOT_CONVERGED","updates":len(histories)-1,"max_translation_history_m":histories,"free_algebraic_residual_max":float(np.max(abs(proj),initial=0)),
                           "inactive_unloaded_rotation_gauges":[{"joint":ids[i],"axis_global":v.tolist()} for i,v in inactive]},"legacy_result_unchanged":True}

def solve_spatial_shear(raw,options):
    prep=prepare(raw,options);result=solve_prepared(prep,options)
    from core.workbench_shear_staad import export_shear_staad
    try:result["staad_comparison"]=export_shear_staad(prep,result,options)
    except ValueError as e:result["staad_comparison"]={"status":"UNAVAILABLE","reason":str(e)}
    return result
