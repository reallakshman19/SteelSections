"""Opt-in bounded spatial EB with objective hinges and explicit pin laws.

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
PIN_METHOD="corotational_eb_pins_3d"

def pin_kinematics(theta,axes,values):
    """Explicit finite joint law and spatial virtual-rotation columns.

    Biaxial pin: ordered local MY then MZ, Qe=Qj Ry(alpha) Rz(beta).
    Spherical pin: independent absolute member-end director, no rotational
    link to the joint, Qe=Exp(A.T q). It transmits no spatial couple.
    Returns member rotation, derivative wrt joint chart and free chart,
    plus the physical instantaneous rotation axes (not fixed global flags).
    """
    theta=np.asarray(theta);axes=np.asarray(axes);values=np.asarray(values)
    if np.linalg.norm(theta)>.5 or np.linalg.norm(values)>.5:
        raise ValueError("3D pin rotation outside bounded scope")
    Q=Rotation.from_rotvec(theta)
    if len(axes)==3:
        end=axes.T@values
        D=np.zeros((3,3));B=left_jacobian(end)@axes.T
    elif len(axes)==2:
        first=Rotation.from_rotvec(axes[0]*values[0])
        end=(Q*first*Rotation.from_rotvec(axes[1]*values[1])).as_rotvec()
        D=left_jacobian(theta)
        B=np.column_stack((Q.apply(axes[0]),(Q*first).apply(axes[1])))
    else:raise ValueError("3D pin requires two bending axes or three spherical axes")
    if np.linalg.norm(end)>.5:raise ValueError("3D pin end rotation outside bounded scope")
    Jinv=np.linalg.inv(left_jacobian(end))
    return end,Jinv@D,Jinv@B,B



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
    for sl,axes,start in e.get("pins",[]):
        stop=start+len(axes)
        end,D,B,_=pin_kinematics(v[sl],axes,v[start:stop])
        u[sl]=end;C[sl,sl]=D;C[sl,start:stop]=B
    return u,C


def hinge_internal(e,v):
    u,C=end_kinematics(e,v);g,U,R=internal(e,u)
    spatial=g.copy()
    for i in (3,9):spatial[i:i+3]=np.linalg.solve(left_jacobian(u[i:i+3]).T,g[i:i+3])
    return C.T@g,U,R,spatial,u


def hinge_tangent(e,v):
    if not e["hinges"] and not e.get("pins"):return tangent(e,v)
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



def pin_projection(points,segments,fixed,spring,F,node_offsets,nd):
    """Eliminate only exact unloaded local orientation-chart redundancies.

    All-spherical joints transmit no couple at all. For one attached
    nonspherical pin and three free rotations, a retained-axis chart plus
    the two relative revolutes is a locally complete Euler chart. Multiple
    universal pins share only a provable common first-axis spin; other
    null modes deliberately remain for the positive-stiffness gate.
    """
    n=len(points);incident=[[] for _ in points]
    for e in segments:
        by={0:None,1:None}
        for sl,axis in e["hinges"]:by[0 if sl.start==3 else 1]=np.array([axis])
        for sl,axes,start in e.get("pins",[]):by[0 if sl.start==3 else 1]=axes
        incident[e["i"]].append(by[0]);incident[e["j"]].append(by[1])
    rr=[];cc=[];vv=[];col=0;inactive=[]
    for i,ends in enumerate(incident):
        for k in range(3):
            j=6*i+k
            if j not in fixed:rr.append(j);cc.append(col);vv.append(1.);col+=1
        free=[k for k in range(3) if 6*i+3+k not in fixed]
        rot_spring=spring[6*i+3:6*i+6]
        effective=[a for a in ends if a is None or len(a)!=3]
        basis=np.eye(3)[free];reason=None
        if free and not effective:
            # Independent end orientations: free joint rotations with zero
            # spring stiffness do not appear in any internal energy.
            retained=[k for k in free if rot_spring[k]>0]
            if len(retained)!=len(free):
                basis=np.eye(3)[retained];reason="spherical ports: unused unloaded joint orientation coordinates"
        elif free and all(a is not None for a in effective) and not np.any(rot_spring):
            a=effective[0][0]
            if len(effective)==1 and len(effective[0])==2 and len(free)==3:
                b=effective[0][1]
                basis=np.array([np.cross(a,b)])
                reason="one universal pin: retained-axis Euler chart, two free relative rotations"
            elif all(abs(abs(float(axes[0]@a))-1)<1e-10 for axes in effective):
                # All relative first revolutes contain the exact common
                # right-multiplication gauge Qj -> Qj Exp(a*gamma).
                if len(free)==3:
                    _,_,vt=np.linalg.svd(a.reshape(1,3),full_matrices=True)
                    basis=vt[1:];reason="common unloaded first-axis revolute gauge"
                elif len(free)==1 and abs(abs(a[free[0]])-1)<1e-10:
                    basis=np.empty((0,3));reason="aligned unloaded first-axis revolute gauge"
        if reason:
            if np.any(F[6*i+3:6*i+6]) or i in node_offsets:
                raise ValueError("3D pin joint orientation gauge is loaded by a direct couple or rotating interface arm; provide physical orientation restraint")
            inactive.append({"node_index":i,"basis":reason,"removed_rotation_coordinates":len(free)-len(basis),"retained_chart_basis_xyz":basis.tolist()})
        for b in basis:
            for k,v in enumerate(b):
                if v:rr.append(6*i+3+k);cc.append(col);vv.append(float(v))
            col+=1
    for j in range(6*n,nd):rr.append(j);cc.append(col);vv.append(1.);col+=1
    return coo_matrix((vv,(rr,cc)),shape=(nd,col)).tocsr(),inactive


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
            "basis":"expanded hinge coordinates, rotation-vector spring tangent, initial elastic EB + mean-axial Hermite geometric stiffness"+(" + symmetric rotating-arm applied tangent" if offset_tangent else "")+"; not design resistance"}
    except Exception as ex:return {"status":"UNVERIFIED_EIGENSOLVE","reason":str(ex)}


def solve_corotational_joints_3d(raw,options,*,preflight_only=False):
    method=options.get("method");multi=method==PIN_METHOD
    if method not in (METHOD,PIN_METHOD):raise ValueError("Select spatial corotational hinge/spring or pin reference")
    model,ids,pointarray,elems,props,nodal,fixed,spring,supports,factors=prepare(raw,{**{k:v for k,v in options.items() if k not in {"interface_offset_law","interface_offset_laws"}},"method":"linear_shear_3d"},euler_bernoulli=True)
    # Strict mechanical scope, not approximate multi-axis hinge release.
    for m,e in zip(model.members,elems):
        if multi:
            if any(e["rel"][:3]) or any(e["rel"][6:9]):
                raise ValueError(f"{m.id}: translational releases not qualified in pin reference")
            for flags in (e["rel"][3:6],e["rel"][9:12]):
                if sum(flags)==2 and flags[0]:
                    raise ValueError(f"{m.id}: biaxial pin requires MY and MZ; mixed torsion/bending two-axis law not qualified")
            props[m.id]["pin_release_basis"]="legacy override: spherical i / ordered MY-MZ j; distributed-load beam not axial-only truss" if m.pinned else "explicit rotational release flags"
        elif m.pinned or any(e["rel"][:3]) or any(e["rel"][6:9]) or sum(e["rel"][3:6])>1 or sum(e["rel"][9:12])>1:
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
            pins=[]
            for present,sl in ((t==0.,slice(3,6)),(v==1.,slice(9,12))):
                if not present:continue
                axes=e["axes"][e["rel"][sl]].copy()
                if len(axes)==1:hs.append((sl,axes[0]))
                elif len(axes)>1:pins.append((sl,axes))
            cursor=12+len(hs);pin_rows=[]
            for sl,axes in pins:
                pin_rows.append((sl,axes,cursor));cursor+=len(axes)
            segments.append({**e,"i":i,"j":j,"L":L,"J":props[e["id"]]["J_m4"],"hinges":hs,"pins":pin_rows,"first":t==0.,"last":v==1.})
            f=np.array([0.,-e["weight"]*L/2,0.,0.,0.,0.]);loads.extend([(i,f),(j,f)])
        if len(points)>MAX_MESH or len(segments)>MAX_MESH:raise ValueError("3D hinge 220 mesh-node/element cap; reduce subdivision")
    points=np.asarray(points);node_nd=6*len(points);nd=node_nd
    for e in segments:
        h=len(e["hinges"])+sum(len(axes) for _,axes,_ in e["pins"]);e["idx"]=np.r_[6*e["i"]+np.arange(6),6*e["j"]+np.arange(6),np.arange(nd,nd+h)].astype(int);nd+=h
    F=np.zeros(node_nd)
    for i,f in loads:F[6*i:6*i+6]+=f
    spring=np.pad(spring,(0,nd-len(spring)));S=diags(spring)
    # action_reference describes transport at the undeformed configuration,
    # not the kinematics of the actual pipe shoe, sliding seat or saddle.
    # Preserve the existing rotating hypothesis when the reviewer has not
    # explicitly selected a law; label it as an assumption, not source fact.
    allowed_laws={"rotating_material_arm","fixed_global_wrench"}
    requested=options.get("interface_offset_law")
    if requested is not None and (not isinstance(requested,str) or requested not in allowed_laws):
        raise ValueError("Unknown interface offset load law")
    overrides=options.get("interface_offset_laws",{})
    if not isinstance(overrides,dict) or any(not isinstance(v,str) or v not in allowed_laws for v in overrides.values()):
        raise ValueError("Invalid per-interface offset load laws")
    eligible={ld.id for ld in model.interface_loads if ld.action_reference=="interface" and any(ld.eccentricity_xyz_m)}
    if set(overrides)-eligible:
        raise ValueError("Offset load law names an unknown or non-offset interface")
    offsets=[];offset_sources=[];fixed_offset_sources=[];law_rows=[];index={name:i for i,name in enumerate(ids)}
    for load in model.interface_loads:
        if load.action_reference!="interface" or not any(load.eccentricity_xyz_m):continue
        i=index[load.target_id] if load.target_type=="port" else stations_by_member[load.target_id][float(load.station_ratio)]
        arm=np.asarray(load.eccentricity_xyz_m,float)
        force=np.array([sum(factors.get(c,0.)*v.get(k,0.) for c,v in load.actions_by_case.items()) for k in ("FX","FY","FZ")])
        law=overrides.get(load.id,requested or "rotating_material_arm")
        explicit=load.id in overrides or requested is not None
        law_rows.append({"load_id":load.id,"law":law,"selection":"explicit_reviewer_choice" if explicit else "legacy_hypothesis_not_source_verified",
            "active":bool(np.any(force)),"reference_arm_xyz_m":arm.tolist(),"dead_force_kn":force.tolist(),
            "reference_moment_knm":np.cross(arm,force).tolist()})
        if not np.any(force):continue
        if law=="fixed_global_wrench":
            # Equivalent wrench defined at the target, fixed spatial moment.
            # Initial wrench exactly matches the rotating-arm hypothesis.
            F[6*i+3:6*i+6]+=np.cross(arm,force)
            fixed_offset_sources.append((load.id,i,arm,force))
        else:
            offsets.append((i,arm,force));offset_sources.append((load.id,i,arm,force))
    P,gauges=(pin_projection if multi else projection)(points,segments,fixed,spring,F,{i for i,a,f in offsets},nd)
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
                for sl,axes,start in e["pins"]:
                    i=e["i"] if sl.start==3 else e["j"]
                    joint=u[6*i+3:6*i+6];values=u[idx[start:start+len(axes)]]
                    Q=Rotation.from_rotvec(joint)
                    relative=Q.inv()*Rotation.from_rotvec(end[sl])
                    mode="SPHERICAL_INDEPENDENT" if len(axes)==3 else "ORDERED_MY_THEN_MZ"
                    if len(axes)==3:
                        # Absolute member director is independent of joint.
                        predicted=Rotation.from_rotvec(axes.T@values)
                        current_axes=Q.apply(axes)
                        kin=float((predicted.inv()*Rotation.from_rotvec(end[sl])).magnitude())
                    else:
                        first=Rotation.from_rotvec(axes[0]*values[0])
                        expected=first*Rotation.from_rotvec(axes[1]*values[1])
                        kin=float((expected.inv()*relative).magnitude())
                        current_axes=np.array([Q.apply(axes[0]),(Q*first).apply(axes[1])])
                    tol=max(1e-7,1e-8*float(np.linalg.norm(spatial[sl])))
                    for k,axis in enumerate(axes):
                        moment=float(current_axes[k]@spatial[sl]);vr=float(g[start+k])
                        hinges.append({"member_id":e["id"],"end":"i" if sl.start==3 else "j","joint_node_index":i,
                            "joint_law":mode,"coordinate_basis":"absolute member chart" if len(axes)==3 else "ordered relative revolute",
                            "reference_axis_xyz":axis.tolist(),"current_axis_xyz":current_axes[k].tolist(),
                            "relative_angle_rad":float(values[k]) if len(axes)==2 else None,"coordinate_rad":float(values[k]),
                            "relative_rotation_vector_rad":relative.as_rotvec().tolist(),
                            "joint_rotation_vector_rad":joint.tolist(),"member_end_rotation_vector_rad":end[sl].tolist(),
                            "spatial_end_moment_knm":spatial[sl].tolist(),"released_axis_moment_knm":moment,
                            "virtual_work_residual_knm":vr,"moment_tolerance_knm":tol,"kinematic_residual_rad":kin,
                            "status":"PASS" if abs(moment)<=tol and abs(vr)<=tol and kin<1e-10 else "FAIL"})
            if with_k:terms.append((idx,hinge_tangent(e,u[idx])))
        appl,kt=external(F*frac,u[:node_nd],with_k,[(i,a,f*frac) for i,a,f in offsets])
        f[:node_nd]-=appl
        potential=energy-frac*float(F@u[:node_nd])-frac*sum(float(force@(Rotation.from_rotvec(u[6*i+3:6*i+6]).apply(a)-a)) for i,a,force in offsets)
        return f,(assembly(nd,terms)-assembly(nd,kt)+S if with_k else None),actions,hinges,potential
    def norm(r):return float(np.max(abs(P.T@r)/sr,initial=0.))
    initial,kt=external(F,np.zeros(node_nd),True,offsets)
    screen=initial_screen(segments,np.pad(initial,(0,nd-node_nd)),P,spring,kt if offsets else None,nd)
    if preflight_only:
        # Preserve the undeformed applied wrench in both screens. The
        # diagnostic suppresses ONLY its changing moment-arm tangent;
        # it is not an alternative nonlinear solution or a resistance.
        axial=initial_screen(segments,np.pad(initial,(0,nd-node_nd)),P,spring,None,nd) if offsets else screen
        model_hash=compute_model_hashes(model)["canonical_sha256"]
        analysis_hash=hashlib.sha256(json.dumps({"model_sha256":model_hash,"options":options},sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
        status="HOLD" if screen.get("elastic_load_factor",math.inf)<=1 or screen["status"].startswith("UNVERIFIED") else "REVIEW"
        return {"schema":"steel-sections/spatial-stability-preflight/v1",
            "status":status,"method":method,"input_sha256":model_hash,"analysis_input_sha256":analysis_hash,
            "interface_offset_load_laws":law_rows,
            "options":options,"combination_factors":factors,
            "mesh":{"nodes":len(points),"elements":len(segments),"projected_dofs":P.shape[1]},
            "rotating_offset_load_ids":[entry[0] for entry in offset_sources],
            "initial_screen":screen,"axial_only_diagnostic":axial,
            "solved":False,"engineering_qualified":False,
            "basis":"Initial linearized diagnostic only; selected offset laws shown separately. Axial-only diagnostic retains the same initial wrench and omits changing material-arm tangent; not a solved displacement or verified physical law."}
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
        eccentric_witness.append({"load_id":lid,"node_index":i,"load_law":"rotating_material_arm","reference_arm_xyz_m":a.tolist(),"current_arm_xyz_m":current.tolist(),
            "current_interface_xyz_m":(points[i]+u[6*i:6*i+3]+current).tolist(),"dead_force_kn":force.tolist(),"moment_at_current_target_knm":np.cross(current,force).tolist()})
    for lid,i,a,force in fixed_offset_sources:
        eccentric_witness.append({"load_id":lid,"node_index":i,"load_law":"fixed_global_wrench","reference_arm_xyz_m":a.tolist(),
            "current_arm_xyz_m":None,"current_interface_xyz_m":None,"dead_force_kn":force.tolist(),
            "moment_at_current_target_knm":np.cross(a,force).tolist()})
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
    gauge_nodes={g["node_index"]:g for g in gauges}
    rotation_status={n:{"status":"CHART_ONLY" if i in gauge_nodes else "SOLVED_CHART",
        "gauge":gauge_nodes.get(i),"basis":"rotation-vector chart; CHART_ONLY joint orientation is not a physical result; see actual member-end director"}
        for i,n in enumerate(ids)}
    model_hash=compute_model_hashes(model)["canonical_sha256"]
    ah=hashlib.sha256(json.dumps({"model_sha256":model_hash,"options":options},sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return {"schema":"steel-sections/shear-frame-candidate/v2","status":"REVIEW_ONLY","method":method,"input_sha256":model_hash,
        "analysis_input_sha256":ah,"engineering_status":status,"defl_ok":None,"options":options,"combination_factors":factors,
        "interface_offset_load_laws":law_rows,
        "scope":("Bounded elastic spatial Euler–Bernoulli pin comparison: ordered local MY then MZ universal joint; spherical independent director; legacy pinned override spherical i / universal j, not an axial-only truss. Unrestrained member roll and unresolved mechanisms held. Bilateral global rotation-vector/translation springs. No directional springs, follower loads, translational releases or design qualification." if multi else
            "Bounded elastic spatial Euler–Bernoulli, explicit single-axis finite revolute member hinges and global bilateral quadratic rotation-vector/translation springs. No multi-axis/pinned presets, directional springs, follower loads, release of translations or design qualification."),
        "node_displacements_m_rad":{n:u[6*i:6*i+6].tolist() for i,n in enumerate(ids)},
        **({"node_rotation_status":rotation_status} if multi else {}),"support_reactions_kn_knm":{s:R[6*i:6*i+6].tolist() for s,i in supports.items()},
        "section_properties":props,"member_actions":actions,"equilibrium":eq,
        "convergence":{"status":"CONVERGED_MESH_MODEL","mesh_nodes":len(points),"mesh_elements":len(segments),"hinge_dofs":nd-node_nd,"load_steps":history,
            "step_retries":retries,"linearized_buckling_screen":screen,"mesh_equilibrium_witness":witness,"inactive_unloaded_rotation_gauges":gauges,"hinge_witness":hinges,
            "support_spring_witness":spring_witness,"eccentric_interface_witness":eccentric_witness,"mesh_member_stations":mesh_stations,"mesh_displacement_peak":mesh_peak,"gravity_basis":"mesh-distributed reference-length dead gravity"},
        "legacy_result_unchanged":True,"staad_comparison":{"status":"UNAVAILABLE","reason":"Finite-rotation hinge and spring constitutive law not mapped to licensed equivalent nonlinear export."}}
