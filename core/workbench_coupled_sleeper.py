"""Opt-in vertical bilateral seat / compression-only ground coupled FEA.

The existing rigid-support analysis is retained as a separate reference.
No coupled resistance or nonvertical soil load path is inferred.
"""
from __future__ import annotations
import math
import numpy as np
from scipy.sparse.linalg import splu
from core.workbench_sleeper_transfer import transfer_review_snapshot, _equal
from core.workbench_actions import actions_at_target

SCHEMA = "steel-sections/coupled-sleeper-study/v1"
SCOPE = "LINEAR_3D_FRAME_EB_SLEEPER_BILATERAL_VERTICAL_SEATS_UNILATERAL_SOIL"


def snapshot(model, s):
    snap = transfer_review_snapshot(model, s)
    snap["soil"] = {k: getattr(s,k) for k in ("concrete_E_mpa","soil_k_kn_m3","unit_weight_kn_m3")}
    return snap


def contact(K, P, spring, *, tol=5e-7):
    """Convex unilateral energy, no tensile soil or artificial stabilizer.

    Newton with Armijo search; full-contact tangent is only a descent
    preconditioner, never included in residual/output when soil is open.
    Reject nonunique final tangent rather than returning an arbitrary mode.
    """
    K=np.asarray(K,float); P=np.asarray(P,float); spring=np.asarray(spring,float)
    if not (np.isfinite(K).all() and np.isfinite(P).all() and np.isfinite(spring).all()) or np.any(spring<0):
        raise ValueError("Nonfinite or negative contact input")
    scale=np.sqrt(np.diag(K)+spring)
    if np.any(scale<=0): raise ValueError("Zero stiffness coordinate")
    A=K/scale[:,None]/scale[None,:]; f=P/scale; ks=spring/scale**2
    full=A+np.diag(ks)
    def good(M):
        ev=np.linalg.eigvalsh((M+M.T)/2)
        return ev[0]>1e-11*max(1.,ev[-1])
    if not good(full): raise ValueError("Full-contact mechanism")
    x=np.linalg.solve(full,f)
    def energy(v): return .5*v@A@v+.5*ks@(np.maximum(v,0.)**2)-f@v
    for i in range(100):
        u=x/scale
        r=K@u+spring*np.maximum(u,0.)-P
        if np.max(abs(r))<=tol*max(1.,np.max(abs(P))):
            active=(u>1e-10)&(spring>0)
            if not good(A+np.diag(ks*active)): raise ValueError("Open/touchdown tangent mechanism: equilibrium not uniquely qualified")
            return u,spring*np.maximum(u,0.),i+1
        g=r/scale; tangent=A+np.diag(ks*(x>0))
        step=np.linalg.solve(tangent if good(tangent) else full,-g)
        e=energy(x); slope=g@step
        accepted=False
        for j in range(30):
            trial=x+step*(.5**j)
            if energy(trial)<=e+1e-4*(.5**j)*slope+1e-14*max(1.,abs(e)):
                x=trial;accepted=True;break
        if not accepted or not np.isfinite(x).all() or np.max(abs(x/scale))>1e3:
            break
    raise ValueError("No qualified unilateral equilibrium / contact convergence")


def beam(L, EI, width, soil, divisions, seats, points, weight):
    anchors=sorted({0.,L,*seats,*(p[0] for p in points)})
    xs=np.array([x for a,b in zip(anchors,anchors[1:]) for x in np.linspace(a,b,max(1,math.ceil((b-a)/L*divisions))+1)[:-1]]+[L])
    xs=np.array([x for i,x in enumerate(xs) if i==0 or x-xs[i-1]>1e-10*L])
    n=len(xs); K=np.zeros((2*n,2*n)); P=np.zeros(2*n); trib=np.zeros(n); elements=[]
    for i,h in enumerate(np.diff(xs)):
        a=np.arange(2*i,2*i+4); ke=EI/h**3*np.array([[12,6*h,-12,6*h],[6*h,4*h*h,-6*h,2*h*h],[-12,-6*h,12,-6*h],[6*h,2*h*h,-6*h,4*h*h]])
        pe=weight*h*np.array([.5,h/12,.5,-h/12])
        K[np.ix_(a,a)]+=ke; P[a]+=pe; trib[i:i+2]+=h/2
        elements.append((a,ke,pe,h))
    for station,p in points: P[2*np.argmin(abs(xs-station))]+=p
    isea=[int(2*np.argmin(abs(xs-x))) for x in seats]
    if len(set(isea))!=len(isea): raise ValueError("Coincident seat coordinates not supported")
    spring=np.zeros(2*n); spring[::2]=soil*width*trib
    return xs,K,P,spring,isea,trib,elements


def _strip_outputs(xs,P,r,u,idx,trib,els,q,points,weight,width,it):
    L=float(xs[-1]); seats=xs[np.array(idx)//2]
    f_res=float(sum(r)-sum(P[::2])-sum(q))
    m_res=float(r[::2]@xs-sum(p*x for x,p in points)-weight*L**2/2-q@seats)
    scale=max(1.,sum(abs(q))+sum(abs(p) for _,p in points)+abs(weight)*L)
    if abs(f_res)>1e-6*scale or abs(m_res)>1e-6*scale*max(1.,L):
        raise ValueError("Independent sleeper force or moment equilibrium did not close")
    mom=[];shear=[]
    for a,ke,pe,h in els:
        local=u[a].copy(); local[2]-=local[0]+h*local[1]; local[3]-=local[1]; local[:2]=0.; e=ke@local-pe
        mom.extend([e[1],-e[3]])
        sa,sb=-e[0],e[2]
        shear.extend([sa,sb])
        if weight and 0<sa/weight<h:
            x=sa/weight;mom.append(e[1]+sa*x-weight*x*x/2)
    return {"station_m":xs.tolist(),"settlement_m":u[::2].tolist(),"ground_reaction_kn":r[::2].tolist(),
            "pressure_kpa":(r[::2]/(width*trib)).tolist(),"seat_settlement_m":u[idx].tolist(),
            "seat_force_down_kn":q.tolist(),"max_abs_moment_knm":max(map(abs,mom)),"max_abs_shear_kn":max(map(abs,shear)),
            "moment_min_knm":min(mom),"moment_max_knm":max(mom),
            "max_abs_settlement_m":float(max(abs(u[::2]))),"max_pressure_kpa":float(max(r[::2]/(width*trib))),
            "force_residual_kn":f_res,"moment_residual_knm":m_res,"contact_nodes":int(sum(r[::2]>1e-8)),
            "iterations":it,"mesh_segments":len(xs)-1}


def strip_coordinate_transform(xs, elements):
    """Exact element relative-displacement coordinates.

    First two coordinates are rigid translation and initial slope. Every
    following pair is local end translation minus rigid sweep, and slope
    change. Assemble block energy directly rather than subtracting nearly
    equal large nodal bending terms at a fine mesh.
    """
    n=2*len(xs);T=np.zeros((n,n));Kb=np.zeros((n,n));T[:2,:2]=np.eye(2)
    for i,(_,ke,_,h) in enumerate(elements):
        j=2*i+2
        T[j]=T[j-2]+h*T[j-1];T[j,j]=1.
        T[j+1]=T[j-1];T[j+1,j+1]=1.
        Kb[j:j+2,j:j+2]=ke[2:,2:]
    return T,Kb


def transformed_contact(K,P,spring,T,physical_p):
    """Same convex compression-only energy, in exact relative coordinates.

    No spring regularization or stiffness relaxation. Verify physical nodal
    residual after inverse transpose transformation and independently verify
    each strip force/moment outside this solve.
    """
    from scipy.linalg import solve_triangular
    B=T*np.sqrt(spring)[:,None]
    scale=np.sqrt(np.diag(K)+np.sum(B*B,axis=0))
    if np.any(scale<=0) or not np.isfinite(scale).all():raise ValueError("Zero transformed stiffness coordinate")
    A=K/scale[:,None]/scale[None,:];C=B/scale[None,:];f=P/scale
    full=A+C.T@C
    def good(M):
        eig=np.linalg.eigvalsh((M+M.T)/2)
        return eig[0]>1e-11*max(1.,eig[-1])
    if not good(full):raise ValueError("Full-contact mechanism")
    x=np.linalg.solve(full,f)
    def energy(v):return .5*v@A@v+.5*np.sum(np.maximum(C@v,0.)**2)-f@v
    for i in range(100):
        z=C@x; g=A@x+C.T@np.maximum(z,0.)-f
        err=solve_triangular(T.T,scale*g,lower=False)
        u=T@(x/scale)
        if np.max(abs(err))<=5e-7*max(1.,np.max(abs(physical_p))):
            mask=(u>1e-10)&(spring>0)
            if not good(A+C[mask].T@C[mask]):raise ValueError("Open/touchdown tangent mechanism: equilibrium not uniquely qualified")
            return u,spring*np.maximum(u,0.),i+1
        active=z>0; tangent=A+C[active].T@C[active]
        step=np.linalg.solve(tangent if good(tangent) else full,-g)
        e=energy(x);slope=g@step;accepted=False
        for j in range(30):
            trial=x+step*.5**j
            if energy(trial)<=e+1e-4*.5**j*slope+1e-14*max(1.,abs(e)):
                x=trial;accepted=True;break
        if not accepted or not np.isfinite(x).all() or np.max(abs(u))>1e3:break
    raise ValueError("No qualified transformed unilateral equilibrium / contact convergence")


def _multi_mech(inputs,kf,pf,refinement):
    from scipy.linalg import block_diag
    blocks=[]; offsets=[]; indices=[]; pos=0
    for d in inputs:
        s=d["s"];L=d["L"]
        b=beam(L,d["EI"],s.width_m,s.soil_k_kn_m3,d["mesh"]*refinement,d["seats"],d["points"],d["weight"])
        offsets.append(pos);indices.extend(pos+i for i in b[4]);pos+=len(b[2]);blocks.append(b)
    if pos>720:raise ValueError("Coupled study budget: 720 sleeper coordinates at refined mesh; reduce mesh or use dedicated solver")
    transformations=[strip_coordinate_transform(b[0],b[6]) for b in blocks]
    T=block_diag(*[v[0] for v in transformations]); K=block_diag(*[v[1] for v in transformations])
    P=np.concatenate([b[2] for b in blocks]); springs=np.concatenate([b[3] for b in blocks])
    seat_map=T[indices,:]; K+=seat_map.T@kf@seat_map; P[indices]+=pf
    u,r,it=transformed_contact(K,T.T@P,springs,T,P); q=pf-kf@u[indices]
    rows={}; j=0
    for d,b,offset in zip(inputs,blocks,offsets):
        xs,k,p,sp,idx,trib,els=b; end=offset+len(p); qpart=q[j:j+len(idx)];j+=len(idx)
        rows[d["s"].id]=_strip_outputs(xs,p,r[offset:end],u[offset:end],idx,trib,els,qpart,d["points"],d["weight"],d["s"].width_m,it)
    return rows,u[indices],q


def seat_mesh_direction(coarse, fine, seat_ids, *, deadband_kn=.001):
    """Independent force direction at each seat, not masked by global norm.
    Deadband is a reporting/numerical threshold (1 N), not anchor resistance.
    """
    def sign(v):
        return "TENSION" if v < -deadband_kn else "COMPRESSION" if v > deadband_kn else "NEAR_ZERO"
    rows=[]
    for sid,a,b in zip(seat_ids,coarse,fine):
        sa,sb=sign(a),sign(b)
        relative=abs(a-b)/max(abs(a),abs(b),deadband_kn)
        sensitive=sa!=sb or (abs(a-b)>deadband_kn and relative>.02)
        rows.append({"seat_id":sid,"coarse_kn":float(a),"fine_kn":float(b),"coarse_direction":sa,"fine_direction":sb,
                     "direction_deadband_kn":deadband_kn,"relative_difference":float(relative),
                     "status":"MESH_SENSITIVE" if sensitive else "REVIEW_DIRECTION_ONLY"})
    return rows

def _finite_positive(v): return type(v) in (int,float) and math.isfinite(v) and v>0


def _hold(reason,cases=None):
    return {"schema":SCHEMA,"scope":SCOPE,"status":"HOLD","reason":reason,"cases":cases or {},"code_check_status":"NOT_EVALUATED"}


def assess(model, fe, combos, use_p_delta, unilateral, *, soil_solve=None):
    reviews=model.metadata.get("coupled_sleeper_studies",{})
    if not isinstance(reviews,dict) or not reviews:return {}
    cases={sid:{} for sid in reviews}
    try:
        if use_p_delta or unilateral:raise ValueError("Only first-order frame with bilateral restraints qualified")
        if any(sp.spring_stiffness_6dof for sp in model.supports):raise ValueError("Other support springs not qualified in this study")
        if len(fe.nodes)>500:raise ValueError("Review budget: up to 500 frame nodes")
        if set(reviews)!={sp.sleeper_id for sp in model.supports if sp.sleeper_id}:raise ValueError("Every linked sleeper requires explicit simultaneous coupled study review")
        inputs=[]; all_supports=[]
        for sid,review in sorted(reviews.items()):
            s=next(s for s in model.sleepers if s.id==sid);ss=snapshot(model,s)
            if not isinstance(review,dict) or review.get("schema")!=SCHEMA or review.get("confirmed") is not True or review.get("bilateral_seats") is not True or review.get("other_dof_separate") is not True or review.get("direct_loads_distinct") is not True or not isinstance(review.get("source"),str) or not review["source"].strip() or not _equal(review.get("snapshot"),ss):raise ValueError(f"{sid}: explicit current soil/source, bilateral seat, remaining restraint and distinct direct load review required")
            eta=review.get("effective_ei_factor");mesh=review.get("mesh_segments")
            if not _finite_positive(eta) or eta>1 or type(mesh)!=int or mesh not in (16,32,64):raise ValueError("Explicit effective EI factor (0,1] and mesh 16/32/64 required")
            if not all(_finite_positive(x) for x in (s.concrete_E_mpa,s.soil_k_kn_m3,s.unit_weight_kn_m3)):raise ValueError("Explicit positive soil modulus, concrete E and unit weight required")
            for r in ss["supports"]:
                if not r["restraint_6dof"][1] or math.hypot(r["offset_xyz_m"][0],r["offset_xyz_m"][2])>1e-7:raise ValueError("Seat must replace fixed DY on sleeper centreline; no eccentric transfer")
            L=math.dist(s.p1_xyz_m,s.p2_xyz_m);seats=[r["station_ratio"]*L for r in ss["supports"]]
            if min(np.diff(sorted(seats)),default=1.)<1e-8*L:raise ValueError("Distinct seat stations required")
            EI=s.concrete_E_mpa*1000*s.width_m*s.depth_m**3/12*eta
            direct=[l for l in model.interface_loads if l.target_type=="sleeper" and l.target_id==sid]
            for l in direct:
                if l.station_ratio is None or not 0<=l.station_ratio<=1 or l.action_reference!="target" or math.dist(l.xyz_m,np.array(s.p1_xyz_m)+l.station_ratio*(np.array(s.p2_xyz_m)-s.p1_xyz_m))>1e-6 or any(abs(v)>1e-9 for v in l.eccentricity_xyz_m):raise ValueError("Direct loads require exact centreline target and zero eccentricity")
            j=len(all_supports);all_supports.extend(ss["supports"])
            inputs.append(dict(s=s,ss=ss,L=L,seats=seats,EI=EI,direct=direct,mesh=mesh,seat_slice=slice(j,len(all_supports))))
        if not 1<=len(all_supports)<=24:raise ValueError("Study budget: 1–24 distinct seats")
        if soil_solve is not None:
            return _assess_rust(model, fe, combos, inputs, all_supports, reviews, cases, soil_solve)
        from Pynite import Analysis
        free,fixed,_=Analysis._partition_D(fe);free=np.array(free,dtype=int);fixed=np.array(fixed,dtype=int)
        si=np.array([6*fe.nodes[r["port_id"]].ID+1 for r in all_supports],dtype=int)
        if len(set(si))!=len(si) or not all(v in fixed for v in si):raise ValueError("Unique rigid-reference seat DY required")
        K=fe.Ke(next(iter(combos)),log=False,check_stability=False,sparse=True).tocsr()
        ff=K[free,:][:,free];fs=K[free,:][:,si].toarray()
        X=splu(ff.tocsc()).solve(fs) if len(free) else np.zeros((0,len(si)))
        kf=K[si,:][:,si].toarray()-K[si,:][:,free]@X;kf=(kf+kf.T)/2
        if np.linalg.eigvalsh(kf)[0]<-1e-7*max(1.,np.max(abs(kf))):raise ValueError("Nonpositive condensed frame stiffness")
        attrs=("DX","DY","DZ","RX","RY","RZ"); node_order=sorted(fe.nodes.values(),key=lambda n:n.ID)
        for name,factors in combos.items():
            try:
                d0=np.array([getattr(n,a)[name] for n in node_order for a in attrs],float)
                p=np.asarray(fe.P(name)-fe.FER(name)).ravel();pf=(K@d0-p)[si]
                for d in inputs:
                    s=d["s"];points=[]
                    for l in d["direct"]:
                        a={k:sum(float(fac)*actions_at_target(l,c)[k] for c,fac in factors.items()) for k in ("FX","FY","FZ","MX","MY","MZ")}
                        if any(abs(a[k])>1e-8 for k in a if k!="FY"):raise ValueError("Direct nonvertical load not qualified")
                        if a["FY"]>1e-8 and l.interface_kind!="anchor":raise ValueError("Direct uplift requires declared anchorage")
                        points.append((d["L"]*l.station_ratio,-a["FY"]))
                    d["points"]=points
                    d["weight"]=s.unit_weight_kn_m3*s.width_m*s.depth_m*(factors.get("D",0.)+factors.get("H",0.)) if model.metadata.get("include_self_weight",True) else 0.
                coarse,_,_=_multi_mech(inputs,kf,pf,1)
                fine,u,q=_multi_mech(inputs,kf,pf,2)
                disp=d0.copy();disp[si]=-u;disp[free]+=X@u
                rx=K@disp-p
                if not np.allclose(rx[si],q,rtol=1e-6,atol=1e-6):raise ValueError("Frame / sleeper interface action mismatch")
                residual=float(max(abs(rx[free]),default=0.))
                if residual>1e-6*max(1.,max(abs(p))):raise ValueError("Recovered frame free-coordinate equilibrium failure")
                load=p.copy();load[fixed]+=rx[fixed];vectors=load.reshape(-1,6);xyz=np.array([[n.X,n.Y,n.Z] for n in node_order])
                fbal=vectors[:,:3].sum(axis=0);mbal=(vectors[:,3:]+np.cross(xyz,vectors[:,:3])).sum(axis=0)
                scale=max(1.,float(np.sum(abs(p))))
                if max(abs(fbal))>1e-6*scale or max(abs(mbal))>1e-6*scale*max(1.,float(np.max(abs(xyz)))):raise ValueError("Recovered frame global equilibrium failure")
                coupled_ends={}
                for mid,mem in fe.members.items():
                    if len(mem.sub_members)!=1:raise ValueError("Coupled end recovery requires the canonical one-edge member")
                    sub=next(iter(mem.sub_members.values()))
                    gd=np.r_[disp[6*sub.i_node.ID:6*sub.i_node.ID+6],disp[6*sub.j_node.ID:6*sub.j_node.ID+6]]
                    ld=sub.T()@gd;end=(sub.ke()@ld+np.asarray(sub.fer(name)).ravel())
                    coupled_ends[mid]=end.tolist()
                staged={}
                for d in inputs:
                    sid=d["s"].id;ss=d["ss"];j=d["seat_slice"];f=fine[sid];c=coarse[sid]
                    comparisons={}
                    for k in ("max_abs_moment_knm","max_abs_shear_kn","max_abs_settlement_m","max_pressure_kpa"):
                        comparisons[k]=abs(f[k]-c[k])/max(abs(f[k]),abs(c[k]),1e-8)
                    for k in ("seat_settlement_m","seat_force_down_kn"):
                        a,b=np.array(f[k]),np.array(c[k]);comparisons[k]=float(np.max(abs(a-b))/max(np.max(abs(a)),np.max(abs(b)),1e-8))
                    direction=seat_mesh_direction(c["seat_force_down_kn"],f["seat_force_down_kn"],[r["support_id"] for r in ss["supports"]])
                    staged[sid]={"status":"REVIEW_MESH_CONVERGED" if max(comparisons.values())<=.02 and not any(v["status"]=="MESH_SENSITIVE" for v in direction) else "REVIEW_REFINE_MESH",
                        "seat_mesh_direction":direction,
                        "rigid_frame_seat_force_down_kn":pf[j].tolist(),"seat_ids":[r["support_id"] for r in ss["supports"]],
                        "mesh_relative_differences":comparisons,"coarse":c,"fine":f,
                        "member_local_end_actions":coupled_ends,"member_end_action_basis":"Local nodal member-end forces [Fx,Fy,Fz,Mx,My,Mz] i then j; not cut actions.",
                        "frame_nodes_m_rad":{n.name:disp[6*n.ID:6*n.ID+6].tolist() for n in node_order},
                        "frame_support_reactions_kn_knm":{sp.id:rx[6*fe.nodes[sp.port_id].ID:6*fe.nodes[sp.port_id].ID+6].tolist() for sp in model.supports},
                        "frame_free_residual":residual,"frame_force_residual_xyz_kn":fbal.tolist(),"frame_moment_residual_xyz_knm":mbal.tolist(),
                        "tension_seat_ids":[r["support_id"] for r,v,dr in zip(ss["supports"],q[j],direction) if v<-1e-8 or dr["coarse_direction"]=="TENSION"]}
                if any(c["status"]!="REVIEW_MESH_CONVERGED" for c in staged.values()):
                    for c in staged.values():c["status"]="REVIEW_REFINE_MESH"
                for sid,c in staged.items():cases[sid][name]=c
            except (ValueError,np.linalg.LinAlgError) as exc:
                for sid in reviews:cases[sid][name]={"status":"HOLD","reason":str(exc)}
        return {d["s"].id:{"schema":SCHEMA,"scope":SCOPE,"status":"REVIEW_ONLY" if cases[d["s"].id] and all(c["status"]=="REVIEW_MESH_CONVERGED" for c in cases[d["s"].id].values()) else "HOLD_OR_REFINE",
                      "source":reviews[d["s"].id]["source"],"snapshot":d["ss"],"effective_ei_knm2":d["EI"],"frame_condensed_stiffness_kn_m":kf.tolist(),
                      "global_seat_order":[r["support_id"] for r in all_supports],"simultaneous_sleeper_ids":[x["s"].id for x in inputs],"cases":cases[d["s"].id],
                      "code_check_status":"NOT_EVALUATED","warning":"Vertical displacement compatibility and mutual frame/soil response only. Remaining restraints are independent paths. Bilateral seat tension requires actual anchorage qualification. Original rigid frame results and one-way checks are SEPARATE; no coupled code resistance, continuous member envelopes, lateral soil or construction approval."} for d in inputs}
    except (ValueError,TypeError,KeyError,AttributeError,StopIteration,RuntimeError,np.linalg.LinAlgError) as exc:
        backend = {"backend": "rust"} if soil_solve is not None else {}
        return {sid: {**_hold(str(exc), cases[sid]), **backend} for sid in reviews}


def _assess_rust(model, fe, combos, inputs, supports, reviews, cases, soil_solve):
    from core.pynite_rust import _lower_frame
    from core.workbench_rust_soil import coupled_case

    frame = _lower_frame(fe, None)
    joint_ids = {r["port_id"]: fe.nodes[r["port_id"]].ID + 1 for r in supports}
    if len(joint_ids) != len(supports) or any(not fe.nodes[pid].support_DY for pid in joint_ids):
        raise ValueError("Rust simultaneous study requires a unique rigid-reference DY joint at each seat")
    links = [
        {"seat_id": r["support_id"], "frame_joint_id": joint_ids[r["port_id"]],
         "sleeper_index": index, "sleeper_x_m": x}
        for index, d in enumerate(inputs) for r, x in zip(d["ss"]["supports"], d["seats"])
    ]
    coarse_h = min(d["L"] / d["mesh"] for d in inputs)
    if coarse_h < 0.04 or sum(math.ceil(2 * d["L"] / coarse_h) + len(d["seats"]) + 1
                              for d in inputs) * 2 > 720:
        raise ValueError("Rust simultaneous study requires a coarse mesh length of at least 40 mm and at most 720 sleeper coordinates")
    for name, factors in combos.items():
        try:
            if any(abs(sum(float(fac)*actions_at_target(load, case)[direction]
                           for case, fac in factors.items())) > 1e-8
                   for d in inputs for load in d["direct"]
                   for direction in ("FX", "FY", "FZ", "MX", "MY", "MZ")):
                raise ValueError("Rust simultaneous sleeper study requires all active vertical loads through frame seats or sleeper self-weight")
            meshes = coupled_case(soil_solve, frame, inputs, links, name, factors,
                                  model.metadata.get("include_self_weight", True), coarse_h * (1 + 1e-10))
            staged = {}
            for d, coarse, fine in zip(inputs, meshes["coarse"], meshes["fine"]):
                seats = d["ss"]["supports"]
                ids = [r["support_id"] for r in seats]
                comparisons = {}
                for key in ("max_abs_moment_knm", "max_abs_shear_kn", "max_abs_settlement_m", "max_pressure_kpa"):
                    a, b = coarse[key], fine[key]
                    comparisons[key] = abs(a-b) / max(abs(a), abs(b), 1e-8)
                for key in ("seat_settlement_m", "seat_force_down_kn"):
                    a, b = np.array(coarse[key]), np.array(fine[key])
                    comparisons[key] = float(np.max(abs(a-b)) / max(np.max(abs(a)), np.max(abs(b)), 1e-8))
                direction = seat_mesh_direction(coarse["seat_force_down_kn"], fine["seat_force_down_kn"], ids)
                needs_refine = max(comparisons.values()) > .02 or any(r["status"] == "MESH_SENSITIVE" for r in direction)
                staged[d["s"].id] = {
                    "status": "REVIEW_REFINE_MESH" if needs_refine else "REVIEW_MESH_CONVERGED",
                    "seat_mesh_direction": direction,
                    "rigid_frame_seat_force_down_kn": [float(fe.nodes[r["port_id"]].RxnFY[name]) for r in seats],
                    "seat_ids": ids, "coarse": coarse, "fine": fine, "mesh_relative_differences": comparisons,
                    **meshes["frame"],
                    "tension_seat_ids": [r["seat_id"] for r in direction
                                         if r["fine_kn"] < -1e-8 or r["coarse_direction"] == "TENSION"],
                }
            if any(c["status"] != "REVIEW_MESH_CONVERGED" for c in staged.values()):
                for c in staged.values():
                    c["status"] = "REVIEW_REFINE_MESH"
            for sid, c in staged.items():
                cases[sid][name] = c
        except (ValueError, TypeError, KeyError) as exc:
            for sid in reviews:
                cases[sid][name] = {"status": "HOLD", "reason": str(exc)}

    return {
        d["s"].id: {
            "schema": SCHEMA, "scope": SCOPE, "backend": "rust",
            "status": "REVIEW_ONLY" if cases[d["s"].id] and all(c["status"] == "REVIEW_MESH_CONVERGED"
                              for c in cases[d["s"].id].values()) else "HOLD_OR_REFINE",
            "source": reviews[d["s"].id]["source"], "snapshot": d["ss"], "effective_ei_knm2": d["EI"],
            "global_seat_order": [r["support_id"] for r in supports],
            "simultaneous_sleeper_ids": [row["s"].id for row in inputs], "cases": cases[d["s"].id],
            "code_check_status": "NOT_EVALUATED",
            "warning": "Rust first-order vertical contact review. Independent restraint paths and bilateral seat anchorage require qualification.",
        }
        for d in inputs
    }
