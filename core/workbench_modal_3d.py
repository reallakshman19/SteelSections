"""Review-only linear spatial modal/response spectrum reference.
Explicit mass register and reviewed project spectra, no automatic code factors.
Lumped translational mass, massless DOFs statically condensed; no rotary or
missing mass correction, no concurrent signed design vectors from peak spectra.
"""
from __future__ import annotations
import math, hashlib, json
import numpy as np
from scipy.linalg import eigh,cho_factor,cho_solve
from core.workbench_shear_3d import prepare,matrices,condense,recover,assemble,gauges,compute_model_hashes
from core.frame_stability import require_positive_stiffness

METHOD="modal_spectrum_3d"
MAX_NODES=180
# Numerical multiplicity test on squared angular frequency. This is not a
# code-specific definition of closely spaced modes or a mode-combination rule.
REPEATED_EIGENVALUE_REL_TOL=1e-10

def repeated_mode_clusters(values,retained):
    values=np.asarray(values,float)
    groups=[];first=0
    for i in range(1,len(values)+1):
        # Compare to first member; adjacent chaining cannot create a false broad cluster.
        if i<len(values) and abs(values[i]-values[first])<=REPEATED_EIGENVALUE_REL_TOL*max(abs(values[i]),abs(values[first])):continue
        if i-first>1:
            groups.append({"first_mode":first+1,"last_mode":i,"retained_count":max(0,min(retained,i)-first),"cutoff_splits_cluster":first<retained<i,"frequency_hz_range":[float(np.sqrt(values[first])/(2*np.pi)),float(np.sqrt(values[i-1])/(2*np.pi))]})
        first=i
    return groups


def cqc(omega,zeta):
    w=np.asarray(omega,float)
    if not np.isfinite(w).all() or np.any(w<=0) or not 0<zeta<1:raise ValueError("CQC requires positive frequencies and 0<damping<1")
    r=w[:,None]/w[None,:]
    rho=8*zeta*zeta*(1+r)*r**1.5/((1-r*r)**2+4*zeta*zeta*r*(1+r)**2)
    rho=(rho+rho.T)/2
    np.fill_diagonal(rho,1.)
    if np.linalg.eigvalsh(rho).min(initial=0)<-1e-9:raise ValueError("CQC correlation matrix not positive semidefinite")
    return rho

def peak(values,rho):
    a=np.asarray(values,float)
    s=np.einsum("i...,ij,j...->...",a,rho,a)
    if np.any(s < -1e-8*np.maximum(1.,np.sum(a*a,axis=0))):raise ValueError("Negative modal combination")
    return np.sqrt(np.maximum(s,0.))

def solve_modal_3d(raw,options):
    if options.get("method")!=METHOD:raise ValueError("Select modal/spectrum candidate")
    cfg=options.get("modal")
    if not isinstance(cfg,dict) or set(cfg)-{"include_steel_mass","additional_masses","source","mode_count","damping_ratio","modal_combination","directional_combination","spectra","participation_target","member_station_masses","formulation"}:raise ValueError("Invalid explicit modal configuration")
    steel=cfg.get("include_steel_mass")
    if type(steel) is not bool:raise ValueError("Explicitly choose steel mass inclusion")
    massrows=cfg.get("additional_masses")
    if not isinstance(massrows,dict):raise ValueError("Provide node additional mass register (kg)")
    formulation=cfg.get("formulation","timoshenko")
    if formulation not in ("timoshenko","euler_bernoulli"):raise ValueError("Select modal Timoshenko or explicit Euler-Bernoulli formulation")
    station_masses=cfg.get("member_station_masses",[])
    if not isinstance(station_masses,list):raise ValueError("Provide member-station mass records")
    station_ids=set();by_member={}
    for row in station_masses:
        if not isinstance(row,dict) or set(row)!={"id","member_id","station_ratio","mass_kg","source"}:
            raise ValueError("Member-station mass requires id, member_id, station_ratio, mass_kg, source")
        i,m,t,w,src=[row[k] for k in ("id","member_id","station_ratio","mass_kg","source")]
        if not isinstance(i,str) or not i.strip() or i in station_ids or not isinstance(m,str) or not m.strip():
            raise ValueError("Unique station mass ID and exact physical member ID required")
        if type(t) not in (float,int) or not math.isfinite(t) or not 0<=t<=1 or type(w) not in (float,int) or not math.isfinite(w) or w<=0:
            raise ValueError("Station ratio in [0,1] and positive finite mass kg required")
        if not isinstance(src,str) or not src.strip():raise ValueError("Station mass requires a source")
        station_ids.add(i);by_member.setdefault(m,[]).append(row)
    source=cfg.get("source")
    if not isinstance(source,str) or not source.strip():raise ValueError("Provide reviewed mass/spectrum basis")
    count=cfg.get("mode_count",12);target=cfg.get("participation_target",.9)
    if type(count) is not int or not 1<=count<=60:raise ValueError("Mode count must be 1–60")
    if type(target) not in (int,float) or not 0<target<=1:raise ValueError("Invalid participation target")
    spectra=cfg.get("spectra",{})
    if not isinstance(spectra,dict) or set(spectra)-{"X","Y","Z"}:raise ValueError("Spectra must be explicit X/Y/Z acceleration curves")
    modecombo=cfg.get("modal_combination","SRSS");dircombo=cfg.get("directional_combination","SRSS")
    if modecombo not in ("SRSS","CQC") or dircombo not in ("SRSS","100/30"):raise ValueError("Select reviewed modal and directional method")
    zeta=cfg.get("damping_ratio")
    if spectra and (type(zeta) not in (int,float) or not 0<zeta<1):raise ValueError("Explicit damping ratio required")
    curves={}
    for direction,rows in spectra.items():
        if not isinstance(rows,list) or len(rows)<2:raise ValueError("Spectrum needs at least two reviewed [period_s, Sa_m_s²] points")
        if any(not isinstance(r,list) or len(r)!=2 or any(type(x) not in (int,float) or not math.isfinite(x) or x<0 for x in r) for r in rows):raise ValueError("Invalid spectrum numeric point")
        arr=np.array(rows,float)
        if np.any(np.diff(arr[:,0])<=0):raise ValueError("Spectrum periods must increase strictly")
        curves[direction]=arr
    opt={k:v for k,v in options.items() if k!="modal"};opt["method"]="linear_shear_3d"
    model,ids,pointarray,elems,props,nodal,fixed,spring,supports,factors=prepare(raw,opt,euler_bernoulli=formulation=="euler_bernoulli")
    if set(by_member)-{e["id"] for e in elems}:raise ValueError("Station mass assigned to unknown physical member")
    sections=__import__("core.workbench_schema",fromlist=["validate_solve_ready"]).validate_solve_ready(model)["sections"]
    if set(massrows)-set(ids):raise ValueError("Mass assigned to unknown node")
    for n,value in massrows.items():
        if type(value) not in (int,float) or not math.isfinite(value) or value<0:raise ValueError("Mass must be finite nonnegative kg")
    if any(np.any(e["rel"][[0,1,2,6,7,8]]) for e in elems):raise ValueError("Modal translational member releases not qualified; rotational full releases supported")
    subdivisions=options.get("subdivisions",2)
    if type(subdivisions) is not int or subdivisions not in (1,2,4,8):raise ValueError("Modal mesh choose 1, 2, 4 or 8")
    points=list(pointarray);mass=[float(massrows.get(n,0)) for n in ids];segments=[]
    station_receipts=[];steel_mass_total=0.
    for e in elems:
        a,b=e["i"],e["j"]
        rows=by_member.get(e["id"],[])
        # Include actual mass seats, not snapped stations or fictitious
        # masses assigned to adjacent joints. Existing uniform mesh unchanged
        # when no station records are provided.
        ts=sorted(set([n/subdivisions for n in range(subdivisions+1)]+[float(r["station_ratio"]) for r in rows]))
        by={0.:a,1.:b};p=props[e["id"]]
        for t in ts[1:-1]:
            by[t]=len(points);points.append((1-t)*points[a]+t*points[b]);mass.append(0.)
        for row in rows:
            idx=by[float(row["station_ratio"])];mass[idx]+=float(row["mass_kg"])
            station_receipts.append({**row,"mesh_node_index":idx,"target_xyz_m":np.asarray(points[idx]).tolist(),
                "original_joint_id":ids[idx] if idx<len(ids) else None})
        for n,(t,v) in enumerate(zip(ts,ts[1:])):
            i,j=by[t],by[v];L=e["L"]*(v-t)
            w=sections[p["section"]].mass_kg_m*L/2 if steel else 0.
            rel=np.r_[e["rel"][:6] if n==0 else [False]*6,e["rel"][6:] if n==len(ts)-2 else [False]*6]
            k=matrices(L,e["E"],e["G"],e["A"],p["J_m4"],e["Iy"],e["Iz"],e["Ay"],e["Az"])
            idx=np.r_[6*i+np.arange(6),6*j+np.arange(6)]
            kc,_,aa,rr,data=condense(k,np.zeros(12),rel)
            segments.append({**e,"i":i,"j":j,"idx":idx,"rel":rel,"k":k,"kc":kc,"rec":(aa,rr,data)})
            mass[i]+=w;mass[j]+=w;steel_mass_total+=2*w
        if len(points)>MAX_NODES:raise ValueError("Modal candidate 180 mesh node limit; reduce subdivisions")
    expected_total=steel_mass_total+sum(massrows.values())+sum(r["mass_kg"] for r in station_masses)
    if not math.isclose(sum(mass),expected_total,rel_tol=1e-12,abs_tol=1e-8):raise ValueError("Modal mass ledger does not close")
    n=6*len(points);spring=np.pad(spring,(0,n-len(spring)))
    P,inactive=gauges(len(points),fixed,spring,segments)
    K=assemble(n,[(e["idx"],e["T"].T@e["kc"]@e["T"]) for e in segments],spring)
    kp=(P.T@K@P).tocsc();require_positive_stiffness(kp,"MODAL STIFFNESS")
    fullmass=np.zeros(n)
    for i,v in enumerate(mass):fullmass[6*i:6*i+3]=v/1000 # kN s²/m
    md=np.asarray(P.power(2).T@fullmass).ravel()
    a=np.flatnonzero(md>0);b=np.flatnonzero(md==0)
    if not len(a):raise ValueError("No nonzero mass on participating translational DOF")
    ka=kp[a,:][:,a].toarray();H=None
    if len(b):
        bb=kp[b,:][:,b].toarray();ba=kp[b,:][:,a].toarray()
        H=cho_solve(cho_factor(bb),ba)
        ka-=ba.T@H
    ka=(ka+ka.T)/2
    # The new EB source-frame option uses the generalized symmetric QR
    # path: on the seat-mass sensitivity fixture, the divide-and-conquer
    # driver produced a 1.106e-7 kNm equilibrium residual versus 1e-7
    # tolerance. QR reduced the residual without weakening the gate.
    # Existing Timoshenko method keeps its previously verified driver.
    vals,phi=eigh(ka,np.diag(md[a]),**({"driver":"gv"} if formulation=="euler_bernoulli" else {}))
    if not np.isfinite(vals).all() or np.any(vals<=0):raise ValueError("Modal stiffness has nonpositive eigenvalues")
    m=min(count,len(vals));clusters=repeated_mode_clusters(vals,m)
    cutoff_split=any(c["cutoff_splits_cluster"] for c in clusters)
    repeated_retained=any(c["retained_count"]>1 for c in clusters)
    modal_basis_dependent=bool(curves and modecombo=="SRSS" and repeated_retained)
    mode_selection={"requested_count":count,"retained_count":m,"available_count":len(vals),"repeated_eigenvalue_relative_tolerance":REPEATED_EIGENVALUE_REL_TOL,"clusters":clusters,"cutoff_complete":not cutoff_split,
       "basis":"Numerical repeated eigenvalues only; a split cluster makes participating mass basis-dependent. SRSS of retained repeated modes is diagnostic; choose reviewed correlation explicitly."}
    vals=vals[:m];phi=phi[:,:m];omega=np.sqrt(vals);period=2*np.pi/omega
    U=np.zeros((kp.shape[0],m));U[a]=phi
    if len(b):U[b]=-H@phi
    U=np.asarray(P@U)
    # Stable sign for display; degenerate modes may rotate in their eigenspace,
    # participation and complete-subspace combinations are the invariant.
    for j in range(m):
        i=int(np.argmax(abs(U[:,j])))
        if U[i,j]<0:U[:,j]*=-1
    orth=U.T@(fullmass[:,None]*U)
    err=np.max(abs(orth-np.eye(m)))
    if err>1e-7:raise ValueError("Modal mass normalization failed")
    participation={};gamma={}
    for d,axis in enumerate("XYZ"):
        r=np.zeros(n);r[d::6]=1
        for k in fixed:r[k]=0
        # All translational coordinates are kept by P except explicit restraints.
        g=U.T@(fullmass*r);total=float(np.sum(fullmass*r*r));gamma[axis]=g
        eff=g*g;fraction=float(np.sum(eff)/total) if total else None
        participation[axis]={"free_mass_kg":total*1000,"effective_mass_kg":(eff*1000).tolist(),
                             "cumulative_fraction":fraction,"target":target,"status":"NO_FREE_MASS" if fraction is None else "HOLD_INCOMPLETE_REPEATED_MODE_CLUSTER" if cutoff_split else "PASS" if fraction>=target-1e-12 else "HOLD_INSUFFICIENT_MASS"}
    rho=cqc(omega,zeta) if spectra and modecombo=="CQC" else np.eye(m)
    bydir={};all_peak=[];base=[]
    # Keep modal shapes and diagnostic participation if cutoff splits a repeated cluster;
    # do not produce spectral peaks from an incomplete modal subspace.
    for axis,curve in (() if cutoff_split else curves.items()):
        if min(period)<curve[0,0] or max(period)>curve[-1,0]:raise ValueError(f"{axis} spectrum outside supplied period coverage; no extrapolation")
        sa=np.interp(period,curve[:,0],curve[:,1]);g=gamma[axis];q=g*sa/vals
        resp=U*q[None,:];peaks=peak(resp.T,rho)
        # mode-shape signs cancel between normalized eigenvector and Gamma.
        base_modes=g*g*sa;bs=float(peak(base_modes,rho))
        modal_forces=fullmass[:,None]*U*(g*sa)[None,:]
        residual=K@resp-modal_forces;react=-spring[:,None]*resp
        for i in fixed:react[i]+=residual[i]
        # Independent static-equivalent six-component equilibrium for EACH
        # signed modal inertia load, before any unsigned spectral combination.
        # Use the first mesh node as a local datum to avoid translation offset.
        def equilibrium_terms(actions):
            a=actions.reshape(-1,6,m)
            arm=np.asarray(points)-np.asarray(points[0])
            moment=a[:,3:,:]+np.cross(arm[:,None,:],a[:,:3,:].transpose(0,2,1)).transpose(0,2,1)
            return np.concatenate([a[:,:3,:],moment],axis=1)
        inertial_terms=equilibrium_terms(modal_forces)
        support_terms=equilibrium_terms(react)
        balance=(inertial_terms+support_terms).sum(axis=0)
        tolerances=np.maximum(1e-7,1e-8*(abs(inertial_terms)+abs(support_terms)).sum(axis=0))
        ferror=float(np.max(abs(balance[:3]),initial=0.))
        merror=float(np.max(abs(balance[3:]),initial=0.))
        if np.any(abs(balance)>tolerances):
            locations=np.argwhere(abs(balance)>tolerances)
            raise ValueError("Modal response six-component equilibrium failed "+str([(int(i),int(j),float(balance[i,j]),float(tolerances[i,j])) for i,j in locations[:20]]))
        endpoints={}
        for e in segments:
            d=e["T"]@resp[e["idx"]]
            end=np.column_stack([e["k"]@recover(d[:,j],*e["rec"]) for j in range(m)])
            if e["id"] not in endpoints:endpoints[e["id"]]=[end[:6],end[6:]]
            else:endpoints[e["id"]][1]=end[6:]
        bydir[axis]={"peak_qualification":"DIAGNOSTIC_ONLY_BASIS_DEPENDENT_SRSS" if modal_basis_dependent else "REVIEW_ONLY", "Sa_m_s2":sa.tolist(),"participation_factor":g.tolist(),"modal_base_shear_kn":base_modes.tolist(),"base_shear_peak_kn":bs,
            "modal_force_balance_max_kn":ferror,"modal_moment_balance_max_knm":merror,
            "modal_equilibrium_basis":"Each signed modal inertia/support action about mesh datum; no combined signed vector",
            "node_peak_m_rad":{name:peaks[6*i:6*i+6].tolist() for i,name in enumerate(ids)},
            "support_peak_kn_knm":{name:peak(react[6*i:6*i+6].T,rho).tolist() for name,i in supports.items()},
            "member_end_peak_local_kn_knm":{name:peak(np.vstack(v).T,rho).tolist() for name,v in endpoints.items()}}
        all_peak.append(peaks);base.append(bs)
    combined={}
    if all_peak:
        arr=np.array(all_peak)
        out=np.sqrt(np.sum(arr*arr,axis=0)) if dircombo=="SRSS" else np.max(arr+.3*(arr.sum(axis=0)-arr),axis=0)
        combined={"method":dircombo,"node_peak_m_rad":{name:out[6*i:6*i+6].tolist() for i,name in enumerate(ids)},
                  "basis":("DIAGNOSTIC ONLY: repeated-mode SRSS depends on valid eigenspace basis; " if modal_basis_dependent else "")+"unsigned response peaks; do not use as concurrent member/connection actions"}
        # The same reviewed directional rule applies independently to each
        # unsigned support/member component. No reconstructed signed vector
        # or load combination is produced. Existing scope/participation holds
        # remain applicable to every peak.
        for field in ("support_peak_kn_knm","member_end_peak_local_kn_knm"):
            values=list(bydir.values());names=set(values[0][field]);
            if any(set(v[field])!=names for v in values):raise ValueError("Directional peak entity coverage mismatch")
            combined[field]={}
            for name in sorted(names):
                v=np.asarray([row[field][name] for row in values],float)
                if not np.isfinite(v).all() or np.any(v<0):raise ValueError("Invalid unsigned directional peak")
                peak_value=np.sqrt(np.sum(v*v,axis=0)) if dircombo=="SRSS" else np.max(v+.3*(v.sum(axis=0)-v),axis=0)
                combined[field][name]=peak_value.tolist()
    model_hash=compute_model_hashes(model)["canonical_sha256"]
    analysis_hash=hashlib.sha256(json.dumps({"model_sha256":model_hash,"options":options},sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()
    return {"schema":"steel-sections/modal-spectrum-candidate/v1","status":"REVIEW_ONLY","method":METHOD,"input_sha256":model_hash,"analysis_input_sha256":analysis_hash,"options":options,
      "scope":("Spatial linear Euler-Bernoulli centroid frame (shear deformation omitted)" if formulation=="euler_bernoulli" else "Spatial linear shear-flexible centroid frame")+"; translational lumped mass and static massless DOF condensation. No rotary inertia, prestress dynamics, missing-mass correction, hazard/code inference, signed design loads or licensed STAAD qualification.",
      "mass":{"source":source,"steel_included":steel,"total_kg":sum(mass),"original_joint_mass_kg":dict(zip(ids,mass[:len(ids)])),"mesh_nodes":len(points),
              "formulation":formulation,"steel_mass_kg":steel_mass_total,"additional_joint_mass_kg":sum(massrows.values()),
              "additional_member_station_mass_kg":sum(r["mass_kg"] for r in station_masses),"station_mass_records":station_receipts,"ledger_residual_kg":sum(mass)-expected_total},
      "modes":[{"number":i+1,"frequency_hz":float(omega[i]/(2*np.pi)),"period_s":float(period[i]),"node_shape_mass_normalized":{name:U[6*j:6*j+6,i].tolist() for j,name in enumerate(ids)}} for i in range(m)],
      "participation":participation,"mode_selection":mode_selection,"mass_orthogonality_max_error":float(err),"eigensolver_driver":"generalized symmetric QR (gv)" if formulation=="euler_bernoulli" else "existing SciPy generalized symmetric default","spectrum_directions":bydir,"directional_peak":combined,
      "spectrum_qualification":"HOLD_INCOMPLETE_REPEATED_MODE_CLUSTER" if cutoff_split else "HOLD_BASIS_DEPENDENT_SRSS" if modal_basis_dependent else "HOLD_INSUFFICIENT_PARTICIPATION" if any(participation[d]["status"]!="PASS" for d in curves) else "REVIEW_ONLY" if curves else "MODAL_ONLY",
      "legacy_result_unchanged":True}
