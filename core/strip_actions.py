"""Longitudinal strip actions using clipped affine pressure and discrete column loads.
Dead load modeled as a uniformly distributed equivalent; local column footprint,
transverse design and punching remain separate engineering checks.
"""
import numpy as np
from scipy.optimize import brentq
from core.contact_polygon import solve_contact, _clip, _gram

def strip_actions(length,width,spacing,dead,columns,transverse_moment=0.):
    locations=(-spacing/2,spacing/2)
    P=dead+sum(n for n,m in columns)
    M=sum(x*n+m for x,(n,m) in zip(locations,columns))
    c=solve_contact(P,transverse_moment,M,length,width)
    if c.status!="EQUILIBRIUM":
        return {"status":c.status,"q_max":c.q_max,"rows":[]}
    coeff=np.array(c.pressure_coefficients)
    poly=list(c.vertices)
    def actions(x, include):
        cut=_clip(poly,np.array([2*x/length,-1.,0.]))
        r=_gram(cut)@coeff*length*width
        distance=x+length/2
        v=r[0]-dead*distance/length
        m=x*r[0]-r[1]*length/2-dead*distance**2/(2*length)
        for xi,(n,mi) in zip(locations,columns):
            if xi<x or (xi==x and include):
                v-=n;m-=n*(x-xi);m+=mi
        return float(v),float(m)
    bounds=sorted(set([-length/2,*locations,length/2,*[x*length/2 for x,z in poly]]))
    candidates=set(bounds)
    # A clipped affine pressure yields a piecewise polynomial resultant.
    # Find interior zero-shear roots; include discontinuity limits.
    for lo,hi in zip(bounds,bounds[1:]):
        xs=np.linspace(lo,hi,17)
        for a,b in zip(xs,xs[1:]):
            aa=float(np.nextafter(a,b));bb=float(np.nextafter(b,a))
            fa=actions(aa,True)[0];fb=actions(bb,False)[0]
            if fa*fb<0:
                candidates.add(brentq(lambda x:actions(x,False)[0],aa,bb))
    # Root numerical noise at an existing boundary must not create a
    # duplicate physical cut. Retain actual column discontinuities exactly.
    tol=1e-9*length
    canonical=list(bounds)
    for x in sorted(candidates):
        if all(abs(x-y)>tol for y in canonical):canonical.append(x)
    rows=[]
    for x in sorted(canonical):
        for side in ([False,True] if x in locations else [True]):
            v,m=actions(x,side);rows.append({"x_m":x,"side":"right" if side else "left","V_kn":v,"M_knm":m})
    return {"status":c.status,"q_max":c.q_max,"positive_M_knm":max(r["M_knm"] for r in rows),
            "negative_M_knm":min(r["M_knm"] for r in rows),"max_shear_kn":max(abs(r["V_kn"]) for r in rows),
            "rows":rows,"end_residual":max(abs(v) for v in actions(length/2,True))}
