"""Elastic in-plane anchor shear and union of clipped projected cone areas."""
import math

def bolt_coordinates(pitch_B_m, pitch_L_m, count):
    if count not in (4,6) or min(pitch_B_m,pitch_L_m)<=0:
        raise ValueError("Expected 4 or 6 bolts on a positive rectangular pitch")
    ys=(-pitch_L_m/2,pitch_L_m/2) if count==4 else (-pitch_L_m/2,0.,pitch_L_m/2)
    return [(x,y) for y in ys for x in (-pitch_B_m/2,pitch_B_m/2)]

def bolt_shear_vectors(points, vx, vy, torque):
    """Return signed forces balancing in-plane demand at actual coordinates."""
    jp=sum(x*x+y*y for x,y in points)
    if jp<=0: raise ValueError("Degenerate bolt group")
    return [{"x_m":x,"y_m":y,"Vx_kn":vx/len(points)-torque*y/jp,
             "Vy_kn":vy/len(points)+torque*x/jp} for x,y in points]

def projected_area(points, half_width, clip):
    """Exact union of square projected areas within rectangular substrate.
    All coordinates and dimensions must use the same length unit.
    """
    l,r,b,t=clip
    rects=[(max(l,x-half_width),min(r,x+half_width),max(b,y-half_width),min(t,y+half_width)) for x,y in points]
    rects=[(a,c,d,e) for a,c,d,e in rects if a<c and d<e]
    edges=sorted({x for a,c,_,_ in rects for x in (a,c)})
    area=0.
    for x0,x1 in zip(edges,edges[1:]):
        intervals=sorted((b,t) for l,r,b,t in rects if l<=x0 and r>=x1)
        if not intervals: continue
        start,end=intervals[0]; length=0.
        for lo,hi in intervals[1:]:
            if lo>end: length+=end-start;start,end=lo,hi
            else: end=max(hi,end)
        area+=(x1-x0)*(length+end-start)
    return area

def tension_eccentricity(points,tensions,s_cr):
    """Eccentricity relative to centroid of active anchors (same length units)."""
    active=[(x,y,t) for (x,y),t in zip(points,tensions) if t>1e-8]
    if not active:return {"ex":0.,"ey":0.,"psi_ec_N":1.}
    total=sum(t for x,y,t in active)
    ex=abs(sum(x*t for x,y,t in active)/total-sum(x for x,y,t in active)/len(active))
    ey=abs(sum(y*t for x,y,t in active)/total-sum(y for x,y,t in active)/len(active))
    return {"ex":ex,"ey":ey,"psi_ec_N":1/(1+2*ex/s_cr)/(1+2*ey/s_cr)}
