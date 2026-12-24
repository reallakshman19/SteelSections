"""Conservative continuous H1 enclosure of native PyNite 3.3 P-Delta segments.

Use actual native rational moment expressions, not fitted interpolants or
independent member-wide maxima. Every retained leaf interval covers a
one-sided native load interval. Interval arithmetic is outward-rounded;
samples remain genuine concurrent native cuts. This certifies only the
mathematical recovered action field and declared capacities, not Chapter C
or physical accuracy. Unknown engine, denominator pole, incomplete coverage
or nonfinite input withhold the enclosure; existing sample result preserved.
"""
from __future__ import annotations
import math,heapq,importlib.metadata
from core.us_interaction import h1_interaction

def down(x):return math.nextafter(x,-math.inf)
def up(x):return math.nextafter(x,math.inf)

class I:
    __slots__=("lo","hi")
    def __init__(self,lo,hi=None):
        self.lo=float(lo);self.hi=float(lo if hi is None else hi)
        if not math.isfinite(self.lo) or not math.isfinite(self.hi) or self.lo>self.hi:raise ValueError("Invalid interval")
    @staticmethod
    def co(v):return v if isinstance(v,I) else I(v)
    def __add__(self,b):
        b=I.co(b);return I(down(self.lo+b.lo),up(self.hi+b.hi))
    __radd__=__add__
    def __neg__(self):return I(-self.hi,-self.lo)
    def __sub__(self,b):return self+-I.co(b)
    def __rsub__(self,b):return I.co(b)+-self
    def __mul__(self,b):
        b=I.co(b);p=[self.lo*b.lo,self.lo*b.hi,self.hi*b.lo,self.hi*b.hi];return I(down(min(p)),up(max(p)))
    __rmul__=__mul__
    def __truediv__(self,b):
        b=I.co(b)
        if b.lo<=0<=b.hi:raise ValueError("Native P-Delta moment denominator cannot be certified nonzero")
        return self*I(down(1/b.hi),up(1/b.lo))
    def sq(self):
        return I(0. if self.lo<=0<=self.hi else down(min(abs(self.lo),abs(self.hi))**2),up(max(abs(self.lo),abs(self.hi))**2))
    def absmax(self):return max(abs(self.lo),abs(self.hi))
    def contains(self,x):
        # Native evaluator computes an algebraically equivalent expression
        # with ordinary floating-point cancellation. Retain explicit small
        # roundoff margin in the final bound, not an engineering tolerance.
        tol=1e-11*max(1.,abs(x),self.absmax())
        return self.lo-tol<=x<=self.hi+tol

def moment_interval(s,x,ysign):
    """Native BeamSegZ/Y P-Delta moment after algebraic delta1 cancellation."""
    l=I(s.length());ei=I(s.EI);p=I(s.P1);w=I(s.w1);dw=I(s.w2)-w;v=I(s.V1);m=I(s.M1)*ysign
    base=m-x*(v+x*(w/2+x*(dw/(6*l))))
    num=x*(2*ei*I(s.theta1)*ysign+x*(-m+x*(v/3+x*(w/12+x*dw/(60*l)))))
    return base+p*num/(2*ei+p*x.sq())

def axial_interval(s,x):
    return I(s.P1)+x*(I(s.p1)+x*(I(s.p2)-I(s.p1))/(2*I(s.length())))

def _score(n,mx,my,b):
    return h1_interaction(axial_kn=abs(n),m_major_knm=mx,m_minor_knm=my,
        axial_available_kn=b["axial_compression_kn"] if n>=0 else b["axial_tension_kn"],
        major_available_knm=b["major_available_knm"],minor_available_knm=b["minor_available_knm"],
        axial_kind="compression" if n>=0 else "tension",method="LRFD",confirmed=True)["ur"]

def _upper(n,mx,my,b):
    m=I(mx.absmax())/b["major_available_knm"]+I(my.absmax())/b["minor_available_knm"]
    out=[]
    branches=[]
    if n.hi>=0:branches.append((max(0.,n.lo),n.hi,b["axial_compression_kn"]))
    if n.lo<=0:branches.append((max(0.,-n.hi),-n.lo,b["axial_tension_kn"]))
    for low,high,cap in branches:
        p=I(low,high)/cap
        if p.lo<=.2:out.append((I(min(.2,p.hi))/2+m).hi)
        if p.hi>=.2:out.append((I(p.hi)+I(8)/9*m).hi)
    if not out:raise ValueError("No H1 branch enclosure")
    v=max(out)
    return up(v+1e-11*max(1.,v))

def shear_interval(s,x):
    return I(s.V1)+x*(I(s.w1)+x*(I(s.w2)-I(s.w1))/(2*I(s.length())))

def _h3_upper(n,mx,my,vy,vz,t,b):
    # t is constant on a native one-sided load interval. Both threshold
    # branches conservatively included if outward rounding overlaps .2.
    tr=I(abs(t))/b["torsion_available_knm"]
    v=max((I(vy.absmax())/b["major_shear_available_kn"]).hi,(I(vz.absmax())/b["minor_shear_available_kn"]).hi)
    m=I(mx.absmax())/b["major_available_knm"]+I(my.absmax())/b["minor_available_knm"]
    out=[]
    if tr.lo<=.2:out.append(max(_upper(n,mx,my,b),v,tr.hi))
    if tr.hi>.2:
        pr=max((I(max(0.,n.hi))/b["axial_compression_kn"]).hi,(I(max(0.,-n.lo))/b["axial_tension_kn"]).hi)
        out.append((I(pr)+m+(I(v)+tr).sq()).hi)
    value=max(out);return up(value+1e-11*max(1.,value))

def recover_h1_enclosure(member,combo,rotated,b,*,max_leaves=2048,target_gap=.005,_mode="H1"):
    if _mode not in ("H1","H3"):raise ValueError("Unknown native interaction enclosure")

    if importlib.metadata.version("PyNiteFEA")!="3.3.0" or member.model.solution!="P-Delta":
        raise ValueError("Continuous H1 enclosure requires pinned native PyNiteFEA 3.3.0 P-Delta action representation")
    from core.us_h3_combined import point_h3,CAPACITY_KEYS
    keys=CAPACITY_KEYS if _mode=="H3" else ("axial_compression_kn","axial_tension_kn","major_available_knm","minor_available_knm")
    for k in keys:
        if type(b.get(k)) not in (float,int) or not math.isfinite(b[k]) or b[k]<=0:raise ValueError("Invalid explicit H1 capacity for enclosure")
    from Pynite.BeamSegY import BeamSegY
    from Pynite.BeamSegZ import BeamSegZ
    intervals=[];offset=0.
    for sub in member.sub_members.values():
        if not sub.active.get(combo,True):raise ValueError("Inactive native submember")
        if sub._solved_combo is None or sub._solved_combo.name!=combo:
            sub._segment_member(combo);sub._solved_combo=sub.model.load_combos[combo]
        axes=(sub.SegmentsZ,sub.SegmentsY,sub.SegmentsX)
        if not all(axes):raise ValueError("Missing native load segment")
        boundaries=sorted({float(x) for seq in axes for s in seq for x in (s.x1,s.x2)})
        if not math.isclose(boundaries[0],0,abs_tol=1e-9) or not math.isclose(boundaries[-1],sub.L(),abs_tol=1e-9):
            raise ValueError("Incomplete native segment coverage")
        for lo,hi in zip(boundaries,boundaries[1:]):
            if hi<=lo:raise ValueError("Invalid native interval")
            mid=(lo+hi)/2;seqs=[[s for s in seq if s.x1<=mid<s.x2] for seq in axes]
            if any(len(s)!=1 for s in seqs):raise ValueError("Missing or overlapping native segment")
            sz,sy,sx=(s[0] for s in seqs)
            if type(sz) is not BeamSegZ or type(sy) is not BeamSegY:raise ValueError("Unsupported native segment class")
            intervals.append((offset,lo,hi,sz,sy,sx))
        offset+=sub.L()
    if not intervals or not math.isclose(offset,member.L(),abs_tol=1e-8):raise ValueError("Native physical member coverage incomplete")
    heap=[];counter=0;best=None
    def leaf(item,lo,hi):
        nonlocal best,counter
        offset,_,_,sz,sy,sx=item
        z=I(lo,hi)-sz.x1;y=I(lo,hi)-sy.x1
        n=axial_interval(sz,z);mz=moment_interval(sz,z,1);my=moment_interval(sy,y,-1)
        maj,minor=(my,-mz) if rotated else (mz,my)
        if _mode=="H3":
            iy= shear_interval(sz,z);iz=shear_interval(sy,y);sec_vy,sec_vz=(-iz,iy) if rotated else (iy,iz)
            torque=float(sx.torsion());upper=_h3_upper(n,maj,minor,sec_vy,sec_vz,torque,b)
        else:upper=_upper(n,maj,minor,b)
        for x,side in ((lo,"native_interval_right"),((lo+hi)/2,"native_interval_interior"),(hi,"native_interval_left")):
            vx=x-sz.x1;vy=x-sy.x1
            nv=float(sz.axial(vx));mzv=float(sz.moment(vx,True));myv=float(sy.moment(vy,True))
            if not (n.contains(nv) and mz.contains(mzv) and my.contains(myv)):
                raise ValueError("Actual native station inconsistent with rational interval expression")
            ma,mi=(myv,-mzv) if rotated else (mzv,myv)
            fy=float(sz.shear(vx));fz=float(sy.shear(vy));t=float(sx.torsion())
            if _mode=="H3":
                if not (iy.contains(fy) and iz.contains(fz)):raise ValueError("Native shear inconsistent with interval expression")
                score=point_h3({"N_compression_kn":nv,"M_major_knm":ma,"M_minor_knm":mi,"Vy_kn":-fz if rotated else fy,"Vz_kn":fy if rotated else fz,"T_knm":t},b,confirmed=True)["ur"]
            else:score=_score(nv,ma,mi,b)
            if score>upper:raise ValueError("Native sample exceeds enclosure")
            if best is None or score>best["ur"]:
                fy=float(sz.shear(vx));fz=float(sy.shear(vy));t=float(sx.torsion())
                best={"ur":score,"station":{"x_m":offset+x,"fraction":(offset+x)/member.L(),"sample_side":side,
                    "local":{"N_compression_kn":nv,"Fy_kn":fy,"Fz_kn":fz,"Mx_torsion_knm":t,"My_knm":myv,"Mz_knm":mzv},
                    "section":{"N_compression_kn":nv,"Vy_kn":-fz if rotated else fy,"Vz_kn":fy if rotated else fz,
                               "T_knm":t,"M_major_knm":ma,"M_minor_knm":mi}}}
        counter+=1;heapq.heappush(heap,(-upper,counter,item,lo,hi))
    if len(intervals)>max_leaves:raise ValueError("Native segment count exceeds bounded recovery budget")
    for item in intervals:leaf(item,item[1],item[2])
    def target():
        high=-heap[0][0];low=best["ur"]
        return min(target_gap,1e-4) if low<=1<high else target_gap*max(1.,low)
    while len(heap)<max_leaves and -heap[0][0]-best["ur"]>target():
        _,_,item,lo,hi=heapq.heappop(heap);mid=(lo+hi)/2
        if not lo<mid<hi:raise ValueError("Native interval cannot refine safely")
        leaf(item,lo,mid);leaf(item,mid,hi)
    upper=-heap[0][0];lower=best["ur"]
    return {"method":"OUTWARD_INTERVAL_NATIVE_RATIONAL_PDELTA","lower_bound_ur":lower,"upper_bound_ur":upper,"absolute_gap":upper-lower,
        "leaves":len(heap),"native_intervals":len(intervals),"target_relative_gap":target_gap,
        "status":"ENCLOSED" if upper-lower<=target_gap*max(1.,lower) else "ENCLOSED_WIDE",
        "best_actual_station":best["station"],"scope":"Bound of native recovered "+_mode+" field, not code-qualified physical demand or verified capacity."}


def recover_h3_enclosure(member,combo,rotated,b):
    return recover_h1_enclosure(member,combo,rotated,b,_mode="H3")
