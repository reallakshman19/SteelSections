"""Separate physical water pressure, dead weight and reinforcement checks.

All dimensions m except bar/section depths mm; pressure kPa; force kN.
Water head at underside assumes drained/no applied surcharge above grade.
No product or geotechnical partial factors inferred.
"""
import math
from core.footing_actions import pressure_integrals,footing_strip_demands

def foundation_weights(area,h,ped_area,ped_height,overburden,soil_gamma,gwt,soil_gamma_sat=None):
    vals=(area,h,ped_area,ped_height,overburden,soil_gamma)
    if not all(math.isfinite(v) for v in vals) or min(area,h,ped_area,ped_height,soil_gamma)<=0 or overburden<0 or ped_area>area:
        raise ValueError("Invalid foundation weight geometry")
    if gwt is not None and not math.isfinite(gwt):raise ValueError("Invalid groundwater depth")
    if soil_gamma_sat is not None and (not math.isfinite(soil_gamma_sat) or soil_gamma_sat<=0):raise ValueError("Invalid saturated soil unit weight")
    wet=0 if gwt is None else max(0.,min(overburden,overburden-gwt))
    dry=overburden-wet
    soil=(area-ped_area)*(soil_gamma*dry+(soil_gamma_sat if soil_gamma_sat is not None else soil_gamma)*wet)
    water=0 if gwt is None else 9.81*area*max(0.,overburden+h-gwt)
    return {"pad_kn":area*h*24,"pedestal_kn":ped_area*ped_height*24,"soil_kn":soil,"water_uplift_kn":water,
        "saturated_soil_assumption":wet>0 and soil_gamma_sat is None,"saturated_overburden_m":wet}

def factored_weights(weights,dead_factor,water_factor):
    if (dead_factor is None)!=(water_factor is None):raise ValueError("Supply both ULS dead and water factors")
    # Legacy multiplier preserved, exposed explicitly; not a code recommendation.
    gd,gw=(1.4,1.4) if dead_factor is None else (dead_factor,water_factor)
    if not all(math.isfinite(v) and v>=0 for v in (gd,gw)):raise ValueError("Nonnegative finite action factors required")
    dead=gd*sum(weights[k] for k in ("pad_kn","pedestal_kn","soil_kn"))
    water=gw*weights["water_uplift_kn"]
    return dead-water,{"dead_factor":gd,"water_factor":gw,"legacy_equal_factors":dead_factor is None,
                       "dead_kn":dead,"water_kn":water}

def reinforcement_pair(h,cover,layout):
    """Actual ordered orthogonal layers, outer X / inner Z."""
    if not all(v is not None for v in layout):
        if any(v is not None for v in layout):raise ValueError("Supply all four mat layout values")
        return None
    bx,bz,sx,sz=layout
    if not all(math.isfinite(v) and v>0 for v in layout) or min(sx-bx,sz-bz)<=0:raise ValueError("Invalid bar layout")
    dx=h*1000-cover-bx/2;dz=h*1000-cover-bx-bz/2
    if min(dx,dz)<=0:raise ValueError("Rebar layers do not fit thickness and cover")
    return {"d_x_mm":dx,"d_z_mm":dz,"As_x":math.pi*bx**2/4*1000/sx,"As_z":math.pi*bz**2/4*1000/sz}

def flexure(mu,d,h,fcu,fy):
    K=abs(mu)*1e6/(1000*d*d*fcu)
    z=min(.95,.5+math.sqrt(max(.25-K/.9,0)))*d
    required=max(.0013*1000*h*1000,abs(mu)*1e6/(.87*fy*z))
    return required,K

def local_punching(contact,length,width,center,pedestal,d,N,Mx,Mz,uniform_dead):
    """Column force equilibrium with clipped internal control perimeter.
    Individual reaction, soil integral and uniform equivalent dead-load demand.
    No free-edge boundary contributes fictitious punching perimeter.
    """
    half=pedestal/2+1.5*d
    x0,x1=max(center-half,-length/2),min(center+half,length/2)
    z0,z1=max(-half,-width/2),min(half,width/2)
    inside,_,_=pressure_integrals(contact,length,width,x0,x1,z0,z1)
    area=max(x1-x0,0)*max(z1-z0,0)
    per=(int(center-half>-length/2)+int(center+half<length/2))*max(z1-z0,0)
    per+=2*max(x1-x0,0) if half<width/2 else 0
    V=N+uniform_dead*area-inside
    Veff=abs(V)+1.5*(abs(Mx)+abs(Mz))/(2*half)
    return {"inside_soil_kn":inside,"inside_uniform_dead_kn":uniform_dead*area,"V_kn":V,
            "V_eff_kn":Veff,"perimeter_m":per,"v_mpa":Veff/(per*d*1000) if per else None,
            "clipped":per<8*half}

def combined_punching(contact,length,width,spacing,pedestal,d,columns,uniform_dead):
    """Outer union of overlapping 1.5d rectangles; no double soil credit.
    columns: (N, signed first moment x, signed first moment z) at ±spacing/2.
    Return exact area, force and moment resultants and an elastic line stress
    screen for free-edge-clipped internal perimeter, separate from individual cuts.
    """
    import numpy as np
    half=pedestal/2+1.5*d
    if spacing>=2*half:return None
    xlo,xhi=-spacing/2-half,spacing/2+half
    zlo,zhi=-half,half
    a,b=max(xlo,-length/2),min(xhi,length/2)
    c,e=max(zlo,-width/2),min(zhi,width/2)
    soil,sx,sz=pressure_integrals(contact,length,width,a,b,c,e)
    area=(b-a)*(e-c)
    N=sum(v[0] for v in columns)+uniform_dead*area-soil
    X=sum(x*v[0]+v[1] for x,v in zip((-spacing/2,spacing/2),columns))+uniform_dead*area*(a+b)/2-sx
    Z=sum(v[2] for v in columns)+uniform_dead*area*(c+e)/2-sz
    lines=[]
    if xlo>-length/2:lines.append(((a,c),(a,e)))
    if xhi<length/2:lines.append(((b,c),(b,e)))
    if zlo>-width/2:lines.append(((a,c),(b,c)))
    if zhi<width/2:lines.append(((a,e),(b,e)))
    per=sum(math.dist(p,q) for p,q in lines)
    base={"area_m2":area,"inside_soil_kn":soil,"perimeter_m":per,"V_kn":N,"first_x_knm":X,"first_z_knm":Z,
          "v_mpa":None,"line_equilibrium_residual":None}
    if not per:return base
    H=np.zeros((3,3))
    for p,q in lines:
        u=np.array([1,*p]);v=np.array([1,*q])
        H+=math.dist(p,q)*(2*np.outer(u,u)+np.outer(u,v)+np.outer(v,u)+2*np.outer(v,v))/6
    load=np.array([N,X,Z])
    if np.linalg.matrix_rank(H)<3:return base|{"line_equilibrium_residual":"rank deficient perimeter"}
    coef=np.linalg.solve(H,load);vmax=max(abs(np.array([1,*p])@coef) for line in lines for p in line)/(1000*d)
    # Preserve elastic line demand and nominal conservative biaxial magnification.
    nominal=(abs(N)+1.5*(abs(X)/(b-a)+abs(Z)/(e-c)))/(1000*d*per)
    return base|{"v_mpa":max(float(vmax),nominal),"elastic_line_v_mpa":float(vmax),"nominal_v_mpa":nominal,
                 "line_equilibrium_residual":float(max(abs(H@coef-load)))}
