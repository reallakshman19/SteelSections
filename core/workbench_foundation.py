"""Unified component design: 4-family foundations, 3-family sleepers & selective 2D plate connections.

All structural reactions are support-on-structure. Transport to soil underside datum
without envelope mixing, separate bearing pressure vs explicit soil settlement (k_s),
evaluate non-blended BS 8110 vs EN 1992/1997 structural RC capacities, and selectively
dispatch baseplate assemblies to 2D Kirchhoff plate2d refinement when eccentric/thin/uplift.
"""
from __future__ import annotations

from dataclasses import asdict
import math
from typing import Any
import numpy as np

from core.bs5950_baseplate import evaluate_baseplate_combos_bs5950
from core.bs8110_footing import (
    _vc_bs8110,
    design_pedestal_bs8110,
    evaluate_pad_footing_combos_bs8110,
    recommend_rebar,
)
from core.contact_polygon import solve_contact
from core.footing_actions import pressure_integrals
from core.foundation_detail import (
    flexure,
    foundation_weights,
    reinforcement_pair,
)
from core.workbench_sleeper import sleeper_screen

FORCES = ("Fx_kn", "Fy_kn", "Fz_kn")
MOMENTS = ("Mx_knm", "My_knm", "Mz_knm")


def foundation_resultant(
    foundation: Any,
    supports: list[Any],
    reactions: dict[str, dict[str, float]],
) -> tuple[np.ndarray, np.ndarray]:
    """Concurrent 6-DOF reaction resultant at soil underside centroid; no envelope mixing."""
    cx, cz = foundation.center_xz_m
    F = np.zeros(3)
    M = np.zeros(3)
    for support in supports:
        r = reactions[support.port_id]
        v = np.array([r[k] for k in FORCES], dtype=float)
        arm = np.array([support.xyz_m[0] - cx, foundation.pedestal_h_m + foundation.h_m, support.xyz_m[2] - cz], dtype=float)
        F += v
        M += np.array([r[k] for k in MOMENTS], dtype=float) + np.cross(arm, v)
    return F, M


def _ec2_shear_vrdc(as_mm2_m: float, d_mm: float, fcu_mpa: float) -> float:
    """EN 1992-1-1 Cl. 6.2.2 concrete shear resistance (MPa) without shear reinforcement."""
    fck = 0.80 * fcu_mpa
    rho = min(max(as_mm2_m, 1e-6) / (1000.0 * d_mm), 0.02)
    k = min(2.0, 1.0 + math.sqrt(200.0 / max(d_mm, 1.0)))
    v_min = 0.035 * (k ** 1.5) * math.sqrt(fck)
    v_rdc = 0.12 * k * ((100.0 * rho * fck) ** (1.0 / 3.0))
    return max(v_rdc, v_min)


def _integrate_strip_axis(
    contact: Any,
    B: float,
    L: float,
    axis: int,
    ped_offsets_and_loads: list[tuple[float, float, float]],
    uniform_dead_kn_m2: float,
    ped_m: float,
    d_m: float,
    n_slices: int = 80,
) -> tuple[float, float, float]:
    """Exact discrete integration along X (axis=0) or Z (axis=1) for N>=1 arbitrary pedestals.
    Returns (M_max_knm_per_m, V_max_kn_per_m, net_force_residual_kn).
    """
    dim = B if axis == 0 else L
    ortho = L if axis == 0 else B
    x_grid = np.linspace(-dim / 2.0, dim / 2.0, n_slices + 1)
    dx = dim / n_slices

    # Compute exact soil upward load minus uniform dead over each slice strip
    q_slice = np.zeros(n_slices)
    for i in range(n_slices):
        a, b = float(x_grid[i]), float(x_grid[i + 1])
        if axis == 0:
            F_s, _, _ = pressure_integrals(contact, B, L, a, b, -L / 2.0, L / 2.0)
        else:
            F_s, _, _ = pressure_integrals(contact, B, L, -B / 2.0, B / 2.0, a, b)
        # Positive upward soil reaction minus downward slab+soil dead load
        q_slice[i] = F_s - uniform_dead_kn_m2 * ortho * dx

    # Evaluate V(x) and M(x) at all slice boundaries plus pedestal faces
    m_vals = []
    v_vals = []
    ped_half = ped_m * 0.5
    for i, x in enumerate(x_grid):
        soil_left = float(np.sum(q_slice[:i]))
        m_soil_left = float(sum(q_slice[j] * (x - 0.5 * (x_grid[j] + x_grid[j + 1])) for j in range(i)))
        col_left = sum(n_k for xc, n_k, _ in ped_offsets_and_loads if xc < x - 1e-9)
        m_col_left = sum(n_k * (x - xc) + m_k for xc, n_k, m_k in ped_offsets_and_loads if xc < x - 1e-9)
        # Linear ramp across pedestal width near column center to avoid artificial zero-width peak spike
        in_ped = any(abs(x - xc) < ped_half - 1e-9 for xc, _, _ in ped_offsets_and_loads)
        if not in_ped:
            m_vals.append(abs(m_soil_left - m_col_left) / ortho)
        # Check 1-way shear only at distance >= d outside every pedestal face
        near_col = any(abs(x - xc) < (ped_half + d_m - 1e-6) for xc, _, _ in ped_offsets_and_loads)
        if not near_col:
            v_vals.append(abs(soil_left - col_left) / ortho)

    total_up = float(np.sum(q_slice))
    total_down = sum(n_k for _, n_k, _ in ped_offsets_and_loads)
    return max(m_vals, default=0.0), max(v_vals, default=0.0), abs(total_up - total_down)


def _general_punching_check(
    contact: Any,
    B: float,
    L: float,
    ped_cx: float,
    ped_cz: float,
    ped_m: float,
    d_m: float,
    offset_mult: float,
    N_ped: float,
    Mx_ped: float,
    Mz_ped: float,
    uniform_dead_kn_m2: float,
) -> dict[str, Any]:
    """2D free-edge-clipped punching perimeter around arbitrarily located pedestal."""
    half = 0.5 * ped_m + offset_mult * d_m
    x0, x1 = max(ped_cx - half, -B * 0.5), min(ped_cx + half, B * 0.5)
    z0, z1 = max(ped_cz - half, -L * 0.5), min(ped_cz + half, L * 0.5)
    inside, _, _ = pressure_integrals(contact, B, L, x0, x1, z0, z1)
    area = max(x1 - x0, 0.0) * max(z1 - z0, 0.0)
    per = 0.0
    if ped_cx - half > -B * 0.5 + 1e-9:
        per += max(z1 - z0, 0.0)
    if ped_cx + half < B * 0.5 - 1e-9:
        per += max(z1 - z0, 0.0)
    if ped_cz - half > -L * 0.5 + 1e-9:
        per += max(x1 - x0, 0.0)
    if ped_cz + half < L * 0.5 - 1e-9:
        per += max(x1 - x0, 0.0)
    V = N_ped + uniform_dead_kn_m2 * area - inside
    Veff = abs(V) + 1.5 * (abs(Mx_ped) + abs(Mz_ped)) / (2.0 * half)
    return {
        "V_kn": float(V),
        "V_eff_kn": float(Veff),
        "perimeter_m": float(per),
        "v_mpa": float(Veff / (per * d_m * 1000.0)) if per > 0.0 and d_m > 0.0 else None,
        "clipped": per < 8.0 * half - 1e-6,
    }


def _evaluate_general_foundation_rc(
    f: Any,
    supports: list[Any],
    reactions: dict[str, Any],
    uls_combos: dict[str, Any],
    weights: dict[str, float],
    code_basis: str,
) -> dict[str, Any]:
    """Unified non-blended BS 8110 or EN 1992-1-1 structural RC check for isolated, eccentric, n_column_combined, or continuous_strip."""
    is_ec2 = code_basis == "EUROCODE_EN1993_EN1992"
    gd = float(f.uls_dead_factor)
    gw = float(f.uls_water_factor)
    area = f.B_m * f.L_m
    open_area = area - len(supports) * (f.pedestal_m ** 2)
    per_ped_wt = gd * (weights["pedestal_kn"] / len(supports))
    if open_area > 1e-9:
        uniform_dead = (
            gd * (weights["pad_kn"] + weights["soil_kn"] * (area / open_area))
            - gw * weights["water_uplift_kn"]
        ) / area
        excluded_soil_wt = gd * (weights["soil_kn"] * (f.pedestal_m ** 2) / open_area)
    else:
        uniform_dead = (
            gd * (weights["pad_kn"] + weights["soil_kn"]) - gw * weights["water_uplift_kn"]
        ) / area
        excluded_soil_wt = 0.0

    layout = f.rebar_layout or {}
    bottom = reinforcement_pair(
        f.h_m,
        f.cover_mm,
        tuple(layout.get(k) for k in ("bar_x_mm", "bar_z_mm", "spacing_x_mm", "spacing_z_mm")),
    )
    d_x = bottom["d_x_mm"] if bottom else (f.h_m * 1000.0 - f.cover_mm - 16.0)
    d_z = bottom["d_z_mm"] if bottom else (f.h_m * 1000.0 - f.cover_mm - 24.0)
    if min(d_x, d_z) <= 0.0:
        raise ValueError("Cover exceeds foundation effective depth")
    d_avg = min(d_x, d_z)
    d_m = d_avg / 1000.0

    lever_h = f.h_m + f.pedestal_h_m
    mu_x_max = 0.0
    mu_z_max = 0.0
    vu_x_max = 0.0
    vu_z_max = 0.0
    v_punch_max = 0.0
    max_ped_ur = 0.0
    max_res_kn = 0.0
    punch_mult = 2.0 if is_ec2 else 1.5
    ped_starter = None
    all_eq = True

    for cname in uls_combos:
        rr = {s.port_id: reactions[s.port_id]["ULS_combos"][cname] for s in supports}
        F, M = foundation_resultant(f, supports, rr)
        offset_m = np.zeros(3)
        for s in supports:
            arm = np.array([s.xyz_m[0] - f.center_xz_m[0], 0.0, s.xyz_m[2] - f.center_xz_m[1]], dtype=float)
            offset_m += np.cross(arm, np.array([0.0, per_ped_wt - excluded_soil_wt, 0.0], dtype=float))
        M += offset_m
        P = float(F[1] + gd * (weights["pad_kn"] + weights["pedestal_kn"] + weights["soil_kn"]) - gw * weights["water_uplift_kn"])
        contact = solve_contact(P, -float(M[0]), float(M[2]), f.B_m, f.L_m)
        if contact.status != "EQUILIBRIUM":
            all_eq = False
            continue

        x_loads: list[tuple[float, float, float]] = []
        z_loads: list[tuple[float, float, float]] = []
        for s in supports:
            r = rr[s.port_id]
            xc = s.xyz_m[0] - f.center_xz_m[0]
            zc = s.xyz_m[2] - f.center_xz_m[1]
            n_col = float(r["Fy_kn"]) + per_ped_wt - excluded_soil_wt
            mx_col = float(r["Mz_knm"]) - float(r["Fx_kn"]) * lever_h
            mz_col = -float(r["Mx_knm"]) - float(r["Fz_kn"]) * lever_h
            x_loads.append((xc, n_col, mx_col))
            z_loads.append((zc, n_col, mz_col))

            pch = _general_punching_check(
                contact, f.B_m, f.L_m, xc, zc, f.pedestal_m, d_m, punch_mult,
                n_col, float(r["Mx_knm"]) + float(r["Fz_kn"]) * f.pedestal_h_m,
                float(r["Mz_knm"]) - float(r["Fx_kn"]) * f.pedestal_h_m,
                uniform_dead,
            )
            if pch["v_mpa"] is not None:
                v_punch_max = max(v_punch_max, pch["v_mpa"])

            ped_chk = design_pedestal_bs8110(
                r, f.pedestal_m, f.pedestal_h_m, f.fcu_mpa, f.fy_mpa,
                starter_layout=layout.get("starter_layout"),
            )
            max_ped_ur = max(max_ped_ur, float(ped_chk.get("Pedestal UR", 0.0)))
            ped_starter = ped_chk.get("Starter Bars", ped_starter)

        mx_strip, vx_strip, res_x = _integrate_strip_axis(contact, f.B_m, f.L_m, 0, x_loads, uniform_dead, f.pedestal_m, d_x / 1000.0)
        mz_strip, vz_strip, res_z = _integrate_strip_axis(contact, f.B_m, f.L_m, 1, z_loads, uniform_dead, f.pedestal_m, d_z / 1000.0)
        mu_x_max = max(mu_x_max, mx_strip)
        mu_z_max = max(mu_z_max, mz_strip)
        vu_x_max = max(vu_x_max, vx_strip)
        vu_z_max = max(vu_z_max, vz_strip)
        max_res_kn = max(max_res_kn, res_x, res_z)

    if is_ec2:
        fck = 0.80 * f.fcu_mpa
        fcd = 0.85 * fck / 1.5
        fyd = f.fy_mpa / 1.15
        fctm = 0.30 * (fck ** (2.0 / 3.0))

        def _ec2_flex(mu: float, d_mm: float) -> tuple[float, float]:
            k_val = abs(mu) * 1e6 / (1000.0 * d_mm * d_mm * fck)
            z = min(0.95, 0.5 + math.sqrt(max(0.25 - abs(mu) * 1e6 / (1.134 * 1000.0 * d_mm * d_mm * fcd), 0.0))) * d_mm
            req = max(0.26 * (fctm / f.fy_mpa) * 1000.0 * d_mm, 0.0013 * 1000.0 * d_mm, abs(mu) * 1e6 / (fyd * z))
            return req, k_val

        as_x, kx = _ec2_flex(mu_x_max, d_x)
        as_z, kz = _ec2_flex(mu_z_max, d_z)
        as_px = bottom["As_x"] if bottom else as_x
        as_pz = bottom["As_z"] if bottom else as_z
        vc_x = _ec2_shear_vrdc(min(as_x, as_px), d_x, f.fcu_mpa)
        vc_z = _ec2_shear_vrdc(min(as_z, as_pz), d_z, f.fcu_mpa)
        vc_p = _ec2_shear_vrdc(min(as_x, as_z, as_px, as_pz), d_avg, f.fcu_mpa)
        k_lim = 0.167
        basis = "EN 1992-1-1 / EN 1997-1 strip-integrated RC design (2d punching perimeter, fck=0.8*fcu)"
    else:
        as_x, kx = flexure(mu_x_max, d_x, f.h_m, f.fcu_mpa, f.fy_mpa)
        as_z, kz = flexure(mu_z_max, d_z, f.h_m, f.fcu_mpa, f.fy_mpa)
        as_px = bottom["As_x"] if bottom else as_x
        as_pz = bottom["As_z"] if bottom else as_z
        vc_x = _vc_bs8110(min(as_x, as_px), d_x, f.fcu_mpa)
        vc_z = _vc_bs8110(min(as_z, as_pz), d_z, f.fcu_mpa)
        vc_p = _vc_bs8110(min(as_x, as_z, as_px, as_pz), d_avg, f.fcu_mpa)
        k_lim = 0.156
        basis = "BS 8110-1:1997 strip-integrated RC design (1.5d punching perimeter)"

    v_x_mpa = (vu_x_max * 1000.0) / (1000.0 * d_x)
    v_z_mpa = (vu_z_max * 1000.0) / (1000.0 * d_z)
    flex_ur = max(kx / k_lim, kz / k_lim, as_x / as_px, as_z / as_pz)
    shear_ur = max(v_x_mpa / vc_x, v_z_mpa / vc_z)
    punch_ur = v_punch_max / vc_p if vc_p > 0.0 else 0.0
    fail = (not all_eq) or max(flex_ur, shear_ur, punch_ur, max_ped_ur) > 1.0

    return {
        "Status": "FAIL" if fail else "REVIEW",
        "Type": f.foundation_type,
        "code_basis": code_basis,
        "basis": basis,
        "Mu_x (kN·m/m)": round(mu_x_max, 2),
        "Mu_z (kN·m/m)": round(mu_z_max, 2),
        "As_req_x (mm2/m)": round(as_x, 1),
        "As_req_z (mm2/m)": round(as_z, 1),
        "Bottom Rebar X": recommend_rebar(as_x),
        "Bottom Rebar Z": recommend_rebar(as_z),
        "Flexure UR": round(flex_ur, 4),
        "Shear UR": round(shear_ur, 4),
        "Punching UR": round(punch_ur, 4),
        "Pedestal UR": round(max_ped_ur, 4),
        "Pedestal Bars": ped_starter,
        "strip_force_residual_kn": float(max_res_kn),
    }


def foundation_screen(
    foundation: Any,
    supports: list[Any],
    reactions: dict[str, Any],
    uls: dict[str, Any],
    sls: dict[str, Any],
    code_basis: str,
) -> dict[str, Any]:
    f = foundation
    if not supports or any(s.port_id not in reactions for s in supports):
        return {"status": "NOT_EVALUATED", "reason": "No corresponding structural reaction"}
    if max(s.xyz_m[1] for s in supports) - min(s.xyz_m[1] for s in supports) > 1e-6:
        return {"status": "NOT_EVALUATED", "reason": "Multiple support base elevations need explicit underside datum"}
    if any(
        abs(s.xyz_m[0] - f.center_xz_m[0]) + f.pedestal_m * 0.5 > f.B_m * 0.5 + 1e-6
        or abs(s.xyz_m[2] - f.center_xz_m[1]) + f.pedestal_m * 0.5 > f.L_m * 0.5 + 1e-6
        for s in supports
    ):
        return {"status": "FAIL", "reason": "Pedestal footprint lies outside pad; global X width B and global Z length L"}

    area = f.B_m * f.L_m
    ped_area = len(supports) * (f.pedestal_m ** 2)
    try:
        w = foundation_weights(area, f.h_m, ped_area, f.pedestal_h_m, f.overburden_m, f.soil_gamma_kn_m3, f.gwt_depth_m, f.soil_gamma_sat_kn_m3)
    except ValueError as e:
        return {"status": "NOT_EVALUATED", "reason": str(e)}

    per_ped = w["pedestal_kn"] / len(supports)
    excluded_soil = w["soil_kn"] * (f.pedestal_m ** 2) / (area - ped_area) if area > ped_area else 0.0
    offset_moment = np.zeros(3)
    for s in supports:
        arm = np.array([s.xyz_m[0] - f.center_xz_m[0], 0.0, s.xyz_m[2] - f.center_xz_m[1]], dtype=float)
        offset_moment += np.cross(arm, np.array([0.0, per_ped - excluded_soil, 0.0], dtype=float))

    cases: dict[str, Any] = {}
    for group, names in (("SLS", sls), ("ULS", uls)):
        for name in names:
            if group == "ULS" and (f.uls_dead_factor is None or f.uls_water_factor is None):
                cases[name] = {"state": group, "status": "NOT_EVALUATED", "reason": "Explicit foundation dead/water factors required"}
                continue
            gd = 1.0 if group == "SLS" else f.uls_dead_factor
            gw = 1.0 if group == "SLS" else f.uls_water_factor
            rr = {s.port_id: reactions[s.port_id][group + "_combos"][name] for s in supports}
            F, M = foundation_resultant(f, supports, rr)
            M += gd * offset_moment
            P = float(F[1] + gd * (w["pad_kn"] + w["pedestal_kn"] + w["soil_kn"]) - gw * w["water_uplift_kn"])
            contact = solve_contact(P, -float(M[0]), float(M[2]), f.B_m, f.L_m)
            q = contact.q_max if contact.status == "EQUILIBRIUM" else None
            q_min = contact.q_min if contact.status == "EQUILIBRIUM" else None
            bearing = q / f.q_allow_kpa if q is not None and f.q_allow_kpa is not None and group == "SLS" else None
            H = math.hypot(F[0], F[2])
            friction_capacity = f.mu_soil * P if f.mu_soil is not None and P > 0.0 else None
            sliding = H / friction_capacity if friction_capacity is not None and friction_capacity > 0.0 else None
            fail = (
                contact.status != "EQUILIBRIUM"
                or (bearing is not None and bearing > 1.0)
                or (sliding is not None and sliding > 1.0)
                or (friction_capacity == 0.0 and H > 0.0)
            )
            cases[name] = {
                "state": group,
                "status": "FAIL" if fail else "REVIEW",
                "soil_contact": asdict(contact),
                "net_compression_kn": P,
                "force_kn": F.tolist(),
                "moment_at_underside_knm": M.tolist(),
                "bearing_ur_sls": bearing,
                "sliding_ur": sliding,
                "horizontal_kn": float(H),
                "settlement_m": (q / f.soil_k_kn_m3) if (q is not None and f.soil_k_kn_m3 is not None and group == "SLS") else None,
                "differential_settlement_m": ((q - q_min) / f.soil_k_kn_m3) if (q is not None and q_min is not None and f.soil_k_kn_m3 is not None and group == "SLS") else None,
                "winkler_local_peak_displacement_m": q / f.soil_k_kn_m3 if q is not None and f.soil_k_kn_m3 is not None else None,
                "torsion_about_vertical_not_checked": abs(float(M[1])) > 1e-9,
            }

    out: dict[str, Any] = {
        "status": "FAIL" if any(c["status"] == "FAIL" for c in cases.values()) else "REVIEW",
        "code_basis": code_basis,
        "basis": f"Rigid compression-only bearing, explicit soil settlement separation, and non-blended {code_basis} structural screen; no soil flexibility fed back to frame",
        "cases": cases,
        "weights": w,
        "structural_design": {"status": "NOT_EVALUATED", "reason": "Explicit uls_dead_factor and uls_water_factor required for ULS concrete design"},
    }

    centered = len(supports) == 1 and math.hypot(supports[0].xyz_m[0] - f.center_xz_m[0], supports[0].xyz_m[2] - f.center_xz_m[1]) <= 1e-6
    has_uls_factors = f.uls_dead_factor is not None and f.uls_water_factor is not None
    if centered and code_basis == "BS5950_BS8110_LEGACY" and f.q_allow_kpa is not None and f.mu_soil is not None and has_uls_factors:
        kwargs = {
            k: getattr(f, k)
            for k in (
                "B_m", "L_m", "h_m", "q_allow_kpa", "fcu_mpa", "fy_mpa", "cover_mm",
                "pedestal_m", "pedestal_h_m", "overburden_m", "soil_gamma_kn_m3",
                "mu_soil", "gwt_depth_m", "soil_gamma_sat_kn_m3", "uls_dead_factor", "uls_water_factor",
            )
        }
        layout = f.rebar_layout or {}
        kwargs.update({
            k: v for k, v in layout.items()
            if k in ("bar_x_mm", "bar_z_mm", "spacing_x_mm", "spacing_z_mm", "top_bar_x_mm", "top_bar_z_mm", "top_spacing_x_mm", "top_spacing_z_mm", "starter_layout")
        })
        try:
            out["structural_design"] = evaluate_pad_footing_combos_bs8110({supports[0].port_id: reactions[supports[0].port_id]}, **kwargs)
            if out["structural_design"].get("Status") == "FAIL":
                out["status"] = "FAIL"
        except (ValueError, KeyError, TypeError, ZeroDivisionError) as e:
            out["structural_design"] = {"status": "NOT_EVALUATED", "reason": str(e)}
    elif has_uls_factors:
        try:
            out["structural_design"] = _evaluate_general_foundation_rc(f, supports, reactions, uls, w, code_basis)
            if out["structural_design"].get("Status") == "FAIL":
                out["status"] = "FAIL"
        except (ValueError, KeyError, TypeError, ZeroDivisionError) as e:
            out["structural_design"] = {"status": "NOT_EVALUATED", "reason": str(e)}

    return out


def _select_plate2d_needed(bp: dict[str, Any], rxn_pack: dict[str, Any], col_sec: Any) -> bool:
    """Selective 2D plate refinement selector: only engage costly 2D plate2d on uplift, biaxial eccentricity, or thin plates."""
    mode = str(bp.get("plate2d_mode", "auto")).lower()
    if mode in {"always", "on", "2d_flexible"} or str(bp.get("plate_analysis", "")).lower() == "2d_flexible":
        return True
    if mode in {"off", "analytical"}:
        return False
    B_mm = float(bp.get("plate_B_mm", 350.0))
    L_mm = float(bp.get("plate_L_mm", 350.0))
    t_mm = float(bp.get("plate_t_mm", 25.0))
    cant = max(0.5 * (B_mm - col_sec.B * 1000.0), 0.5 * (L_mm - col_sec.D * 1000.0), 25.0)
    thin_plate = t_mm / cant < 0.14
    uls_map = rxn_pack.get("ULS_combos") or {"ULS": rxn_pack.get("ULS", {})}
    for r in uls_map.values():
        fy = float(r.get("Fy_kn", 0.0))
        mx = abs(float(r.get("Mx_knm", 0.0)))
        mz = abs(float(r.get("Mz_knm", 0.0)))
        if fy < -1e-6 or (mx > 1.0 and mz > 1.0) or (thin_plate and (mx > 2.0 or mz > 2.0 or fy > 50.0)):
            return True
    return False


def _connection_screen(
    sp: Any,
    col_member: Any,
    rxn_pack: dict[str, Any],
    sec_db: dict[str, Any],
    code_basis: str,
    grade: str,
    weld_leg_mm: float,
) -> dict[str, Any]:
    """Screen baseplate connection with selective 2D Kirchhoff plate2d refinement (never inventing stiffness)."""
    bp = dict(sp.baseplate or {})
    if not bp or col_member is None or col_member.section not in sec_db:
        return {"status": "NOT_EVALUATED", "screen_tier": "not_evaluated", "reason": "Explicit baseplate dimensions and attached steel member required"}
    col_sec = sec_db[col_member.section]
    mode = str(bp.get("plate2d_mode", "auto")).lower()
    warranted_2d = _select_plate2d_needed(bp, rxn_pack, col_sec)
    k_conc = bp.get("concrete_contact_k_kn_m3")
    k_anch = bp.get("anchor_axial_k_kn_m")
    has_stiff = (k_conc is not None) and (k_anch is not None)

    if mode in {"always", "on", "2d_flexible"} and not has_stiff:
        return {"status": "NOT_EVALUATED", "screen_tier": "not_evaluated", "reason": "2D flexible plate2d mode requested without explicit concrete_contact_k_kn_m3 and anchor_axial_k_kn_m"}

    kwargs: dict[str, Any] = {
        "plate_B_mm": float(bp.get("plate_B_mm", 350.0)),
        "plate_L_mm": float(bp.get("plate_L_mm", 350.0)),
        "plate_t_mm": float(bp.get("plate_t_mm", 25.0)),
        "bolt_dia": str(bp.get("bolt_dia", "M20")),
        "bolt_grade": str(bp.get("bolt_grade", "8.8")),
        "n_bolts": int(bp.get("n_bolts", 4)),
        "edge_dist_mm": float(bp.get("edge_dist_mm", 45.0)),
        "fcu_mpa": float(bp.get("fcu_mpa", 35.0)),
        "embed_depth_mm": float(bp.get("embed_depth_mm", 300.0)),
        "pedestal_edge_mm": float(bp.get("pedestal_edge_mm", 95.0)),
        "use_shear_lug": bool(bp.get("use_shear_lug", False)),
        "lug_width_mm": float(bp.get("lug_width_mm", 150.0)),
        "lug_depth_mm": float(bp.get("lug_depth_mm", 100.0)),
        "lug_thick_mm": float(bp.get("lug_thick_mm", 20.0)),
        "washer_d_mm": bp.get("washer_d_mm"),
        "plate_grade": grade,
        "weld_leg_mm": float(bp.get("weld_leg_mm", weld_leg_mm)),
        "anchor_orientation": sp.orientation,
        "rotate_post_90": bool(col_member.rotated_90),
        "section_rotation_deg": float(col_member.rotation_deg),
        "code_basis": code_basis,
    }
    if has_stiff:
        kwargs["concrete_contact_k_kn_m3"] = float(k_conc)
        kwargs["anchor_axial_k_kn_m"] = float(k_anch)
    advisory = (
        "2D flexible plate refinement warranted (uplift/biaxial/thin) — supply explicit concrete_contact_k_kn_m3 and anchor_axial_k_kn_m"
        if warranted_2d and not has_stiff
        else None
    )
    try:
        _, bp_res = evaluate_baseplate_combos_bs5950({sp.port_id: rxn_pack}, col_sec, **kwargs)
        if warranted_2d and has_stiff:
            e_default = 210000.0 if code_basis == "EUROCODE_EN1993_EN1992" else 205000.0
            spec2d = {
                "elastic_modulus_mpa": float(bp.get("elastic_modulus_mpa", e_default)),
                "poisson_ratio": float(bp.get("poisson_ratio", 0.3)),
                "patch_B_mm": float(bp.get("patch_B_mm", col_sec.B * 1000.0)),
                "patch_L_mm": float(bp.get("patch_L_mm", col_sec.D * 1000.0)),
                "divisions": int(bp.get("divisions", 8)),
                "solver": str(bp.get("solver", "dense")),
                "return_fields": bool(bp.get("return_fields", False)),
            }
            uls_map = rxn_pack.get("ULS_combos")
            if uls_map and len(uls_map) > 4:
                cands = {
                    bp_res.get("Gov. Combo"),
                    min(uls_map, key=lambda c: float(uls_map[c].get("Fy_kn", 0.0))),
                    max(uls_map, key=lambda c: math.hypot(float(uls_map[c].get("Mx_knm", 0.0)), float(uls_map[c].get("Mz_knm", 0.0)))),
                    max(uls_map, key=lambda c: float(uls_map[c].get("Fy_kn", 0.0))),
                }
                sub_pack = {**rxn_pack, "ULS_combos": {k: uls_map[k] for k in cands if k in uls_map}}
            else:
                sub_pack = rxn_pack
            _, bp_2d = evaluate_baseplate_combos_bs5950({sp.port_id: sub_pack}, col_sec, flexible_plate_2d=spec2d, **kwargs)
            if (bp_2d["Status"] == "FAIL", bp_2d["Gov. UR"]) >= (bp_res["Status"] == "FAIL", bp_res["Gov. UR"]) or not bp_res.get("2D flexible plate contact screen"):
                bp_res = bp_2d

        used_2d = bool(bp_res.get("2D flexible plate contact screen"))
        tier = "refined_2d_plate2d" if used_2d else "analytical_rigid_screen"
        return {
            "status": bp_res.get("Status", "REVIEW"),
            "screen_tier": tier,
            "code_basis": code_basis,
            "gov_ur": float(bp_res.get("Gov. UR", 0.0)),
            "bolt_comb_ur": float(bp_res.get("Bolt Comb UR", 0.0)),
            "bearing_w_mpa": bp_res.get("Bearing w (MPa)"),
            "base_weld_ur": float(bp_res.get("Base Weld UR", 0.0)),
            "plate2d_screen": bp_res.get("2D flexible plate contact screen"),
            "advisory": advisory,
            "detail": bp_res,
        }
    except (ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        return {"status": "NOT_EVALUATED", "screen_tier": "not_evaluated", "reason": str(exc)}


def assess_support_components(
    model: Any,
    reactions: dict[str, Any],
    uls: dict[str, Any],
    sls: dict[str, Any],
    sections: dict[str, Any],
) -> dict[str, Any]:
    supports = {s.id: s for s in model.supports}
    foundations = {
        f.id: foundation_screen(f, [supports[x] for x in f.support_ids], reactions, uls, sls, model.code_basis)
        for f in model.foundations
    }
    sleepers = {
        s.id: sleeper_screen(
            s,
            [l for l in model.interface_loads if l.target_type == "sleeper" and l.target_id == s.id],
            uls,
            sls,
            sections,
            model.analysis,
            include_self_weight=model.metadata.get("include_self_weight", True),
            coupled=bool(s.coupled_tie_ids or any(sp.sleeper_id == s.id for sp in model.supports)),
            code_basis=model.code_basis,
            grade=model.grade,
        )
        for s in model.sleepers
    }

    # Map support port -> attached structural column/hanger member for connection screening
    port_member: dict[str, Any] = {}
    for m in model.members:
        if m.role in {"column", "post", "hanger"}:
            port_member.setdefault(m.ni_port, m)
            port_member.setdefault(m.nj_port, m)
    connections: dict[str, Any] = {}
    for sp in model.supports:
        if sp.baseplate and sp.port_id in reactions:
            connections[sp.id] = _connection_screen(
                sp, port_member.get(sp.port_id), reactions[sp.port_id], sections,
                model.code_basis, model.grade, model.weld_leg_mm,
            )

    any_fail = any(x["status"] == "FAIL" for x in [*foundations.values(), *sleepers.values(), *connections.values()])
    return {
        "status": "FAIL" if any_fail else "REVIEW",
        "foundations": foundations,
        "sleepers": sleepers,
        "connections": connections,
        "coverage": "Separate foundation, sleeper, and selective connection screens; NOT_EVALUATED fields do not count as completed design",
    }
