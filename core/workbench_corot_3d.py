"""Bounded objective spatial co-rotational elastic reference candidate.

The chord/mean-director frame removes finite rigid rotation. Axial stretch,
St Venant relative twist and principal Timoshenko bending are elastic basic
deformations. Rotational DOFs are exponential coordinates; the left Jacobian
maps virtual rotations and spatial moments. Exact first derivative, numerical
consistent tangent, independent current-position statics. Review only.
"""
from __future__ import annotations
import math,json,hashlib
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu,eigsh
from scipy.linalg import eigh
from core.frame_stability import require_positive_stiffness
from core.workbench_shear_3d import prepare,compute_model_hashes,matrices,geometric_3d

METHOD="corotational_3d"
EB_METHOD="corotational_eb_3d"
METHODS=(METHOD,EB_METHOD)
MAX_MESH=220

def skew(x):
    a,b,c=x
    return np.array([[0.,-c,b],[c,0.,-a],[-b,a,0.]])

def left_jacobian(x):
    t=float(np.linalg.norm(x));S=skew(x)
    if t<1e-5:a=.5-t*t/24;b=1/6-t*t/120
    else:a=(1-math.cos(t))/t**2;b=(t-math.sin(t))/t**3
    return np.eye(3)+a*S+b*S@S

def basic(e,u):
    L=e["L"];R0=e["axes"].T
    ri=u[3:6];rj=u[9:12]
    if max(np.linalg.norm(ri),np.linalg.norm(rj))>.5:raise ValueError("3D corotational rotation outside bounded scope")
    Qi,Qj=Rotation.from_rotvec(np.array([ri,rj])).as_matrix()
    Ji,Jj=left_jacobian(ri),left_jacobian(rj)
    d=L*R0[:,0]+u[6:9]-u[:3];l=float(np.linalg.norm(d))
    if not .5*L<l<1.5*L:raise ValueError("3D corotational stretch outside bounded scope")
    x=d/l;P=np.eye(3)-np.outer(x,x);Dd=np.zeros((3,12));Dd[:,:3]=-np.eye(3);Dd[:,6:9]=np.eye(3)
    Dx=P@Dd/l
    yi=Qi@R0[:,1];yj=Qj@R0[:,1];v=yi+yj
    Dv=np.zeros((3,12));Dv[:,3:6]=-skew(yi)@Ji;Dv[:,9:12]=-skew(yj)@Jj
    w=P@v;n=float(np.linalg.norm(w))
    if n<.5:raise ValueError("3D corotational director frame singular")
    y=w/n;Dy=(np.eye(3)-np.outer(y,y))@(P@Dv-(x@v)*Dx-np.outer(x,v@Dx))/n
    z=np.cross(x,y);Dz=-skew(y)@Dx+skew(x)@Dy
    R=np.column_stack((x,y,z));DR=.5*(skew(x)@Dx+skew(y)@Dy+skew(z)@Dz)
    psi=[];Dpsi=[]
    for Q,J,sl in ((Qi,Ji,slice(3,6)),(Qj,Jj,slice(9,12))):
        p=Rotation.from_matrix(R.T@Q@R0).as_rotvec()
        if np.linalg.norm(p)>.3:raise ValueError("3D corotational relative rotation outside elastic scope")
        dtheta=np.zeros((3,12));dtheta[:,sl]=J
        dp=np.linalg.solve(left_jacobian(p),R.T@(dtheta-DR))
        psi.append(p);Dpsi.append(dp)
    a,b=psi;Da,Db=Dpsi
    q=np.array([l-L,b[0]-a[0],a[1],b[1],a[2],b[2]])
    B=np.vstack([x@Dd,Db[0]-Da[0],Da[1],Db[1],Da[2],Db[2]])
    D=np.zeros((6,6));D[0,0]=e["E"]*e["A"]/L;D[1,1]=e["G"]*e["J"]/L
    for j,I,Av in [(2,e["Iy"],e["Az"]),(4,e["Iz"],e["Ay"])]:
        phi=12*e["E"]*I/(e["G"]*Av*L**2) if Av is not None else 0.
        D[j:j+2,j:j+2]=e["E"]*I/(L*(1+phi))*np.array([[4+phi,2-phi],[2-phi,4+phi]])
    return q,B,D,R

def internal(e,u):
    q,B,D,R=basic(e,u)
    return B.T@(D@q),float(.5*q@D@q),R

def tangent(e,u):
    out=np.empty((12,12))
    for j in range(12):
        h=2e-6*(max(e["L"],.05) if j%6<3 else 1.)
        d=np.zeros(12);d[j]=h
        out[:,j]=(internal(e,u+d)[0]-internal(e,u-d)[0])/(2*h)
    asym=np.max(abs(out-out.T))/max(1.,np.max(abs(out)))
    if asym>2e-5:raise ValueError("3D corotational tangent symmetry not verified")
    return (out+out.T)/2

def external(F,u,tangent_needed,offsets=()):
    """Generalized dead spatial wrenches, optional material offsets.

    Rotating eccentric arms carry a fixed global dead force at Q(theta)r.
    Its generalized moment is J_l(theta)^T ((Q r) × F); applied free
    couples remain fixed global spatial couples. The translational force
    is already included in F exactly once.
    """
    by={}
    for i,arm,force in offsets:by.setdefault(i,[]).append((arm,force))
    out=F.copy();pieces=[]
    for i in range(0,len(F),6):
        m=F[i+3:i+6]
        extras=by.get(i//6,())
        if not np.any(m) and not extras:continue
        th=u[i+3:i+6]
        def gv(theta):
            Q=Rotation.from_rotvec(theta).as_matrix()
            spatial=m+sum((np.cross(Q@arm,force) for arm,force in extras),np.zeros(3))
            return left_jacobian(theta).T@spatial
        out[i+3:i+6]=gv(th)
        if tangent_needed:
            k=np.zeros((3,3))
            for j in range(3):
                d=np.eye(3)[j]*2e-6
                k[:,j]=(gv(th+d)-gv(th-d))/(4e-6)
            pieces.append((np.arange(i+3,i+6),k))
    return out,pieces


def assembly(n,parts):
    rr=[];cc=[];vv=[]
    for idx,k in parts:
        rr.extend(np.repeat(idx,len(idx)));cc.extend(np.tile(idx,len(idx)));vv.extend(k.ravel())
    return coo_matrix((vv,(rr,cc)),shape=(n,n)).tocsr()

def buckling_screen(segments,F,free,nd,spring=None,offset_tangent=None):
    """Linearized axial-geometric bifurcation diagnostic, not design resistance."""
    if not len(free):return {"status":"NO_FREE_DOF"}
    pieces=[]
    for e in segments:
        k=matrices(e["L"],e["E"],e["G"],e["A"],e["J"],e["Iy"],e["Iz"],e["Ay"],e["Az"])
        pieces.append((e["idx"],e["T"].T@k@e["T"]))
    K=assembly(nd,pieces)
    if spring is not None:
        from scipy.sparse import diags
        K=K+diags(spring)
    kf=K[free,:][:,free].tocsc();require_positive_stiffness(kf,"3D BUCKLING ELASTIC")
    u=np.zeros(nd);u[free]=splu(kf).solve(F[free]);pieces=[];axial=[]
    for e in segments:
        v=e["T"]@u[e["idx"]];N=e["E"]*e["A"]/e["L"]*(v[6]-v[0]);axial.append(float(N))
        pieces.append((e["idx"],-e["T"].T@geometric_3d(e["L"],N)@e["T"]))
    Q=assembly(nd,pieces)
    # The legacy screen remains an axial-only estimate. The optional EB
    # screen also includes the symmetric initial offset-load tangent.
    if offset_tangent:
        qoff=assembly(nd,offset_tangent)
        Q=Q+(qoff+qoff.T)*.5
    q=Q[free,:][:,free].tocsc()
    if not q.nnz:return {"status":"NO_AXIAL_GEOMETRIC_TERMS"}
    if segments[0]["Ay"] is None and not offset_tangent and all(v>=0 for v in axial):
        # Tension makes every Hermite geometric block positive semidefinite;
        # Q = -Kg cannot have a positive axial bifurcation eigenvalue. Avoid
        # treating a null-space eigenvector's near-zero relative denominator
        # as an unverified compressive stability witness.
        return {"status":"NO_POSITIVE_AXIAL_BUCKLING_WITNESS","basis":"all initial segment axial forces nonnegative; no eccentric-load tangent"}
    try:
        if len(free)<=300:
            vals,vecs=eigh(q.toarray(),kf.toarray(),subset_by_index=[len(free)-1,len(free)-1]);val=float(vals[0]);v=vecs[:,0]
        else:
            vals,vecs=eigsh(q,k=1,M=kf,which="LA",tol=1e-8);val=float(vals[0]);v=vecs[:,0]
        err=np.linalg.norm(q@v-val*(kf@v))/max(1e-14,np.linalg.norm(q@v),abs(val)*np.linalg.norm(kf@v))
        if err>1e-6:return {"status":"UNVERIFIED_EIGEN_RESIDUAL","relative_eigen_residual":float(err)}
        if val<=1e-12:return {"status":"NO_POSITIVE_AXIAL_BUCKLING_WITNESS"}
        return {"status":"ESTIMATE_ONLY","elastic_load_factor":1/val,"relative_eigen_residual":float(err),"basis":("initial elastic Euler–Bernoulli plus mean-axial Hermite geometric stiffness and symmetric initial eccentric-load tangent; no design resistance" if segments[0]["Ay"] is None else "initial elastic Timoshenko plus mean-axial Hermite geometric stiffness; no design resistance")}
    except Exception as ex:return {"status":"UNVERIFIED_EIGENSOLVE","reason":str(ex)}

def solve_corotational_3d(raw,options):
    method=options.get("method");eb=method==EB_METHOD
    if method not in METHODS:raise ValueError("Select spatial corotational reference")
    # Same source/area/explicit-combination checks as independently verified
    # spatial linear solver; no new inference or imported code qualification.
    opts={**options,"method":"linear_shear_3d"}
    model,ids,pointarray,elems,props,nodal,fixed,spring,supports,factors=prepare(raw,opts,euler_bernoulli=eb)
    if any(np.any(e["rel"]) for e in elems):raise ValueError("3D corotational member releases not qualified; choose spatial linear/reference or explicit rigid model")
    if np.any(spring):
        if not eb:raise ValueError("3D corotational support springs not qualified")
        if np.any(spring.reshape(-1,6)[:,3:]):raise ValueError("3D Euler–Bernoulli rotational support springs not qualified")
    # An interface offset is an actual rigid arm only in the explicit EB
    # route. Timoshenko retains its existing fixed target-wrench behavior.
    subdivisions=options.get("subdivisions",2)
    allowed=(1,2,4,8,16) if eb else (1,2,4,8)
    if type(subdivisions) is not int or subdivisions not in allowed:raise ValueError(f"3D corotational mesh: choose {', '.join(map(str,allowed))}")
    points=list(pointarray);original_n=len(points);loads=list(nodal);segments=[];stations_by_member={}
    for e in elems:
        a,b=e["i"],e["j"];stations=sorted(set([i/subdivisions for i in range(subdivisions+1)]+[t for t,f in e["loads"]]))
        by={0.:a,1.:b}
        for t in stations[1:-1]:by[t]=len(points);points.append((1-t)*points[a]+t*points[b])
        stations_by_member[e["id"]]=by
        for t,f in e["loads"]:loads.append((by[t],f))
        for t,v in zip(stations,stations[1:]):
            i,j=by[t],by[v];L=e["L"]*(v-t)
            segments.append({**e,"i":i,"j":j,"idx":np.r_[6*i+np.arange(6),6*j+np.arange(6)],"L":L,"J":props[e["id"]]["J_m4"]})
            f=np.array([0,-e["weight"]*L/2,0,0,0,0]);loads.extend([(i,f),(j,f)])
        if len(points)>MAX_MESH or len(segments)>MAX_MESH:raise ValueError("3D corotational 220 mesh-node/element review limit; reduce subdivision")
    points=np.asarray(points);nd=6*len(points);F=np.zeros(nd)
    for i,f in loads:F[6*i:6*i+6]+=f
    spring=np.pad(spring,(0,nd-len(spring)))
    offsets=[];offset_sources=[]
    if eb:
        index={name:i for i,name in enumerate(ids)}
        for load in model.interface_loads:
            if load.action_reference!="interface" or not any(load.eccentricity_xyz_m):continue
            i=index[load.target_id] if load.target_type=="port" else stations_by_member[load.target_id][float(load.station_ratio)]
            arm=np.asarray(load.eccentricity_xyz_m,float)
            force=np.array([sum(factors.get(c,0.)*v.get(k,0.) for c,v in load.actions_by_case.items()) for k in ("FX","FY","FZ")])
            offsets.append((i,arm,force));offset_sources.append((load.id,i,arm,force))
    free=np.array(sorted(set(range(nd))-fixed),dtype=int)
    sf=max(1e-7,1e-9*np.max(abs(F.reshape(-1,6)[:,:3]),initial=0.))
    sm=max(1e-7,1e-9*np.max(abs(F.reshape(-1,6)[:,3:]),initial=0.),1e-9*sum(np.linalg.norm(arm)*np.linalg.norm(force) for _,arm,force in offsets))
    scale=np.tile([sf,sf,sf,sm,sm,sm],len(points))
    def response(u,frac,with_k):
        f=np.zeros(nd);terms=[];actions={};energy=0.
        for e in segments:
            idx=e["idx"];force,Ue,R=internal(e,u[idx]);f[idx]+=force;energy+=Ue
            # Convert generalized nodal rotational force to spatial couples.
            spatial=force.copy()
            for i in (3,9):spatial[i:i+3]=np.linalg.solve(left_jacobian(u[idx][i:i+3]).T,force[i:i+3])
            local=np.r_[R.T@spatial[:3],R.T@spatial[3:6],R.T@spatial[6:9],R.T@spatial[9:12]]
            if e["id"] not in actions:
                actions[e["id"]]=[local[:6].tolist(),local[6:].tolist(),spatial[:6].tolist(),spatial[6:].tolist(),R.T.tolist(),R.T.tolist()]
            else:
                actions[e["id"]][1]=local[6:].tolist()
                actions[e["id"]][3]=spatial[6:].tolist()
                actions[e["id"]][5]=R.T.tolist()
            if with_k:terms.append((idx,tangent(e,u[idx])))
        f+=spring*u;energy+=.5*float(u@(spring*u))
        applied,kt=external(F*frac,u,with_k,[(i,arm,force*frac) for i,arm,force in offsets]);r=f-applied
        potential=energy-frac*float(F@u)
        # Work of a dead force at the actually rotated interface arm.
        potential-=frac*sum(float(force@(Rotation.from_rotvec(u[6*i+3:6*i+6]).apply(arm)-arm)) for i,arm,force in offsets)
        if not with_k:return r,None,actions,potential
        from scipy.sparse import diags
        K=assembly(nd,terms)-assembly(nd,kt)+diags(spring)
        return r,K,actions,potential
    def norm(r):return float(np.max(abs(r[free])/scale[free],initial=0.))
    initial,initial_kt=external(F,np.zeros(nd),True,offsets) if eb else (F,[])
    screen=buckling_screen(segments,initial,free,nd,spring if eb else None,initial_kt if eb and offsets else None)
    if screen.get("elastic_load_factor",math.inf)<=1:raise ValueError("3D corotational requested load at/above linearized buckling estimate; no post-buckling credit")
    if eb and screen["status"].startswith("UNVERIFIED"):raise ValueError("3D Euler–Bernoulli initial stability diagnostic unverified; no nonlinear result accepted")
    u=np.zeros(nd);history=[];retries=[];frac=0.;step=.125
    conservative=not np.any(F.reshape(-1,6)[:,3:])
    # Roll back failed increments and halve; do not loosen force/moment residual
    # or ignore indefinite tangent. For conservative forces use energy descent
    # as an additional globalization merit (slender members can temporarily
    # increase the max residual during a Newton correction).
    while frac<1-1e-12:
        target=min(1.,frac+step);saved=u.copy();converged=False;failure_reason="Newton iteration/line search did not reach unchanged residual gate"
        for it in range(25):
            try:
                r,K,_,potential=response(u,target,True);kf=K[free,:][:,free].tocsc()
                require_positive_stiffness((kf+kf.T)*.5,"3D COROTATIONAL TANGENT")
            except ValueError as ex:
                # Optional EB can roll back an unsuccessful trial to the
                # last *accepted stable* state, never accept an indefinite
                # tangent or loosen equilibrium to cross a critical point.
                if not eb:raise
                failure_reason=str(ex);break
            old=norm(r)
            if old<=1:converged=True;break
            du=np.zeros(nd);du[free]=splu(kf).solve(-r[free])
            slope=float(r@du)
            accepted=False
            for j in range(12):
                alpha=1/2**j;candidate=u+alpha*du
                try:rr,_,_,trial=response(candidate,target,False)
                except ValueError:continue
                if norm(rr)<old or (conservative and slope<0 and trial<=potential+1e-4*alpha*slope):
                    u=candidate;accepted=True;break
            if not accepted:break
        if not converged:
            u=saved;retries.append({"from":frac,"attempted":target,"step":step,**({"reason":failure_reason} if eb else {})})
            step/=2
            if step<1/128:raise ValueError("3D corotational equilibrium failed after bounded adaptive step reduction"+(": "+failure_reason if eb else ""))
            continue
        frac=target;history.append({"fraction":frac,"iterations":it,"normalized_residual":norm(r)})
        if it<6:step=min(.125,step*2)
    resid,_,actions,_=response(u,1.,False);R=-spring*u
    for i in fixed:R[i]=resid[i]
    # Node generalized rotational reactions are converted to actual spatial
    # moments; independent deformed statics evaluated on original load vectors.
    for i in range(0,nd,6):R[i+3:i+6]=np.linalg.solve(left_jacobian(u[i+3:i+6]).T,R[i+3:i+6])
    terms=[];witness=[];origin=points[0];physical_offsets={}
    eccentric_witness=[]
    for load_id,i,arm,force in offset_sources:
        current=Rotation.from_rotvec(u[6*i+3:6*i+6]).apply(arm)
        physical_offsets[i]=physical_offsets.get(i,np.zeros(3))+np.cross(current,force)
        eccentric_witness.append({"load_id":load_id,"node_index":i,"reference_arm_xyz_m":arm.tolist(),
            "current_arm_xyz_m":current.tolist(),"current_interface_xyz_m":(points[i]+u[6*i:6*i+3]+current).tolist(),
            "dead_force_kn":force.tolist(),"moment_at_current_target_knm":np.cross(current,force).tolist()})
    for i,p in enumerate(points):
        pos=p+u[6*i:6*i+3];f=F[6*i:6*i+6].copy();f[3:]+=physical_offsets.get(i,np.zeros(3));r=R[6*i:6*i+6]
        for x in (f,r):terms.append(np.r_[x[:3],x[3:]+np.cross(pos-origin,x[:3])])
        witness.append({"node_index":i,"original_xyz_m":p.tolist(),"current_xyz_m":pos.tolist(),"applied_fx_fy_fz_mx_my_mz":f.tolist(),"reaction_fx_fy_fz_mx_my_mz":r.tolist()})
    terms=np.asarray(terms);balance=terms.sum(axis=0);tol=np.maximum(1e-7,1e-8*abs(terms).sum(axis=0))
    if np.any(abs(balance)>tol):raise ValueError("3D corotational physical equilibrium failed")
    eq={"status":"PASS","residual_fx_fy_fz_mx_my_mz":balance.tolist(),"tolerance_fx_fy_fz_mx_my_mz":tol.tolist(),"basis":"independent current-position spatial statics","moment_datum_xyz_m":origin.tolist()}
    spring_witness=[{"support_id":sid,"node_index":i,"stiffness_kn_m":spring[6*i:6*i+3].tolist(),"translation_m":u[6*i:6*i+3].tolist(),"reaction_kn":(-spring[6*i:6*i+3]*u[6*i:6*i+3]).tolist()} for sid,i in supports.items() if np.any(spring[6*i:6*i+3])]
    from core.engineering_status import engineering_status
    comparison_status=engineering_status(
        {"max_mm":1000*float(np.max(np.linalg.norm(u.reshape(-1,6)[:,:3],axis=1))),"coverage":"NODAL_MESH_ONLY",
         "basis":"optional comparison nodal mesh; no qualified service-limit/continuous design assessment"},
        None,{options["combination"]:{**eq,"force_norm_kn":float(np.linalg.norm(balance[:3])),"moment_norm_knm":float(np.linalg.norm(balance[3:]))}})
    model_hash=compute_model_hashes(model)["canonical_sha256"]
    analysis_hash=hashlib.sha256(json.dumps({"model_sha256":model_hash,"options":options},sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return {"schema":"steel-sections/shear-frame-candidate/v2","status":"REVIEW_ONLY","method":method,"input_sha256":model_hash,**({"analysis_input_sha256":analysis_hash,"engineering_status":comparison_status,"defl_ok":None} if eb else {}),"options":options,"combination_factors":factors,"scope":("Bounded spatial corotational Euler–Bernoulli elastic rigid-jointed reference; dead spatial forces/couples, rotating interface offsets, global bilateral translational springs and refined gravity mesh; no member releases, rotational springs, follower loads or strength qualification" if eb else "Bounded spatial corotational elastic rigid-jointed reference; dead spatial loads, refined mesh, no release/spring/dynamic/strength qualification"),
            "node_displacements_m_rad":{n:u[6*i:6*i+6].tolist() for i,n in enumerate(ids)},"support_reactions_kn_knm":{s:R[6*i:6*i+6].tolist() for s,i in supports.items()},"section_properties":props,
            "member_actions":{n:{"local_end_actions_current":v[0]+v[1],"basis":"spatial forces/couples on end mesh segments in their current chord frames",**({"global_end_actions_current":v[2]+v[3],"start_axes_rows_current":v[4],"end_axes_rows_current":v[5]} if eb else {})} for n,v in actions.items()},"equilibrium":eq,
            "convergence":{"status":"CONVERGED_MESH_MODEL","mesh_nodes":len(points),"mesh_elements":len(segments),"load_steps":history,"step_retries":retries,"linearized_buckling_screen":screen,"mesh_equilibrium_witness":witness,"inactive_unloaded_rotation_gauges":[],**({"eccentric_interface_witness":eccentric_witness,"gravity_basis":"mesh-distributed dead global Y gravity; trapezoidal nodal loads over reference lengths","translation_spring_basis":"bilateral global linear springs reacting at current support node","translation_spring_witness":spring_witness} if eb else {})},
            "legacy_result_unchanged":True,"staad_comparison":{"status":"UNAVAILABLE","reason":"No licensed equivalent nonlinear export; use separately selected linear/reference deck."}}
