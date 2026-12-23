"""Coupled elastic lateral displacement/twist member eigenanalysis.

Vlasov beam, doubly symmetric sections, prescribed first-order major moment
and axial compression, fixed-direction point load-height terms. No global
frame coupling, distortional buckling, follower loads or BS resistance credit.
Units kN, m, radians; each endpoint independently declared by project.
"""
import math
import json
import numpy as np
from scipy.linalg import eigh
from core.open_section_warping import sectorial_properties

DOFS=("lateral","slope","twist","warping")
def _shape(s,h):
    return (np.array([1-3*s*s+2*s**3,h*(s-2*s*s+s**3),3*s*s-2*s**3,h*(-s*s+s**3)]),
            np.array([(-6*s+6*s*s)/h,1-4*s+3*s*s,(6*s-6*s*s)/h,-2*s+3*s*s]),
            np.array([(-6+12*s)/h**2,(-4+6*s)/h,(6-12*s)/h**2,(-2+6*s)/h]))

def _boundary(spec):
    if not isinstance(spec,dict) or set(spec)!=set(DOFS):
        raise ValueError("Each LTB endpoint must specify lateral, slope, twist, warping")
    for v in spec.values():
        if v not in ("fixed","free") and (type(v) not in (int,float) or not math.isfinite(v) or v<=0):
            raise ValueError("LTB restraint must be fixed/free or positive spring stiffness")

def coupled_modes(L,E,G,I,J,Cw,r2,stations,start,end,point_terms=(),elements=16,count=3):
    """Eigenvalues scaling the concurrent M,N and force*height actions.
    Lateral/slope/twist/warping springs in kN/m, kNm, kNm, kNm³ respectively.
    Positive point terms are destabilizing kNm at x. Endpoint slope is dv/dx;
    warping is dtheta/dx. Cw must be positive, including genuine rolled-I value.
    """
    _boundary(start);_boundary(end)
    if not all(math.isfinite(x) and x>0 for x in (L,E,G,I,J,Cw,r2)) or elements<2:
        raise ValueError("Positive section and member data required")
    points=np.asarray(stations,dtype=float)
    if points.ndim!=2 or points.shape[1]!=3 or not np.isfinite(points).all() or len(points)<2 or not np.all(np.diff(points[:,0])>=0) or not np.isclose(points[0,0],0) or not np.isclose(points[-1,0],L):
        raise ValueError("LTB stations must span member, x/M/N signed")
    terms=list(point_terms)
    if any(not (math.isfinite(x) and math.isfinite(v) and 0<=x<=L) for x,v in terms):
        raise ValueError("Point load-height terms outside span")
    # Retain actual force jump/point-load coordinates; refine uniformly.
    breaks=sorted(set([0.,L,*points[:,0],*(x for x,v in terms)]))
    breaks=[x for i,x in enumerate(breaks) if i==0 or x-breaks[i-1]>1e-9*L]
    grid=[0.]
    for a,b in zip(breaks,breaks[1:]):
        grid.extend(np.linspace(a,b,max(1,math.ceil((b-a)/L*elements-1e-9))+1)[1:])
    grid[-1]=L
    K=np.zeros((4*len(grid),4*len(grid)));Q=np.zeros_like(K)
    gauss,weights=np.polynomial.legendre.leggauss(5)
    for i,(a,b) in enumerate(zip(grid,grid[1:])):
        h=b-a;v=np.array([4*i,4*i+1,4*i+4,4*i+5]);t=v+2
        for xi,w in zip(gauss,weights):
            s=(1+xi)/2;F,d,dd=_shape(s,h);p=a+s*h
            M,N=(np.interp(p,points[:,0],points[:,j]) for j in (1,2))
            scale=w*h/2
            K[np.ix_(v,v)]+=scale*E*I*np.outer(dd,dd)
            K[np.ix_(t,t)]+=scale*(E*Cw*np.outer(dd,dd)+G*J*np.outer(d,d))
            Q[np.ix_(v,v)]+=scale*N*np.outer(d,d)
            Q[np.ix_(t,t)]+=scale*N*r2*np.outer(d,d)
            bmat=scale*M*np.outer(dd,F)
            Q[np.ix_(v,t)]+=bmat;Q[np.ix_(t,v)]+=bmat.T
    for x,term in terms:
        i=min(len(grid)-2,max(0,np.searchsorted(grid,x,side="right")-1))
        h=grid[i+1]-grid[i];F,_,_=_shape((x-grid[i])/h,h);t=np.array([4*i+2,4*i+3,4*i+6,4*i+7])
        Q[np.ix_(t,t)]+=term*np.outer(F,F)
    fixed=[]
    for offset,spec in ((0,start),(4*(len(grid)-1),end)):
        for i,key in enumerate(DOFS):
            v=spec[key]
            if v=="fixed":fixed.append(offset+i)
            elif v!="free":K[offset+i,offset+i]+=v
    free=np.setdiff1d(np.arange(len(K)),fixed);K=K[np.ix_(free,free)];Q=Q[np.ix_(free,free)]
    d=np.sqrt(np.diag(K))
    if np.any(d<=0):raise ValueError("Unrestrained LTB rigid-body mode")
    K=K/d[:,None]/d[None,:];Q=Q/d[:,None]/d[None,:]
    if eigh(K,subset_by_index=[0,0],eigvals_only=True)[0]<1e-11:
        raise ValueError("Unrestrained or ill-conditioned LTB boundary")
    mus=eigh(Q,K,subset_by_index=[max(0,len(K)-count),len(K)-1],eigvals_only=True)
    return [float(1/u) for u in reversed(mus) if u>1e-12]

def span_checks(topo,members,sections,E,G,combos,config):
    """Optional declared physical beam spans. Never infer fork support at a pipe node."""
    profiles=json.loads(config or "{}")
    if not isinstance(profiles,dict):raise ValueError("LTB profiles must be an object")
    if not profiles:return {"status":"NOT_RUN","basis":"No project LTB endpoint restraints supplied","spans":{}}
    grouped={}
    for n,m in members.items():
        if m["role"]=="beam":grouped.setdefault(m["physical_span_id"],[]).append(n)
    if not set(profiles)<=set(grouped):raise ValueError("LTB profile does not name an actual beam physical span: "+str(sorted(grouped)))
    output={}
    for span,profile in profiles.items():
        if not isinstance(profile,dict) or not {"start","end"}<=set(profile)<={"start","end","height_terms_by_combo"}:raise ValueError("Specify start/end LTB restraints and optional explicit combo height terms")
        names=grouped[span];sec=sections[members[names[0]]["section"]]
        from core.published_supplement import is_elastic_reference
        if is_elastic_reference(sec.name):
            output[span]={"section":sec.name,"status":"NOT_RUN","basis":"Published elastic-reference carrier; LTB not qualified","cases":{}}
            continue
        if sec.section_type not in {"UB","UC"}:
            output[span]={"section":sec.name,"status":"NOT_RUN","basis":"Coupled LTB currently supports doubly symmetric UB/UC only","cases":{}}
            continue
        # Sort on physical global X, align cut x to positive global X; reverse
        # stations (and signs for local major when X reverses). Vertical beams unsupported.
        names.sort(key=lambda n:min(topo["nodes"][members[n]["ni"]][0],topo["nodes"][members[n]["nj"]][0]))
        origin=min(topo["nodes"][members[n]["ni"]][0] for n in names)
        origin=min(origin,min(topo["nodes"][members[n]["nj"]][0] for n in names))
        L=sum(members[n]["L_m"] for n in names)
        geom=sectorial_properties(sec);cw=geom["Cw_m6"];r2=(sec.Ixx+sec.Iyy)/sec.A
        cases={}
        for c in combos:
            data=[]
            for n in names:
                m=members[n];a,b=(topo["nodes"][m[k]][0] for k in ("ni","nj"))
                if not math.isclose(abs(b-a),m["L_m"],abs_tol=1e-9):raise ValueError("LTB profile requires horizontal straight span")
                for s in m["combo_forces"][c]["signed_station_actions"]:
                    x=round(a-origin+(b-a)*s["fraction"],10)
                    M=float(s["section"]["M_major_knm"])*(1 if b>a else -1)
                    N=float(s["section"]["N_compression_kn"])
                    # Exact duplicate cut coordinate represents left/right
                    # actions. Interior quadrature interpolates on the correct side.
                    data.append((x,M,N))
            stations=sorted(data,key=lambda v:v[0])
            stations[0]=(0.,*stations[0][1:]);stations[-1]=(L,*stations[-1][1:])
            terms=profile.get("height_terms_by_combo",{}).get(c,[])
            coarse=coupled_modes(L,E,G,sec.Iyy,sec.J,cw,r2,stations,profile["start"],profile["end"],terms,8)
            fine=coupled_modes(L,E,G,sec.Iyy,sec.J,cw,r2,stations,profile["start"],profile["end"],terms,16)
            cases[c]={"factors":fine,"coarse":coarse,"alpha_cr":fine[0] if fine else None,
                "refinement_change_pct":abs(coarse[0]-fine[0])/fine[0]*100 if coarse and fine else None}
        output[span]={"length_m":L,"section":sec.name,"Cw_m6":cw,"restraints":profile,"cases":cases}
    factors=[x["alpha_cr"] for v in output.values() for x in v["cases"].values() if x["alpha_cr"] is not None]
    a=min(factors,default=None)
    return {"status":"FAIL" if a is not None and a<=1 else "REVIEW","alpha_cr":a,"spans":output,
        "basis":"Explicit member Vlasov LTB/axial eigenanalysis; not global 3D flexural-torsional frame buckling or a BS resistance."}
