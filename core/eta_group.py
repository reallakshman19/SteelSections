"""Historical HST3 ETA C2/C4 tension group and edge-geometry screening.
Check every subset of actual active anchors; no favourable reinforcement,
compression, or concrete thickness enhancement. Not installation approval.
"""
import itertools
import math
from core.anchor_group import projected_area,tension_eccentricity
from core.eta_reference import HST3_2023,REFERENCE

def group_reference(size,hef,concrete,gamma,points,tensions,clip,detail):
    """mm, kN. Explicit thickness, assessed minimum thickness/edge/spacing,
    and reinforcement factor required. No credit or implicit project values."""
    keys={"member_thickness_mm","minimum_member_thickness_mm","minimum_edge_mm","minimum_spacing_mm","psi_re_N"}
    if not isinstance(detail,dict) or set(detail)!=keys or any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in detail.values()) or detail["psi_re_N"]>1:
        raise ValueError("ETA group needs member thickness, assessed installation minima and psi_re_N")
    if size not in HST3_2023 or not HST3_2023[size][0]<=hef<=HST3_2023[size][1] or concrete not in ("cracked","uncracked") or not math.isfinite(gamma) or gamma<1:
        raise ValueError("Unsupported historical ETA group inputs")
    if len(points)!=len(tensions) or not 1<=len(points)<=6 or any(t<0 or not math.isfinite(t) for t in tensions):raise ValueError("Invalid anchor group action data")
    l,r,b,t=clip
    edges=[min(x-l,r-x,y-b,t-y) for x,y in points]
    if min(edges)<=0 or len(set(map(tuple,points)))!=len(points):raise ValueError("Anchor positions outside substrate or duplicate")
    spacing=min((math.dist(a,b) for a,b in itertools.combinations(points,2)),default=None)
    installation_ok=detail["member_thickness_mm"]>=max(hef,detail["minimum_member_thickness_mm"]) and min(edges)>=detail["minimum_edge_mm"] and (spacing is None or spacing>=detail["minimum_spacing_mm"])
    active=[i for i,t in enumerate(tensions) if t>1e-8];states=[]
    for n in range(1,len(active)+1):
        for subset in itertools.combinations(active,n):
            pp=[points[i] for i in subset];tt=[tensions[i] for i in subset];c=min(edges[i] for i in subset)
            def resistance(half,basic):
                ratio=projected_area(pp,half,clip)/(2*half)**2
                psi_s=min(.7+.3*c/half,1.)
                psi_ec=tension_eccentricity(pp,tt,2*half)["psi_ec_N"]
                return basic/gamma*ratio*psi_s*psi_ec*detail["psi_re_N"],ratio,psi_s,psi_ec
            rc,ratio,psi_s,psi_ec=resistance(1.5*hef,(7.7 if concrete=="cracked" else 11.)*math.sqrt(20)*hef**1.5/1000)
            sp,_,_,_=resistance((1.9 if size=="M20" else 1.5)*hef,HST3_2023[size][-1])
            demand=sum(tt)
            states.append({"anchors":list(subset),"N_kn":demand,"cone_Rd_kn":rc,"split_Rd_kn":sp,
                "area_ratio":ratio,"psi_s":psi_s,"psi_ec":psi_ec,"cone_ur":demand/rc,"splitting_screen_ur":demand/sp})
    gov=max(states,key=lambda s:max(s["cone_ur"],s["splitting_screen_ur"]),default=None)
    return {"reference":REFERENCE,"installation_minima_met":installation_ok,"minimum_edge_actual_mm":min(edges),"minimum_spacing_actual_mm":spacing,
        "governing":gov,"states":states,"governing_screen":max(gov["cone_ur"],gov["splitting_screen_ur"]) if gov else 0.,
        "limitations":"Historical C20/25 tension cone and conservative splitting screen without thickness enhancement. Actual ETA installation minima independently supplied; combined concrete interaction and product installation still need assessed resistance."}

def shear_reference(size,hef,concrete,gamma,points,vectors,clip,detail):
    """Bounded group pry-out and closest-edge plane screen. No beneficial
    parallel-load, supplementary reinforcement or thin-member enhancement.
    For each edge, sum magnitudes (including torsion) conservatively;
    closest-row projection at a common c1. No steel lever arm qualification.
    """
    if len(points)!=len(vectors):raise ValueError("Anchor vector count mismatch")
    k8={"M16":3.41,"M20":3.20,"M24":2.50}[size]
    ds=[math.hypot(v["Vx_kn"],v["Vy_kn"]) for v in vectors]
    l,r,b,t=clip;half=1.5*hef;h=detail["member_thickness_mm"];rows=[]
    for n in range(1,len(points)+1):
        for idx in itertools.combinations(range(len(points)),n):
            pp=[points[i] for i in idx];c=min(min(x-l,r-x,y-b,t-y) for x,y in pp)
            area=projected_area(pp,half,clip)/(2*half)**2
            base=(7.7 if concrete=="cracked" else 11.)*math.sqrt(20)*hef**1.5/1000/gamma
            rd=k8*base*area*min(.7+.3*c/half,1)*detail["psi_re_N"]
            demand=sum(ds[i] for i in idx)
            rows.append({"anchors":list(idx),"V_kn":demand,"Rd_kn":rd,"ur":demand/rd})
    shear_edges=[]
    for name,axis,edge,lo,hi in (("left",0,l,b,t),("right",0,r,b,t),("bottom",1,b,l,r),("top",1,t,l,r)):
        distances=[abs(p[axis]-edge) for p in points];c=min(distances)
        row=[i for i,x in enumerate(distances) if abs(x-c)<1e-6]
        rr=1.5*c;intervals=sorted((max(lo,points[i][1-axis]-rr),min(hi,points[i][1-axis]+rr)) for i in row)
        start,end=intervals[0];length=0.
        for a,z in intervals[1:]:
            if a>end:length+=end-start;start,end=a,z
            else:end=max(end,z)
        length+=end-start
        ratio=length*min(h,rr)/(4.5*c*c)
        c2=min(min(points[i][1-axis]-lo,hi-points[i][1-axis]) for i in row)
        dnom=int(size[1:]);lf=hef
        alpha=.1*math.sqrt(lf/c);beta=.1*(dnom/c)**.2
        base=(1.7 if concrete=="cracked" else 2.4)*dnom**alpha*lf**beta*math.sqrt(20)*c**1.5/1000/gamma
        # Full group shear demand and worst eccentric load position within row.
        # Use conservative max possible eccentricity relative to row centroid.
        ctr=sum(points[i][1-axis] for i in row)/len(row)
        eccentric=max(abs(p[1-axis]-ctr) for p in points)
        psi_ec=1/(1+2*eccentric/(3*c))
        rd=base*ratio*min(.7+.3*c2/rr,1)*psi_ec
        shear_edges.append({"edge":name,"c1_mm":c,"area_ratio":ratio,"Rd_kn":rd,"V_kn":sum(ds),"ur":sum(ds)/rd})
    cp=max(rows,key=lambda x:x["ur"]);edge=max(shear_edges,key=lambda x:x["ur"])
    return {"pryout":cp,"edges":shear_edges,"governing_edge":edge,"governing_screen":max(cp["ur"],edge["ur"]),
        "basis":"2023 ETA C4 k8 and lf; EN 1992-4 single-edge projected geometry with conservative full group shear magnitude and closest row. No favourable interaction/parallel load or member thickness enhancement; detailed code review required."}
