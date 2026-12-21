"""Independent vertical and biaxial sleeper design: ground_winkler_rc, pedestal_rc, and pedestal_steel.

Separates pipe interface semantics (shoe without friction double-counting, guide, stop, anchor)
and uses non-blended BS 8110 / EN 1992-1-1 (RC) or BS 5950 / EN 1993-1-1 (steel) member checks.
"""
from __future__ import annotations

import math
from typing import Any
import numpy as np

from core.bs8110_footing import _vc_bs8110
from core.bs5950_check import evaluate_member_combos_bs5950
from core.eurocode_check import evaluate_member_combos_ec3
from core.foundation_detail import flexure
from core.workbench_actions import actions_at_target


def simple_span_demands(L: float, points: list[tuple[float, float]], w: float) -> dict[str, Any]:
    """Simply supported, downward-positive point/line loads; exact peak bending."""
    R2 = (sum(p * x for x, p in points) + w * L * L / 2.0) / L
    R1 = sum(p for _, p in points) + w * L - R2
    stations = sorted(set([0.0, L, *[x for x, _p in points]]))
    candidates = set(stations)
    for a, b in zip(stations, stations[1:]):
        if w:
            x = (R1 - sum(p for t, p in points if t <= a)) / w
            if a < x < b:
                candidates.add(x)

    def _moment(x: float) -> float:
        return R1 * x - w * x * x / 2.0 - sum(p * (x - t) for t, p in points if t < x)

    V: list[float] = []
    for x in stations:
        V.extend([
            R1 - w * x - sum(p for t, p in points if t < x),
            R1 - w * x - sum(p for t, p in points if t <= x),
        ])
    return {
        "left_reaction_kn": R1,
        "right_reaction_kn": R2,
        "max_abs_moment_knm": max(abs(_moment(x)) for x in candidates),
        "max_abs_shear_kn": max(map(abs, V)),
        "force_residual_kn": R1 + R2 - sum(p for _, p in points) - w * L,
    }


def winkler_demands(
    L: float,
    EI: float,
    width: float,
    k: float,
    points: list[tuple[float, float]],
    w: float,
    divisions: int,
) -> dict[str, Any]:
    """Euler-Bernoulli beam on compression-only tributary springs. Downward displacement positive."""
    xs = np.array(sorted(set([*(float(x) for x in np.linspace(0.0, L, divisions + 1)), *[x for x, _ in points]])))
    xs = np.array([x for i, x in enumerate(xs) if i == 0 or x - xs[i - 1] > 1e-10 * L])
    n = len(xs)
    K = np.zeros((2 * n, 2 * n))
    P = np.zeros(2 * n)
    trib = np.zeros(n)
    elements = []
    for i, h in enumerate(np.diff(xs)):
        a = np.array([2 * i, 2 * i + 1, 2 * i + 2, 2 * i + 3])
        ke = EI / (h ** 3) * np.array([
            [12.0, 6.0 * h, -12.0, 6.0 * h],
            [6.0 * h, 4.0 * h * h, -6.0 * h, 2.0 * h * h],
            [-12.0, -6.0 * h, 12.0, -6.0 * h],
            [6.0 * h, 2.0 * h * h, -6.0 * h, 4.0 * h * h],
        ])
        pe = w * h * np.array([0.5, h / 12.0, 0.5, -h / 12.0])
        K[np.ix_(a, a)] += ke
        P[a] += pe
        trib[i : i + 2] += h / 2.0
        elements.append((a, ke, pe))
    for x, p in points:
        P[2 * int(np.argmin(np.abs(xs - x)))] += p
    springs = k * width * trib
    active = np.ones(n, dtype=bool)
    seen: set[tuple[bool, ...]] = set()
    for _ in range(2 * n + 10):
        key = tuple(active)
        if key in seen or active.sum() < 2:
            raise ValueError("Unilateral soil contact did not converge")
        seen.add(key)
        ka = K.copy()
        ka[2 * np.arange(n), 2 * np.arange(n)] += springs * active
        u = np.linalg.solve(ka, P)
        new = u[::2] >= -1e-10
        if np.array_equal(new, active):
            break
        active = new
    else:
        raise ValueError("Unilateral soil contact did not converge")

    R = np.maximum(u[::2], 0.0) * springs
    if abs(float(sum(R)) - float(sum(P[::2]))) > 1e-6 * max(1.0, float(sum(abs(P[::2])))):
        raise ValueError("Sleeper vertical equilibrium failure")
    mr = abs(float(R @ xs) - sum(p * x for x, p in points) - w * L * L / 2.0)
    if mr > 1e-6 * max(1.0, float(abs(R) @ xs)):
        raise ValueError("Sleeper moment equilibrium failure")
    end = [ke @ u[a] - pe for a, ke, pe in elements]
    return {
        "max_pressure_kpa": float(max(R / (width * trib))),
        "max_displacement_m": float(max(u[::2])),
        "max_abs_moment_knm": max(float(max(abs(e[1::2]))) for e in end),
        "max_abs_shear_kn": max(float(max(abs(e[::2]))) + abs(w) * float(h) / 2.0 for e, h in zip(end, np.diff(xs))),
        "force_residual_kn": float(abs(sum(R) - sum(P[::2]))),
        "moment_residual_knm": mr,
        "contact_nodes": int(np.count_nonzero(R > 0)),
        "mesh_segments": len(xs) - 1,
    }


def _extract_interface_actions(load: Any, factors: dict[str, float]) -> tuple[dict[str, float], str, list[str]]:
    """Accumulate factored load actions with shoe friction handled without double-counting."""
    a = {k: 0.0 for k in ("FX", "FY", "FZ", "MX", "MY", "MZ")}
    for case, factor in factors.items():
        for k, v in actions_at_target(load, case).items():
            a[k] += factor * v

    notes: list[str] = []
    fric_mode = "not_applicable"
    kind = str(getattr(load, "interface_kind", "shoe"))
    mu = getattr(load, "friction_mu", None)
    if kind == "shoe":
        if mu is not None:
            n_down = max(0.0, -a["FY"])
            h_explicit = math.hypot(a["FX"], a["FZ"])
            if h_explicit <= 1e-9 and n_down > 0.0:
                a["FZ"] = float(mu) * n_down
                fric_mode = "derived_from_mu"
            else:
                fric_mode = "explicit_actions_not_double_counted"
                if h_explicit > float(mu) * n_down + 1e-6:
                    notes.append(f"SHOE_LATERAL_EXCEEDS_MU: |H|={h_explicit:.2f} > mu*N={float(mu)*n_down:.2f} kN on {load.id}")
        if a["FY"] > 1e-8:
            notes.append(f"SHOE_UPLIFT: Unanchored shoe {load.id} has uplift FY={a['FY']:.2f} kN")
    elif kind == "guide":
        if abs(a["FZ"]) > 1e-6:
            notes.append(f"GUIDE_AXIAL_LOAD: Guide {load.id} carries unexpected FZ={a['FZ']:.2f} kN")
    elif kind == "anchor":
        fric_mode = "anchored_6dof"
    elif kind == "stop":
        fric_mode = "axial_stop"
    return a, fric_mode, notes


def _rc_sleeper_capacity(
    b_m: float,
    h_m: float,
    cover_mm: float,
    fcu_mpa: float,
    fy_mpa: float,
    mu_vert_knm: float,
    vu_vert_kn: float,
    mu_lat_knm: float,
    vu_lat_kn: float,
    code_basis: str,
    rebar_layout: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Check RC sleeper flexure & shear under non-blended BS 8110-1 or EN 1992-1-1."""
    b_mm = b_m * 1000.0
    h_mm = h_m * 1000.0
    bar_mm = float((rebar_layout or {}).get("bar_mm", 12.0))
    n_bars = int((rebar_layout or {}).get("n_bars_tension", 3))
    d_mm = h_mm - cover_mm - bar_mm * 0.5
    d_lat_mm = b_mm - cover_mm - bar_mm * 0.5
    if min(d_mm, d_lat_mm) <= 0.0:
        raise ValueError("Cover exceeds RC sleeper cross-section")

    as_prov = n_bars * (math.pi * (bar_mm ** 2) / 4.0) if rebar_layout else None
    if code_basis == "EUROCODE_EN1993_EN1992":
        fck = 0.80 * fcu_mpa
        fcd = 0.85 * fck / 1.5
        fyd = fy_mpa / 1.15
        k_val = (abs(mu_vert_knm) * 1e6) / (b_mm * (d_mm ** 2) * fck)
        k_lim = 0.167
        la = min(0.95, 0.5 + math.sqrt(max(0.25 - abs(mu_vert_knm) * 1e6 / (1.134 * b_mm * d_mm * d_mm * fcd), 0.0)))
        z_mm = la * d_mm
        fctm = 0.30 * (fck ** (2.0 / 3.0))
        as_min = max(0.26 * (fctm / fy_mpa) * b_mm * d_mm, 0.0013 * b_mm * d_mm)
        as_req = max(as_min, abs(mu_vert_knm) * 1e6 / (fyd * z_mm))
        k_lat = (abs(mu_lat_knm) * 1e6) / (h_mm * (d_lat_mm ** 2) * fck)
        as_eval = as_prov if as_prov is not None else as_req
        rho1 = min(as_eval / (b_mm * d_mm), 0.02)
        kk = min(2.0, 1.0 + math.sqrt(200.0 / d_mm))
        v_rdc = max(0.12 * kk * ((100.0 * rho1 * fck) ** (1.0 / 3.0)), 0.035 * (kk ** 1.5) * math.sqrt(fck))
        v_ed = abs(vu_vert_kn) * 1000.0 / (b_mm * d_mm)
        v_lat = abs(vu_lat_kn) * 1000.0 / (h_mm * d_lat_mm)
        lat_rho = min((as_prov or as_min) / (h_mm * d_lat_mm), 0.02)
        kk_lat = min(2.0, 1.0 + math.sqrt(200.0 / d_lat_mm))
        v_rdc_lat = max(0.12 * kk_lat * ((100.0 * lat_rho * fck) ** (1.0 / 3.0)), 0.035 * (kk_lat ** 1.5) * math.sqrt(fck))
        flex_ur = max(k_val / k_lim, k_lat / k_lim, (as_req / as_prov) if as_prov is not None else 0.0)
        shear_ur = max(v_ed / v_rdc, v_lat / v_rdc_lat)
        basis = "EN 1992-1-1 Cl. 6.1 / 6.2.2 (fck=0.8*fcu, fcd=0.85fck/1.5, fyd=fy/1.15)"
    else:
        # BS 8110-1
        as_req_pm, k_val = flexure(abs(mu_vert_knm) / b_m, d_mm, h_m, fcu_mpa, fy_mpa)
        as_req = as_req_pm * b_m
        _, k_lat = flexure(abs(mu_lat_knm) / h_m, d_lat_mm, b_m, fcu_mpa, fy_mpa)
        as_eval_pm = (as_prov / b_m) if as_prov is not None else as_req_pm
        vc_vert = _vc_bs8110(min(as_eval_pm, as_req_pm), d_mm, fcu_mpa)
        vc_lat = _vc_bs8110(min((as_prov or as_req) / h_m, as_req_pm), d_lat_mm, fcu_mpa)
        v_ed = abs(vu_vert_kn) * 1000.0 / (b_mm * d_mm)
        v_lat = abs(vu_lat_kn) * 1000.0 / (h_mm * d_lat_mm)
        flex_ur = max(k_val / 0.156, k_lat / 0.156, (as_req / as_prov) if as_prov is not None else 0.0)
        shear_ur = max(v_ed / vc_vert, v_lat / vc_lat)
        basis = "BS 8110-1:1997 (K<=0.156, fyd=0.87fy, Cl. 3.4.5 shear)"

    return {
        "code_basis": code_basis,
        "basis": basis,
        "flexure_ur": float(flex_ur),
        "shear_ur": float(shear_ur),
        "As_req_mm2": float(as_req),
        "As_prov_mm2": float(as_prov) if as_prov is not None else None,
        "v_vert_mpa": float(v_ed),
        "status": "FAIL" if max(flex_ur, shear_ur) > 1.0 else "REVIEW",
    }


def sleeper_screen(
    s: Any,
    loads: list[Any],
    uls: dict[str, dict[str, float]],
    sls: dict[str, dict[str, float]],
    sections: dict[str, Any],
    cfg: Any,
    *,
    coupled: bool = False,
    include_self_weight: bool = True,
    code_basis: str = "BS5950_BS8110_LEGACY",
    grade: str = "S275",
) -> dict[str, Any]:
    if coupled:
        return {"status": "NOT_EVALUATED", "reason": "Coupled structural sleeper needs compatible FE connection and soil model"}
    if not loads:
        return {"status": "NOT_EVALUATED", "reason": "No explicit sleeper interface loads"}

    L = math.dist(s.p1_xyz_m, s.p2_xyz_m)
    if abs(s.p1_xyz_m[1] - s.p2_xyz_m[1]) > 1e-6:
        return {"status": "NOT_EVALUATED", "reason": "Vertical sleeper screen requires horizontal span"}

    if s.sleeper_type == "pedestal_steel":
        if s.section not in sections:
            return {"status": "NOT_EVALUATED", "reason": "Select catalogue steel section"}
        sec = sections[s.section]
        w = sec.mass_kg_m * cfg.gravity_m_s2 / 1000.0
        EI = cfg.elastic_modulus_mpa * 1000.0 * sec.Ixx
    else:
        if s.concrete_E_mpa is None or s.unit_weight_kn_m3 is None:
            return {"status": "NOT_EVALUATED", "reason": "Explicit concrete elastic modulus and unit weight required"}
        EI = s.concrete_E_mpa * 1000.0 * s.width_m * (s.depth_m ** 3) / 12.0
        w = s.unit_weight_kn_m3 * s.width_m * s.depth_m

    if s.sleeper_type != "ground_winkler_rc" and (
        len(s.pedestal_stations_m) != 2 or abs(min(s.pedestal_stations_m)) > 1e-6 or abs(max(s.pedestal_stations_m) - L) > 1e-6
    ):
        return {"status": "NOT_EVALUATED", "reason": "Discrete screen requires two endpoint pedestals; overhangs/multispan not qualified"}
    if s.sleeper_type == "ground_winkler_rc" and s.soil_k_kn_m3 is None:
        return {"status": "NOT_EVALUATED", "reason": "Explicit Winkler modulus required"}

    cases: dict[str, Any] = {}
    steel_combo_forces: dict[str, dict[str, float]] = {}
    max_rc_flex_ur = 0.0
    max_rc_shear_ur = 0.0
    max_sliding_ur = 0.0

    for state, names in (("ULS", uls), ("SLS", sls)):
        for name, factors in names.items():
            pts_v: list[tuple[float, float]] = []
            pts_lat_x: list[tuple[float, float]] = []
            pts_lat_z: list[tuple[float, float]] = []
            torque_sum = 0.0
            sum_fx = 0.0
            sum_fz = 0.0
            fric_modes: list[str] = []
            combo_notes: list[str] = []

            for l in loads:
                a, fm, n_list = _extract_interface_actions(l, factors)
                fric_modes.append(fm)
                combo_notes.extend(n_list)
                x_loc = L * l.station_ratio
                pts_v.append((x_loc, -a["FY"]))
                pts_lat_z.append((x_loc, a["FZ"]))
                pts_lat_x.append((x_loc, a["FX"]))
                sum_fx += a["FX"]
                sum_fz += a["FZ"]
                torque_sum += abs(a["MX"]) + abs(a["MY"]) + abs(a["MZ"])

            weight = w * (factors.get("D", 0.0) + factors.get("H", 0.0)) if include_self_weight else 0.0
            try:
                if s.sleeper_type == "ground_winkler_rc":
                    coarse = winkler_demands(L, EI, s.width_m, s.soil_k_kn_m3, pts_v, weight, 32)
                    r = winkler_demands(L, EI, s.width_m, s.soil_k_kn_m3, pts_v, weight, 64)
                    r["pressure_refinement_pct"] = 100.0 * abs(r["max_pressure_kpa"] - coarse["max_pressure_kpa"]) / max(r["max_pressure_kpa"], 1e-12)
                    r["bearing_ur_sls"] = r["max_pressure_kpa"] / s.q_allow_kpa if s.q_allow_kpa is not None and state == "SLS" else None
                    r["settlement_m"] = r["max_displacement_m"]

                    lat_z_dem = simple_span_demands(L, pts_lat_z, 0.0)
                    r["lateral_moment_knm"] = lat_z_dem["max_abs_moment_knm"]
                    r["lateral_shear_kn"] = lat_z_dem["max_abs_shear_kn"]
                    p_total_down = sum(p for _, p in pts_v) + weight * L
                    h_total = math.hypot(sum_fx, sum_fz)
                    sliding_ur = (h_total / (s.mu_soil * p_total_down)) if (s.mu_soil is not None and s.mu_soil > 0.0 and p_total_down > 0.0) else None
                    r["sliding_ur"] = sliding_ur
                    if sliding_ur is not None:
                        max_sliding_ur = max(max_sliding_ur, sliding_ur)

                    fail = (r["bearing_ur_sls"] is not None and r["bearing_ur_sls"] > 1.0) or (sliding_ur is not None and sliding_ur > 1.0)
                else:
                    r = simple_span_demands(L, pts_v, weight)
                    lat_z_dem = simple_span_demands(L, pts_lat_z, 0.0)
                    r["lateral_moment_knm"] = lat_z_dem["max_abs_moment_knm"]
                    r["lateral_shear_kn"] = lat_z_dem["max_abs_shear_kn"]
                    r["axial_demand_kn"] = abs(sum_fx)
                    # Check uplift against anchor interface permissions
                    has_anchor = any(getattr(l, "interface_kind", "shoe") == "anchor" for l in loads)
                    uplift_fail = (min(r["left_reaction_kn"], r["right_reaction_kn"]) < -1e-8) and not has_anchor
                    fail = uplift_fail
                    r["sliding_ur"] = None

                if state == "ULS":
                    if s.sleeper_type == "pedestal_steel":
                        m_maj = r["max_abs_moment_knm"]
                        v_maj = r["max_abs_shear_kn"]
                        m_min = r["lateral_moment_knm"]
                        v_min = r["lateral_shear_kn"]
                        steel_combo_forces[name] = {
                            "Mx_knm": m_maj, "My_knm": m_min,
                            "Vy_kn": v_maj, "Vz_kn": v_min,
                            "F_comp_kn": max(0.0, -sum_fx), "F_tens_kn": max(0.0, sum_fx),
                            "T_knm": torque_sum,
                            "m_start": 0.0, "m_q2": 0.75 * m_maj, "m_q3": m_maj, "m_q4": 0.75 * m_maj, "m_end": 0.0,
                        }
                    else:
                        rc = _rc_sleeper_capacity(
                            s.width_m, s.depth_m, s.cover_mm, s.fcu_mpa, s.fy_mpa,
                            r["max_abs_moment_knm"], r["max_abs_shear_kn"],
                            r["lateral_moment_knm"], r["lateral_shear_kn"],
                            code_basis, getattr(s, "rebar_layout", None),
                        )
                        r["rc_check"] = rc
                        max_rc_flex_ur = max(max_rc_flex_ur, rc["flexure_ur"])
                        max_rc_shear_ur = max(max_rc_shear_ur, rc["shear_ur"])
                        fail = fail or (rc["status"] == "FAIL")

                if any("SHOE_UPLIFT" in n or "SHOE_LATERAL_EXCEEDS_MU" in n for n in combo_notes):
                    fail = True
                r.update(
                    status="FAIL" if fail else "REVIEW",
                    state=state,
                    friction_modes=sorted(set(fric_modes)),
                    interface_warnings=combo_notes,
                    other_actions_not_evaluated=False,
                )
            except (ValueError, np.linalg.LinAlgError) as ex:
                r = {"status": "NOT_EVALUATED", "reason": str(ex), "state": state}
            cases[name] = r

    steel_check = None
    if s.sleeper_type == "pedestal_steel" and steel_combo_forces:
        sec = sections[s.section]
        m_data = {
            "L_m": L, "Le_x_m": L, "Le_y_m": L, "L_ltb_m": L,
            "E_mpa": cfg.elastic_modulus_mpa,
            "G_mpa": cfg.elastic_modulus_mpa / (2.0 * (1.0 + cfg.poisson_ratio)),
            "gov_combo": next(iter(steel_combo_forces)),
            "combo_forces": steel_combo_forces,
            "Mx_knm": max(v["Mx_knm"] for v in steel_combo_forces.values()),
            "My_knm": max(v["My_knm"] for v in steel_combo_forces.values()),
            "Vy_kn": max(v["Vy_kn"] for v in steel_combo_forces.values()),
            "Vz_kn": max(v["Vz_kn"] for v in steel_combo_forces.values()),
            "F_comp_kn": max(v["F_comp_kn"] for v in steel_combo_forces.values()),
            "F_tens_kn": max(v["F_tens_kn"] for v in steel_combo_forces.values()),
            "T_knm": max(v["T_knm"] for v in steel_combo_forces.values()),
        }
        steel_check = (
            evaluate_member_combos_ec3(sec, m_data, grade)
            if code_basis == "EUROCODE_EN1993_EN1992"
            else evaluate_member_combos_bs5950(sec, m_data, grade)
        )
        if steel_check.get("Status") == "FAIL":
            for nm in steel_combo_forces:
                if nm in cases and cases[nm].get("status") != "FAIL":
                    cases[nm]["status"] = "FAIL"

    overall_fail = any(c.get("status") == "FAIL" for c in cases.values()) or (steel_check is not None and steel_check.get("Status") == "FAIL")
    return {
        "status": "FAIL" if overall_fail else "REVIEW",
        "code_basis": code_basis,
        "basis": f"{s.sleeper_type} decoupled biaxial bending, shear, interface semantics, and non-blended {code_basis} check; no coupled soil-structure frame feedback",
        "cases": cases,
        "steel_design": steel_check,
        "summary_urs": {
            "rc_flexure_ur": max_rc_flex_ur if s.sleeper_type != "pedestal_steel" else None,
            "rc_shear_ur": max_rc_shear_ur if s.sleeper_type != "pedestal_steel" else None,
            "sliding_ur": max_sliding_ur if s.sleeper_type == "ground_winkler_rc" and s.mu_soil is not None else None,
            "steel_ur": steel_check.get("Gov. UR") if steel_check else None,
        },
    }
