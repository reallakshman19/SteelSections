"""Signed elastic weld-line group for explicitly accessible segments.
Coordinates and reference in mm; forces kN and moments kNm; throat mm.
Linear vector stress has a convex norm on each straight segment, so maxima
are attained at segment endpoints. No assumption of inaccessible perimeter.
"""
import math
import numpy as np

def evaluate_weld_path(spec,throat,pw,N,Vx,Vy,Mx,My,T):
    if not isinstance(spec,dict) or set(spec)!={"segments_mm","reference_mm"}:raise ValueError("Actual weld path requires segments_mm and reference_mm")
    seg=np.asarray(spec["segments_mm"],dtype=float);ref=np.asarray(spec["reference_mm"],dtype=float)
    if seg.ndim!=3 or seg.shape[1:]!=(2,2) or len(seg)<2 or ref.shape!=(2,) or not np.isfinite(seg).all() or not np.isfinite(ref).all():
        raise ValueError("Invalid weld line/ref geometry")
    if throat<=0 or pw<=0:raise ValueError("Invalid weld throat/strength")
    length=np.linalg.norm(seg[:,1]-seg[:,0],axis=1)
    if np.any(length<=0):raise ValueError("Zero length weld segment")
    # Exact duplicate (either orientation) would falsely increase area.
    keys=[tuple(sorted(tuple(p) for p in line)) for line in seg]
    if len(set(keys))!=len(keys):raise ValueError("Duplicate weld segment")
    # Collinear overlapping lines must not count twice.
    for i,(a,b) in enumerate(seg):
        d=b-a;l=length[i];v=d/l
        for c,e in seg[i+1:]:
            delta=np.stack([c-a,e-a]);cross=delta[:,0]*v[1]-delta[:,1]*v[0]
            if max(abs(cross))<1e-8:
                lo,hi=sorted(delta@v)
                if min(l,hi)-max(0.,lo)>1e-8:raise ValueError("Overlapping weld segments")
    weights=throat*length;A=float(weights.sum());center=np.average(seg.mean(axis=1),axis=0,weights=weights)
    xy=seg-center;S=np.zeros((2,2))
    for (a,b),w in zip(xy,weights):
        S+=w*(np.outer(a,a)/3+np.outer(b,b)/3+(np.outer(a,b)+np.outer(b,a))/6)
    if np.linalg.det(S)<=0:raise ValueError("Weld path lacks biaxial moment resistance")
    force=np.array([Vx,Vy,N])*1000
    moment=np.array([Mx,My,T])*1e6+np.cross(np.r_[ref-center,0],force)
    # first moments of normal traction in x,y equal (-My,Mx).
    slope=np.linalg.solve(S,np.array([-moment[1],moment[0]]))
    endpoints=xy.reshape(-1,2)
    normal=force[2]/A+endpoints@slope
    shear=force[:2]/A+moment[2]/np.trace(S)*np.column_stack([-endpoints[:,1],endpoints[:,0]])
    stress=np.sqrt(normal**2+np.sum(shear**2,axis=1));i=int(np.argmax(stress))
    return {"area_mm2":A,"centroid_mm":center.tolist(),"J_mm4":float(np.trace(S)),
        "maximum_stress_mpa":float(stress[i]),"endpoint_mm":(endpoints[i]+center).tolist(),
        "Weld UR":float(stress[i]/pw),"basis":"Explicit accessible weld lines, signed resultant at supplied reference; elastic line-group only."}
