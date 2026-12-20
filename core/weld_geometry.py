"""Sharp-corner perimeter weld line integrals with centroid/product inertia.
Open section idealizations omit root radii and access; actual weld path is a
project detail. Return conservative axis moduli including product-inertia coupling.
"""
import math

def line_properties(points,throat):
    A=X=Y=Ix=Iy=Ixy=0.
    for (x,y),(u,v) in zip(points,points[1:]+points[:1]):
        a=throat*math.hypot(u-x,v-y)
        A+=a;X+=a*(x+u)/2;Y+=a*(y+v)/2
        Ix+=a*(y*y+y*v+v*v)/3
        Iy+=a*(x*x+x*u+u*u)/3
        Ixy+=a*(2*x*y+x*v+u*y+2*u*v)/6
    cx,cy=X/A,Y/A
    Ix-=A*cy*cy;Iy-=A*cx*cx;Ixy-=A*cx*cy
    det=Ix*Iy-Ixy*Ixy
    if det<=0: raise ValueError("Degenerate weld path")
    shifted=[(x-cx,y-cy) for x,y in points]
    zx=1/max(abs((Iy*y-Ixy*x)/det) for x,y in shifted)
    zy=1/max(abs((Ix*x-Ixy*y)/det) for x,y in shifted)
    return A,zx,zy,Ix+Iy,max(math.hypot(x,y) for x,y in shifted)

def open_profile(sec):
    D,B,t,T=(v*1000 for v in (sec.D,sec.B,sec.t,sec.T))
    if sec.section_type=="EA":
        return [(0,0),(B,0),(B,T),(t,T),(t,D),(0,D)]
    if sec.section_type=="PFC":
        return [(0,0),(B,0),(B,T),(t,T),(t,D-T),(B,D-T),(B,D),(0,D)]
    raise ValueError("Unsupported open weld profile")
