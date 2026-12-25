"""Opt-in bounded spatial EB with objective one-axis hinges.

Kinematics: Q_end = Q_joint Exp(a_ref * hinge_angle); the free hinge
coordinate is an actual extra rotational DOF, not a deleted global
coordinate, a softened stiffness, or a linear condensed release.
Global bilateral support rotational springs are explicitly defined by
the quadratic energy 1/2 rotvec^T K rotvec in the reference global
rotation-vector chart. The reacted spatial couple is J_l^-T (-K rotvec).
Only small elastic relative member strains and bounded rotations are
covered. No design resistance or production-default qualification.
"""
from __future__ import annotations
import math,json,hashlib
import numpy as np
from scipy.spatial.transform import Rotation
from scipy.sparse import coo_matrix,diags
from scipy.sparse.linalg import splu,eigsh
from scipy.linalg import eigh
from core.frame_stability import require_positive_stiffness
from core.workbench_shear_3d import prepare,compute_model_hashes,matrices,geometric_3d
from core.workbench_corot_3d import internal,tangent,external,assembly,left_jacobian,MAX_MESH
from core.engineering_status import engineering_status
METHOD="corotational_eb_joints_3d"


def end_kinematics(e,v):
    """Member-end rotations and exact virtual-work derivative.

    Each (local end rotational slice, reference axis) has one free scalar
    appended to the element vector. Translational DOFs remain shared.
    """
    v=np.asarray(v,float);u=v[:12].copy();C=np.zeros((12,len(v)));C[:,:12]=np.eye(12)
    for k,(sl,axis) in enumerate(e["hinges"]):
        theta=v[sl];alpha=v[12+k]
        if np.linalg.norm(theta)>.5 or abs(alpha)>.5:raise ValueError("3D hinge rotation outside bounded scope")
        Q=Rotation.from_rotvec(theta)
        end=(Q*Rotation.from_rotvec(axis*alpha)).as_rotvec()
        if np.linalg.norm(end)>.5:raise ValueError("3D hinge end rotation outside bounded scope")
        Jinv=np.linalg.inv(left_jacobian(end))
        C[sl,sl]=Jinv@left_jacobian(theta)
        C[sl,12+k]=Jinv@Q.apply(axis)
        u[sl]=end
    return u,C


def hinge_internal(e,v):
    u,C=end_kinematics(e,v);g,U,R=internal(e,u)
    spatial=g.copy()
    for i in (3,9):spatial[i:i+3]=np.linalg.solve(left_jacobian(u[i:i+3]).T,g[i:i+3])
    return C.T@g,U,R,spatial,u


def hinge_tangent(e,v):
    if not e["hinges"]:return tangent(e,v)
    size=len(v);K=np.empty((size,size))
    for i in range(size):
        h=2e-6*(max(e["L"],.05) if i<12 and i%6<3 else 1.)
        d=np.zeros(size);d[i]=h
        K[:,i]=(hinge_internal(e,v+d)[0]-hinge_internal(e,v-d)[0])/(2*h)
    asym=np.max(abs(K-K.T))/max(1.,np.max(abs(K)))
    if asym>2e-5:raise ValueError("3D hinge tangent symmetry not verified")
    return (K+K.T)/2


def projection(points,segments,fixed,spring,F,node_offsets,nd):
    """Exact orientation-chart gauges only for an unloaded co-axial joint.

    If every attached end is hinged about the same reference axis, the
    joint's roll about that axis is not a physical DOF. Remove its chart
    gauge only with zero joint moment/rotational springs and either no
    rotational restraints or a single aligned free rotation. Otherwise
    keep all restraint semantics: positive stiffness decides, never pin
    a mechanism or silently suppress a moment.
    """
    n=len(points);incident=[[] for _ in points]
    for e in segments:
        by={0:None,1:None}
        for sl,axis in e["hinges"]:by[0 if sl.start==3 else 1]=axis
        incident[e["i"]].append(by[0]);incident[e["j"]].append(by[1])
    rr=[];cc=[];vv=[];col=0;inactive=[]
    for i in range(n):
        for k in range(3):
            j=6*i+k
            if j not in fixed:rr.append(j);cc.append(col);vv.append(1.);col+=1
        free=[k for k in range(3) if 6*i+3+k not in fixed]
        axes=incident[i];a=axes[0] if axes else None
        parallel=a is not None and all(x is not None and abs(abs(float(x@a))-1)<1e-10 for x in axes)
        basis=None
        if parallel and free and not np.any(spring[6*i+3:6*i+6]):
            eligible=len(free)==3 or (len(free)==1 and abs(abs(a[free[0]])-1)<1e-10)
            if eligible:
                if np.any(F[6*i+3:6*i+6]) or i in node_offsets:
                    raise ValueError("3D hinge joint orientation gauge is loaded by a direct couple or rotating interface arm; provide a physical orientational restraint or a connected retained member")
                if len(free)==3:
                    # Chart section theta·a=0 (minimal director rotation).
                    _,_,vt=np.linalg.svd(a.reshape(1,3),full_matrices=True)
                    basis=vt[1:]
                else:basis=np.empty((0,3))
                inactive.append({"node_index":i,"reference_axis_xyz":a.tolist(),"basis":"unloaded common hinge spin only; joint orientation is a gauge convention, member-end orientation recovered"})
        if basis is None:basis=np.eye(3)[free]
        for b in basis:
            for k,v in enumerate(b):
                if v:rr.append(6*i+3+k);cc.append(col);vv.append(float(v))
            col+=1
    for j in range(6*n,nd):rr.append(j);cc.append(col);vv.append(1.);col+=1
    P=coo_matrix((vv,(rr,cc)),shape=(nd,col)).tocsr()
    return P,inactive


def initial_screen(segments,F,P,spring,offset_tangent,nd):
    """Expanded hinge DOFs and springs in initial axial buckling witness."""
    n=P.shape[1]
    if not n:return {"status":"NO_FREE_DOF"}
    parts=[];maps=[]
    for e in segments:
        _,C=end_kinematics(e,np.zeros(len(e["idx"])))
        T=e["T"]@C
        k=matrices(e["L"],e["E"],e["G"],e["A"],e["J"],e["Iy"],e["Iz"],None,None)
        parts.append((e["idx"],T.T@k@T));maps.append(T)
    K=(P.T@(assembly(nd,parts)+diags(spring))@P).tocsc()
    require_positive_stiffness(K,"3D HINGE INITIAL ELASTIC STIFFNESS (physical mechanism or unsupported rotational gauge)")
    u=np.asarray(P@splu(K).solve(P.T@F)).ravel()
    parts=[];axial=[]
    for e,T in zip(segments,maps):
        d=T@u[e["idx"]];N=e["E"]*e["A"]/e["L"]*(d[6]-d[0]);axial.append(N)
        parts.append((e["idx"],-T.T@geometric_3d(e["L"],N)@T))
    Q=assembly(nd,parts)
    if offset_tangent:
        Qoff=assembly(nd,offset_tangent);Q=Q+(Qoff+Qoff.T)*.5
    q=(P.T@Q@P).tocsc()
    if not q.nnz:return {"status":"NO_AXIAL_GEOMETRIC_TERMS"}
    if not offset_tangent and all(v>=0 for v in axial):
        return {"status":"NO_POSITIVE_AXIAL_BUCKLING_WITNESS","basis":"all initial axial forces nonnegative; no eccentric tangent"}
    try:
        if n<=300:
            vals,vecs=eigh(q.toarray(),K.toarray(),subset_by_index=[n-1,n-1]);value=float(vals[0]);v=vecs[:,0]
        else:
            vals,vecs=eigsh(q,k=1,M=K,which="LA",tol=1e-8);value=float(vals[0]);v=vecs[:,0]
        err=np.linalg.norm(q@v-value*(K@v))/max(1e-14,np.linalg.norm(q@v),abs(value)*np.linalg.norm(K@v))
        if err>1e-6:return {"status":"UNVERIFIED_EIGEN_RESIDUAL","relative_eigen_residual":float(err)}
        if value<=1e-12:return {"status":"NO_POSITIVE_AXIAL_BUCKLING_WITNESS"}
        return {"status":"ESTIMATE_ONLY","elastic_load_factor":1/value,"relative_eigen_residual":float(err),
            "basis":"expanded hinge coordinates, rotation-vector spring tangent, initial elastic EB + mean-axial Hermite geometric stiffness; not design resistance"}
    except Exception as ex:return {"status":"UNVERIFIED_EIGENSOLVE","reason":str(ex)}


def solve_corotational_joints_3d(raw,options):
    if options.get("method")!=METHOD:raise ValueError("Select spatial corotational hinge/spring reference")
    model,ids,pointarray,elems,props,nodal,fixed,spring,supports,factors=prepare(raw,{**options,"method":"linear_shear_3d"},euler_bernoulli=True)
    # Strict mechanical scope, not approximate multi-axis hinge release.
    for m,e in zip(model.members,elems):
        if m.pinned or any(e["rel"][:3]) or any(e["rel"][6:9]) or sum(e["rel"][3:6])>1 or sum(e["rel"][9:12])>1:
            raise ValueError(f"{m.id}: only one explicit rotational release per member end qualified; translational, multi-axis and legacy pinned presets held")
    subdivisions=options.get("subdivisions",2)
    if type(subdivisions) is not int or subdivisions not in (1,2,4,8,16):raise ValueError("3D hinge mesh: choose 1, 2, 4, 8, 16")
    # Endpoint moments/arms on a released member are ambiguous unless
    # explicitly applied at a joint port, not its free member director.
    element_by_id={e["id"]:e for e in elems}
    for ld in model.interface_loads:
        if ld.target_type!="member" or ld.station_ratio not in (0.,1.):continue
        e=element_by_id[ld.target_id];rel=e["rel"][:6] if ld.station_ratio==0. else e["rel"][6:]
        if any(rel):
            has_arm=ld.action_reference=="interface" and any(ld.eccentricity_xyz_m)
            has_couple=any(any(v.get(k,0.) for k in ("MX","MY","MZ")) and factors.get(c,0.) for c,v in ld.actions_by_case.items())
            if has_arm or has_couple:raise ValueError(f"{ld.id}: released member-end offset/couple not qualified; use explicit joint-port target")
    points=list(pointarray);loads=list(nodal);segments=[];stations_by_member={}
    for e in elems:
        a,b=e["i"],e["j"];stations=sorted(set([i/subdivisions for i in range(subdivisions+1)]+[t for t,f in e["loads"]]))
        by={0.:a,1.:b}
        for t in stations[1:-1]:by[t]=len(points);points.append((1-t)*points[a]+t*points[b])
        stations_by_member[e["id"]]=by
        for t,f in e["loads"]:loads.append((by[t],f))
        for t,v in zip(stations,stations[1:]):
            i,j=by[t],by[v];L=e["L"]*(v-t);hs=[]
            if t==0.:
                for k in np.flatnonzero(e["rel"][3:6]):hs.append((slice(3,6),e["axes"][k].copy()))
            if v==1.:
                for k in np.flatnonzero(e["rel"][9:12]):hs.append((slice(9,12),e["axes"][k].copy()))
            segments.append({**e,"i":i,"j":j,"L":L,"J":props[e["id"]]["J_m4"],"hinges":hs,"first":t==0.,"last":v==1.})
            f=np.array([0.,-e["weight"]*L/2,0.,0.,0.,0.]);loads.extend([(i,f),(j,f)])
        if len(points)>MAX_MESH or len(segments)>MAX_MESH:raise ValueError("3D hinge 220 mesh-node/element cap; reduce subdivision")
    points=np.asarray(points);node_nd=6*len(points);nd=node_nd
    for e in segments:
        h=len(e["hinges"]);e["idx"]=np.r_[6*e["i"]+np.arange(6),6*e["j"]+np.arange(6),np.arange(nd,nd+h)].astype(int);nd+=h
    F=np.zeros(node_nd)
    for i,f in loads:F[6*i:6*i+6]+=f
    spring=np.pad(spring,(0,nd-len(spring)));S=diags(spring)
    offsets=[];offset_sources=[];index={name:i for i,name in enumerate(ids)}
    for load in model.interface_loads:
        if load.action_reference!="interface" or not any(load.eccentricity_xyz_m):continue
        i=index[load.target_id] if load.target_type=="port" else stations_by_member[load.target_id][float(load.station_ratio)]
        arm=np.asarray(load.eccentricity_xyz_m,float)
        force=np.array([sum(factors.get(c,0.)*v.get(k,0.) for c,v in load.actions_by_case.items()) for k in ("FX","FY","FZ")])
        if np.any(force):offsets.append((i,arm,force));offset_sources.append((load.id,i,arm,force))
    P,gauges=projection(points,segments,fixed,spring,F,{i for i,a,f in offsets},nd)
    real_free=np.array(sorted(set(range(nd))-fixed),int)
    sf=max(1e-7,1e-9*np.max(abs(F.reshape(-1,6)[:,:3]),initial=0.))
    sm=max(1e-7,1e-9*np.max(abs(F.reshape(-1,6)[:,3:]),initial=0.),1e-9*sum(np.linalg.norm(a)*np.linalg.norm(f) for _,a,f in offsets))
    scale=np.r_[np.tile([sf,sf,sf,sm,sm,sm],len(points)),np.full(nd-node_nd,sm)]
    sr=np.sqrt(np.asarray(P.power(2).T@(scale**2)).ravel())
    def response(u,frac,with_k,collect=False):
        f=spring*u;terms=[];energy=.5*float(u@(spring*u));actions={};hinges=[]
        for e in segments:
            idx=e["idx"];g,U,R,spatial,end=hinge_internal(e,u[idx]);f[idx]+=g;energy+=U
            if collect:
                local=np.r_[R.T@spatial[:3],R.T@spatial[3:6],R.T@spatial[6:9],R.T@spatial[9:12]]
                if e["first"]:actions[e["id"]]={"local_end_actions_current":local[:6].tolist(),"global_end_actions_current":spatial[:6].tolist(),"start_axes_rows_current":R.T.tolist(),"basis":"spatial forces/couples on end segments; local current chord axes differ from a rotating hinge director"}
                if e["last"]:
                    d=actions[e["id"]];d["local_end_actions_current"]+=local[6:].tolist();d["global_end_actions_current"]+=spatial[6:].tolist();d["end_axes_rows_current"]=R.T.tolist()
                for k,(sl,axis) in enumerate(e["hinges"]):
                    i=e["i"] if sl.start==3 else e["j"];joint=u[6*i+3:6*i+6];current=Rotation.from_rotvec(joint).apply(axis);angle=u[idx[12+k]]
                    q=float(current@spatial[sl]);tol=max(1e-7,1e-8*float(np.linalg.norm(spatial[sl])))
                    # Independently recompute the relative rotation directly
                    # from the two finite director triads, not scalar DOF only.
                    rel=(Rotation.from_rotvec(joint).inv()*Rotation.from_rotvec(end[sl])).as_rotvec()
                    kin=float(np.linalg.norm(rel-angle*axis))
                    hinges.append({"member_id":e["id"],"end":"i" if sl.start==3 else "j","joint_node_index":i,
                        "reference_axis_xyz":axis.tolist(),"current_axis_xyz":current.tolist(),"relative_angle_rad":float(angle),
                        "joint_rotation_vector_rad":joint.tolist(),"member_end_rotation_vector_rad":end[sl].tolist(),
                        "spatial_end_moment_knm":spatial[sl].tolist(),"released_axis_moment_knm":q,
                        "virtual_work_residual_knm":float(g[12+k]),"moment_tolerance_knm":tol,"kinematic_residual_rad":kin,
                        "status":"PASS" if abs(q)<=tol and abs(g[12+k])<=tol and kin<1e-10 else "FAIL"})
            if with_k:terms.append((idx,hinge_tangent(e,u[idx])))
        appl,kt=external(F*frac,u[:node_nd],with_k,[(i,a,f*frac) for i,a,f in offsets])
        f[:node_nd]-=appl
        potential=energy-frac*float(F@u[:node_nd])-frac*sum(float(force@(Rotation.from_rotvec(u[6*i+3:6*i+6]).apply(a)-a)) for i,a,force in offsets)
        return f,(assembly(nd,terms)-assembly(nd,kt)+S if with_k else None),actions,hinges,potential
    def norm(r):return float(np.max(abs(P.T@r)/sr,initial=0.))
    initial,kt=external(F,np.zeros(node_nd),True,offsets)
    screen=initial_screen(segments,np.pad(initial,(0,nd-node_nd)),P,spring,kt if offsets else None,nd)
    if screen.get("elastic_load_factor",math.inf)<=1:raise ValueError("3D hinge requested load at/above linearized buckling estimate; no post-buckling credit")
    if screen["status"].startswith("UNVERIFIED"):raise ValueError("3D hinge initial stability diagnostic unverified")
    u=np.zeros(nd);frac=0.;step=.125;history=[];retries=[]
    conservative=not np.any(F.reshape(-1,6)[:,3:])
    while frac<1-1e-12:
        target=min(1.,frac+step);saved=u.copy();converged=False;reason="Newton residual gate not reached"
        for it in range(25):
            try:
                r,K,_,_,energy=response(u,target,True);kf=(P.T@K@P).tocsc()
                if P.shape[1]:require_positive_stiffness((kf+kf.T)*.5,"3D HINGE COROTATIONAL TANGENT")
            except ValueError as ex:reason=str(ex);break
            old=norm(r)
            if old<=1:converged=True;break
            du=np.asarray(P@splu(kf).solve(-(P.T@r))).ravel();slope=float(r@du);accepted=False
            for j in range(12):
                alpha=1/2**j;v=u+alpha*du
                try:rr,_,_,_,trial=response(v,target,False)
                except ValueError:continue
                if norm(rr)<old or (conservative and slope<0 and trial<=energy+1e-4*alpha*slope):
                    u=v;accepted=True;break
            if not accepted:break
        if not converged:
            u=saved;retries.append({"from":frac,"attempted":target,"step":step,"reason":reason});step/=2
            if step<1/128:raise ValueError("3D hinge equilibrium failed after bounded adaptive step reduction: "+reason)
            continue
        frac=target;history.append({"fraction":frac,"iterations":it,"normalized_residual":norm(r)})
        if it<6:step=min(.125,step*2)
    resid,_,actions,hinges,_=response(u,1.,False,collect=True)
    # Inactive chart axes must exert no physically invented gauge reaction.
    if np.any(abs(resid[real_free])>scale[real_free]):raise ValueError("3D hinge full-coordinate equilibrium/gauge residual failed")
    if any(h["status"]!="PASS" for h in hinges):raise ValueError("3D released-axis physical moment or finite joint kinematics failed")
    R=-spring[:node_nd]*u[:node_nd];spring_witness=[]
    for i in fixed:R[i]=resid[i]
    for i in range(len(points)):
        q=u[6*i+3:6*i+6];J=left_jacobian(q)
        R[6*i+3:6*i+6]=np.linalg.solve(J.T,R[6*i+3:6*i+6])
    for sid,i in supports.items():
        k=spring[6*i:6*i+6];v=u[6*i:6*i+6];g=-k*v
        physical=np.r_[g[:3],np.linalg.solve(left_jacobian(v[3:]).T,g[3:])]
        if np.any(k):
            spring_witness.append({"support_id":sid,"node_index":i,"stiffness_kn_m":k[:3].tolist(),"stiffness_knm_rad":k[3:].tolist(),
                "translation_m":v[:3].tolist(),"rotation_vector_rad":v[3:].tolist(),"generalized_reaction_kn_knm":g.tolist(),
                "spatial_reaction_kn_knm":physical.tolist(),"energy_knm":.5*float(v@(k*v)),
                "basis":"global bilateral translation and quadratic rotation-vector spring energy; physical couple J_l^-T generalized couple"})
    terms=[];witness=[];origin=points[0];physical_offsets={};eccentric_witness=[]
    for lid,i,a,force in offset_sources:
        current=Rotation.from_rotvec(u[6*i+3:6*i+6]).apply(a)
        physical_offsets[i]=physical_offsets.get(i,np.zeros(3))+np.cross(current,force)
        eccentric_witness.append({"load_id":lid,"node_index":i,"reference_arm_xyz_m":a.tolist(),"current_arm_xyz_m":current.tolist(),
            "current_interface_xyz_m":(points[i]+u[6*i:6*i+3]+current).tolist(),"dead_force_kn":force.tolist(),"moment_at_current_target_knm":np.cross(current,force).tolist()})
    for i,p in enumerate(points):
        pos=p+u[6*i:6*i+3];f=F[6*i:6*i+6].copy();f[3:]+=physical_offsets.get(i,np.zeros(3));r=R[6*i:6*i+6]
        for x in (f,r):terms.append(np.r_[x[:3],x[3:]+np.cross(pos-origin,x[:3])])
        witness.append({"node_index":i,"original_xyz_m":p.tolist(),"current_xyz_m":pos.tolist(),"applied_fx_fy_fz_mx_my_mz":f.tolist(),"reaction_fx_fy_fz_mx_my_mz":r.tolist()})
    terms=np.asarray(terms);balance=terms.sum(axis=0);tol=np.maximum(1e-7,1e-8*abs(terms).sum(axis=0))
    if np.any(abs(balance)>tol):raise ValueError("3D hinge independent physical equilibrium failed")
    eq={"status":"PASS","residual_fx_fy_fz_mx_my_mz":balance.tolist(),"tolerance_fx_fy_fz_mx_my_mz":tol.tolist(),
        "basis":"independent current-position spatial statics; physical spring couples, no artificial gauge reactions","moment_datum_xyz_m":origin.tolist()}
    # Preserve physical stations, not only original joint coordinates.
    # A propped or simply supported span can have all original translations
    # exactly zero while its interior mesh moves substantially.
    end_rot={(h["member_id"],h["end"]):h["member_end_rotation_vector_rad"] for h in hinges}
    mesh_stations={}
    for mid,by in stations_by_member.items():
        rows=[]
        for t,i in sorted(by.items()):
            rot=end_rot.get((mid,"i" if t==0. else "j" if t==1. else ""),u[6*i+3:6*i+6].tolist())
            rows.append({"station_ratio":float(t),"node_index":i,"translation_m":u[6*i:6*i+3].tolist(),"member_rotation_vector_rad":rot})
        mesh_stations[mid]=rows
    norms=np.linalg.norm(u[:node_nd].reshape(-1,6)[:,:3],axis=1);peak=int(np.argmax(norms))
    mesh_peak={"node_index":peak,"max_mm":1000*float(norms[peak]),"original_joint_id":ids[peak] if peak<len(ids) else None,
        "member_stations":[{"member_id":mid,"station_ratio":row["station_ratio"]} for mid,rows in mesh_stations.items() for row in rows if row["node_index"]==peak],
        "original_xyz_m":points[peak].tolist(),"translation_m":u[6*peak:6*peak+3].tolist()}
    status=engineering_status({"max_mm":mesh_peak["max_mm"],
        "coverage":"NODAL_MESH_ONLY","basis":"optional bounded comparison; continuous displacement/service-limit design assessment not qualified"},None,
        {options["combination"]:{**eq,"force_norm_kn":float(np.linalg.norm(balance[:3])),"moment_norm_knm":float(np.linalg.norm(balance[3:]))}})
    model_hash=compute_model_hashes(model)["canonical_sha256"]
    ah=hashlib.sha256(json.dumps({"model_sha256":model_hash,"options":options},sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return {"schema":"steel-sections/shear-frame-candidate/v2","status":"REVIEW_ONLY","method":METHOD,"input_sha256":model_hash,
        "analysis_input_sha256":ah,"engineering_status":status,"defl_ok":None,"options":options,"combination_factors":factors,
        "scope":"Bounded elastic spatial Euler–Bernoulli, explicit single-axis finite revolute member hinges and global bilateral quadratic rotation-vector/translation springs. No multi-axis/pinned presets, directional springs, follower loads, release of translations or design qualification.",
        "node_displacements_m_rad":{n:u[6*i:6*i+6].tolist() for i,n in enumerate(ids)},"support_reactions_kn_knm":{s:R[6*i:6*i+6].tolist() for s,i in supports.items()},
        "section_properties":props,"member_actions":actions,"equilibrium":eq,
        "convergence":{"status":"CONVERGED_MESH_MODEL","mesh_nodes":len(points),"mesh_elements":len(segments),"hinge_dofs":nd-node_nd,"load_steps":history,
            "step_retries":retries,"linearized_buckling_screen":screen,"mesh_equilibrium_witness":witness,"inactive_unloaded_rotation_gauges":gauges,"hinge_witness":hinges,
            "support_spring_witness":spring_witness,"eccentric_interface_witness":eccentric_witness,"mesh_member_stations":mesh_stations,"mesh_displacement_peak":mesh_peak,"gravity_basis":"mesh-distributed reference-length dead gravity"},
        "legacy_result_unchanged":True,"staad_comparison":{"status":"UNAVAILABLE","reason":"Finite-rotation hinge and spring constitutive law not mapped to licensed equivalent nonlinear export."}}
