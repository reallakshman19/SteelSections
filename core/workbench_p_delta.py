"""Consistent geometric-stiffness iteration for the canonical frame path.

Small-rotation P-Delta, not a finite-rotation/corotational solver. The same
updated axial stiffness is used for the final equilibrium and force recovery.
"""
from __future__ import annotations
import numpy as np
from scipy.sparse.linalg import splu
from core.frame_stability import require_positive_stiffness

DOFS = ("DX", "DY", "DZ", "RX", "RY", "RZ")
RXNS = ("RxnFX", "RxnFY", "RxnFZ", "RxnMX", "RxnMY", "RxnMZ")


def solve_consistent_p_delta(fe, max_iter):
    from Pynite import Analysis

    free, fixed, d2 = Analysis._partition_D(fe)
    free = np.asarray(free, dtype=int)
    fixed = np.asarray(fixed, dtype=int)
    d2 = np.asarray(d2, dtype=float).reshape(-1)
    nodes = sorted(fe.nodes.values(), key=lambda node: node.ID)
    # Canonical workbench contains frame members and support springs, not
    # tension/compression-only inter-node elements. Each combination starts
    # with its own spring state, avoiding cross-combination reaction leakage.
    directional = [getattr(node, "spring_" + dof) for node in nodes for dof in DOFS
                   if getattr(node, "spring_" + dof)[1] is not None]

    # The initial elastic matrix is often identical across all combinations.
    # Keep only exact matrix witnesses, separately for elastic and tangent K.
    certificates = {}

    def checked_free(K, combo, stage):
        kff = K[free, :][:, free].tocsr()
        previous = certificates.get(stage)
        if previous is None or (kff != previous).nnz:
            require_positive_stiffness(kff, f"P_DELTA_{stage}_STIFFNESS: {combo.name}")
            certificates[stage] = kff
        return kff

    def solve(K, kff, p, combo):
        _d = np.zeros(len(nodes) * 6)
        _d[fixed] = d2
        if free.size:
            try:
                _d[free] = splu(kff.tocsc()).solve(
                    p[free] - K[free, :][:, fixed] @ d2)
            except RuntimeError as exc:
                raise ValueError(f"P_DELTA_MECHANISM: {combo.name}: {exc}") from exc
        if not np.all(np.isfinite(_d)):
            raise ValueError(f"P_DELTA_NONFINITE: {combo.name}")
        Analysis._store_displacements(fe, _d[free].reshape(-1,1), d2.reshape(-1,1),
                                      free.tolist(), fixed.tolist(), combo)
        return _d

    receipts = {}
    fe.solution = "P-Delta"
    for combo in fe.load_combos.values():
        c = combo.name
        for spring in directional:
            spring[2] = True
        p = (fe.P(c) - fe.FER(c)).ravel()
        ke = fe.Ke(c, log=False, check_stability=False, sparse=True).tocsr()
        d = solve(ke, checked_free(ke, combo, "ELASTIC"), p, combo)
        # Separate force and moment tolerances. Absolute 1e-7 engineering-unit
        # floor; local nodal load scale only. Global statics tolerance is
        # unchanged and checked independently, not replaced by this receipt.
        trans = free[free % 6 < 3]
        rot = free[free % 6 >= 3]
        def absmax(a):
            return float(np.max(np.abs(a), initial=0.))
        ftol = 1e-7 * max(1., absmax(p[trans]))
        mtol = 1e-7 * max(1., absmax(p[rot]))
        for iteration in range(1, max_iter + 1):
            active_ok = Analysis._check_TC_convergence(fe, c, log=False)
            if not active_ok:
                ke = fe.Ke(c, log=False, check_stability=False, sparse=True).tocsr()
            K = (ke + fe.Kg(c, log=False, sparse=True, first_step=False).tocsr()).tocsr()
            # A small residual alone also describes an inverted post-buckling
            # solution. Certify the current active-set tangent before accepting
            # or solving it, including the final no-update iteration.
            kff = checked_free(K, combo, "TANGENT")
            residual = K @ d - p
            fnorm, mnorm = absmax(residual[trans]), absmax(residual[rot])
            if active_ok and fnorm <= ftol and mnorm <= mtol:
                break
            d = solve(K, kff, p, combo)
        else:
            raise ValueError(f"P_DELTA_NONCONVERGENCE: {c} within {max_iter} updates")
        # Reactions from exactly the final K, then the external active support
        # spring action. Only fixed DOFs carry restraint reactions.
        R = np.zeros_like(d)
        R[fixed] = residual[fixed]
        for node in nodes:
            for i, (dof, rxn) in enumerate(zip(DOFS, RXNS)):
                idx = node.ID * 6 + i
                spring = getattr(node, "spring_" + dof)
                if spring[0] is not None and spring[2]:
                    R[idx] -= float(spring[0]) * d[idx]
                getattr(node, rxn)[c] = float(R[idx])
        receipts[c] = {"status": "CONVERGED", "iterations": iteration,
                       "tangent_stiffness_status": "VERIFIED_POSITIVE",
                       "free_force_max_kn": fnorm, "free_moment_max_knm": mnorm,
                       "force_tolerance_kn": ftol, "moment_tolerance_knm": mtol,
                       "active_directional_springs": sum(bool(s[2]) for s in directional)}
    return receipts
