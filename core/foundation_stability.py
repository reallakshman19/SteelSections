"""R19: source-bound discrete contact stability / friction-wrench diagnostic.

No lateral stiffness or slip displacement is solved, no soil strength is inferred
from k, and no separate frame restraint action is silently transferred.  A
static admissible friction allocation is a mathematical witness, not an actual
traction solution; failure is reported ONLY for a violated necessary bound or
an explicit, independently confirmed contact-area criterion.  No generic FS.
"""
from __future__ import annotations
import math
from core.foundation_resistance import _num, _signed, _ref, _hold, trench_basis_snapshot
from core.workbench_sleeper_transfer import _equal
from core.workbench_actions import actions_at_target

SCHEMA="steel-sections/foundation-stability-review/v1"
TOL=1e-8


def vec(v,name):
    if not isinstance(v,(list,tuple)) or len(v)!=3:raise ValueError(f"Explicit three-component {name} required")
    return [_signed(x,name) for x in v]


def cross(a,b):return [a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]]


def transport(force,moment,origin,centroid):
    """External applied wrench, same force; M_c=M_o+(o-c) cross F."""
    f,m,o,c=[vec(v,n) for v,n in ((force,"force"),(moment,"moment"),(origin,"source datum"),(centroid,"contact centre"))]
    return f,[m[i]+v for i,v in enumerate(cross([a-b for a,b in zip(o,c)],f))]


def _close(a,b,scale):return abs(a-b)<=1e-6*max(1.,scale)


def _ratio(d,c):return d/c if c>0. else None


def contact_result(points,footprint):
    """Actual nodal forces and tributary areas, horizontal model-plane X/Z.

    Points carry coordinates relative to declared base centroid; ground
    compression positive; no extrapolated pressure, no inferred continuum.
    """
    if not points:raise ValueError("Complete native compression contact points required")
    half_l,half_w,axis=footprint
    half_l=_num(half_l,"contact longitudinal half extent",strict=True);half_w=_num(half_w,"contact transverse half extent",strict=True)
    u,v=axis
    if not _close(math.hypot(u,v),1,1):raise ValueError("Invalid contact axes")
    rows=[];ids=set()
    for p in points:
        name=p["id"];x,z=[_signed(p[k],k) for k in ("x_m","z_m")]
        n=_signed(p["normal_kn"],"normal force");a=_num(p["area_m2"],"tributary contact area",strict=True)
        if name in ids or n < -TOL:raise ValueError("Duplicate point or tensile ground reaction")
        if abs(x*u+z*v)>half_l+TOL or abs(-x*v+z*u)>half_w+TOL:raise ValueError("Contact point outside declared footprint")
        ids.add(name);n=max(0.,n);rows.append(dict(id=name,x_m=x,z_m=z,normal_kn=n,area_m2=a))
    N=math.fsum(p["normal_kn"] for p in rows);A=math.fsum(p["area_m2"] for p in rows)
    if not _close(A,4*half_l*half_w,4*half_l*half_w):raise ValueError("Native tributary area does not close to footprint")
    if N<=TOL:raise ValueError("No positive native soil compression")
    sx=math.fsum(p["normal_kn"]*p["x_m"] for p in rows);sz=math.fsum(p["normal_kn"]*p["z_m"] for p in rows)
    cx,cz=sx/N,sz/N;el=cx*u+cz*v;et=-cx*v+cz*u
    # Active contact area is a discrete tributary surrogate, not an exact polygon.
    area=math.fsum(p["area_m2"] for p in rows if p["normal_kn"]>TOL)
    return dict(normal_kn=N,pressure_centroid_xz_m=[cx,cz],pressure_first_moment_xz_knm=[sx,sz],
        reaction_moment_about_centroid_xyz_knm=[-sz,0.,sx],centroid_in_plane_axis_m=[el,et],
        centroid_to_footprint_edge_m=[half_l-abs(el),half_w-abs(et)],
        tributary_contact_area_m2=area,tributary_total_area_m2=A,contact_fraction=area/A,
        lifted_or_touchdown_count=sum(p["normal_kn"]<=TOL for p in rows),compression_node_count=sum(p["normal_kn"]>TOL for p in rows),
        peak_nodal_pressure_kpa=max(p["normal_kn"]/p["area_m2"] for p in rows),points=rows)


def friction_witness(contact,force_xz,target_my,coeff):
    """Balance target reaction F_x,F_z and M_y on fixed native normals.

    Translation proportional to normal; pure yaw correction proportional to
    normal and perpendicular radius from pressure centroid.  When feasible,
    it proves a discrete static allocation exists within local friction disks.
    Otherwise do NOT call failure unless a necessary bound is exceeded.
    """
    fx,fz=(_signed(i,"horizontal reaction target") for i in force_xz);my=_signed(target_my,"yaw target")
    coeff=_num(coeff,"effective friction coefficient",strict=True)
    if coeff>1:raise ValueError("Effective friction coefficient outside scope")
    rows=contact["points"];N=contact["normal_kn"];cx,cz=contact["pressure_centroid_xz_m"]
    H=math.hypot(fx,fz);C=coeff*N
    # Turning about the pressure centroid, not about arbitrary model origin.
    residual_yaw=my-(cz*fx-cx*fz)
    upper_yaw=coeff*math.fsum(p["normal_kn"]*math.hypot(p["x_m"]-cx,p["z_m"]-cz) for p in rows)
    J=math.fsum(p["normal_kn"]*((p["x_m"]-cx)**2+(p["z_m"]-cz)**2) for p in rows)
    exceeds=[]
    if H>C+TOL*max(1.,H,C):exceeds.append("NET_TRANSLATIONAL_UPPER_BOUND")
    if abs(residual_yaw)>upper_yaw+TOL*max(1.,abs(residual_yaw),upper_yaw):exceeds.append("YAW_UPPER_BOUND_ABOUT_PRESSURE_CENTROID")
    # Stronger necessary combined bound from virtual-work dual witnesses.
    # Any hypothetical local friction allocation must supply no more work than
    # the sum of local disk support functions for the same rigid virtual twist.
    radius=max(math.hypot(p["x_m"]-cx,p["z_m"]-cz) for p in rows)
    worst_dual=None
    if radius>TOL:
        for k in range(16):
            vx,vz=math.cos(k*math.pi/8),math.sin(k*math.pi/8)
            for w in (-4.,-2.,-1.,-.5,-.25,.25,.5,1.,2.,4.):
                omega=w/radius
                demand=abs(vx*fx+vz*fz+omega*residual_yaw)
                bound=coeff*math.fsum(p["normal_kn"]*math.hypot(vx+omega*(p["z_m"]-cz),vz-omega*(p["x_m"]-cx)) for p in rows)
                ratio=_ratio(demand,bound)
                if worst_dual is None or (ratio or 0)>(worst_dual["ratio"] or 0):
                    worst_dual=dict(virtual_translation_xz=[vx,vz],virtual_yaw_per_m=omega,demand_work_kn=demand,upper_work_kn=bound,ratio=ratio)
                if demand>bound+TOL*max(1.,demand,bound) and "COMBINED_VIRTUAL_WORK_UPPER_BOUND" not in exceeds:exceeds.append("COMBINED_VIRTUAL_WORK_UPPER_BOUND")
    out=dict(method="NECESSARY_RESULTANT_AND_VIRTUAL_WORK_BOUNDS_PLUS_STATIC_LOCAL_FRICTION_WITNESS",target_reaction_xz_kn=[fx,fz],target_yaw_knm=my,
             translation_demand_kn=H,translation_upper_kn=C,translation_upper_ratio=_ratio(H,C),
             yaw_demand_about_pressure_centroid_knm=residual_yaw,yaw_upper_knm=upper_yaw,yaw_upper_ratio=_ratio(abs(residual_yaw),upper_yaw),
             exceeded_necessary_bounds=exceeds,governing_sampled_virtual_work_bound=worst_dual,engineering_qualified=False)
    if exceeds:
        translation="NET_TRANSLATIONAL_UPPER_BOUND" in exceeds
        return dict(out,status="FAIL_NECESSARY_FRICTION_BOUND",failure_scope="NET_TRANSLATION_FOR_DECLARED_NORMAL_FORCE_AND_FRICTION" if translation else "DISCRETE_FIXED_NORMALS_AND_POINT_LEVER_ARMS_ONLY",physical_yaw_or_combined_capacity_qualified=False,
                    reason="No static local friction allocation balances the declared wrench in this discrete point model; yaw/combined bounds do not bound unmodelled physical footprint traction" if not translation else "Net translation exceeds the total declared friction limit for current model compression; scoped screen only",witness=None)
    if J<=TOL*max(1.,N) and abs(residual_yaw)>TOL:return dict(out,status="NOT_EVALUATED",reason="Insufficient separated pressure lever arms for numerical yaw witness",witness=None)
    lam=residual_yaw/J if J>TOL*max(1.,N) else 0.
    alloc=[]
    for p in rows:
        n=p["normal_kn"];dx,dz=p["x_m"]-cx,p["z_m"]-cz
        tx=n*(fx/N+lam*dz);tz=n*(fz/N-lam*dx);cap=coeff*n;d=math.hypot(tx,tz)
        alloc.append({**p,"trial_reaction_xz_kn":[tx,tz],"friction_limit_kn":cap,"trial_demand_kn":d,"trial_ur":_ratio(d,cap)})
    R=[math.fsum(r["trial_reaction_xz_kn"][i] for r in alloc) for i in (0,1)];M=math.fsum(r["z_m"]*r["trial_reaction_xz_kn"][0]-r["x_m"]*r["trial_reaction_xz_kn"][1] for r in alloc)
    if not (_close(R[0],fx,H) and _close(R[1],fz,H) and _close(M,my,max(abs(my),upper_yaw))):raise ValueError("Local friction witness wrench residual failed")
    # A tiny floating error is allowed on the check, but its signed numerical UR is retained.
    maximum=max((r for r in alloc if r["trial_ur"] is not None),key=lambda r:r["trial_ur"],default=None)
    admissible=all(r["trial_demand_kn"]<=r["friction_limit_kn"]+TOL*max(1.,r["friction_limit_kn"]) for r in alloc)
    witness=dict(admissible=admissible,trial_reaction_xz_kn=R,trial_yaw_knm=M,residual_xyz=[R[0]-fx,R[1]-fz,M-my],max_trial_ur=maximum["trial_ur"] if maximum else None,governing_point=maximum,points=alloc)
    return dict(out,status="REVIEW_STATIC_ADMISSIBLE_ONLY" if admissible else "NOT_EVALUATED",reason="Mathematically feasible friction wrench, not solved traction/slip" if admissible else "Constructed witness exceeds a local disk; other admissible allocations may exist, no failure inferred",witness=witness)


def _declaration(d,level,case,kind):
    if not isinstance(d,dict) or d.get("confirmed") is not True or d.get("schema")!=SCHEMA or d.get("case_name")!=case or d.get("level")!=level:raise ValueError("Exact confirmed named-case and load-level stability declaration required")
    if d.get("vertical_basis_confirmed") is not True or d.get("horizontal_path_confirmed") is not True:raise ValueError("Confirm all concurrent vertical/contact actions and independently reviewed horizontal path")
    src=_ref(d.get("source"),"project geotech/contact source");ref=_ref(d.get("action_reference"),"same-case horizontal action and reference datum")
    mu=_num(d.get("mu"),"project friction coefficient",strict=True)
    if mu>1:raise ValueError("Friction coefficient outside 0<mu<=1 scope")
    if level=="SLS" and d.get("resistance_level")=="ALLOWABLE_SERVICE":fac=_num(d.get("factor"),"service FS",minimum=1);eff=mu/fac
    elif level=="ULS" and d.get("resistance_level")=="FACTORED_STRENGTH":fac=_num(d.get("factor"),"strength phi",strict=True);eff=mu*fac
    else:raise ValueError("Explicit matching service/strength friction factor basis required")
    if eff>1 or level=="ULS" and fac>1:raise ValueError("Strength phi must be <=1")
    expected="EXTERNAL_WRENCH_NO_FRAME_REALLOCATION" if kind=="sleeper" else "SHELL_HORIZONTAL_ANCHOR_REPLACEMENT_ONLY"
    if d.get("action_basis")!=expected:raise ValueError("No automatic frame reaction reallocation or omitted alternate lateral path")
    limit=d.get("minimum_contact_fraction")
    if limit is not None:
        limit=_num(limit,"minimum tributary contact fraction",strict=True)
        if limit>1:raise ValueError("Minimum tributary contact fraction must be <=1")
        _ref(d.get("contact_limit_reference"),"discrete contact fraction criterion")
    return dict(source=src,action_reference=ref,mu=mu,factor=fac,effective_mu=eff,resistance_level=d["resistance_level"],minimum_contact_fraction=limit,contact_limit_reference=d.get("contact_limit_reference"))


def _mesh_checks(contact,external_f,external_m,basis):
    # The external wrench is already at the model contact centroid, global Y up.
    fr=friction_witness(contact,[-external_f[0],-external_f[2]],-external_m[1],basis["effective_mu"])
    lim=basis["minimum_contact_fraction"]
    if lim is None:area=_hold("No explicit project minimum discrete contact fraction criterion")
    else:
        actual=contact["contact_fraction"];area=dict(status="FAIL_CONTACT_FRACTION" if actual+TOL<lim else "REVIEW_CONTACT_FRACTION",actual=actual,minimum=lim,source=basis["contact_limit_reference"],engineering_qualified=False)
    return dict(contact=contact,friction=fr,contact_criterion=area)


def _failed_families(mesh):
    failed=set()
    # A failed yaw/combined bound on point normals (especially the strip
    # centreline) does NOT bound the physical footprint friction wrench.
    # Only a net translation necessary inequality or an explicit discrete
    # contact criterion can propagate a bounded model failure.
    if "NET_TRANSLATIONAL_UPPER_BOUND" in mesh["friction"].get("exceeded_necessary_bounds",[]):failed.add("friction_translation")
    if mesh["contact_criterion"]["status"].startswith("FAIL"):failed.add("contact_criterion")
    return failed


def _state(mesh):
    st=[mesh["friction"]["status"],mesh["contact_criterion"]["status"]]
    if _failed_families(mesh):return "FAIL_BOUNDED_SCREEN"
    if st[0]=="FAIL_NECESSARY_FRICTION_BOUND":return "REVIEW_DISCRETE_WRENCH_INFEASIBLE"
    if "NOT_EVALUATED" in st:return "REVIEW_INCOMPLETE"
    return "REVIEW_ONLY"


def _strip_contact(sleeper,mesh,factors,model,snapshot):
    a,b=vec(sleeper.p1_xyz_m,"sleeper start"),vec(sleeper.p2_xyz_m,"sleeper end")
    L=math.dist(a,b);u,v=(b[0]-a[0])/L,(b[2]-a[2])/L
    xs=mesh["station_m"];rs=mesh["ground_reaction_kn"]
    if len(xs)!=len(rs) or len(xs)<2 or abs(xs[0])>TOL or abs(xs[-1]-L)>TOL or any(x>=y for x,y in zip(xs,xs[1:])):raise ValueError("Native strip station coverage incomplete")
    dx=[y-x for x,y in zip(xs,xs[1:])];areas=[dx[0]/2]+[(x+y)/2 for x,y in zip(dx,dx[1:])]+[dx[-1]/2]
    pts=[dict(id=f"station:{i}",x_m=(x-L/2)*u,z_m=(x-L/2)*v,normal_kn=n,area_m2=A*sleeper.width_m) for i,(x,n,A) in enumerate(zip(xs,rs,areas))]
    contact=contact_result(pts,(L/2,sleeper.width_m/2,(u,v)))
    # Independent exact signed first-moment reconstruction: every actual seat,
    # original explicit direct vertical loads, and opted-in self-weight.
    supports=snapshot["supports"];seats=mesh["seat_force_down_kn"]
    if len(supports)!=len(seats):raise ValueError("Native seat identities/forces incomplete")
    loads=[(L*p["station_ratio"],float(q)) for p,q in zip(supports,seats)]
    for l in model.interface_loads:
        if l.target_type!="sleeper" or l.target_id!=sleeper.id:continue
        w={k:sum(float(fac)*actions_at_target(l,c)[k] for c,fac in factors.items()) for k in ("FX","FY","FZ","MX","MY","MZ")}
        if any(abs(w[k])>TOL for k in w if k!="FY"):raise ValueError("Direct nonvertical action cannot be reconstructed as vertical soil demand")
        loads.append((L*l.station_ratio,-w["FY"]))
    if model.metadata.get("include_self_weight",True):loads.append((L/2,sleeper.unit_weight_kn_m3*sleeper.width_m*sleeper.depth_m*L*(factors.get("D",0.)+factors.get("H",0.))))
    expected_N=math.fsum(p for _,p in loads);expected_Q=math.fsum((x-L/2)*p for x,p in loads)
    actual_Q=contact["pressure_first_moment_xz_knm"][0]*u+contact["pressure_first_moment_xz_knm"][1]*v
    scale=math.fsum(abs(p) for _,p in loads)
    if not (_close(expected_N,contact["normal_kn"],scale) and _close(expected_Q,actual_Q,scale*L)):raise ValueError("Actual strip normal force or overturning moment does not close to explicit concurrent loads")
    contact.update(vertical_action_force_kn=expected_N,vertical_pressure_first_moment_longitudinal_knm=expected_Q,vertical_balance_residual_kn_knm=[contact["normal_kn"]-expected_N,actual_Q-expected_Q],
                   overturning_scope="LONGITUDINAL_VERTICAL_STRIP_ONLY; TRANSVERSE CONTACT AND ROLL NOT SOLVED",geometry_scope="LINE_CENTRE_NODAL_CONTACT; TRIBUTARY FULL WIDTH IS A MODEL SURROGATE")
    return contact


def assess_coupled_stability(model,studies,uls,sls,coverage):
    if not studies:return
    reviews=model.metadata.get("foundation_stability_reviews",{})
    if not isinstance(reviews,dict):return
    for sid,study in studies.items():
        d=reviews.get(sid)
        if d is None:continue
        def held(reason):return dict(schema=SCHEMA,status="NOT_EVALUATED",reason=reason,cases={},engineering_qualified=False)
        if study.get("backend") == "rust":
            study["foundation_stability"] = held("Rust coupled sleeper response is qualified for soil contact review only")
            continue
        basis_id=study.get("resistance_study_basis_sha256");groups=study.get("resistance_case_groups",{})
        if not basis_id or not isinstance(d,dict) or d.get("schema")!=SCHEMA or d.get("confirmed") is not True or d.get("study_basis_sha256")!=basis_id:
            study["foundation_stability"]=held("Stale or unconfirmed stability source basis; solve exact named cases and rebind");continue
        s=next((v for v in model.sleepers if v.id==sid),None);cases={}
        for name,case in study.get("cases",{}).items():
            rec=d.get("cases",{}).get(name) if isinstance(d.get("cases"),dict) else None
            if not isinstance(rec,dict):continue
            try:
                level=groups.get(name)
                if case.get("status")!="REVIEW_MESH_CONVERGED" or level not in ("SLS","ULS") or str(coverage.get("design_basis_status","")).startswith("HOLD_"):raise ValueError("Current mesh-converged, unambiguous source-qualified named case required")
                b=_declaration(rec,level,name,"sleeper")
                y=_signed(rec.get("ground_y_m"),"reviewed physical ground plane elevation")
                if y>min(s.p1_xyz_m[1],s.p2_xyz_m[1])+TOL or y<min(s.p1_xyz_m[1],s.p2_xyz_m[1])-s.depth_m-TOL:raise ValueError("Declared ground plane outside physical sleeper depth relative to seat centreline")
                c=[(s.p1_xyz_m[0]+s.p2_xyz_m[0])/2,y,(s.p1_xyz_m[2]+s.p2_xyz_m[2])/2]
                e=rec.get("external_wrench",{});force,mom=transport(e.get("force_kn"),e.get("moment_knm"),e.get("xyz_m"),c)
                if abs(force[1])>TOL or abs(mom[0])>TOL or abs(mom[2])>TOL:raise ValueError("Unmodelled added vertical action or pitch/roll overturning moment: cannot reuse current vertical soil pressures")
                factors=(uls if level=="ULS" else sls)[name]
                rows={k:_mesh_checks(_strip_contact(s,case[k],factors,model,study["snapshot"]),force,mom,b) for k in ("coarse","fine")}
                states=[_state(v) for v in rows.values()]
                # Require the SAME failed limit family on both meshes; a
                # crossing or different failed family remains mesh-sensitive.
                failed_families=[_failed_families(row) for row in rows.values()]
                common_failed=sorted(set.intersection(*failed_families))
                status="FAIL_BOUNDED_SCREEN" if common_failed else "REVIEW_REFINE_MESH" if "FAIL_BOUNDED_SCREEN" in states else "REVIEW_DISCRETE_WRENCH_INFEASIBLE" if "REVIEW_DISCRETE_WRENCH_INFEASIBLE" in states else "REVIEW_INCOMPLETE" if "REVIEW_INCOMPLETE" in states else "REVIEW_ONLY"
                cases[name]=dict(schema=SCHEMA,status=status,level=level,base_centroid_xyz_m=c,declared_external_wrench=e,external_force_kn=force,external_moment_about_base_centroid_knm=mom,basis=b,meshes=rows,common_failed_limit_families=common_failed,engineering_qualified=False,
                                  warning="Centreline-only conservative friction allocation; discrete yaw/combined infeasibility does not establish physical width traction failure. No transverse normal distribution, actual tractions, slip, lateral deformation, or general overturning resistance. Remaining frame restraints separate; no solver feedback.")
            except (ValueError,KeyError,TypeError,AttributeError,ArithmeticError) as exc:cases[name]=_hold(str(exc))
        states=[v["status"] for v in cases.values()]
        study["foundation_stability"]=dict(schema=SCHEMA,status="FAIL_BOUNDED_SCREEN" if "FAIL_BOUNDED_SCREEN" in states else "REVIEW_DISCRETE_WRENCH_INFEASIBLE" if "REVIEW_DISCRETE_WRENCH_INFEASIBLE" in states else "REVIEW_ONLY" if states and all(st=="REVIEW_ONLY" for st in states) else "REVIEW_INCOMPLETE",study_basis_sha256=basis_id,cases=cases,engineering_qualified=False)


def assess_trench_stability(result,d):
    try:
        g,sh=result["inputs"]["geometry"],result["inputs"]["shell"];f=result["load_basis"];level={"SERVICE":"SLS","STRENGTH":"ULS"}.get(f["level"])
        if level is None or not isinstance(d,dict) or not _equal(d.get("basis_snapshot"),trench_basis_snapshot(g,sh)):raise ValueError("Stale shell geometry/support/load source binding; rebind current exact case")
        if result["supports"]["mode"]!="WINKLER_COMPRESSION_ONLY" or result["equilibrium"]["status"]!="PASS":raise ValueError("Actual equilibrium-qualified compression-only shell required")
        basis=_declaration(d,level,f["named_case"],"trench")
        xyz={n["id"]:vec(n["xyz_m"],"node position") for n in result["nodes"]};contact=result["soil_contact"]
        p=[xyz[v["node"]] for v in contact];xmin,xmax=min(x[0] for x in p),max(x[0] for x in p);zmin,zmax=min(x[2] for x in p),max(x[2] for x in p);y=p[0][1]
        if any(abs(x[1]-y)>TOL for x in p):raise ValueError("Native model contact plane not horizontal")
        c=[(xmin+xmax)/2,y,(zmin+zmax)/2]
        points=[dict(id=v["node"],x_m=xyz[v["node"]][0]-c[0],z_m=xyz[v["node"]][2]-c[2],normal_kn=v["reaction_kn"],area_m2=v["area_m2"]) for v in contact]
        r=contact_result(points,((xmax-xmin)/2,(zmax-zmin)/2,(1.,0.)))
        F,M=transport(f["applied_force_kn"],f["applied_moment_about_origin_knm"],[0,0,0],c)
        # Verify actual normal reactions close applied force and BOTH tilt moments.
        C=r["reaction_moment_about_centroid_xyz_knm"];scale=max(r["normal_kn"],math.hypot(F[0],F[2]),abs(F[1]));ls=max(xmax-xmin,zmax-zmin,g["wall_height_m"])
        if not all((_close(F[1]+r["normal_kn"],0,scale),_close(M[0]+C[0],0,scale*ls),_close(M[2]+C[2],0,scale*ls))):raise ValueError("Actual contact force/overturning moment does not balance same-case applied action at base model plane")
        # Reference-anchor wrench must be purely horizontal in that same plane.
        horizontal=[0.,0.,0.];hm=[0.,0.,0.];normal_ids={v["node"] for v in contact};reaction_ids=set()
        for q in result["signed_reactions"]:
            if q["id"] in reaction_ids:raise ValueError("Duplicate native reaction identity")
            reaction_ids.add(q["id"]);p=vec(q["xyz_m"],"reaction datum");R=vec(q["force_kn"],"support force");RM=vec(q["moment_knm"],"support moment")
            if q["id"] not in normal_ids and abs(R[1])>TOL:raise ValueError("Other vertical reaction path unqualified")
            _,mm=transport([R[0],0.,R[2]],RM,p,c)
            for i in range(3):horizontal[i]+=[R[0],0.,R[2]][i];hm[i]+=mm[i]
        if not all(_close(v,0,scale*ls) for v in (hm[0],hm[2],M[1]+hm[1])) or not all(_close(F[i]+horizontal[i],0,scale) for i in (0,2)):raise ValueError("Idealized reference-anchor wrench not a pure horizontal model-plane replacement")
        r.update(vertical_balance_residual_kn_knm=[F[1]+r["normal_kn"],M[0]+C[0],M[2]+C[2]],overturning_scope="ACTUAL_SAME_CASE_NATIVE_BIAXIAL_VERTICAL_CONTACT_EQUILIBRIUM_ONLY",geometry_scope="SHELL_MIDSURFACE_MODEL_CONTACT_PLANE; PHYSICAL UNDERSIDE OFFSET NOT INFERRED")
        checks=_mesh_checks(r,F,M,basis);state=_state(checks)
        return dict(schema=SCHEMA,status=state if state=="FAIL_BOUNDED_SCREEN" else "REVIEW_SINGLE_MESH" if state=="REVIEW_ONLY" else state,level=level,case_name=f["named_case"],base_centroid_xyz_m=c,external_force_kn=F,external_moment_about_base_centroid_knm=M,reference_anchor_force_kn=horizontal,reference_anchor_moment_knm=hm,basis=basis,meshes={"current":checks},engineering_qualified=False,warning="Single native shell mesh; refine separately. Friction witness replaces idealized horizontal reference-anchor net wrench only; discrete yaw/combined infeasibility is not whole-footprint traction failure. Not actual tractions, slip, global soil failure or RC approval.")
    except (ValueError,KeyError,TypeError,AttributeError,ArithmeticError) as exc:return _hold(str(exc))


def rigid_pad_geometry_witness(contact,P,M,B,L,center_xz):
    """Read-only exact continuous affine pad pressure integration.

    No added design criterion.  Independent triangle barycentric quadrature
    verifies force and both first moments directly from reported polygon and
    pressure coefficients.  Existing pad force transport, resistance and
    legacy verdict remain untouched.
    """
    try:
        B=_num(B,"pad width",strict=True);L=_num(L,"pad length",strict=True);P=_signed(P,"same-case compression")
        M=vec(M,"same-case underside moment")
        if contact.status!="EQUILIBRIUM":return dict(status="NOT_EVALUATED",reason="No equilibrated positive rigid-pad contact polygon",engineering_qualified=False)
        if P<=0 or len(contact.vertices)<3:raise ValueError("No positive equilibrated contact")
        a,b,d=contact.pressure_coefficients;points=[(x*B/2,z*L/2,max(0.,a+b*x+d*z)) for x,z in contact.vertices]
        N=Qx=Qz=A=0.
        for i in range(1,len(points)-1):
            t=[points[0],points[i],points[i+1]];x,z,q=zip(*t)
            area=abs((x[1]-x[0])*(z[2]-z[0])-(x[2]-x[0])*(z[1]-z[0]))/2
            A+=area;N+=area*sum(q)/3
            Qx+=area*(sum(x)*sum(q)+sum(u*v for u,v in zip(x,q)))/12
            Qz+=area*(sum(z)*sum(q)+sum(u*v for u,v in zip(z,q)))/12
        if N<=0 or not (_close(N,P,P) and _close(Qx,M[2],P*B) and _close(Qz,-M[0],P*L) and _close(A/(B*L)*100,contact.area_pct,100)):raise ValueError("Independent pad pressure polygon force/first-moment/area balance failed")
        x,z=Qx/N,Qz/N
        return dict(status="REVIEW_RIGID_CONTACT_GEOMETRY_ONLY",engineering_qualified=False,normal_kn=N,pressure_centroid_relative_xz_m=[x,z],pressure_centroid_world_xz_m=[center_xz[0]+x,center_xz[1]+z],centroid_to_footprint_edge_m=[B/2-abs(x),L/2-abs(z)],pressure_first_moment_xz_knm=[Qx,Qz],pressure_force_first_moment_residual=[N-P,Qx-M[2],Qz+M[0]],contact_area_m2=A,contact_fraction=A/(B*L),reported_underside_moment_xyz_knm=M,reason="Exact rigid-pad compression geometry only; no inferred geotechnical overturning factor, friction/torsion resistance or soil deformation. Separate source-bearing and code checks unchanged.")
    except (ValueError,TypeError,AttributeError,KeyError,ArithmeticError) as e:return _hold(str(e))
