"""Independent vertical sleeper screening: actual station loads, no inferred coupling."""
from __future__ import annotations
import math
import numpy as np
from core.workbench_actions import actions_at_target


def simple_span_demands(L,points,w):
    """Simply supported, downward-positive point/line loads; exact peak bending."""
    R2=(sum(p*x for x,p in points)+w*L*L/2)/L
    R1=sum(p for _,p in points)+w*L-R2
    stations=sorted(set([0.,L,*[x for x,p in points]]))
    candidates=set(stations)
    for a,b in zip(stations,stations[1:]):
        if w:
            x=(R1-sum(p for t,p in points if t<=a))/w
            if a<x<b:candidates.add(x)
    M=lambda x:R1*x-w*x*x/2-sum(p*(x-t) for t,p in points if t<x)
    V=[]
    for x in stations:
        V.extend([R1-w*x-sum(p for t,p in points if t<x),R1-w*x-sum(p for t,p in points if t<=x)])
    return {"left_reaction_kn":R1,"right_reaction_kn":R2,"max_abs_moment_knm":max(abs(M(x)) for x in candidates),
            "max_abs_shear_kn":max(map(abs,V)),"force_residual_kn":R1+R2-sum(p for _,p in points)-w*L}


def winkler_demands(L,EI,width,k,points,w,divisions):
    """Euler-Bernoulli beam on compression-only tributary springs.
    Downward displacement positive. Include each point load as a mesh node.
    """
    xs=np.array(sorted(set([*(float(x) for x in np.linspace(0,L,divisions+1)),*[x for x,_ in points]])))
    # Merge floating duplicates (numerical tolerance, not geometric snapping).
    xs=np.array([x for i,x in enumerate(xs) if i==0 or x-xs[i-1]>1e-10*L])
    n=len(xs);K=np.zeros((2*n,2*n));P=np.zeros(2*n);trib=np.zeros(n);elements=[]
    for i,h in enumerate(np.diff(xs)):
        a=np.array([2*i,2*i+1,2*i+2,2*i+3])
        ke=EI/h**3*np.array([[12,6*h,-12,6*h],[6*h,4*h*h,-6*h,2*h*h],[-12,-6*h,12,-6*h],[6*h,2*h*h,-6*h,4*h*h]])
        pe=w*h*np.array([.5,h/12,.5,-h/12])
        K[np.ix_(a,a)]+=ke;P[a]+=pe;trib[i:i+2]+=h/2
        elements.append((a,ke,pe))
    for x,p in points:P[2*int(np.argmin(abs(xs-x)))]+=p
    springs=k*width*trib;active=np.ones(n,dtype=bool);seen=set()
    for _ in range(2*n+10):
        key=tuple(active)
        if key in seen or active.sum()<2:raise ValueError("Unilateral soil contact did not converge")
        seen.add(key);ka=K.copy()
        ka[2*np.arange(n),2*np.arange(n)]+=springs*active
        u=np.linalg.solve(ka,P);new=u[::2]>=-1e-10
        if np.array_equal(new,active):break
        active=new
    else:raise ValueError("Unilateral soil contact did not converge")
    R=np.maximum(u[::2],0)*springs
    if abs(float(sum(R))-float(sum(P[::2])))>1e-6*max(1.,sum(abs(P[::2]))):raise ValueError("Sleeper vertical equilibrium failure")
    mr=abs(float(R@xs)-sum(p*x for x,p in points)-w*L*L/2)
    if mr>1e-6*max(1.,float(abs(R)@xs)):raise ValueError("Sleeper moment equilibrium failure")
    end=[ke@u[a]-pe for a,ke,pe in elements]
    return {"max_pressure_kpa":float(max(R/(width*trib))),"max_displacement_m":float(max(u[::2])),
            "max_abs_moment_knm":max(float(max(abs(e[1::2]))) for e in end),
            "max_abs_shear_kn":max(float(max(abs(e[::2])))+abs(w)*float(h)/2 for e,h in zip(end,np.diff(xs))),
            "force_residual_kn":float(abs(sum(R)-sum(P[::2]))),"moment_residual_knm":mr,
            "contact_nodes":int(np.count_nonzero(R>0)),"mesh_segments":len(xs)-1}


def sleeper_screen(s,loads,uls,sls,sections,cfg,*,coupled=False,include_self_weight=True):
    if coupled:
        return {"status":"NOT_EVALUATED","reason":"Coupled structural sleeper needs compatible FE connection and soil model"}
    if not loads:
        return {"status":"NOT_EVALUATED","reason":"No explicit sleeper interface loads"}
    L=math.dist(s.p1_xyz_m,s.p2_xyz_m)
    if abs(s.p1_xyz_m[1]-s.p2_xyz_m[1])>1e-6:
        return {"status":"NOT_EVALUATED","reason":"Vertical sleeper screen requires horizontal span"}
    if s.sleeper_type=="pedestal_steel":
        if s.section not in sections:return {"status":"NOT_EVALUATED","reason":"Select catalogue steel section"}
        sec=sections[s.section];w=sec.mass_kg_m*cfg.gravity_m_s2/1000.
        EI=cfg.elastic_modulus_mpa*1000*sec.Ixx
    else:
        if s.concrete_E_mpa is None or s.unit_weight_kn_m3 is None:
            return {"status":"NOT_EVALUATED","reason":"Explicit concrete elastic modulus and unit weight required"}
        EI=s.concrete_E_mpa*1000*s.width_m*s.depth_m**3/12
        w=s.unit_weight_kn_m3*s.width_m*s.depth_m
    if s.sleeper_type!="ground_winkler_rc" and (len(s.pedestal_stations_m)!=2 or abs(min(s.pedestal_stations_m))>1e-6 or abs(max(s.pedestal_stations_m)-L)>1e-6):
        return {"status":"NOT_EVALUATED","reason":"Discrete screen requires two endpoint pedestals; overhangs/multispan not qualified"}
    if s.sleeper_type=="ground_winkler_rc" and s.soil_k_kn_m3 is None:
        return {"status":"NOT_EVALUATED","reason":"Explicit Winkler modulus required"}
    cases={}
    for state,names in (("ULS",uls),("SLS",sls)):
        for name,factors in names.items():
            pts=[];other=0.
            for l in loads:
                a={k:0. for k in ("FX","FY","FZ","MX","MY","MZ")}
                for case,factor in factors.items():
                    for k,v in actions_at_target(l,case).items():a[k]+=factor*v
                pts.append((L*l.station_ratio,-a["FY"]))
                other+=sum(abs(a[k]) for k in a if k!="FY")
            # Only weight under explicit D/H dead action factors; existing convention.
            weight=w*(factors.get("D",0.)+factors.get("H",0.)) if include_self_weight else 0.
            try:
                if s.sleeper_type=="ground_winkler_rc":
                    coarse=winkler_demands(L,EI,s.width_m,s.soil_k_kn_m3,pts,weight,32)
                    r=winkler_demands(L,EI,s.width_m,s.soil_k_kn_m3,pts,weight,64)
                    r["pressure_refinement_pct"]=100*abs(r["max_pressure_kpa"]-coarse["max_pressure_kpa"])/max(r["max_pressure_kpa"],1e-12)
                    r["bearing_ur_sls"]=r["max_pressure_kpa"]/s.q_allow_kpa if s.q_allow_kpa is not None and state=="SLS" else None
                    fail=r["bearing_ur_sls"] is not None and r["bearing_ur_sls"]>1.
                else:
                    r=simple_span_demands(L,pts,weight);fail=min(r["left_reaction_kn"],r["right_reaction_kn"])<-1e-8
                r.update(status="FAIL" if fail else "REVIEW",state=state,other_actions_not_evaluated=other>1e-9)
            except (ValueError,np.linalg.LinAlgError) as ex:
                r={"status":"NOT_EVALUATED","reason":str(ex),"state":state}
            cases[name]=r
    return {"status":"FAIL" if any(c["status"]=="FAIL" for c in cases.values()) else "REVIEW",
        "basis":"Independent vertical demand screen only; no RC reinforcement capacity, steel utilization, lateral/axial/sliding or coupled FE qualification",
        "cases":cases}
