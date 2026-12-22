"""Rectangular Mindlin MITC4 plate on compression-only Winkler contact and
tension-only anchor springs (with optional finite washer-patch regularization).
Load patch is an explicit traction distribution, not a stiffened column footprint
or verified connection model. kN, m, radians; no reduction of baseline demand.
"""
import itertools
import math
import numpy as np


def _shape(x, y, hx, hy):
    signs = np.array([[-1, -1], [1, -1], [1, 1], [-1, 1]])
    a, b = signs.T
    return (1 + a * x) * (1 + b * y) / 4, a * (1 + b * y) / (2 * hx), b * (1 + a * x) / (2 * hy)


def _matrices(x, y, hx, hy):
    N, dx, dy = _shape(x, y, hx, hy)
    w = np.arange(0, 12, 3)
    tx = w + 1
    ty = w + 2
    B = np.zeros((3, 12))
    B[0, tx] = dx
    B[1, ty] = dy
    B[2, tx] = dy
    B[2, ty] = dx
    S = np.zeros((2, 12))
    # MITC4 assumed shear: tie x at horizontal edge midpoints, y at vertical.
    for yy, weight in ((-1, (1 - y) / 2), (1, (1 + y) / 2)):
        n, d, _ = _shape(0, yy, hx, hy)
        S[0, w] += weight * d
        S[0, tx] -= weight * n
    for xx, weight in ((-1, (1 - x) / 2), (1, (1 + x) / 2)):
        n, _, d = _shape(xx, 0, hx, hy)
        S[1, w] += weight * d
        S[1, ty] -= weight * n
    return N, B, S


def _matrices_batch(xi, eta, hx, hy):
    """Vectorized MITC4 shape, bending B (ne, 3, 12), and assumed shear S (ne, 2, 12)."""
    ne = len(hx)
    signs = np.array([[-1.0, -1.0], [1.0, -1.0], [1.0, 1.0], [-1.0, 1.0]])
    a, b = signs.T
    sh = (1.0 + a * xi) * (1.0 + b * eta) / 4.0
    inv_2hx = 1.0 / (2.0 * hx)[:, None]
    inv_2hy = 1.0 / (2.0 * hy)[:, None]
    dx = a[None, :] * (1.0 + b[None, :] * eta) * inv_2hx
    dy = b[None, :] * (1.0 + a[None, :] * xi) * inv_2hy

    w = np.arange(0, 12, 3)
    tx = w + 1
    ty = w + 2
    B = np.zeros((ne, 3, 12))
    B[:, 0, tx] = dx
    B[:, 1, ty] = dy
    B[:, 2, tx] = dy
    B[:, 2, ty] = dx

    S = np.zeros((ne, 2, 12))
    for yy, weight in ((-1.0, (1.0 - eta) / 2.0), (1.0, (1.0 + eta) / 2.0)):
        n_e = (1.0 + b * yy) / 4.0
        d_e = a[None, :] * (1.0 + b[None, :] * yy) * inv_2hx
        S[:, 0, w] += weight * d_e
        S[:, 0, tx] -= weight * n_e[None, :]
    for xx, weight in ((-1.0, (1.0 - xi) / 2.0), (1.0, (1.0 + xi) / 2.0)):
        n_e = (1.0 + a * xx) / 4.0
        d_e = b[None, :] * (1.0 + a[None, :] * xx) * inv_2hy
        S[:, 1, w] += weight * d_e
        S[:, 1, ty] -= weight * n_e[None, :]
    return sh, B, S


def _axis(L, patch, anchors, n, extra=()):
    raw = [-L / 2, -patch / 2, 0.0, patch / 2, L / 2, *anchors]
    q = sorted(set(raw))
    if any(b - a < 1e-9 * L for a, b in zip(q, q[1:])):
        raise ValueError("Near-coincident plate mesh coordinates")
    for val in sorted(set(extra)):
        if -L / 2 + 1e-6 * L < val < L / 2 - 1e-6 * L and all(abs(val - existing) > 1e-5 * L for existing in q):
            q.append(val)
    q.sort()
    grid = [q[0]]
    for a, b in zip(q, q[1:]):
        grid.extend(np.linspace(a, b, max(1, math.ceil(n * (b - a) / L - 1e-9)) + 1)[1:])
    return np.asarray(grid)


def _effective_washer_half_width(B, L, coords, washer_d_m):
    min_edge_x = min(B / 2.0 - abs(x) for x, _ in coords)
    min_edge_y = min(L / 2.0 - abs(y) for _, y in coords)
    xs_u = sorted({round(x, 9) for x, _ in coords})
    ys_u = sorted({round(y, 9) for _, y in coords})
    min_dx = min((b - a for a, b in zip(xs_u, xs_u[1:])), default=B)
    min_dy = min((b - a for a, b in zip(ys_u, ys_u[1:])), default=L)
    return min(washer_d_m / 2.0, 0.85 * min_edge_x, 0.85 * min_edge_y, 0.45 * min_dx, 0.45 * min_dy)


def _trapezoid_1d_weights(grid, center, hw):
    lo, hi = center - hw, center + hw
    idx = np.where((grid >= lo - 1e-9) & (grid <= hi + 1e-9))[0]
    if len(idx) < 2:
        nearest = int(np.argmin(np.abs(grid - center)))
        return np.array([nearest]), np.array([1.0])
    sub = grid[idx]
    w = np.zeros(len(sub))
    dx = np.diff(sub)
    w[:-1] += 0.5 * dx
    w[1:] += 0.5 * dx
    w /= max(sub[-1] - sub[0], 1e-12)
    return idx, w


def solve_plate(B, L, t, E, nu, coords, N, Mx, My, kc, kb, patch_B, patch_L, n, *, solver="dense", return_fields=False, washer_d_m=None):
    if not all(math.isfinite(v) and v > 0 for v in (B, L, t, E, kc, kb, patch_B, patch_L)) or not -1 < nu < 0.5 or type(n) is not int or not 3 <= n <= 24 or not all(math.isfinite(v) for v in (N, Mx, My)) or patch_B > B or patch_L > L:
        raise ValueError("Invalid 2D plate or load patch inputs")
    if solver not in {"dense", "sparse"}:
        raise ValueError("2D plate solver must be dense or sparse")
    if type(return_fields) is not bool:
        raise ValueError("return_fields must be boolean")
    if washer_d_m is not None and (not math.isfinite(washer_d_m) or washer_d_m <= 0):
        raise ValueError("Washer bearing diameter must be finite and positive")
    if not coords or any(not (-B / 2 < x < B / 2 and -L / 2 < y < L / 2) for x, y in coords):
        raise ValueError("Anchor coordinates outside plate")
    if any(math.hypot(x - a, y - b) <= 1e-9 * max(B, L) for i, (x, y) in enumerate(coords) for a, b in coords[:i]):
        raise ValueError("Duplicate/coincident plate anchor coordinates")

    sparse = solver == "sparse"
    if sparse:
        import scipy.sparse as sp
        from scipy.sparse.linalg import spsolve

    hw_eff = _effective_washer_half_width(B, L, coords, washer_d_m) if washer_d_m is not None else None
    extra_x = [v for x, _ in coords for v in (x - hw_eff, x + hw_eff)] if hw_eff else ()
    extra_y = [v for _, y in coords for v in (y - hw_eff, y + hw_eff)] if hw_eff else ()

    xs = _axis(B, patch_B, [p[0] for p in coords], n, extra_x)
    ys = _axis(L, patch_L, [p[1] for p in coords], n, extra_y)
    nx_g, ny_g = len(xs), len(ys)
    nodes = np.column_stack([np.tile(xs, ny_g), np.repeat(ys, nx_g)])
    nd = 3 * len(nodes)
    F = np.zeros(nd)

    D = E * t ** 3 / (12 * (1 - nu * nu)) * np.array([[1, nu, 0], [nu, 1, 0], [0, 0, (1 - nu) / 2]])
    G = 5 / 6 * E / (2 * (1 + nu)) * t

    ne_x, ne_y = nx_g - 1, ny_g - 1
    ne = ne_x * ne_y
    ix_grid = (np.arange(ne_y)[:, None] * nx_g + np.arange(ne_x)[None, :]).ravel()
    connectivity = np.stack([ix_grid, ix_grid + 1, ix_grid + 1 + nx_g, ix_grid + nx_g], axis=1)
    dofs = np.stack([3 * connectivity, 3 * connectivity + 1, 3 * connectivity + 2], axis=2).reshape(ne, 12)

    hx_e = np.broadcast_to((xs[1:] - xs[:-1])[None, :], (ne_y, ne_x)).ravel()
    hy_e = np.broadcast_to((ys[1:] - ys[:-1])[:, None], (ne_y, ne_x)).ravel()
    area_e = hx_e * hy_e / 4.0
    xy_e = nodes[connectivity]

    gauss = (-1 / math.sqrt(3), 1 / math.sqrt(3))
    ke_all = np.zeros((ne, 12, 12))
    points_list = np.empty((ne, 4, 2))
    sh_list = np.empty((4, 4))

    for g_idx, (xi, eta) in enumerate(itertools.product(gauss, gauss)):
        sh, B_arr, S_arr = _matrices_batch(xi, eta, hx_e, hy_e)
        ke_all += area_e[:, None, None] * (
            np.einsum("eij,ik,ekl->ejl", B_arr, D, B_arr)
            + G * np.einsum("eij,eil->ejl", S_arr, S_arr)
        )
        p_g = np.einsum("n,enk->ek", sh, xy_e)
        points_list[:, g_idx, :] = p_g
        sh_list[g_idx, :] = sh
        mask = (np.abs(p_g[:, 0]) < patch_B / 2) & (np.abs(p_g[:, 1]) < patch_L / 2)
        if np.any(mask):
            pressure = (N + 12 * Mx * p_g[:, 0] / patch_B ** 2 + 12 * My * p_g[:, 1] / patch_L ** 2) / (patch_B * patch_L)
            f_add = np.where(mask[:, None], sh[None, :] * (pressure * area_e)[:, None], 0.0)
            np.add.at(F, 3 * connectivity, f_add)

    points = points_list.reshape(4 * ne, 2)
    weights = np.repeat(area_e, 4)

    if sparse:
        kr = np.repeat(dofs, 12, axis=1).ravel()
        kc_idx = np.tile(dofs, (1, 12)).ravel()
        K = sp.coo_matrix((ke_all.ravel(), (kr, kc_idx)), shape=(nd, nd)).tocsr()
        cr = np.repeat(np.arange(4 * ne), 4)
        cc = np.repeat(3 * connectivity, 4, axis=0).ravel()
        cv = np.tile(sh_list, (ne, 1)).ravel()
        C = sp.coo_matrix((cv, (cr, cc)), shape=(4 * ne, nd)).tocsr()
    else:
        K = np.zeros((nd, nd))
        np.add.at(K, (dofs[:, :, None], dofs[:, None, :]), ke_all)
        C = np.zeros((4 * ne, nd))
        r_idx = np.repeat(np.arange(4 * ne), 4)
        c_idx = np.repeat(3 * connectivity, 4, axis=0).ravel()
        C[r_idx, c_idx] = np.tile(sh_list, (ne, 1)).ravel()

    arows, acols, avals = [], [], []
    for k, (ax, ay) in enumerate(coords):
        if hw_eff is not None:
            ixs, wxs = _trapezoid_1d_weights(xs, ax, hw_eff)
            iys, wys = _trapezoid_1d_weights(ys, ay, hw_eff)
            for iy, wy in zip(iys, wys):
                for ix, wx in zip(ixs, wxs):
                    w_tot = float(wx * wy)
                    if w_tot > 0:
                        arows.append(k)
                        acols.append(3 * (int(iy) * nx_g + int(ix)))
                        avals.append(w_tot)
        else:
            arows.append(k)
            acols.append(3 * int(np.argmin(np.linalg.norm(nodes - (ax, ay), axis=1))))
            avals.append(1.0)

    if sparse:
        A = sp.csr_matrix((avals, (arows, acols)), shape=(len(coords), nd))
    else:
        A = np.zeros((len(coords), nd))
        A[arows, acols] = avals

    def gram(mat, w):
        return mat.T @ (mat.multiply(w[:, None]) if sparse else w[:, None] * mat)

    H0 = K + gram(C, kc * weights) + kb * A.T @ A
    scale = np.sqrt(H0.diagonal())
    if not np.all(np.isfinite(scale)) or np.any(scale <= 0):
        raise ValueError("Invalid plate stiffness scale")

    def solve_scaled(H, rhs, regularize=False):
        if sparse:
            d = sp.diags(1 / scale)
            q = d @ H @ d
            sol = spsolve(q + (1e-12 * sp.eye(nd, format="csr") if regularize else sp.csr_matrix(q.shape)), rhs / scale)
        else:
            q = H / scale[:, None] / scale[None, :]
            sol = np.linalg.solve(q + 1e-12 * np.eye(nd) if regularize else q, rhs / scale)
        if not np.all(np.isfinite(sol)):
            raise ValueError("Invalid plate linear solution")
        return sol / scale

    u = solve_scaled(H0, F)
    rigid = np.zeros((3, nd))
    rigid[0, ::3] = 1
    rigid[1, ::3] = nodes[:, 0]
    rigid[1, 1::3] = 1
    rigid[2, ::3] = nodes[:, 1]
    rigid[2, 2::3] = 1

    def state(u_vec, tangent=True):
        cp = np.maximum(C @ u_vec, 0)
        tn = np.minimum(A @ u_vec, 0)
        f = K @ u_vec + C.T @ (kc * weights * cp) + kb * A.T @ tn - F
        energy = 0.5 * (u_vec @ K @ u_vec + kc * np.dot(weights, cp * cp) + kb * np.dot(tn, tn)) - F @ u_vec
        if not tangent:
            return energy
        active = cp > 0
        H = K + gram(C[active], kc * weights[active]) + kb * A[tn < 0].T @ A[tn < 0]
        return f, H, energy

    tol = 1e-7 * max(1, abs(N), abs(Mx) / B, abs(My) / L)
    for it in range(100):
        f, H, energy = state(u)
        if max(np.max(abs(f[::3])), np.max(abs(f[1::3])) / B, np.max(abs(f[2::3])) / L, max(abs(rigid @ f) / [1.0, B, L])) < tol:
            break
        du = solve_scaled(H, -f, True)
        step = 1.0
        for _ in range(40):
            trial = u + du * step
            if state(trial, False) <= energy + 1e-4 * step * (f @ du) + 1e-11:
                u = trial
                break
            step *= 0.5
        else:
            raise ValueError("2D plate line search not converged")
    else:
        raise ValueError("2D plate contact did not converge")

    cp = kc * np.maximum(C @ u, 0)
    tn = np.maximum(-kb * (A @ u), 0)
    cforce = float(cp @ weights)
    first = points.T @ (cp * weights)
    residual = np.r_[cforce - sum(tn) - N, first - np.asarray(coords).T @ tn - [Mx, My]]

    u_elem = u[dofs]
    raw_stress = 0.0
    outside_stress = 0.0
    any_outside = False
    for x, y in itertools.product((-1.0, 0.0, 1.0), repeat=2):
        sh_pt, B_arr, _ = _matrices_batch(x, y, hx_e, hy_e)
        m_elem = np.einsum("ij,ejk,ek->ei", D, B_arr, u_elem)
        sig = m_elem * (6.0 / (t * t) / 1000.0)
        vm = np.sqrt(np.maximum(sig[:, 0] ** 2 + sig[:, 1] ** 2 - sig[:, 0] * sig[:, 1] + 3.0 * sig[:, 2] ** 2, 0.0))
        raw_stress = max(raw_stress, float(np.max(vm)))
        if hw_eff is not None:
            pts_xy = np.einsum("n,enk->ek", sh_pt, xy_e)
            outside = np.ones(ne, dtype=bool)
            for ax, ay in coords:
                outside &= (np.abs(pts_xy[:, 0] - ax) > hw_eff + 1e-9) | (np.abs(pts_xy[:, 1] - ay) > hw_eff + 1e-9)
            if np.any(outside):
                any_outside = True
                outside_stress = max(outside_stress, float(np.max(vm[outside])))

    reported_stress = outside_stress if (hw_eff is not None and any_outside) else raw_stress
    result = {
        "tensions_kn": tn.tolist(),
        "compression_kn": cforce,
        "compression_first_knm": first.tolist(),
        "peak_pressure_kpa": float(max(cp)),
        "max_elastic_bending_stress_mpa": reported_stress,
        "raw_peak_bending_stress_mpa": raw_stress,
        "outside_washer_bending_stress_mpa": outside_stress if (hw_eff is not None and any_outside) else raw_stress,
        "washer_d_m": float(2.0 * hw_eff) if hw_eff is not None else None,
        "residual_force_moments": residual.tolist(),
        "nodes": len(nodes),
        "elements": ne,
        "max_displacement_mm": float(max(abs(u[::3])) * 1000),
        "iterations": it + 1,
        "solver": solver,
        "contact_area_m2": float(weights[cp > 0].sum()),
    }
    if return_fields:
        result["fields"] = {
            "nodes_xy_m": nodes.tolist(),
            "elements": connectivity.tolist(),
            "w_mm": (1000 * u[::3]).tolist(),
            "gauss_xy_m": points.tolist(),
            "pressure_kpa": cp.tolist(),
            "anchor_xy_m": [list(p) for p in coords],
            "washer_d_m": result["washer_d_m"],
        }
    return result


def plate2d_screen(spec, B, L, t, coords, actions, kc, kb, py):
    keys = {"elastic_modulus_mpa", "poisson_ratio", "patch_B_mm", "patch_L_mm", "divisions"}
    allowed_opt = {"solver", "return_fields", "washer_d_mm"}
    if not isinstance(spec, dict) or not keys <= set(spec) or set(spec) - keys - allowed_opt:
        raise ValueError("2D plate requires E, nu, actual patch dimensions and mesh divisions")
    args = (
        B, L, t, spec["elastic_modulus_mpa"] * 1000, spec["poisson_ratio"],
        coords, actions["normal_signed_kn"], actions["first_x_knm"], actions["first_y_knm"],
        kc, kb, spec["patch_B_mm"] / 1000, spec["patch_L_mm"] / 1000,
    )
    n = spec["divisions"]
    n0 = max(3, (2 * n) // 3) if n >= 18 else max(3, n // 2)
    method = spec.get("solver", "dense")
    w_mm = spec.get("washer_d_mm")
    w_m = float(w_mm) / 1000.0 if w_mm is not None else None
    coarse = solve_plate(*args, n0, solver=method, washer_d_m=w_m)
    fine = solve_plate(*args, n, solver=method, return_fields=spec.get("return_fields", False), washer_d_m=w_m)
    quantities = ("peak_pressure_kpa", "max_elastic_bending_stress_mpa", "max_displacement_mm", "compression_kn")
    changes = {k: abs(fine[k] - coarse[k]) / max(abs(fine[k]), abs(coarse[k]), 1e-6) for k in quantities}
    changes["anchor_tension"] = max(
        (abs(a - b) / max(abs(a), abs(b), 1e-6) for a, b in zip(fine["tensions_kn"], coarse["tensions_kn"])),
        default=0.0,
    )
    coarse["bending_ur"] = coarse["max_elastic_bending_stress_mpa"] / py
    fine["mesh_refinement"] = {
        "coarse_divisions": n0,
        "fine_divisions": n,
        "relative_changes": changes,
        "status": "REVIEW" if n0 == n or max(changes.values()) > 0.05 else "SCREEN_CONVERGED",
        "basis": "5% change on comparable mesh quantities" + ("; washer-patch regularized outside-washer bending stress" if w_m else "; unregularized point anchors"),
    }
    fine["coarse_screen"] = coarse
    fine.update(
        bending_ur=fine["max_elastic_bending_stress_mpa"] / py,
        mesh_tension_difference_kn=max(abs(a - b) for a, b in zip(coarse["tensions_kn"], fine["tensions_kn"])),
        basis="MITC4 rectangular Mindlin elastic bending with assumed linear traction patch; unilateral contact. Local weld load introduction, mesh convergence and concrete/bolt resistance must be verified.",
    )
    return fine
