"""Opt-in, bounded XY plane-frame comparison. Independent of the legacy solver.

Elastic Timoshenko stiffness (prismatic, centroidal), finite two-update
secondary-load reference, and a discretized, elastic corotational equilibrium
candidate. Never supplies design utilization, overrides Workbench results, or
implies a licensed STAAD run. kN, m, radians internally.
"""
from __future__ import annotations
import math
import numpy as np
from scipy.sparse import coo_matrix, diags
from scipy.sparse.linalg import splu
from core.frame_stability import require_positive_stiffness

DOF=(0,1,5)
METHODS=("linear_shear","two_step_reference","corotational","corotational_eb")
MAX_NODES=800
GAUSS=np.polynomial.legendre.leggauss(4)


def beam_stiffness(L, E, G, A, I, Av):
    phi=12*E*I/(G*Av*L**2) if Av is not None else 0.
    a=E*A/L; b=E*I/(L**3*(1+phi))
    return np.array([[a,0,0,-a,0,0],
                     [0,12*b,6*b*L,0,-12*b,6*b*L],
                     [0,6*b*L,(4+phi)*b*L**2,0,-6*b*L,(2-phi)*b*L**2],
                     [-a,0,0,a,0,0],
                     [0,-12*b,-6*b*L,0,12*b,-6*b*L],
                     [0,6*b*L,(2-phi)*b*L**2,0,-6*b*L,(4+phi)*b*L**2]])


def transform(p,q):
    d=np.asarray(q)-p; L=float(np.linalg.norm(d))
    if L<=1e-8: raise ValueError("Shear frame: zero/near-zero element length")
    c,s=d/L
    v=np.array([[c,s,0],[-s,c,0],[0,0,1]])
    T=np.zeros((6,6));T[:3,:3]=v;T[3:,3:]=v
    return L,T


def shape(L,phi,t):
    """Exact static Timoshenko interpolation for consistent force/couple loads."""
    z=1+phi
    a=np.array([1-t,0,0,t,0,0])
    v=np.array([0,(1+phi*(1-t)-3*t*t+2*t**3)/z,
                L*(t-2*t*t+t**3+phi*(t-t*t)/2)/z,0,
                (phi*t+3*t*t-2*t**3)/z,
                L*(-t*t+t**3-phi*(t-t*t)/2)/z])
    # theta = transverse slope minus constant shear strain.
    dv=np.array([0,(-phi-6*t+6*t*t)/(L*z),
                 (1-4*t+3*t*t+phi*(1-2*t)/2)/z,0,
                 (phi+6*t-6*t*t)/(L*z),
                 (-2*t+3*t*t-phi*(1-2*t)/2)/z])
    gamma=phi/z*np.array([0,-1/L,-.5,0,1/L,-.5])
    return np.vstack([a,v,dv-gamma])


def geometric(L,N):
    """Tension positive, mean axial force, standard Hermite transverse Kg."""
    return N/(30*L)*np.array([[0,0,0,0,0,0],
                     [0,36,3*L,0,-36,3*L],
                     [0,3*L,4*L**2,0,-3*L,-L**2],
                     [0,0,0,0,0,0],
                     [0,-36,-3*L,0,36,-3*L],
                     [0,3*L,-L**2,0,-3*L,4*L**2]])


def element_indices(i,j):
    return np.r_[3*i+np.arange(3),3*j+np.arange(3)]


def assemble(size, pieces, springs):
    rows=[];cols=[];vals=[]
    for idx,k in pieces:
        rows.extend(np.repeat(idx,len(idx)));cols.extend(np.tile(idx,len(idx)));vals.extend(k.ravel())
    return coo_matrix((vals,(rows,cols)),shape=(size,size)).tocsr()+diags(springs)


def check_matrix(K,free):
    k=K[free,:][:,free].tocsc()
    if free.size:
        require_positive_stiffness(k,"SHEAR_FRAME_STIFFNESS")
    return k


def solve_linear(K,F,free):
    u=np.zeros(len(F))
    k=check_matrix(K,free)
    if len(free): u[free]=splu(k).solve(F[free])
    if not np.isfinite(u).all():raise ValueError("Shear frame: nonfinite displacement")
    return u


def corot_element(pi,pj,u,E,G,A,I,Av):
    """Energy-consistent 2D co-rotational element with analytic tangent."""
    L,T=transform(pi,pj)
    d=np.asarray(pj)+u[3:5]-np.asarray(pi)-u[:2]
    l=float(np.linalg.norm(d))
    if l<L*.5 or l>1.5*L:raise ValueError("Shear frame: excessive member stretch")
    c,s=d/l;t=np.array([c,s]);n=np.array([-s,c])
    alpha=math.atan2(T[0,0]*s-T[0,1]*c,T[0,0]*c+T[0,1]*s)
    if abs(alpha)>0.5 or max(abs(u[2]-alpha),abs(u[5]-alpha))>.5:
        raise ValueError("Shear frame: rotation outside candidate scope")
    D0=np.array([[-1.,0,0,1,0,0],[0,-1.,0,0,1,0]])
    ba=n@D0/l
    B=np.vstack([t@D0,-ba,-ba]); B[1,2]+=1;B[2,5]+=1
    phi=12*E*I/(G*Av*L**2) if Av is not None else 0.
    D=np.zeros((3,3));D[0,0]=E*A/L
    D[1:,1:]=E*I/(L*(1+phi))*np.array([[4+phi,2-phi],[2-phi,4+phi]])
    q=D@np.array([l-L,u[2]-alpha,u[5]-alpha])
    hL=D0.T@np.outer(n,n)@D0/l
    ha=-D0.T@(np.outer(n,t)+np.outer(t,n))@D0/l**2
    return B.T@q,B.T@D@B+q[0]*hL-(q[1]+q[2])*ha


def equilibrium(points,u,forces,reactions,*,deformed):
    # forces is list of (original position, applied vector, target displacement).
    terms=[];origin=np.asarray(points[0])
    for p,f,disp in forces:
        x=np.asarray(p)-origin+(disp if deformed else 0)
        terms.append((f[0],f[1],f[2]+x[0]*f[1]-x[1]*f[0]))
    for i,p in enumerate(points):
        f=reactions[3*i:3*i+3]; x=np.asarray(p)-origin+(u[3*i:3*i+2] if deformed else 0)
        terms.append((f[0],f[1],f[2]+x[0]*f[1]-x[1]*f[0]))
    v=np.asarray(terms);res=v.sum(axis=0)
    # Separate force and moment tolerances, fixed relative threshold not fitted.
    tol=np.maximum(1e-7,1e-8*np.abs(v).sum(axis=0))
    return {"status":"PASS" if np.all(np.abs(res)<=tol) else "FAIL",
            "residual_fx_fy_mz":res.tolist(),"tolerance_fx_fy_mz":tol.tolist(),
            "basis":"deformed spatial statics" if deformed else "undeformed spatial statics",
            "moment_datum_xy_m":origin.tolist()}


def prepare(model,options):
    from core.workbench_schema import validate_solve_ready,compute_model_hashes
    from core.workbench_actions import actions_at_target
    from core.aisc_benchmark_sections import is_aisc_reference
    if not isinstance(options,dict) or set(options)-{"method","combination","shear_areas","use_aisc_gross_web","subdivisions"}:
        raise ValueError("Invalid shear-frame options")
    method=options.get("method")
    if method not in METHODS:raise ValueError("Select explicit optional shear-frame method")
    if model.foundations or model.sleepers or model.array_instances or any(model.metadata.get(k) for k in (
            "environmental_wind_receipts","environmental_seismic_receipts","environmental_external_receipts","pipe_reaction_imports")):
        raise ValueError("Shear-frame candidate only accepts explicit standalone plane frames; coupled domains/import receipts are not supported")
    ready=validate_solve_ready(model);sections=ready["sections"]
    combinations={name:factors for group in model.load_combinations.values() for name,factors in group.items()}
    combination=options.get("combination")
    if combination not in combinations:raise ValueError("Choose a named explicit Workbench combination (ULS/SLS)")
    factors=combinations[combination]
    referenced={p for m in model.members for p in (m.ni_port,m.nj_port)}
    if referenced!={p.id for p in model.joint_ports}:raise ValueError("Shear frame: all joints must be part of explicit member graph")
    ids=[p.id for p in model.joint_ports]; points=[np.array(p.xyz_m[:2],float) for p in model.joint_ports]
    if max(p.xyz_m[2] for p in model.joint_ports)-min(p.xyz_m[2] for p in model.joint_ports)>1e-9:
        raise ValueError("Shear frame requires a single global XY plane")
    if len(points)>MAX_NODES:raise ValueError("Shear frame node limit exceeded")
    index={p:i for i,p in enumerate(ids)};fixed=set();spring=np.zeros(len(points)*3)
    # Scope is projected XY mechanics only. All original out-of-plane loads
    # must be absent; no inference of 3D stability or reaction in omitted DOFs.
    support_map={}
    for s in model.supports:
        i=index[s.port_id];support_map[s.id]=i
        if any(v is not None for v in s.spring_directions.values()):raise ValueError("Directional springs unsupported in shear candidate")
        if s.foundation_id or s.sleeper_id:raise ValueError("Coupled foundation/sleeper unsupported")
        for k,dof in enumerate(DOF):
            if s.restraint_6dof[dof]:fixed.add(3*i+k)
        for key,val in (s.spring_stiffness_6dof or {}).items():
            if key not in ("DX","DY","RZ"):raise ValueError("Out-of-plane springs unsupported")
            spring[3*i+("DX","DY","RZ").index(key)]=val
    rows=options.get("shear_areas",{})
    if not isinstance(rows,dict) or set(rows)-{m.section for m in model.members}:raise ValueError("Invalid section effective area map")
    use_w=options.get("use_aisc_gross_web",False)
    if type(use_w) is not bool:raise ValueError("AISC shear-area source selection must be Boolean")
    if method=="corotational_eb" and (rows or use_w):
        raise ValueError("Euler–Bernoulli comparison omits shear deformation; remove shear area inputs")
    E=model.analysis.elastic_modulus_mpa*1000;G=E/(2*(1+model.analysis.poisson_ratio))
    elems={};properties={}
    for m in model.members:
        if m.pinned or any(m.releases_i) or any(m.releases_j):raise ValueError("Member-end releases/pinned member idealizations not yet supported; use explicit supported joint restraints")
        if not math.isclose(m.rotation_deg%180,0,abs_tol=1e-9) and not math.isclose(m.rotation_deg%180,90,abs_tol=1e-9):
            raise ValueError("Shear frame supports only 0/90-degree principal axes")
        minor=bool(m.rotated_90)^math.isclose(m.rotation_deg%180,90,abs_tol=1e-9)
        sec=sections[m.section];I=sec.Iyy if minor else sec.Ixx;A=sec.A
        row=rows.get(m.section);axis="minor" if minor else "major"
        if method=="corotational_eb":
            Av=None;source="Explicit Euler–Bernoulli hypothesis: shear deformation omitted, no equivalent area inferred"
        elif row is not None:
            if not isinstance(row,dict) or set(row)!={"major_mm2","minor_mm2","source"} or not isinstance(row["source"],str) or not row["source"].strip():
                raise ValueError(f"{m.section}: provide effective areas and source")
            for area in (row["major_mm2"],row["minor_mm2"]):
                if area is not None and (type(area) not in (int,float) or not math.isfinite(area) or not 0<area<=A*1e6):
                    raise ValueError(f"{m.section}: supplied effective areas must be positive and ≤ gross area")
            value=row[axis+"_mm2"]
            if value is None:
                raise ValueError(f"{m.section}: positive effective {axis} area ≤ gross area required")
            Av=value*1e-6;source=row["source"]
        elif use_w and is_aisc_reference(m.section) and not minor:
            Av=sec.D*sec.t;source="Bentley KB0028354: gross d × tw; source-bound AISC W geometry; major plane only"
        else:raise ValueError(f"{m.section}: explicit {axis} effective shear area required")
        i,j=index[m.ni_port],index[m.nj_port];L,T=transform(points[i],points[j])
        elems[m.id]={"i":i,"j":j,"L":L,"T":T,"A":A,"I":I,"Av":Av,"E":E,"G":G,"loads":[]}
        properties[m.id]={"section":m.section,"bending_axis":axis,"I_m4":I,"Av_m2":Av,"source":source}
        if is_aisc_reference(m.section):
            record=next(c for c in model.custom_sections if c["name"]==m.section)
            properties[m.id]["source_row_sha256"]=record["source_row_sha256"]
    nodal=[]
    for load in model.interface_loads:
        # Reject all concurrent out-of-plane source actions; do not drop them
        # even if a particular combination happens to cancel them.
        for case in load.actions_by_case:
            a=actions_at_target(load,case)
            if any(abs(a[k])>1e-10 for k in ("FZ","MX","MY")):raise ValueError(f"Out-of-plane action: {load.id}")
        a={k:sum(factors.get(c,0)*actions_at_target(load,c)[k] for c in load.actions_by_case) for k in ("FX","FY","MZ")}
        f=np.array(list(a.values()))
        if load.target_type=="port":nodal.append((index[load.target_id],f))
        elif load.target_type=="member":elems[load.target_id]["loads"].append((float(load.station_ratio),f))
        else:raise ValueError("Unsupported target")
    active={c for load in model.interface_loads for c in load.actions_by_case}
    sw=(factors.get("D",0)+ (factors.get("H",0) if "H" in active else 0)) if model.metadata.get("include_self_weight",True) else 0
    for mid,e in elems.items():
        m=next(m for m in model.members if m.id==mid)
        w=sections[m.section].mass_kg_m*model.analysis.gravity_m_s2/1000*sw
        e["weight"]=w
    return ids,points,elems,properties,nodal,fixed,spring,support_map,compute_model_hashes(model)["canonical_sha256"],factors


def reference(points,elems,nodal,fixed,spring,method):
    size=3*len(points);F=np.zeros(size)
    for i,f in nodal:F[3*i:3*i+3]+=f
    prepared=[]
    for name,e in elems.items():
        i,j,L,T,A,I,Av,E,G=(e[k] for k in ("i","j","L","T","A","I","Av","E","G"))
        idx=element_indices(i,j);phi=12*E*I/(G*Av*L**2)
        k=beam_stiffness(L,E,G,A,I,Av);fl=np.zeros(6)
        loads=list(e["loads"])
        for x,w in zip(*GAUSS):
            loads.append(((1+x)/2,np.array([0,-e["weight"]*L*w/2,0])))
        for s,f in loads:fl+=shape(L,phi,s).T@(T[:3,:3]@f)
        F[idx]+=T.T@fl;prepared.append((name,idx,L,T,k,fl,phi,loads))
    K=assemble(size,[(idx,T.T@k@T) for _,idx,L,T,k,fl,phi,loads in prepared],spring)
    free=np.array(sorted(set(range(size))-fixed),dtype=int)
    u=solve_linear(K,F,free);history=[];eff=F.copy();Hg=K*0
    if method=="two_step_reference":
        for count in range(2):
            gp=[]
            for name,idx,L,T,k,fl,phi,loads in prepared:
                e=elems[name];v=T@u[idx];N=e["E"]*e["A"]/L*(v[3]-v[0])
                gp.append((idx,T.T@geometric(L,N)@T))
            Hg=assemble(size,gp,np.zeros(size));check_matrix(K+Hg,free)
            eff=F-Hg@u;u=solve_linear(K,eff,free)
            history.append(float(max(np.linalg.norm(u.reshape(-1,3)[:,:2],axis=1),default=0)))
    residual=K@u-eff
    R=-spring*u
    for i in fixed:R[i]+=residual[i]
    # The finite-step case retains previous-iterate secondary load for recovery.
    actual=[(points[i],f,u[3*i:3*i+2]) for i,f in nodal]
    actions={}
    for name,idx,L,T,k,fl,phi,loads in prepared:
        e=elems[name];v=T@u[idx]
        actions[name]={"elastic_end_actions_local":(k@v-fl).tolist(),"basis":"local elastic actions before finite-step geometric correction"}
        for s,f in loads:
            p=(1-s)*points[e["i"]]+s*points[e["j"]]
            disp=(T[:3,:3].T@(shape(L,phi,s)@v))[:2]
            actual.append((p,f,disp))
    eq=equilibrium(points,u,actual,R,deformed=method=="two_step_reference")
    if method=="two_step_reference":eq["basis"]="small-rotation interpolated deformed load stations; diagnostic (no particular solution)"
    elif eq["status"]!="PASS":raise ValueError("Linear equilibrium failed; no qualified result")
    return u,R,actions,eq,{"updates":len(history),"max_translation_history_m":history,
                          "free_algebraic_residual_max":float(np.max(np.abs(residual[free]),initial=0.)),
                          "status":"FINITE_REFERENCE_NOT_CONVERGED" if history else "LINEAR"}


def nonlinear(points,elems,nodal,fixed,spring,subdivisions):
    # Preserve physical point/station loads as actual nodes; mesh only
    # subdivides original members. Dead self-weight becomes tributary
    # vertical point forces on mesh nodes. Resultants verified in current geometry.
    n_original=len(points);points=list(points);loads=list(nodal);segments=[]
    for name,e in elems.items():
        i,j=e["i"],e["j"]
        stations=sorted(set([k/subdivisions for k in range(subdivisions+1)]+[s for s,f in e["loads"]]))
        nodes={0.:i,1.:j}
        for s in stations[1:-1]:
            nodes[s]=len(points);points.append((1-s)*points[i]+s*points[j])
        if len(points)>MAX_NODES:raise ValueError("Shear-frame mesh exceeds 800 nodes; reduce subdivisions")
        for s,f in e["loads"]:loads.append((nodes[s],f))
        for a,b in zip(stations,stations[1:]):
            p,q=nodes[a],nodes[b]
            params=tuple(e[k] for k in ("E","G","A","I","Av"))
            segments.append((name,p,q,element_indices(p,q),params))
            w=e["weight"]*e["L"]*(b-a)/2
            loads.extend([(p,np.array([0,-w,0])),(q,np.array([0,-w,0]))])
    size=3*len(points);spring=np.pad(spring,(0,size-len(spring)));F=np.zeros(size)
    for i,f in loads:F[3*i:3*i+3]+=f
    free=np.array(sorted(set(range(size))-fixed),dtype=int)
    def response(u,tangent=True):
        internal=spring*u;pieces=[];action={}
        for name,i,j,idx,p in segments:
            f,k=corot_element(points[i],points[j],u[idx],*p)
            internal[idx]+=f
            L,T=transform(points[i]+u[3*i:3*i+2],points[j]+u[3*j:3*j+2])
            fl=T@f
            if name not in action:action[name]=[fl[:3].tolist(),fl[3:].tolist()]
            else:action[name][1]=fl[3:].tolist()
            if tangent:pieces.append((idx,k))
        return internal,assemble(size,pieces,spring) if tangent else None,action
    u=np.zeros(size);hist=[];total=0
    # Force and moment residual certification use separate global component scales.
    ft=max(1e-7,1e-9*np.max(np.abs(F.reshape(-1,3)[:,:2]),initial=0))
    mt=max(1e-7,1e-9*np.max(np.abs(F[2::3]),initial=0))
    scale=np.tile([ft,ft,mt],len(points))
    def norm(res):return float(np.max(np.abs(res[free])/scale[free],initial=0.))
    for step in range(1,11):
        target=F*(step/10)
        for it in range(30):
            f,K,_=response(u);r=f-target;k=check_matrix(K,free)
            if norm(r)<=1:break
            du=np.zeros(size);du[free]=splu(k).solve(-r[free])
            old=norm(r);accepted=False
            for j in range(12):
                v=u+du/(2**j)
                try:rv=response(v,False)[0]-target
                except ValueError:continue
                if norm(rv)<old:
                    u=v;accepted=True;break
            if not accepted:raise ValueError("Corotational equilibrium line search failed; no qualified result")
            total+=1
        else:raise ValueError("Corotational equilibrium did not converge")
        hist.append({"load_fraction":step/10,"iterations":it,"normalized_residual":norm(r)})
    f,K,action=response(u);r=f-F;check_matrix(K,free)
    R=-spring*u
    for i in fixed:R[i]+=r[i]
    actual=[(p,F[3*i:3*i+3],u[3*i:3*i+2]) for i,p in enumerate(points)]
    eq=equilibrium(points,u,actual,R,deformed=True)
    if eq["status"]!="PASS":raise ValueError("Corotational physical equilibrium failed; no qualified result")
    actions={name:{"end_actions_current_local":[*v[0],*v[1]],"basis":"first/last mesh segment; current chord axes"} for name,v in action.items()}
    witness=[{"node_index":i,"original_xy_m":np.asarray(p).tolist(),
              "current_xy_m":(p+u[3*i:3*i+2]).tolist(),
              "applied_fx_fy_mz":F[3*i:3*i+3].tolist(),
              "reaction_fx_fy_mz":R[3*i:3*i+3].tolist()} for i,p in enumerate(points)]
    return u[:3*n_original],R[:3*n_original],actions,eq,{"status":"CONVERGED_MESH_MODEL","mesh_nodes":len(points),
                                                          "mesh_elements":len(segments),"iterations":total,"load_steps":hist,
                                                          "mesh_equilibrium_witness":witness}


def solve_shear_frame(raw,options):
    from core.workbench_schema import ProjectModel
    model=ProjectModel.from_dict(raw)
    if model.metadata.get("uniform_member_loads"):
        raise ValueError("Explicit uniform loads not qualified in planar comparison solver; select native linear")
    ids,points,elems,props,nodal,fixed,spring,support_map,sha,factors=prepare(model,options)
    method=options["method"]
    if method in ("corotational","corotational_eb"):
        subdivisions=options.get("subdivisions",2)
        if type(subdivisions) is not int or subdivisions not in (1,2,4,8,16):raise ValueError("Choose 1, 2, 4, 8 or 16 subdivisions per member")
        result=nonlinear(points,elems,nodal,fixed,spring,subdivisions)
    else:result=reference(points,elems,nodal,fixed,spring,method)
    u,R,actions,eq,conv=result
    return {"schema":"steel-sections/shear-frame-candidate/v1","status":"REVIEW_ONLY","method":method,
            "input_sha256":sha,"options":options,"combination_factors":factors,
            "scope":("Explicit Euler–Bernoulli corotational XY elastic comparison; shear deformation omitted; no AISC DAM, 3D stability, code, or STAAD qualification"
                     if method=="corotational_eb" else "XY plane frame only; no 3D stability, design, resistance, foundation, connection or STAAD qualification"),
            "node_displacements_m_rad":{i:u[3*n:3*n+3].tolist() for n,i in enumerate(ids)},
            "support_reactions_kn_knm":{s:R[3*i:3*i+3].tolist() for s,i in support_map.items()},
            "section_properties":props,"member_actions":actions,"equilibrium":eq,"convergence":conv,
            "legacy_result_unchanged":True}
