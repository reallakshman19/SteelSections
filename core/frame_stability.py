"""Elastic bifurcation diagnostic from first-order signed axial forces.

Euler-Bernoulli 3D centroid beams with St Venant torsion, explicit homogeneous support restraints,
axial-only knee braces and straight undeformed geometry. Does not model
warping, load-height destabilization, material yielding or imperfections.
The positive eigenvalue factor is a diagnostic, not a BS 5950 resistance.
"""
from __future__ import annotations

from collections import OrderedDict
import hashlib
import json
import math
from typing import Any
import numpy as np
from scipy.linalg import eigh
from scipy.sparse import coo_matrix, diags, csr_matrix
from scipy.sparse.linalg import eigsh, splu, LinearOperator, ArpackNoConvergence, spsolve_triangular
from scipy.sparse.csgraph import reverse_cuthill_mckee
from core.spatial_axes import member_axes

_TEMPLATE_CACHE: OrderedDict[tuple[Any, ...], dict[str, Any]] = OrderedDict()
_MAX_TEMPLATES = 12


def _remember_template(key, template):
    _TEMPLATE_CACHE[key] = template
    while len(_TEMPLATE_CACHE) > _MAX_TEMPLATES:
        _TEMPLATE_CACHE.popitem(last=False)
    return template


def _beam_stiffness(L: float, E: float, G: float, A: float, Iy: float, Iz: float, J: float) -> np.ndarray:
    k = np.zeros((12, 12))
    for ids, v in (([0, 6], E * A / L), ([3, 9], G * J / L)):
        k[np.ix_(ids, ids)] = v * np.array([[1.0, -1.0], [-1.0, 1.0]])
    for ids, I, s in (([1, 5, 7, 11], Iz, 1), ([2, 4, 8, 10], Iy, -1)):
        q = np.array([
            [12, 6 * L, -12, 6 * L],
            [6 * L, 4 * L * L, -6 * L, 2 * L * L],
            [-12, -6 * L, 12, -6 * L],
            [6 * L, 2 * L * L, -6 * L, 4 * L * L],
        ])
        sign = np.diag([1, s, 1, s])
        k[np.ix_(ids, ids)] = E * I / (L ** 3) * (sign @ q @ sign)
    return k


def _beam_geometric(L: float, p0: float, p1: float) -> np.ndarray:
    # Integral of P(s) dN/dx outer dN/dx; 3 Gauss points exact for
    # linear P and quadratic Hermite derivatives. Compression positive.
    k = np.zeros((12, 12))
    a = np.zeros((4, 4))
    for xi, w in ((-math.sqrt(0.6), 5 / 9), (0.0, 8 / 9), (math.sqrt(0.6), 5 / 9)):
        s = (xi + 1) / 2
        d = np.array([
            (-6 * s + 6 * s * s) / L,
            1 - 4 * s + 3 * s * s,
            (6 * s - 6 * s * s) / L,
            -2 * s + 3 * s * s,
        ])
        a += L * w / 2 * ((1 - s) * p0 + s * p1) * np.outer(d, d)
    for ids, sgn in (([1, 5, 7, 11], 1), ([2, 4, 8, 10], -1)):
        S = np.diag([1, sgn, 1, sgn])
        k[np.ix_(ids, ids)] = S @ a @ S
    return k


_STIFFNESS_FLOOR = 1e-11
# No numerical credit in the gap from the established floor to this
# conservative sparse verification shift.
_CERTIFICATE_SHIFT = 32 * _STIFFNESS_FLOOR
_STIFFNESS_BASIS = "Elastic axial-geometric flexural eigenvalue; 2/4 subdivisions per physical span plus axial breaks; no warping/LTB/follower-load/imperfection or nonlinear equilibrium. Actual declared bilateral support restraints; legacy fixed anchors; explicit beam joint release rotations retained as independent DOFs. Brace Euler diagnostic separately."


class _StiffnessGateError(ValueError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


def _maximum_row_sum(A):
    return float(np.asarray(abs(A).sum(axis=1)).max(initial=0.0))


def _negative_pair(A, *, matrix_relative=False):
    """Find one principal 2x2 negative-energy witness, without dense assembly."""
    A = csr_matrix(A)
    diag = A.diagonal()
    if not np.isfinite(A.data).all() or not np.isfinite(diag).all():
        return False
    # One pass over stored couplings. A strongly negative pair can survive a
    # disconnected singular block. Use symmetric pairs only.
    coo = A.tocoo()
    upper = coo.row < coo.col
    i, j, b = coo.row[upper], coo.col[upper], coo.data[upper]
    if not b.size:
        return False
    a, d = diag[i], diag[j]
    scale = np.maximum(np.maximum(np.abs(a), np.abs(d)), np.abs(b))
    good = (scale > 0) & (a >= 0) & (d >= 0)
    if not np.any(good):
        return False
    i, j, a, d, b, scale = (q[good] for q in (i, j, a, d, b, scale))
    # Use original coefficients for the final energy check. In the unscaled
    # zero-diagonal path, normalize by a local coefficient to avoid overflow.
    a, d, b = a / scale, d / scale, b / scale
    scores = np.abs(b) - np.sqrt(a) * np.sqrt(d)
    k = int(np.argmax(scores))
    if scores[k] <= 0:
        return False
    reverse = float(A[j[k], i[k]]) / scale[k]
    if not math.isclose(reverse, b[k], rel_tol=0.0, abs_tol=_STIFFNESS_FLOOR):
        return False
    coupling = 0.5 * (b[k] + reverse)
    pair = np.array([[a[k], coupling], [coupling, d[k]]])
    _, v = eigh(pair, subset_by_index=[0, 0])
    floor = _STIFFNESS_FLOOR
    if matrix_relative:
        # For an unscaled matrix, reject tiny local directions relative to
        # the full matrix coefficient scale as inconclusive, not negative.
        floor *= float(np.max(np.abs(A.data), initial=0.0)) / scale[k]
    return float(v[:, 0] @ (pair @ v[:, 0])) < -floor


class _WitnessBudgetExhausted(RuntimeError):
    pass


def _negative_sparse_witness(A, symmetry_error):
    """Best effort after failed positivity proof; cannot establish positivity."""
    if _negative_pair(A):
        return True
    n = A.shape[0]
    calls = 0

    def checked_matvec(v):
        nonlocal calls
        calls += 1
        if calls > 160:
            raise _WitnessBudgetExhausted()
        return A @ v

    op = LinearOperator(A.shape, matvec=checked_matvec, dtype=float)
    try:
        # The solver only proposes a direction. Never trust its Ritz value
        # or use a failed search to rule out a negative direction.
        _, vectors = eigsh(op, k=1, which="SA", ncv=16, maxiter=20, tol=1e-6,
                           v0=np.random.default_rng(913).standard_normal(n))
    except ArpackNoConvergence as exc:
        vectors = exc.eigenvectors
    except (ValueError, RuntimeError, ArithmeticError, np.linalg.LinAlgError):
        return False
    if vectors is None or not vectors.size:
        return False
    v = vectors[:, 0]
    norm = np.linalg.norm(v)
    if not math.isfinite(norm) or norm == 0:
        return False
    v = v / norm
    allowance = 8 * np.finfo(float).eps * (n + 8) * _maximum_row_sum(A) + symmetry_error
    energy = float(v @ (A @ v))
    return math.isfinite(energy) and energy < -max(_STIFFNESS_FLOOR, allowance)


def _checked_scale(K):
    d = np.asarray(K.diagonal(), dtype=float)
    if np.any(np.isfinite(d) & (d < 0)):
        raise _StiffnessGateError("FAIL", "Negative elastic stiffness confirmed by a coordinate direction.")
    if np.all(np.isfinite(d)) and np.any(d == 0) and _negative_pair(K, matrix_relative=True):
        raise _StiffnessGateError("FAIL", "Negative elastic stiffness confirmed by a coupled coordinate pair.")
    if np.any(~np.isfinite(d)) or np.any(d <= 0):
        raise _StiffnessGateError("ERROR", "Elastic stiffness not verified: invalid or unrestrained diagonal.")
    return diags(1.0 / np.sqrt(d))


def _verify_stiffness(A, *, build_inverse=True):
    """Require positive elastic stiffness before solving the generalized eigenproblem.

    For large systems use SuperLU only to form a candidate symmetric LDLᵀ
    factor of the shifted stiffness, not as evidence by itself. Verify the
    factors against the original matrix. No closest-to-zero mode can qualify
    a matrix with an untested negative direction.
    """
    try:
        A = csr_matrix(A)
        if not np.isfinite(A.data).all():
            raise _StiffnessGateError("ERROR", "Elastic stiffness not verified: non-finite coefficients.")
        symmetry_error = _maximum_row_sum(A - A.T)
        if symmetry_error > _STIFFNESS_FLOOR:
            raise _StiffnessGateError("ERROR", "Elastic stiffness not verified: matrix is not symmetric.")
        A = ((A + A.T) * 0.5).tocsr()
        n = A.shape[0]
        if n <= 300:
            eigenvalue = float(eigh(A.toarray(), subset_by_index=[0, 0], eigvals_only=True)[0])
            if not math.isfinite(eigenvalue):
                raise _StiffnessGateError("ERROR", "Elastic stiffness not verified: non-finite eigenvalue.")
            if eigenvalue < -_STIFFNESS_FLOOR:
                raise _StiffnessGateError("FAIL", "Negative elastic stiffness confirmed by the smallest algebraic eigenvalue.")
            if eigenvalue <= _STIFFNESS_FLOOR:
                raise _StiffnessGateError("ERROR", "Elastic stiffness not verified: singular or near-singular matrix.")
            return None

        try:
            return _sparse_positive_certificate(A, symmetry_error, build_inverse=build_inverse)
        except _StiffnessGateError as exc:
            if exc.status == "FAIL":
                raise
            if _negative_sparse_witness(A, symmetry_error):
                raise _StiffnessGateError("FAIL", "Negative elastic stiffness confirmed by a checked negative-energy direction.") from exc
            raise
        except (ValueError, RuntimeError, ArithmeticError, np.linalg.LinAlgError) as exc:
            if _negative_sparse_witness(A, symmetry_error):
                raise _StiffnessGateError("FAIL", "Negative elastic stiffness confirmed by a checked negative-energy direction.") from exc
            raise
    except _StiffnessGateError:
        raise
    except (ValueError, RuntimeError, ArithmeticError, np.linalg.LinAlgError) as exc:
        raise _StiffnessGateError("ERROR", f"Elastic stiffness not verified: {exc}") from exc


def _sparse_positive_certificate(A, symmetry_error, *, build_inverse=True):
    n = A.shape[0]
    order = reverse_cuthill_mckee(A, symmetric_mode=True)
    B = A[order, :][:, order].tocsr()
    shifted = B - diags(np.full(n, _CERTIFICATE_SHIFT))
    f = splu(shifted.tocsc(), permc_spec="NATURAL", diag_pivot_thresh=0.0,
             options={"Equil": False, "SymmetricMode": True})
    identity = np.arange(n)
    if not (np.array_equal(f.perm_r, identity) and np.array_equal(f.perm_c, identity)):
        raise _StiffnessGateError("ERROR", "Elastic stiffness not verified: factorization required pivoting.")
    L = f.L.tocsr()
    pivot = f.U.diagonal()
    if not np.isfinite(pivot).all() or not np.isfinite(L.data).all():
        raise _StiffnessGateError("ERROR", "Elastic stiffness not verified: non-finite factors.")
    if np.any(pivot <= 0):
        # Test a physical negative direction against the unshifted matrix;
        # a negative shifted pivot alone could merely mean a weak positive mode.
        i = int(np.argmin(pivot))
        rhs = np.zeros(n); rhs[i] = 1.0
        v = spsolve_triangular(L.T.tocsr(), rhs, lower=False, unit_diagonal=True)
        norm = np.linalg.norm(v)
        if math.isfinite(norm) and norm > 0:
            v /= norm
            energy_error = 8 * np.finfo(float).eps * (n + 8) * _maximum_row_sum(B)
            if float(v @ (B @ v)) < -max(_STIFFNESS_FLOOR, energy_error):
                raise _StiffnessGateError("FAIL", "Negative elastic stiffness confirmed by a checked negative-energy direction.")
        raise _StiffnessGateError("ERROR", "Elastic stiffness not verified: no safely positive factorization.")

    DLt = (diags(pivot) @ L.T).tocsr()
    # A positive diagonal makes LDLᵀ positive definite. Bound the difference
    # to B - shift I in the infinity norm, including a roundoff allowance.
    # Work in row blocks to bound temporary sparse-product size.
    row_terms = int(np.diff(L.indptr).max(initial=0))
    eps = np.finfo(float).eps
    allowance = 8 * eps * (row_terms + 8) * _maximum_row_sum(L) * _maximum_row_sum(DLt)
    limit = _CERTIFICATE_SHIFT - _STIFFNESS_FLOOR - allowance - symmetry_error
    if not math.isfinite(limit) or limit <= 0:
        raise _StiffnessGateError("ERROR", "Elastic stiffness not verified: insufficient numerical margin.")
    for i in range(0, n, 128):
        block = slice(i, i + 128)
        defect = _maximum_row_sum((L[block] @ DLt) - shifted[block])
        if not math.isfinite(defect) or defect >= limit:
            raise _StiffnessGateError("ERROR", "Elastic stiffness not verified: factor residual exceeds the positive margin.")

    if not build_inverse:
        return None
    # Keep the actual generalized solve on the existing unshifted stiffness.
    lu = splu(A.tocsc())
    return LinearOperator(shape=A.shape, matvec=lu.solve, dtype=float)


def verify_constrained_stiffness(K):
    """Require a positive free-DOF stiffness matrix, independent of the RHS.

    Use the same diagonal scaling and verified positive factor certificate as
    elastic bifurcation. Do not form an inverse or discard zero-load DOFs.
    An empty free partition is valid (all physical DOFs explicitly restrained).
    """
    if K.shape[0]:
        S = _checked_scale(K)
        _verify_stiffness((S @ K @ S).tocsr(), build_inverse=False)


def require_positive_stiffness(K, context):
    """Raise with a distinct negative versus unverified stiffness receipt."""
    try:
        verify_constrained_stiffness(K)
    except _StiffnessGateError as exc:
        raise ValueError(f"{context}: {exc}") from exc


def _largest_factor(K, Q, K_scaled=None, S=None, Minv=None):
    """Scaled generalized eigenproblem. Dense reference for small cases;
    sparse with verified positive stiffness and Minv for larger cases."""
    if K_scaled is None:
        K, Q = csr_matrix(K), csr_matrix(Q)
        n = K.shape[0]
        if not n:
            return None
        S = _checked_scale(K)
        K_scaled = (S @ K @ S).tocsr()
        Q_scaled = (S @ Q @ S).tocsr()
        prechecked = False
    else:
        n = K_scaled.shape[0]
        if not n:
            return None
        Q_scaled = (S @ csr_matrix(Q) @ S).tocsr()
        prechecked = True

    if not prechecked:
        Minv = _verify_stiffness(K_scaled)
    if not Q_scaled.nnz:
        return None

    if n <= 300:
        kd, qd = K_scaled.toarray(), Q_scaled.toarray()
        mu, vec = eigh(qd, kd, subset_by_index=[n - 1, n - 1])
    else:
        try:
            mu, vec = eigsh(Q_scaled, k=1, M=K_scaled, Minv=Minv, which="LA", tol=1e-8)
        except (ArpackNoConvergence, RuntimeError) as exc:
            raise ValueError(f"Sparse stability eigenproblem did not converge: {exc}") from exc

    value = float(mu[-1])
    v = vec[:, -1]
    lhs, rhs = Q_scaled @ v, value * (K_scaled @ v)
    residual = np.linalg.norm(lhs - rhs)
    scale = max(np.linalg.norm(lhs), np.linalg.norm(rhs), 1e-12)
    if not math.isfinite(value) or residual / scale > 1e-5:
        raise ValueError("Stability eigenpair residual exceeds tolerance")
    return float(1.0 / value) if value > 1e-12 else None


def _topology_stability_digest(topology: dict[str, Any], sections: dict[str, Any], E: float, G: float, divisions: int) -> str:
    used_secs = {m["section"] for m in topology["members"].values()}
    sec_payload = {
        k: (sections[k].A, sections[k].Ixx, sections[k].Iyy, sections[k].J)
        for k in sorted(used_secs)
    }
    raw = {
        "E": float(E),
        "G": float(G),
        "divisions": int(divisions),
        "nodes": {k: [float(v) for v in topology["nodes"][k]] for k in sorted(topology["nodes"])},
        "members": {
            k: {
                "ni": m["ni"],
                "nj": m["nj"],
                "sec": m["section"],
                "rot90": bool(m.get("rotated_90", False)),
                "rot": float(m.get("section_rotation_deg", 0.0)),
                "pin": bool(m.get("pinned", False)),
                "rel": list(m.get("joint_release_local_dofs", [])),
                "span": float(m.get("physical_span_m", 0.0)),
            }
            for k, m in sorted(topology["members"].items())
        },
        "axial_breaks": topology.get("axial_breaks", {}),
        "restraints": topology.get("support_restraints"),
        "support_nodes": sorted(topology.get("support_nodes", [])),
        "sections": sec_payload,
    }
    return hashlib.sha256(json.dumps(raw, sort_keys=True).encode("utf-8")).hexdigest()


def _build_template(topology: dict[str, Any], sections: dict[str, Any], E: float, G: float, divisions: int) -> dict[str, Any]:
    digest = _topology_stability_digest(topology, sections, E, G, divisions)
    key = (digest,)
    if key in _TEMPLATE_CACHE:
        _TEMPLATE_CACHE.move_to_end(key)
        return _TEMPLATE_CACHE[key]

    nodes = {n: np.array(x, dtype=float) for n, x in topology["nodes"].items()}
    # Split each element linear geometric contribution into base p0 and p1 matrices
    k_entries: list[tuple[np.ndarray, np.ndarray]] = []
    q_entries: list[tuple[np.ndarray, np.ndarray, np.ndarray, str, float, float]] = []
    brace_specs: list[tuple[str, float]] = []

    for name, m in topology["members"].items():
        a, b = nodes[m["ni"]], nodes[m["nj"]]
        L = float(np.linalg.norm(b - a))
        R = np.kron(np.eye(4), member_axes(a, b, m.get("section_rotation_deg", 0.0)))
        sec = sections[m["section"]]
        Iy, Iz = (sec.Ixx, sec.Iyy) if m.get("rotated_90") else (sec.Iyy, sec.Ixx)
        if m.get("pinned"):
            K_loc = np.zeros((12, 12))
            K_loc[np.ix_([0, 6], [0, 6])] = (E * sec.A / L) * np.array([[1.0, -1.0], [-1.0, 1.0]])
            q_unit = np.zeros((12, 12))
            for ids in ([1, 7], [2, 8]):
                q_unit[np.ix_(ids, ids)] = (0.5 / L) * np.array([[1.0, -1.0], [-1.0, 1.0]])
            T_mat = R
            ix_rel: list[int] = []
            k_glob = T_mat.T @ K_loc @ T_mat
            q_glob = T_mat.T @ q_unit @ T_mat
            k_entries.append(((m["ni"], m["nj"], ix_rel), k_glob))
            q_entries.append(((m["ni"], m["nj"], ix_rel), q_glob, q_glob, name, 1.0, 0.0))
            brace_specs.append((name, (math.pi ** 2) * E * min(Iy, Iz) / (L ** 2)))
            continue

        base_n = max(1, math.ceil(divisions * L / m.get("physical_span_m", L) - 1e-9))
        cuts = sorted(set([round(j / base_n, 12) for j in range(base_n + 1)]
                          + list(topology.get("axial_breaks", {}).get(name, ()))))
        n_seg = len(cuts) - 1
        chain: list[Any] = [m["ni"]]
        for j, fraction in enumerate(cuts[1:-1], 1):
            key_n = (name, j)
            nodes[key_n] = a + (b - a) * fraction
            chain.append(key_n)
        chain.append(m["nj"])
        rels_all = m.get("joint_release_local_dofs", [])
        local_matrices = {}

        for j in range(n_seg):
            span_fraction = round(cuts[j + 1] - cuts[j], 12)
            if span_fraction not in local_matrices:
                sub_L = L * span_fraction
                k_loc = _beam_stiffness(sub_L, E, G, sec.A, Iy, Iz, sec.J)
                g0_loc = _beam_geometric(sub_L, 1.0, 0.0)
                g1_loc = _beam_geometric(sub_L, 0.0, 1.0)
                local_matrices[span_fraction] = (
                    k_loc, g0_loc, g1_loc, R.T @ k_loc @ R, R.T @ g0_loc @ R, R.T @ g1_loc @ R
                )
            k_loc, g0_loc, g1_loc, k_std, g0_std, g1_std = local_matrices[span_fraction]
            releases = [d for d in rels_all if (d < 6 and j == 0) or (d >= 6 and j == n_seg - 1)]
            if not releases:
                kk, qq0, qq1 = k_std, g0_std, g1_std
            else:
                T_mat = np.zeros((12, 12 + len(releases)))
                T_mat[:, :12] = R
                for i, row in enumerate(releases):
                    T_mat[row, :] = 0.0
                    T_mat[row, 12 + i] = 1.0
                kk = T_mat.T @ k_loc @ T_mat
                qq0 = T_mat.T @ g0_loc @ T_mat
                qq1 = T_mat.T @ g1_loc @ T_mat
            w0 = 1.0 - cuts[j]
            w1 = 1.0 - cuts[j + 1]
            k_entries.append(((chain[j], chain[j + 1], releases), kk))
            q_entries.append(((chain[j], chain[j + 1], releases), qq0, qq1, name, w0, w1))

    ids = {n: 6 * i for i, n in enumerate(nodes)}
    extra = 6 * len(nodes)
    elem_ixs: list[np.ndarray] = []
    for na, nb, releases in [x[0] for x in k_entries]:
        ia, ib = ids[na], ids[nb]
        base = [ia, ia + 1, ia + 2, ia + 3, ia + 4, ia + 5, ib, ib + 1, ib + 2, ib + 3, ib + 4, ib + 5]
        if releases:
            base.extend(range(extra, extra + len(releases)))
            extra += len(releases)
        elem_ixs.append(np.asarray(base, dtype=np.int32))
    ndof = extra

    k_rows_parts, k_cols_parts, k_vals_parts = [], [], []
    for ix, (_, kk) in zip(elem_ixs, k_entries):
        m_dim = len(ix)
        k_rows_parts.append(np.repeat(ix, m_dim))
        k_cols_parts.append(np.tile(ix, m_dim))
        k_vals_parts.append(kk.ravel())

    fixed_list: list[int] = []
    restraints = topology.get("support_restraints")
    if restraints is None:
        restraints = {n: {"fixed": (True,) * 6, "springs": {}, "directions": {}} for n in topology["support_nodes"]}
    dofs = ("DX", "DY", "DZ", "RX", "RY", "RZ")
    for node, spec in restraints.items():
        base_id = ids[node]
        for j, flag in enumerate(spec["fixed"]):
            if flag:
                fixed_list.append(base_id + j)
        for dof, kval in spec.get("springs", {}).items():
            if spec.get("directions", {}).get(dof) is not None:
                tpl = {"error": _StiffnessGateError("NOT_EVALUATED", "Elastic buckling factor not qualified for unilateral support springs")}
                return _remember_template(key, tpl)
            j = base_id + dofs.index(dof)
            k_rows_parts.append(np.array([j], dtype=np.int32))
            k_cols_parts.append(np.array([j], dtype=np.int32))
            k_vals_parts.append(np.array([float(kval)], dtype=float))

    K = coo_matrix(
        (np.concatenate(k_vals_parts), (np.concatenate(k_rows_parts), np.concatenate(k_cols_parts))),
        shape=(ndof, ndof),
    ).tocsr()
    K.eliminate_zeros()

    free = np.setdiff1d(np.arange(ndof, dtype=np.int32), np.asarray(fixed_list, dtype=np.int32))
    free_map = np.full(ndof, -1, dtype=np.int32)
    free_map[free] = np.arange(len(free), dtype=np.int32)
    n_free = len(free)

    K_free = K[free][:, free]
    try:
        S = _checked_scale(K_free) if n_free else None
        K_scaled = (S @ K_free @ S).tocsr() if n_free else None
        Minv = _verify_stiffness(K_scaled) if n_free else None
    except _StiffnessGateError as exc:
        tpl = {"error": exc}
        return _remember_template(key, tpl)

    # Pre-build free-DOF COO sparsity structure for Q assembly per combo
    q_r_parts, q_c_parts, q0_parts, q1_parts, q_mem_names, q_w0, q_w1, q_lens = [], [], [], [], [], [], [], []
    for ix, (_, qq0, qq1, m_name, w0, w1) in zip(elem_ixs, q_entries):
        mapped = free_map[ix]
        keep = mapped >= 0
        if not np.any(keep):
            continue
        f_ix = mapped[keep]
        m_dim = len(f_ix)
        q_r_parts.append(np.repeat(f_ix, m_dim))
        q_c_parts.append(np.tile(f_ix, m_dim))
        q0_parts.append(qq0[np.ix_(keep, keep)].ravel())
        q1_parts.append(qq1[np.ix_(keep, keep)].ravel())
        q_mem_names.append(m_name)
        q_w0.append(w0)
        q_w1.append(w1)
        q_lens.append(m_dim * m_dim)

    q_rows = np.concatenate(q_r_parts) if q_r_parts else np.zeros(0, dtype=np.int32)
    q_cols = np.concatenate(q_c_parts) if q_c_parts else np.zeros(0, dtype=np.int32)
    q0_vec = np.concatenate(q0_parts) if q0_parts else np.zeros(0, dtype=float)
    q1_vec = np.concatenate(q1_parts) if q1_parts else np.zeros(0, dtype=float)

    tpl = {
        "error": None,
        "n_free": n_free,
        "K_scaled": K_scaled,
        "S": S,
        "Minv": Minv,
        "q_rows": q_rows,
        "q_cols": q_cols,
        "q0_vec": q0_vec,
        "q1_vec": q1_vec,
        "q_mem_names": q_mem_names,
        "q_w0": np.asarray(q_w0, dtype=float),
        "q_w1": np.asarray(q_w1, dtype=float),
        "q_lens": np.asarray(q_lens, dtype=np.int32),
        "brace_specs": brace_specs,
    }
    return _remember_template(key, tpl)


def _solve_from_template(tpl, axial):
    if tpl.get("error") is not None:
        raise tpl["error"]
    profiles = {name: ((0., 1., *v),) if len(v) == 2 and isinstance(v[0], (float, int, np.number)) else v
                for name, v in axial.items()}
    peaks = {name: max(max(a,b) for _, _, a, b in p) for name,p in profiles.items()}
    brace_alpha = [(euler / peaks[name], name) for name, euler in tpl["brace_specs"] if peaks[name] > 0.]
    brace = min(brace_alpha, default=(None, None), key=lambda p: p[0])
    n_free = tpl["n_free"]
    if not n_free or not len(tpl["q_rows"]) or not any(p > 0. for p in peaks.values()):
        return None, brace

    names = tpl["q_mem_names"]
    w0,w1 = tpl["q_w0"],tpl["q_w1"]
    p0 = np.fromiter((profiles[n][0][2] for n in names),dtype=float,count=len(names))
    p1 = np.fromiter((profiles[n][-1][3] for n in names),dtype=float,count=len(names))
    pa_elem = w0*p0+(1.-w0)*p1
    pb_elem = w1*p0+(1.-w1)*p1
    varying = {n:p for n,p in profiles.items() if len(p)>1}
    # Retain vectorized assembly for constant/linear diagrams. Visit only
    # solver rows with an internal jump or a change of slope.
    if varying:
        from bisect import bisect_right
        ends = {name:[q[1] for q in p] for name,p in varying.items()}
        pinned = {name for name,_ in tpl["brace_specs"]}
        for i,name in enumerate(names):
            p = varying.get(name)
            if p is None: continue
            if name in pinned:
                pa_elem[i]=pb_elem[i]=sum((b-a)*(pa+pb)/2. for a,b,pa,pb in p)
            else:
                u,v=1.-w0[i],1.-w1[i]
                a,b,pa,pb=p[bisect_right(ends[name],(u+v)/2.)]
                slope=(pb-pa)/(b-a)
                pa_elem[i]=pa+slope*(u-a)
                pb_elem[i]=pa+slope*(v-a)
    counts = tpl["q_lens"]
    q_vals = np.repeat(pa_elem, counts) * tpl["q0_vec"] + np.repeat(pb_elem, counts) * tpl["q1_vec"]
    Q_free = coo_matrix((q_vals, (tpl["q_rows"], tpl["q_cols"])), shape=(n_free, n_free)).tocsr()
    Q_free.eliminate_zeros()
    factor = _largest_factor(None, Q_free, K_scaled=tpl["K_scaled"], S=tpl["S"], Minv=tpl["Minv"])
    return factor, brace


def _mesh(topology, sections, E, G, axial, divisions):
    """Compatibility helper preserved for unit tests & direct inspection."""
    tpl = _build_template(topology, sections, E, G, divisions)
    return _solve_from_template(tpl, axial)


def _stability_profiles(topology, member_results, combos, axial_segments):
    by_combo = {c: {} for c in combos}
    breakpoints = {n: set() for n in topology["members"]}
    for n in topology["members"]:
        for combo in combos:
            signed = member_results[n]["combo_forces"][combo]
            if axial_segments is not None:
                p = tuple(tuple(float(x) for x in row) for row in axial_segments[n][combo])
            else:
                rows = signed["signed_station_actions"]
                f = [round(float(row.get("fraction", i / max(1, len(rows)-1))),12) for i,row in enumerate(rows)]
                loads = [float(row["local"]["N_compression_kn"]) for row in rows]
                p = tuple((a,b,pa,pb) for a,b,pa,pb in zip(f,f[1:],loads,loads[1:]))
            if (not p or p[0][0] != 0. or p[-1][1] != 1.
                or any(not all(math.isfinite(x) for x in row) or row[0]>=row[1] for row in p)
                or any(a[1] != b[0] for a,b in zip(p,p[1:]))):
                raise ValueError(f"Invalid axial diagram for {n} / {combo}")
            # Merge constant spans and continuous adjacent lines only when they
            # really represent the same line; never merge a point-action jump.
            merged = [p[0]]
            for a,b,pa,pb in p[1:]:
                c,d,pc,pd = merged[-1]
                if math.isclose(pa,pd,abs_tol=1e-9,rel_tol=1e-12) and math.isclose(
                    (pd-pc)*(b-a), (pb-pa)*(d-c), abs_tol=1e-9,rel_tol=1e-12
                ):
                    merged[-1] = (c,b,pc,pb)
                else:
                    merged.append((a,b,pa,pb))
            by_combo[combo][n] = merged
            breakpoints[n].update(row[1] for row in merged[:-1])
    return by_combo, {n: sorted(b) for n,b in breakpoints.items() if b}


def elastic_stability(topology, sections, E, G, member_results, combos, *, axial_segments=None):
    """Geometric stiffness respects piecewise signed axial forces and their jumps."""
    cases = {}
    try:
        profiles, breaks = _stability_profiles(topology, member_results, combos, axial_segments)
        topology = {**topology, "axial_breaks": breaks}
        tpl_coarse = _build_template(topology, sections, E, G, 2)
        tpl_fine = _build_template(topology, sections, E, G, 4)
        errors = [t["error"] for t in (tpl_coarse, tpl_fine) if t.get("error") is not None]
        if errors:
            # A confirmed negative direction on either mesh outranks uncertainty.
            raise next((err for err in errors if getattr(err, "status", None) == "FAIL"), errors[0])
    except (KeyError, TypeError, ValueError, np.linalg.LinAlgError, RuntimeError) as exc:
        status = getattr(exc, "status", "ERROR")
        for combo in combos:
            cases[combo] = {"status": status, "modal_status": "NOT_RUN", "message": str(exc), "alpha_cr": None}
        return {
            "alpha_cr": None,
            "governing_combo": None,
            "cases": cases,
            "status": status,
            "stiffness_status": "NEGATIVE" if status == "FAIL" else "NOT_VERIFIED",
            "modal_status": "NOT_RUN",
            "message": str(exc),
            "coverage_complete": False,
            "basis": _STIFFNESS_BASIS,
        }

    for combo in combos:
        axial = profiles[combo]
        try:
            coarse, _ = _solve_from_template(tpl_coarse, axial)
            fine, brace = _solve_from_template(tpl_fine, axial)
            candidates = [(v, k) for v, k in ((fine, "frame flexural"), brace) if v is not None]
            alpha, mode = min(candidates, default=(None, "no positive mode"))
            cases[combo] = {
                "alpha_cr": alpha,
                "mode": mode,
                "modal_status": "SOLVED" if alpha is not None else "NO_POSITIVE_MODE",
                "frame_alpha_coarse": coarse,
                "frame_alpha_fine": fine,
                "brace_alpha": brace[0],
                "refinement_change_pct": abs(fine - coarse) / fine * 100 if fine and coarse else None,
                "status": "FAIL" if alpha is not None and alpha <= 1 else "REVIEW",
            }
        except (ValueError, np.linalg.LinAlgError, RuntimeError) as exc:
            cases[combo] = {"status": "ERROR", "modal_status": "NOT_VERIFIED", "message": str(exc), "alpha_cr": None}

    candidates = [(v["alpha_cr"], k) for k, v in cases.items() if v["alpha_cr"] is not None]
    alpha, combo = min(candidates, default=(None, None))
    failed_cases = sum(v["modal_status"] == "NOT_VERIFIED" for v in cases.values())
    modal_status = ("NOT_RUN" if not cases else "COMPLETE" if not failed_cases else
                    "NOT_VERIFIED" if failed_cases == len(cases) else "INCOMPLETE")
    return {
        "alpha_cr": alpha,
        "governing_combo": combo,
        "cases": cases,
        "status": "FAIL" if any(v["status"] == "FAIL" for v in cases.values()) else "ERROR" if any(v["status"] == "ERROR" for v in cases.values()) else "REVIEW",
        "coverage_complete": all(v["status"] != "ERROR" for v in cases.values()),
        "stiffness_status": "VERIFIED_POSITIVE",
        "modal_status": modal_status,
        "basis": _STIFFNESS_BASIS,
    }
