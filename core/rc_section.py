"""BS 8110 rectangular section strain-block and straight-bar development screens.
Actual square perimeter reinforcement, compression positive. Uniaxial capacities
at concurrent axial force; linear biaxial sum, no beneficial confinement credit.
"""
import math
from scipy.optimize import brentq

def anchorage(dia,stress,fcu,spec):
    keys={"bar_type","links_qualified","pedestal_available_mm","footing_available_mm"}
    if not isinstance(spec,dict) or set(spec)!=keys or spec["bar_type"] not in {"plain","type1","type2"} or type(spec["links_qualified"]) is not bool or not all(type(spec[k]) in (int,float) and math.isfinite(spec[k]) and spec[k]>0 for k in ("pedestal_available_mm","footing_available_mm")):
        raise ValueError("Starter development requires bar type, links qualification and both actual straight lengths")
    beta={"plain":.28,"type1":.40,"type2":.50}[spec["bar_type"]] if spec["links_qualified"] else .28
    bond=beta*math.sqrt(fcu);need=dia*max(stress,0)/(4*bond)
    return {"bond_mpa":bond,"required_straight_mm":need,"pedestal_ur":need/spec["pedestal_available_mm"],
            "footing_ur":need/spec["footing_available_mm"],"basis":"BS 8110 3.12.8.4 Table 3.26 straight tension bond; no bend/lap allowance."}

def uniaxial_capacity(b,points,dia,fcu,fy,N_kn,axis,*,basis="BS8110"):
    """Rectangular equivalent .45fcu block of depth 0.9x; strain compatibility.
    Positive axial compression; actual steel bars replace concrete in block.
    """
    if min(b,dia,fcu,fy)<=0 or not points:raise ValueError("Invalid RC section")
    a=math.pi*dia*dia/4;Es=200000.
    if basis=="EC2":
        if .8*fcu>50:raise ValueError("EC2 normal-strength stress block requires fck <= 50 MPa")
        stress_c=.85*.8*fcu/1.5;lam=.8;fyd=fy/1.15
    elif basis=="BS8110":
        stress_c=.45*fcu;lam=.9;fyd=.87*fy
    else:raise ValueError("Unknown concrete stress block")
    positions=[p[axis] for p in points]
    if any(abs(p)>=b/2 for p in positions):raise ValueError("Bar outside section")
    nmin=-len(points)*a*fyd/1000
    nmax=(stress_c*(b*b-len(points)*a)+len(points)*a*(min(fyd,Es*.002) if basis=="EC2" else fyd))/1000
    if N_kn<=nmin or N_kn>=nmax:
        return {"M_Rd_knm":0.,"axial_bounds_kn":[nmin,nmax],"status":"FAIL" if N_kn<nmin or N_kn>nmax else "LIMIT"}
    def response(x):
        dep=min(lam*x,b);F=stress_c*b*dep;M=F*(b/2-dep/2)
        for p in positions:
            y=b/2-p
            stress=max(-fyd,min(fyd,Es*.0035*(1-y/x)))
            # Subtract equivalent concrete displaced by bars. Smooth across
            # the actual circular bar at block boundary, avoiding discontinuity.
            radius=dia/2;u=max(-1.,min(1.,(dep-y)/radius))
            fraction=(math.acos(-u)+u*math.sqrt(max(0.,1-u*u)))/math.pi
            force=a*(stress-stress_c*fraction);F+=force;M+=force*p
        return F/1000,M/1e6
    x=brentq(lambda x:response(x)[0]-N_kn,b*1e-9,b*1e7,xtol=1e-8)
    _,m=response(x)
    return {"M_Rd_knm":max(0.,m),"neutral_axis_mm":x,"axial_bounds_kn":[nmin,nmax],"status":"REVIEW"}

def biaxial_screen(b,pts,dia,fcu,fy,N,Mx,Mz,*,basis="BS8110"):
    rx=uniaxial_capacity(b,pts,dia,fcu,fy,N,1,basis=basis);rz=uniaxial_capacity(b,pts,dia,fcu,fy,N,0,basis=basis)
    lo,hi=rx["axial_bounds_kn"];ax=N/hi if N>=0 else N/lo
    mx=abs(Mx);mz=abs(Mz)
    # Pure axial at/above capacity does not falsely pass on zero moments.
    if (mx and rx["M_Rd_knm"]<=0) or (mz and rz["M_Rd_knm"]<=0):ur=max(ax,2.)
    else:ur=max(ax,(mx/rx["M_Rd_knm"] if mx else 0.)+(mz/rz["M_Rd_knm"] if mz else 0.))
    return {"N_kn":N,"Mx_knm":Mx,"Mz_knm":Mz,"x_capacity":rx,"z_capacity":rz,"linear_biaxial_ur":ur,
        "basis":f"{basis} uniaxial strain block at concurrent signed N, linear biaxial interaction screen; no slenderness/second order or full biaxial strain surface."}
