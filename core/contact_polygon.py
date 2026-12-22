"""Compression-only affine rectangular contact: exact clipped polygon integration.

Coordinates normalized to [-1,1]^2, unknown pressure normalized by P/area.
Moments use the existing positive first-moment convention; caller translates
signed global reactions into that convention. No grid or artificial pressure cap.
"""
from dataclasses import dataclass
import math
import numpy as np

RECT = [(-1.,-1.),(1.,-1.),(1.,1.),(-1.,1.)]

@dataclass(frozen=True)
class Contact:
    q_max: float
    q_min: float
    area_pct: float
    pressure_coefficients: tuple
    vertices: tuple
    residual: float
    status: str

def _clip(poly, p):
    result=[]
    for a,b in zip(poly,poly[1:]+poly[:1]):
        va=p[0]+p[1]*a[0]+p[2]*a[1]
        vb=p[0]+p[1]*b[0]+p[2]*b[1]
        if va >= 0: result.append(a)
        if (va >= 0) != (vb >= 0):
            t=va/(va-vb)
            result.append((a[0]+t*(b[0]-a[0]),a[1]+t*(b[1]-a[1])))
    return result

def _gram(poly):
    """Integral of outer product [1,x,z] over a polygon by exact triangle rule."""
    g=np.zeros((3,3))
    if len(poly)<3: return g
    for i in range(1,len(poly)-1):
        tri=np.array([poly[0],poly[i],poly[i+1]])
        u,v=tri[1]-tri[0],tri[2]-tri[0]
        area=abs(u[0]*v[1]-u[1]*v[0])/2
        a=np.column_stack((np.ones(3),tri))
        sums=a.sum(axis=0)
        g+=area*(np.outer(sums,sums)+a.T@a)/12
    return g/4

def solve_contact(P, Mx, Mz, B, L):
    if not all(math.isfinite(v) for v in (P,Mx,Mz,B,L)) or min(B,L)<=0:
        raise ValueError("Invalid rectangular contact dimensions/actions")
    if P<=0 or abs(Mz)>=P*B/2 or abs(Mx)>=P*L/2:
        return Contact(9999.,0.,0.,(),(),0.,"NO_EQUILIBRIUM")
    target=np.array([1.,2*Mz/(P*B),2*Mx/(P*L)])
    p=target*np.array([1.,3.,3.])
    # Exact triangular corner: centroid of linearly loaded triangle is 1/4
    # of each leg from peak. Avoid ill-conditioning close to the edge.
    a,b=4*(1-abs(target[1])),4*(1-abs(target[2]))
    if a<=2 and b<=2:
        peak=24/(a*b)
        sx,sz=np.sign(target[1:]); p=np.array([peak*(1-1/a-1/b),peak*sx/a,peak*sz/b])
    for _ in range(100):
        poly=_clip(RECT,p); g=_gram(poly)
        f=g@p-target
        err=float(np.linalg.norm(f,np.inf))
        if err<=1e-9:
            q=P/(B*L)
            values=[max(0.,float(p[0]+p[1]*x+p[2]*z))*q for x,z in RECT]
            return Contact(max(values),min(values),float(g[0,0]*100),
                           tuple(map(float,p*q)),tuple(poly),err,"EQUILIBRIUM")
        try: delta=np.linalg.solve(g,-f)
        except np.linalg.LinAlgError: break
        # Convex energy line search; its gradient is the resultant residual.
        energy=lambda x, gram: .5*float(x@gram@x)-float(target@x)
        current=energy(p,g)
        step=1.
        for _ in range(40):
            test=p+step*delta; gt=_gram(_clip(RECT,test))
            if energy(test,gt)<=current+1e-4*step*float(f@delta)+1e-13:
                p=test; break
            step*=.5
        else: break
    return Contact(9999.,0.,0.,(),(),float(err),"NONCONVERGENCE")
