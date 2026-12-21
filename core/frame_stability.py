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
from scipy.sparse.linalg import eigsh, splu, LinearOperator, ArpackNoConvergence
from core.spatial_axes import member_axes

_TEMPLATE_CACHE: OrderedDict[tuple[Any, ...], dict[str, Any]] = OrderedDict()
_MAX_TEMPLATES = 12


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


def _largest_factor(K, Q, K_scaled=None, S=None, Minv=None):
    """Scaled generalized eigenproblem. Dense reference for small cases;
    sparse with shift-invert stiffness precheck and Minv for larger cases."""
    if K_scaled is None:
        K, Q = csr_matrix(K), csr_matrix(Q)
        n = K.shape[0]
        if not n:
            return None
        d = np.sqrt(K.diagonal())
        if np.any(~np.isfinite(d)) or np.any(d <= 0):
            raise ValueError("Unrestrained stability degree of freedom")
        S = diags(1.0 / d)
        K_scaled = (S @ K @ S).tocsr()
        Q_scaled = (S @ Q @ S).tocsr()
        prechecked = False
    else:
        n = K_scaled.shape[0]
        if not n:
            return None
        Q_scaled = (S @ csr_matrix(Q) @ S).tocsr()
        prechecked = True

    if not Q_scaled.nnz:
        return None

    if n <= 300:
        kd, qd = K_scaled.toarray(), Q_scaled.toarray()
        if not prechecked and eigh(kd, subset_by_index=[0, 0], eigvals_only=True)[0] <= 1e-11:
            raise ValueError("Unrestrained or ill-conditioned stability stiffness")
        mu, vec = eigh(qd, kd, subset_by_index=[n - 1, n - 1])
    else:
        try:
            if not prechecked:
                lu = splu(K_scaled.tocsc())
                Minv = LinearOperator(shape=K_scaled.shape, matvec=lu.solve, dtype=float)
                low_vals, low_vecs = eigsh(K_scaled, k=1, sigma=0.0, OPinv=Minv, which="LM", tol=1e-8)
                v0 = low_vecs[:, 0]
                if float(low_vals[0]) <= 1e-11 or float(v0 @ (K_scaled @ v0)) <= 1e-11:
                    raise ValueError("Unrestrained or ill-conditioned stability stiffness")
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

        n_seg = max(1, math.ceil(divisions * L / m.get("physical_span_m", L) - 1e-9))
        chain: list[Any] = [m["ni"]]
        for j in range(1, n_seg):
            key_n = (name, j)
            nodes[key_n] = a + (b - a) * j / n_seg
            chain.append(key_n)
        chain.append(m["nj"])

        sub_L = L / n_seg
        k_loc = _beam_stiffness(sub_L, E, G, sec.A, Iy, Iz, sec.J)
        g0_loc = _beam_geometric(sub_L, 1.0, 0.0)
        g1_loc = _beam_geometric(sub_L, 0.0, 1.0)
        rels_all = m.get("joint_release_local_dofs", [])

        # Group shared R^T @ mat @ R when releases absent
        k_std = R.T @ k_loc @ R
        g0_std = R.T @ g0_loc @ R
        g1_std = R.T @ g1_loc @ R

        for j in range(n_seg):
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
            w0 = 1.0 - j / n_seg
            w1 = 1.0 - (j + 1) / n_seg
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
                tpl = {"error": ValueError("Unilateral support tangent stability not qualified")}
                _TEMPLATE_CACHE[key] = tpl
                return tpl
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
    d = np.sqrt(K_free.diagonal())
    if len(d) and (np.any(~np.isfinite(d)) or np.any(d <= 0)):
        tpl = {"error": ValueError("Unrestrained stability degree of freedom")}
        _TEMPLATE_CACHE[key] = tpl
        return tpl

    S = diags(1.0 / d) if n_free else None
    K_scaled = (S @ K_free @ S).tocsr() if n_free else None
    Minv = None
    if n_free:
        try:
            if n_free <= 300:
                if eigh(K_scaled.toarray(), subset_by_index=[0, 0], eigvals_only=True)[0] <= 1e-11:
                    raise ValueError("Unrestrained or ill-conditioned stability stiffness")
            else:
                lu = splu(K_scaled.tocsc())
                Minv = LinearOperator(shape=K_scaled.shape, matvec=lu.solve, dtype=float)
                low_vals, low_vecs = eigsh(K_scaled, k=1, sigma=0.0, OPinv=Minv, which="LM", tol=1e-8)
                v0 = low_vecs[:, 0]
                if float(low_vals[0]) <= 1e-11 or float(v0 @ (K_scaled @ v0)) <= 1e-11:
                    raise ValueError("Unrestrained or ill-conditioned stability stiffness")
        except (ValueError, RuntimeError, ArpackNoConvergence, np.linalg.LinAlgError) as exc:
            msg = exc if isinstance(exc, ValueError) else ValueError(f"Unrestrained or ill-conditioned stability stiffness: {exc}")
            tpl = {"error": msg}
            _TEMPLATE_CACHE[key] = tpl
            return tpl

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
    _TEMPLATE_CACHE[key] = tpl
    while len(_TEMPLATE_CACHE) > _MAX_TEMPLATES:
        _TEMPLATE_CACHE.popitem(last=False)
    return tpl


def _solve_from_template(tpl: dict[str, Any], axial: dict[str, tuple[float, float]]) -> tuple[float | None, tuple[float | None, str | None]]:
    if tpl.get("error") is not None:
        raise tpl["error"]
    brace_alpha = [
        (euler_load / max(axial[name][0], axial[name][1]), name)
        for name, euler_load in tpl["brace_specs"]
        if max(axial[name][0], axial[name][1]) > 0.0
    ]
    brace = min(brace_alpha, default=(None, None), key=lambda p: p[0])

    n_free = tpl["n_free"]
    if not n_free or not len(tpl["q_rows"]):
        return None, brace

    # Short-circuit zero-compression combos cleanly (positive factor requires compression > 0)
    mem_names = tpl["q_mem_names"]
    p0_arr = np.fromiter((axial[nm][0] for nm in mem_names), dtype=float, count=len(mem_names))
    p1_arr = np.fromiter((axial[nm][1] for nm in mem_names), dtype=float, count=len(mem_names))
    if not np.any(p0_arr > 0.0) and not np.any(p1_arr > 0.0):
        return None, brace

    w0 = tpl["q_w0"]
    w1 = tpl["q_w1"]
    pa_elem = w0 * p0_arr + (1.0 - w0) * p1_arr
    pb_elem = w1 * p0_arr + (1.0 - w1) * p1_arr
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


def elastic_stability(topology, sections, E, G, member_results, combos):
    """Two refinements give a sensitivity receipt; template stiffness & LU precomputed per refinement."""
    cases = {}
    try:
        tpl_coarse = _build_template(topology, sections, E, G, 2)
        tpl_fine = _build_template(topology, sections, E, G, 4)
    except (ValueError, np.linalg.LinAlgError, RuntimeError) as exc:
        for combo in combos:
            cases[combo] = {"status": "ERROR", "message": str(exc), "alpha_cr": None}
        return {
            "alpha_cr": None,
            "governing_combo": None,
            "cases": cases,
            "status": "ERROR",
            "coverage_complete": False,
            "basis": "Elastic axial-geometric flexural eigenvalue; 2/4 subdivisions per physical span; no warping/LTB/follower-load/imperfection or nonlinear equilibrium. Actual declared bilateral support restraints; legacy fixed anchors; explicit beam joint release rotations retained as independent DOFs. Brace Euler diagnostic separately.",
        }

    for combo in combos:
        axial = {}
        for n, m in member_results.items():
            ss = m["combo_forces"][combo]["signed_station_actions"]
            axial[n] = (ss[0]["local"]["N_compression_kn"], ss[-1]["local"]["N_compression_kn"])
        try:
            coarse, _ = _solve_from_template(tpl_coarse, axial)
            fine, brace = _solve_from_template(tpl_fine, axial)
            candidates = [(v, k) for v, k in ((fine, "frame flexural"), brace) if v is not None]
            alpha, mode = min(candidates, default=(None, "no positive mode"))
            cases[combo] = {
                "alpha_cr": alpha,
                "mode": mode,
                "frame_alpha_coarse": coarse,
                "frame_alpha_fine": fine,
                "brace_alpha": brace[0],
                "refinement_change_pct": abs(fine - coarse) / fine * 100 if fine and coarse else None,
                "status": "FAIL" if alpha is not None and alpha <= 1 else "REVIEW",
            }
        except (ValueError, np.linalg.LinAlgError, RuntimeError) as exc:
            cases[combo] = {"status": "ERROR", "message": str(exc), "alpha_cr": None}

    candidates = [(v["alpha_cr"], k) for k, v in cases.items() if v["alpha_cr"] is not None]
    alpha, combo = min(candidates, default=(None, None))
    return {
        "alpha_cr": alpha,
        "governing_combo": combo,
        "cases": cases,
        "status": "FAIL" if any(v["status"] == "FAIL" for v in cases.values()) else "ERROR" if any(v["status"] == "ERROR" for v in cases.values()) else "REVIEW",
        "coverage_complete": all(v["status"] != "ERROR" for v in cases.values()),
        "basis": "Elastic axial-geometric flexural eigenvalue; 2/4 subdivisions per physical span; no warping/LTB/follower-load/imperfection or nonlinear equilibrium. Actual declared bilateral support restraints; legacy fixed anchors; explicit beam joint release rotations retained as independent DOFs. Brace Euler diagnostic separately.",
    }
