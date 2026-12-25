"""Continuous linear-static member translation extrema in the actual solver basis.

PyNite 3.3 linear BeamSeg displacements are polynomials of degree <=5 on
each load segment. Recover them in a normalized Chebyshev basis, locate
stationary points of the squared vector norm, and evaluate actual segment
displacements there. Includes endpoints and actual global nodal values.
"""
from __future__ import annotations

import math
import numpy as np
from numpy.polynomial import chebyshev as ch

# Six distinct Chebyshev-Lobatto samples exactly span a degree-five polynomial.
_T = np.cos(np.arange(6) * np.pi / 5)
_V = ch.chebvander(_T, 5)
_INTERPOLATION = np.linalg.inv(_V)


def _stationary_parameters(values):
    """Roots of d(||u||²)/dt on the normalized interval [-1, 1]."""
    scale = float(np.max(np.abs(values)))
    if not scale:
        return []
    c = _INTERPOLATION @ (values / scale)
    # Roundoff-only trailing modes from polynomial recovery need not become
    # poorly conditioned high-order roots.
    c[np.abs(c) < 32 * np.finfo(float).eps] = 0.
    squared = np.zeros(11)
    for axis in range(3):
        term = ch.chebmul(c[:, axis], c[:, axis])
        squared[:len(term)] += term
    deriv = ch.chebtrim(ch.chebder(squared), tol=64 * np.finfo(float).eps)
    if len(deriv) <= 1:
        return []
    return [float(root.real) for root in ch.chebroots(deriv)
            if abs(root.imag) <= 1e-7 and -1 < root.real < 1]


def member_peak_translation(member, combo, min_best_m: float = 0.0):
    """Return actual norm, member-local station and signed global components.

    Uses the existing linear solver's load segments; lossless Chebyshev coefficient
    triangle-inequality bound prunes segments provably below min_best_m.
    """
    best = None
    best_norm_m = max(0.0, float(min_best_m))
    offset = 0.
    for sub in member.sub_members.values():
        if not sub.active[combo]:
            offset += sub.L()
            continue
        sub.deflection("dx", 0., combo)  # initialize actual combination segments
        zs, ys = sub.SegmentsZ, sub.SegmentsY
        if len(zs) != len(ys):
            raise ValueError("Unexpected PyNite displacement segment topology")
        T3_T = None
        for z, y in zip(zs, ys):
            if not (math.isclose(z.x1, y.x1, abs_tol=1e-10)
                    and math.isclose(z.x2, y.x2, abs_tol=1e-10)):
                raise ValueError("Unaligned PyNite displacement segments")
            length = z.length()
            def evaluate(t):
                x = (float(t) + 1.) * length / 2.
                return np.array([z.axial_deflection(x), z.deflection(x),
                                 y.deflection(x)], dtype=float)
            values = np.array([evaluate(t) for t in _T])
            if not np.all(np.isfinite(values)):
                raise ValueError("Non-finite displacement recovery")
            # Lossless Chebyshev L1-sum upper bound: max ||u(t)||_2 <= ||sum(|c_k|)||_2
            coeffs = _INTERPOLATION @ values
            ub = float(np.linalg.norm(np.sum(np.abs(coeffs), axis=0)))
            if ub <= best_norm_m:
                continue
            if T3_T is None:
                T3_T = sub.T()[:3, :3].T
            for t in [-1., 1., *_stationary_parameters(values)]:
                local = evaluate(t)
                norm = float(np.linalg.norm(local))
                if norm > best_norm_m or best is None:
                    if best is None or norm > best["norm_m"]:
                        best_norm_m = max(best_norm_m, norm)
                        best = {"norm_m": norm, "station_m": float(offset + z.x1 + (t + 1) * length / 2),
                                "global_mm": [float(v) * 1000 for v in T3_T @ local]}
        offset += sub.L()
    return best


def pdelta_element_translation(sub, combo, t):
    """Conforming discrete Euler–Bernoulli field of the solved frame element.

    The P-Delta tangent is assembled in a fixed reference local frame.
    Recover its kinematic field from solved end translations and rotations,
    not BeamSeg's separate force-integrated polynomial/rational approximations.
    With released DOFs PyNite condenses elastic and geometric matrices
    separately; a common physical released-end rotation is not established.
    """
    if any(sub.Releases):
        raise ValueError("P-Delta released-member continuous field not verified")
    t = float(t)
    if not 0. <= t <= 1.:
        raise ValueError("P-Delta interpolation station outside element")
    d = sub.d(combo).ravel()
    L = sub.L()
    h1, h2 = 1 - 3*t*t + 2*t**3, L*(t - 2*t*t + t**3)
    h3, h4 = 3*t*t - 2*t**3, L*(-t*t + t**3)
    local = np.array([(1-t)*d[0] + t*d[6],
                      h1*d[1] + h2*d[5] + h3*d[7] + h4*d[11],
                      h1*d[2] - h2*d[4] + h3*d[8] - h4*d[10]])
    return sub.T()[:3, :3].T @ local


def _pdelta_member_peak(member, combo, min_best_m):
    best = None
    offset = 0.
    threshold = float(min_best_m)
    for sub in member.sub_members.values():
        L = sub.L()
        if sub.active[combo] and not any(sub.Releases):
            values = np.array([pdelta_element_translation(sub, combo, (t+1)/2)
                               for t in _T])
            if not np.all(np.isfinite(values)):
                raise ValueError("Non-finite P-Delta displacement interpolation")
            ub = float(np.linalg.norm(np.sum(np.abs(_INTERPOLATION @ values), axis=0)))
            if ub > threshold:
                # Endpoint translations have already been included directly
                # from authoritative global nodes. Only interior stationary
                # points can supersede those values.
                for t in _stationary_parameters(values):
                    vector = pdelta_element_translation(sub, combo, (t+1)/2)
                    norm = float(np.linalg.norm(vector))
                    if norm > threshold:
                        threshold = norm
                        best = {"norm_m":norm,"station_m":float(offset+(t+1)*L/2),
                                "global_mm":(1000*vector).tolist()}
        offset += L
    return best


def frame_peak_translation(model, sls_combos):
    best = {"max_mm": 0., "combo": next(iter(sls_combos)), "member": None,
            "station_m": None, "node": None, "global_mm": [0., 0., 0.]}
    pdelta = getattr(model, "solution", None) == "P-Delta"
    withheld = set()
    for combo in sls_combos:
        for name, node in model.nodes.items():
            vector = [1000.*float(getattr(node, a)[combo]) for a in ("DX","DY","DZ")]
            value = math.hypot(*vector)
            if value > best["max_mm"]:
                best = {"max_mm": value,"combo": combo,"member": None,
                        "station_m": None,"node": name,"global_mm": vector}
        for name, member in model.members.items():
            if pdelta:
                if any(sub.active[combo] and any(sub.Releases) for sub in member.sub_members.values()):
                    withheld.add(name)
                peak = _pdelta_member_peak(member, combo, best["max_mm"] * 0.001)
            else:
                peak = member_peak_translation(member, combo, best["max_mm"] * 0.001)
            if peak is not None and peak["norm_m"]*1000 > best["max_mm"]:
                best = {"max_mm": peak["norm_m"]*1000,"combo":combo,"member":name,
                        "station_m":peak["station_m"],"node":None,"global_mm":peak["global_mm"]}
    if pdelta:
        best["basis"] = ("maximum resultant global translation of solved nodes and conforming "
                         "discrete P-Delta Hermite field; refine mesh for interior loads")
        best["coverage"] = "NODAL_ONLY_FOR_RELEASED_MEMBERS" if withheld else "DISCRETE_MESH_REVIEW"
        best["withheld_member_ids"] = sorted(withheld)
    else:
        best["basis"] = "maximum absolute resultant global translation, continuous linear member and nodes"
    return best
