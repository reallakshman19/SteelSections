"""Exact integrals of compression-only affine soil pressure over rectangles.

Coordinates and dimensions m; pressure kPa. Results kN and kNm.
The design strip reports both full-width resultant and worst local 1 m strip
(at a transverse edge, a conservative upper bound for clipped affine pressure).
"""
import numpy as np
from core.contact_polygon import _clip, _gram


def pressure_integrals(contact,B,L,x0,x1,y0,y1):
    x0,x1=max(x0,-B/2),min(x1,B/2)
    y0,y1=max(y0,-L/2),min(y1,L/2)
    if x1<=x0 or y1<=y0: return (0.,0.,0.)
    if contact.status!="EQUILIBRIUM":
        raise ValueError("No equilibrated soil pressure field")
    p=np.array(contact.pressure_coefficients)
    rectangle=[(2*x0/B,2*y0/L),(2*x1/B,2*y0/L),(2*x1/B,2*y1/L),(2*x0/B,2*y1/L)]
    f=(_gram(_clip(rectangle,p))@p)*B*L
    return float(f[0]),float(f[1]*B/2),float(f[2]*L/2)


def _edge_line_result(contact,B,L,axis,face,edge):
    """Integral of positive affine pressure along line from face to slab edge.
    Return force per metre and first moment about face.
    """
    domain=B if axis==0 else L
    if abs(face)>=domain/2:return 0.,0.
    q=contact.pressure_coefficients
    slope=q[axis+1]*2/domain
    a=q[0]+q[2-axis]*edge # edge = normalized orthogonal coordinate
    lo,hi=sorted((face,domain/2 if face>=0 else -domain/2))
    if hi<=lo:return 0.,0.
    if a+slope*lo<=0 and a+slope*hi<=0:return 0.,0.
    if slope!=0:
        root=-a/slope
        if slope>0:lo=max(lo,root)
        else:hi=min(hi,root)
    if hi<=lo:return 0.,0.
    load=a*(hi-lo)+slope*(hi**2-lo**2)/2
    moment=a*(hi**2-lo**2)/2+slope*(hi**3-lo**3)/3-face*load
    return max(0.,load),abs(moment)


def footing_strip_demands(contact,B,L,pedestal,dx,dz):
    if min(B,L,pedestal,dx,dz)<=0 or pedestal>min(B,L):
        raise ValueError("Pedestal/effective depths do not fit footing")
    if contact.status!="EQUILIBRIUM":raise ValueError("No equilibrated soil pressure field")
    answer={}
    for k,axis,dim,depth in (("x",0,B,dx),("z",1,L,dz)):
        moments=[]; shears=[]; integrated=[]
        for sign in (-1,1):
            face=sign*pedestal/2
            for edge in (-1,1):
                _,m=_edge_line_result(contact,B,L,axis,face,edge);moments.append(m)
                v,_=_edge_line_result(contact,B,L,axis,sign*(pedestal/2+depth),edge)
                shears.append(v)
            a,b=sorted((face,sign*dim/2))
            if axis==0:
                F,X,Y=pressure_integrals(contact,B,L,a,b,-L/2,L/2);integrated.append(abs(X-face*F)/L)
            else:
                F,X,Y=pressure_integrals(contact,B,L,-B/2,B/2,a,b);integrated.append(abs(Y-face*F)/B)
        answer[k]={"moment_knm_m":max(moments),"shear_kn_m":max(shears),
                    "full_width_average_moment_knm_m":max(integrated)}
    return answer


def punching_demand(contact,B,L,pedestal,critical_offset):
    """Net soil force outside internal rectangular critical region, gross of
    downward distributed dead load (conservative when that load acts downward).
    Free footing boundaries are excluded from the available shear perimeter.
    """
    half=pedestal/2+critical_offset
    total,*_=pressure_integrals(contact,B,L,-B/2,B/2,-L/2,L/2)
    inside,*_=pressure_integrals(contact,B,L,-half,half,-half,half)
    perimeter=(2*min(2*half,L) if half<B/2 else 0.)+(2*min(2*half,B) if half<L/2 else 0.)
    return {"outside_kn":max(0.,total-inside),"inside_kn":inside,"perimeter_m":perimeter,
            "clipped":half>=min(B,L)/2,"full_perimeter_m":8*half}
