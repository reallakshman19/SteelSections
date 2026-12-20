"""Rigid elastic fixture on unilateral concrete / anchor springs.

This is action recovery, not EN 1992-4 resistance or a plate-flexibility check.
Coordinates in m, force in kN, pressure in kPa. Both stiffnesses must be
project-supplied: foundation pressure/displacement (kN/m³) and each anchor
force/displacement (kN/m). No tensile concrete or compressive anchors.
"""
import math
import numpy as np
from core.contact_polygon import RECT, _clip, _gram


def compatible_plate(B, L, points, normal, first_x, first_y, kc, kb):
    values = (B, L, normal, first_x, first_y, kc, kb)
    if not all(math.isfinite(v) for v in values) or min(B,L,kc,kb)<=0:
        raise ValueError("Plate dimensions and both specified stiffnesses must be finite and positive")
    if len(points)<3 or any(abs(x)>=B/2 or abs(y)>=L/2 for x,y in points):
        raise ValueError("Anchor coordinates must be inside the contact plate")
    Q = np.array([[1,2*x/B,2*y/L] for x,y in points])
    if np.linalg.matrix_rank(Q)<3:
        raise ValueError("Anchor layout cannot resist both bending components")
    target=np.array([normal,2*first_x/B,2*first_y/L])
    scale=max(kc*B*L,kb)
    C=kc*B*L/scale; K=kb/scale
    def state(p):
        G=_gram(_clip(RECT,p))
        active=Q[Q@p<0]
        tangent=C*G+K*(active.T@active)
        return tangent@p-target,tangent
    p=np.linalg.solve(C*np.diag([1.,1/3,1/3])+K*Q.T@Q,target)
    tolerance=1e-9*max(1.,float(np.max(np.abs(target))))
    for iteration in range(100):
        f,H=state(p)
        if np.max(np.abs(f))<=tolerance:
            G=_gram(_clip(RECT,p))
            contact=C*G@p
            tensions=np.maximum(-K*Q@p,0.)
            pressure=max(0.,max(float(p[0]+p[1]*x+p[2]*y) for x,y in RECT))*kc/scale
            return {"compression_kn":float(contact[0]),"tensions_kn":tensions.tolist(),
                    "peak_pressure_kpa":pressure,"contact_area_pct":100*float(G[0,0]) if pressure>0 else 0.,
                    "compression_first_x_knm":float(contact[1]*B/2),
                    "compression_first_y_knm":float(contact[2]*L/2),
                    "displacement_coefficients_m":(p/scale).tolist(),
                    "residual_kn_equivalent":float(np.max(np.abs(f))),"iterations":iteration+1}
        # The active set Hessian can be rank-deficient near contact transitions;
        # use least-squares plus a tiny scale-independent regularization.
        delta=np.linalg.solve(H+np.eye(3)*1e-12,-f)
        E=lambda a,h: .5*float(a@(h@a))-float(target@a)
        current=E(p,H)
        step=1.
        for _ in range(45):
            trial=p+step*delta; _,ht=state(trial)
            if E(trial,ht)<=current+1e-4*step*float(f@delta)+1e-12*max(1,abs(current)):
                p=trial;break
            step*=.5
        else: break
    raise ValueError("Rigid fixture spring equilibrium did not converge")
