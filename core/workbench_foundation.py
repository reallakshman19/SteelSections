"""Unified component design: 4-family foundations, 3-family sleepers & selective 2D plate connections.

All structural reactions are support-on-structure. Transport to soil underside datum
without envelope mixing, separate bearing pressure vs explicit soil settlement (k_s),
evaluate non-blended BS 8110 vs EN 1992/1997 structural RC capacities, and selectively
dispatch baseplate assemblies to 2D Kirchhoff plate2d refinement when eccentric/thin/uplift.
"""
from __future__ import annotations

from collections import Counter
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
from core.ec3_baseplate import EC_BASE, evaluate_ec3_baseplate_combos
from core.footing_actions import pressure_integrals
from core.foundation_detail import (
    flexure,
    foundation_weights,
    reinforcement_pair,
)
from core.workbench_sleeper import sleeper_screen

FORCES = ("Fx_kn", "Fy_kn", "Fz_kn")
MOMENTS = ("Mx_knm", "My_knm", "Mz_knm")


def _reported_status(row: dict | None) -> str:
    if not row:
        return "NOT_EVALUATED"
    # Legacy individual detail receipts retain capitalised Status. Prefer
    # the canonical key, but never let a disagreement mask a failure/error.
    found = {row.get("status"), row.get("Status")}
    if "FAIL" in found:
        return "FAIL"
    if "ERROR" in found:
        return "ERROR"
    status = row.get("status", row.get("Status"))
    return status if status in {"NOT_EVALUATED", "REVIEW", "PASS"} else "NOT_EVALUATED"


def component_status(*rows: dict) -> str:
    """A missing/unknown scope is not a completed design (and never PASS)."""
    statuses = {_reported_status(row) for row in rows}
    for status in ("FAIL", "ERROR", "NOT_EVALUATED"):
        if status in statuses:
            return status
    return "REVIEW" if statuses else "NOT_EVALUATED"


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


def _integrate_strip_axis(contact,B,L,axis,ped_offsets_and_loads,uniform_dead_kn_m2,ped_m,d_m,n_slices=80):
    """Full-width strip resultants using exact pressure integrals at signed cuts."""
    from functools import lru_cache
    from scipy.optimize import brentq
    dim,ortho=(B,L) if axis==0 else (L,B)
    lo,hi=-dim/2.,dim/2.
    half=ped_m/2.
    at={lo,hi,*(float(x) for x in np.linspace(lo,hi,n_slices+1))}
    for xc,_,_ in ped_offsets_and_loads:
        at.update(x for x in (xc,xc-half,xc+half,xc-half-d_m,xc+half+d_m) if lo<=x<=hi)

    @lru_cache(maxsize=1024)
    def cut(x, right_limit=False):
        if axis==0:
            force,first,_=pressure_integrals(contact,B,L,lo,x,-L/2.,L/2.)
        else:
            force,_,first=pressure_integrals(contact,B,L,-B/2.,B/2.,lo,x)
        dead=uniform_dead_kn_m2*ortho*(x-lo)
        left=[(xc,n,m) for xc,n,m in ped_offsets_and_loads if xc<x or (right_limit and xc==x)]
        shear=force-dead-sum(n for _,n,_ in left)
        # m is the signed pressure first-moment contribution at the
        # underside, not a downward load times a positive lever.  About
        # the cut, the corresponding left-segment applied couple adds to
        # -N*(x-xc) in both the x and the z strip conventions.
        moment=force*x-first-dead*(x-lo)/2.-sum(n*(x-xc)-m for xc,n,m in left)
        return moment/ortho,shear/ortho

    # Evaluate exact pressure at geometry cut stations and continuous-zero shear roots.
    grid=sorted(at)
    for x,y in zip(grid,grid[1:]):
        mid=(x+y)/2.
        if any(abs(mid-xc)<half-1e-9 for xc,_,_ in ped_offsets_and_loads):
            continue
        # Bracket inside the open interval, not across a point-load jump
        # at an endpoint; do not manufacture an extremum at that jump.
        v1,v2=cut(x,True)[1],cut(y)[1]
        if v1*v2 < 0.:
            at.add(brentq(lambda z:cut(z,z==x)[1],x,y))
    moments,shears=[],[]
    for x in sorted(at):
        m,v=cut(x)
        if not any(abs(x-xc)<half-1e-9 for xc,_,_ in ped_offsets_and_loads):
            moments.append(m)
        if not any(abs(x-xc)<half+d_m-1e-9 for xc,_,_ in ped_offsets_and_loads):
            shears.append(abs(v))
    end_m,end_v=cut(hi,True)
    return (max([0.,*moments]),max([0.,*(-m for m in moments)]),
            max(shears,default=None),end_v*ortho,end_m*ortho)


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
    top = reinforcement_pair(f.h_m,f.cover_mm,tuple(layout.get(k) for k in
        ("top_bar_x_mm","top_bar_z_mm","top_spacing_x_mm","top_spacing_z_mm")))
    d_x = bottom["d_x_mm"] if bottom else (f.h_m * 1000.0 - f.cover_mm - 16.0)
    d_z = bottom["d_z_mm"] if bottom else (f.h_m * 1000.0 - f.cover_mm - 24.0)
    if min(d_x, d_z) <= 0.0:
        raise ValueError("Cover exceeds foundation effective depth")
    d_top_x = top["d_x_mm"] if top else d_x
    d_top_z = top["d_z_mm"] if top else d_z
    d_avg = min(d_x,d_z,d_top_x,d_top_z)
    d_m = d_avg / 1000.0

    lever_h = f.h_m + f.pedestal_h_m
    mu_x_max = 0.0
    mu_z_max = 0.0
    mu_x_top = mu_z_top = 0.
    missing = set()
    punching = {}
    if is_ec2:
        missing.add("EC2 pedestal resistance not evaluated; BS pedestal check not substituted")
    vu_x_max = 0.0
    vu_z_max = 0.0
    v_punch_max = None
    max_ped_ur = 0.0
    max_res_kn = max_res_knm = 0.0
    strip_equilibrium = {}
    punch_mult = 2.0 if is_ec2 else 1.5
    ped_starter = None
    all_eq = True

    for cname in uls_combos:
        punching[cname] = {}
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
            inner = _general_punching_check(contact,f.B_m,f.L_m,xc,zc,f.pedestal_m,d_m,0.,n_col,
                float(r["Mx_knm"])+float(r["Fz_kn"])*f.pedestal_h_m,
                float(r["Mz_knm"])-float(r["Fx_kn"])*f.pedestal_h_m,uniform_dead)
            half = .5*f.pedestal_m+punch_mult*d_m
            overlaps = any(o.id!=s.id and abs(o.xyz_m[0]-s.xyz_m[0])<2*half and
                           abs(o.xyz_m[2]-s.xyz_m[2])<2*half for o in supports)
            evaluated = not is_ec2 and pch["v_mpa"] is not None and not overlaps and not pch["clipped"]
            punching[cname][s.id]={"outer":pch,"column_face":inner,"overlapping":overlaps,
                 "outer_status":"SCREENED" if evaluated else "LEGACY_RECTANGULAR_REFERENCE" if is_ec2 else "NOT_EVALUATED",
                 "column_face_status":"DEMAND_ONLY"}
            missing.add("Column-face punching resistance not evaluated")
            if evaluated:
                v_punch_max = max(v_punch_max or 0.,pch["v_mpa"])
            else:
                missing.add("EC2 rounded control-line results reported separately; full punching design not qualified" if is_ec2 else "Clipped, overlapping or absent outer punching perimeter not qualified")
            if not is_ec2:
                ped_chk = design_pedestal_bs8110(r,f.pedestal_m,f.pedestal_h_m,f.fcu_mpa,f.fy_mpa,
                                               starter_layout=layout.get("starter_layout"))
                max_ped_ur=max(max_ped_ur,float(ped_chk.get("Pedestal UR",0.)))
                ped_starter=ped_chk.get("Starter Bars",ped_starter)

        mx_strip,mx_top,vx_strip,res_x,res_mx = _integrate_strip_axis(contact,f.B_m,f.L_m,0,x_loads,uniform_dead,f.pedestal_m,min(d_x,d_top_x)/1000.)
        mz_strip,mz_top,vz_strip,res_z,res_mz = _integrate_strip_axis(contact,f.B_m,f.L_m,1,z_loads,uniform_dead,f.pedestal_m,min(d_z,d_top_z)/1000.)
        force_scale=max(1.,abs(P),abs(uniform_dead*area)+sum(abs(n) for _,n,_ in x_loads))
        moment_scale=max(1.,force_scale*max(f.B_m,f.L_m),
                         sum(abs(m) for _,_,m in x_loads),sum(abs(m) for _,_,m in z_loads))
        eq_ok=max(abs(res_x),abs(res_z))<=1e-7*force_scale and max(abs(res_mx),abs(res_mz))<=1e-7*moment_scale
        strip_equilibrium[cname]={"status":"PASS" if eq_ok else "FAIL",
            "force_residual_kn":{"x":float(res_x),"z":float(res_z)},
            "moment_residual_knm":{"x":float(res_mx),"z":float(res_mz)}}
        max_res_kn = max(max_res_kn,abs(res_x),abs(res_z))
        max_res_knm = max(max_res_knm,abs(res_mx),abs(res_mz))
        if not eq_ok:
            all_eq=False
            missing.add("Signed free-edge strip force/moment equilibrium did not close")
            continue
        mu_x_top=max(mu_x_top,mx_top)
        mu_z_top=max(mu_z_top,mz_top)
        if vx_strip is None or vz_strip is None:
            missing.add("No qualified one-way shear section outside pedestal zones")
        mu_x_max = max(mu_x_max, mx_strip)
        mu_z_max = max(mu_z_max, mz_strip)
        vu_x_max = max(vu_x_max,vx_strip or 0.)
        vu_z_max = max(vu_z_max,vz_strip or 0.)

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
    def top_check(demand,depth,bar_area):
        if is_ec2:
            req,k = _ec2_flex(demand,depth)
        else:
            req,k = flexure(demand,depth,f.h_m,f.fcu_mpa,f.fy_mpa)
        if demand>1e-8 and bar_area is None:
            missing.add("Positive top-face demand without supplied top reinforcement")
        return {"demand_knm_per_m":demand,"As_req_mm2_m":req,"As_prov_mm2_m":bar_area,
                "ur":max(k/k_lim,req/bar_area) if bar_area is not None else None}
    top_x=top_check(mu_x_top,d_top_x,top["As_x"] if top else None)
    top_z=top_check(mu_z_top,d_top_z,top["As_z"] if top else None)
    if bottom is None and max(mu_x_max,mu_z_max)>1e-8:
        missing.add("Bottom reinforcement not supplied; required steel is not provided steel")
    flex_ur = max(kx/k_lim,kz/k_lim,as_x/as_px,as_z/as_pz,top_x["ur"] or 0.,top_z["ur"] or 0.)
    shear_ur=max(v_x_mpa/vc_x,v_z_mpa/vc_z)
    # EC2 rectangular legacy comparison is not a code control-line resistance.
    punch_ur=v_punch_max/vc_p if not is_ec2 and v_punch_max is not None and vc_p>0. else None
    fail=(not all_eq) or max(flex_ur,shear_ur,punch_ur or 0.,max_ped_ur)>1.

    return {
        "Status":"FAIL" if fail else "NOT_EVALUATED" if missing else "REVIEW",
        "coverage_gaps":sorted(missing),
        "punching_by_combo":punching,
        "signed_top_face":{"x":top_x,"z":top_z},
        "Type": f.foundation_type,
        "code_basis": code_basis,
        "basis": basis,
        "Mu_x (kN·m/m)":round(max(mu_x_max,mu_x_top),2),
        "Mu_z (kN·m/m)":round(max(mu_z_max,mu_z_top),2),
        "signed_bottom_face_knm_per_m":{"x":mu_x_max,"z":mu_z_max},
        "As_req_x (mm2/m)": round(as_x, 1),
        "As_req_z (mm2/m)": round(as_z, 1),
        "Bottom Rebar X": recommend_rebar(as_x),
        "Bottom Rebar Z": recommend_rebar(as_z),
        "Flexure UR": round(flex_ur, 4),
        "Shear UR": round(shear_ur, 4),
        "Punching UR":round(punch_ur,4) if punch_ur is not None else None,
        "Pedestal UR":round(max_ped_ur,4) if not is_ec2 else None,
        "Pedestal Bars": ped_starter,
        "strip_force_residual_kn": float(max_res_kn),
        "strip_moment_residual_knm": float(max_res_knm),
        "strip_equilibrium_by_combo":strip_equilibrium,
    }


def foundation_screen(
    foundation: Any,
    supports: list[Any],
    reactions: dict[str, Any],
    uls: dict[str, Any],
    sls: dict[str, Any],
    code_basis: str,
    *, soil_solve=None,
) -> dict[str, Any]:
    from core.us_code_basis import US_CODE
    if code_basis==US_CODE:
        return {"status":"NOT_EVALUATED","code_basis":code_basis,"reason":"ACI 318 foundation strength, geotechnical checks and detailing not qualified; frame reactions retained."}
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

    if any(abs(a.xyz_m[0]-b.xyz_m[0])<f.pedestal_m-1e-6 and
           abs(a.xyz_m[2]-b.xyz_m[2])<f.pedestal_m-1e-6
           for i,a in enumerate(supports) for b in supports[i+1:]):
        return {"status":"NOT_EVALUATED","reason":"Overlapping pedestals require an explicit common footprint"}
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

    from core.foundation_stability import rigid_pad_geometry_witness
    cases: dict[str, Any] = {}
    for group, names in (("SLS", sls), ("ULS", uls)):
        for name in names:
            if group == "ULS" and (f.uls_dead_factor is None or f.uls_water_factor is None):
                cases[name] = {"state": group, "status": "NOT_EVALUATED", "reason": "Explicit foundation dead/water factors required",
                               "bearing": {"status": "NOT_EVALUATED", "ur": None,
                                           "reason": "ULS bearing resistance is outside the scope of an SLS allowable pressure."}}
                continue
            gd = 1.0 if group == "SLS" else f.uls_dead_factor
            gw = 1.0 if group == "SLS" else f.uls_water_factor
            rr = {s.port_id: reactions[s.port_id][group + "_combos"][name] for s in supports}
            F, M = foundation_resultant(f, supports, rr)
            M += gd * offset_moment
            P = float(F[1] + gd * (w["pad_kn"] + w["pedestal_kn"] + w["soil_kn"]) - gw * w["water_uplift_kn"])
            soil_solver = None
            if soil_solve is None:
                contact = solve_contact(P, -float(M[0]), float(M[2]), f.B_m, f.L_m)
            else:
                from core.workbench_rust_soil import rigid_contact
                contact, soil_solver = rigid_contact(soil_solve, f, P, F, M)
            q = contact.q_max if contact.status == "EQUILIBRIUM" else None
            q_min = contact.q_min if contact.status == "EQUILIBRIUM" else None
            bearing = q / f.q_allow_kpa if q is not None and f.q_allow_kpa is not None and group == "SLS" else None
            bearing_scope = "Allowable soil pressure comparison is SLS-only; no factored geotechnical ULS resistance implied."
            if bearing is not None:
                bearing_check = {"status": "FAIL" if bearing > 1. else "REVIEW",
                                 "ur": bearing, "basis": bearing_scope}
            else:
                reason = ("ULS bearing resistance is outside the scope of an SLS allowable pressure."
                          if group == "ULS" else "Explicit allowable pressure and equilibrated SLS soil contact required.")
                bearing_check = {"status": "NOT_EVALUATED", "ur": None, "basis": bearing_scope, "reason": reason}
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
                **({"soil_solver": soil_solver} if soil_solver is not None else {}),
                "rigid_contact_stability_geometry": rigid_pad_geometry_witness(contact,P,M.tolist(),f.B_m,f.L_m,f.center_xz_m),
                "net_compression_kn": P,
                "force_kn": F.tolist(),
                "moment_at_underside_knm": M.tolist(),
                "bearing_ur_sls": bearing,
                "bearing": bearing_check,
                "sliding_ur": sliding,
                "horizontal_kn": float(H),
                "settlement_m": (q / f.soil_k_kn_m3) if (q is not None and f.soil_k_kn_m3 is not None and group == "SLS") else None,
                "differential_settlement_m": ((q - q_min) / f.soil_k_kn_m3) if (q is not None and q_min is not None and f.soil_k_kn_m3 is not None and group == "SLS") else None,
                "winkler_local_peak_displacement_m": q / f.soil_k_kn_m3 if q is not None and f.soil_k_kn_m3 is not None else None,
                "torsion_about_vertical_not_checked": abs(float(M[1])) > 1e-9,
            }

    out: dict[str, Any] = {
        "status": component_status(*cases.values()),
        "bearing_sls_status": component_status(*(c["bearing"] for c in cases.values() if c["state"] == "SLS")),
        "bearing_uls_status": "NOT_EVALUATED",
        "bearing_basis": "Allowable bearing is SLS-only; no factored geotechnical ULS resistance implied.",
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
        except (ValueError, KeyError, TypeError, ZeroDivisionError) as e:
            out["structural_design"] = {"status": "NOT_EVALUATED", "reason": str(e)}
    elif has_uls_factors:
        try:
            out["structural_design"] = _evaluate_general_foundation_rc(f, supports, reactions, uls, w, code_basis)
        except (ValueError, KeyError, TypeError, ZeroDivisionError) as e:
            out["structural_design"] = {"status": "NOT_EVALUATED", "reason": str(e)}

    # Read both historic spellings, then expose one canonical status. Keep
    # the legacy key for consumers of the calculation detail table.
    structural = out["structural_design"]
    structural_status = _reported_status(structural)
    structural["status"] = structural["Status"] = structural_status
    out["status"] = component_status(out, structural, {"status": out["bearing_sls_status"]})

    if has_uls_factors and code_basis in {"BS5950_BS8110_LEGACY","EUROCODE_EN1993_EN1992"}:
        from core.foundation_punching import audit_foundation
        try:
            audit=audit_foundation(f,supports,reactions,uls,w,cases,code_basis)
            out["control_line_audit"]=audit
            if audit["status"]=="FAIL" or code_basis == EC_BASE:
                out["status"] = component_status(out, audit)
        except (ValueError,KeyError,TypeError,ZeroDivisionError,np.linalg.LinAlgError) as exc:
            out["control_line_audit"]={"status":"NOT_EVALUATED","reason":str(exc)}
            if out["status"]!="FAIL":out["status"]="NOT_EVALUATED"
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
        return {"status": "NOT_EVALUATED", "screen_tier": "not_evaluated", "code_basis": code_basis,
                "reason": "Explicit baseplate dimensions and attached steel member required"}
    if not (rxn_pack.get("ULS_combos") or rxn_pack.get("ULS")):
        return {"status": "NOT_EVALUATED", "screen_tier": "not_evaluated", "code_basis": code_basis,
                "reason": "No corresponding concurrent ULS reactions available."}
    col_sec = sec_db[col_member.section]
    # Old array files used this spelling for the same documented overhead
    # plate axes. Keep their canonical JSON intact; normalize only at dispatch.
    orientation = "overhead_hanger" if sp.orientation == "ceiling_hanger" else sp.orientation
    if code_basis == EC_BASE:
        _, bp_res = evaluate_ec3_baseplate_combos(
            {sp.port_id: rxn_pack}, col_sec, bp, orientation=orientation,
            rotated_90=bool(col_member.rotated_90), rotation_deg=float(col_member.rotation_deg),
        )
        scoped = bp_res.get("compression_screen")
        return {"status": bp_res["Status"], "screen_tier": "ec3_compression" if scoped else "not_evaluated",
                "code_basis": EC_BASE, "gov_ur": bp_res["Gov. UR"],
                "compression_screen": scoped, "reason": bp_res["reason"],
                "bolt_comb_ur": None, "base_weld_ur": None, "bearing_w_mpa": None,
                "plate2d_screen": None, "detail": bp_res}
    if code_basis != "BS5950_BS8110_LEGACY":
        return {"status": "NOT_EVALUATED", "screen_tier": "not_evaluated", "code_basis": code_basis,
                "reason": "Unsupported baseplate screening code basis."}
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
        "anchor_orientation": orientation,
        "rotate_post_90": bool(col_member.rotated_90),
        "section_rotation_deg": float(col_member.rotation_deg),
        "code_basis": code_basis,
    }
    for key in ("project_anchor_resistance","lug_transfer_axis","lug_grout_gap_mm","eta_hst3_concrete",
                "eta_gamma_concrete","actual_weld_path","plate_flexibility_reference","flexible_plate_strip",
                "eta_group_detail"):
        if key in bp:
            kwargs[key] = bp[key]
    if has_stiff:
        kwargs["concrete_contact_k_kn_m3"] = float(k_conc)
        kwargs["anchor_axial_k_kn_m"] = float(k_anch)
    advisory = (
        "2D flexible plate refinement warranted (uplift/biaxial/thin) — supply explicit concrete_contact_k_kn_m3 and anchor_axial_k_kn_m"
        if warranted_2d and not has_stiff
        else None
    )
    try:
        uls_map=rxn_pack.get("ULS_combos") or {"ULS":rxn_pack.get("ULS",{})}
        def all_cases(extra):
            out={}
            for combo, reaction in uls_map.items():
                try:
                    _, row=evaluate_baseplate_combos_bs5950(
                        {sp.port_id:{"ULS_combos":{combo:reaction}}},col_sec,**kwargs,**extra)
                    out[combo]=row
                except (ValueError,KeyError,TypeError,ZeroDivisionError) as exc:
                    out[combo]={"Status":"NOT_EVALUATED","Gov. UR":None,"reason":str(exc)}
            return out
        analytical=all_cases({})
        refined={}
        if warranted_2d and has_stiff:
            e_default=205000.
            spec2d={
                "elastic_modulus_mpa":float(bp.get("elastic_modulus_mpa",e_default)),
                "poisson_ratio":float(bp.get("poisson_ratio",.3)),
                "patch_B_mm":float(bp.get("patch_B_mm",col_sec.B*1000.)),
                "patch_L_mm":float(bp.get("patch_L_mm",col_sec.D*1000.)),
                "divisions":int(bp.get("divisions",8)),
                "solver":str(bp.get("solver","dense")),
                "return_fields":bool(bp.get("return_fields",False)),
            }
            refined=all_cases({"flexible_plate_2d":spec2d})
        key=lambda r:(r["Status"]=="FAIL",r["Gov. UR"])
        evaluated=[r for r in [*analytical.values(),*refined.values()] if r["Gov. UR"] is not None]
        tier="refined_2d_plate2d" if refined else "analytical_rigid_screen"
        bp_res=max(evaluated,key=key,default={})
        ref_gov=max((r for r in refined.values() if r["Gov. UR"] is not None),key=key,default={})
        incomplete=any(r["Status"]=="NOT_EVALUATED" for r in [*analytical.values(),*refined.values()])
        def receipts(rows):
            return {c:{"status":r["Status"],"ur":r["Gov. UR"],**({"reason":r["reason"]} if "reason" in r else {})}
                    for c,r in rows.items()}
        return {
            "status":"FAIL" if bp_res.get("Status")=="FAIL" else "NOT_EVALUATED" if incomplete else bp_res.get("Status","NOT_EVALUATED"),
            "screen_tier": tier,
            "code_basis": code_basis,
            "gov_ur":bp_res.get("Gov. UR"),
            "bolt_comb_ur": float(bp_res.get("Bolt Comb UR", 0.0)),
            "bearing_w_mpa": bp_res.get("Bearing w (MPa)"),
            "base_weld_ur": float(bp_res.get("Base Weld UR", 0.0)),
            "plate2d_screen":ref_gov.get("2D flexible plate contact screen"),
            "analytical_by_combo":receipts(analytical),
            "refined_by_combo":receipts(refined),
            "advisory": advisory,
            "detail": bp_res,
        }
    except (ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        return {"status": "NOT_EVALUATED", "screen_tier": "not_evaluated", "reason": str(exc)}


def foundation_footprint_conflicts(foundations, supports):
    """Independent rectangular pad bodies cannot occupy the same volume.

    Recompute from canonical dimensions/support datum on every solve, including
    imported or reopened models. Edge contact is not positive overlap; unknown
    vertical datum cannot authorize two independent bearing areas. This is a
    geometry/coverage check, not a soil interaction or combined-footing solver.
    """
    tol = 1e-8
    def bounds(f):
        x, z = f.center_xz_m
        return (x-f.B_m/2, x+f.B_m/2, z-f.L_m/2, z+f.L_m/2)
    def vertical(f):
        ss = [supports.get(k) for k in f.support_ids]
        if not ss or any(a is None or a.orientation != "floor_post" for a in ss):
            return None
        ys = [a.xyz_m[1] for a in ss]
        if max(ys)-min(ys)>1e-6:
            return None
        top=ys[0]-f.pedestal_h_m
        return (top-f.h_m, top)
    ordered=sorted(((f,bounds(f),vertical(f)) for f in foundations),key=lambda a:(a[1][0],a[0].id))
    hits={}
    for i,(f,a,va) in enumerate(ordered):
        for j in range(i+1,len(ordered)):
            g,b,vb=ordered[j]
            dx=min(a[1],b[1])-max(a[0],b[0])
            if b[0]>=a[1]-tol:break
            dz=min(a[3],b[3])-max(a[2],b[2])
            if dx<=tol or dz<=tol:continue
            dy=None if va is None or vb is None else min(va[1],vb[1])-max(va[0],vb[0])
            if dy is not None and dy<=tol:continue
            kind="PAD_VOLUME_OVERLAP" if dy is not None else "PLAN_OVERLAP_DATUM_UNVERIFIED"
            for main,other,vertical_main,vertical_other in ((f,g,va,vb),(g,f,vb,va)):
                hits.setdefault(main.id,[]).append({"other_foundation_id":other.id,"kind":kind,
                    "plan_overlap_m2":dx*dz,"vertical_overlap_m":dy,"pad_y_range_m":vertical_main,
                    "other_pad_y_range_m":vertical_other})
    return hits


def assess_support_components(
    model: Any,
    reactions: dict[str, Any],
    uls: dict[str, Any],
    sls: dict[str, Any],
    sections: dict[str, Any],
    *, physical_equilibrium=None, soil_solve=None,
) -> dict[str, Any]:
    supports = {s.id: s for s in model.supports}
    # Historical horizontal XZ arrays remain loadable. Their template
    # anchorage has no declared vertical-plane footing/plate orientation.
    xz_defs = {d.id for d in model.array_defs if d.plane == "XZ"}
    xz_ports = {p.id for p in model.joint_ports if p.provenance.get("array_def_id") in xz_defs}
    def hold_xz():
        return {"status":"NOT_EVALUATED","code_basis":model.code_basis,"screen_tier":"not_evaluated",
                "reason":"Historical XZ array anchor/footing orientation is not qualified."}
    conflicts=foundation_footprint_conflicts(model.foundations,supports)
    def hold_overlap(f):
        records=conflicts[f.id]
        return {"status":"NOT_EVALUATED","code_basis":model.code_basis,
                "geometry_status":"CONFLICT" if any(r["kind"]=="PAD_VOLUME_OVERLAP" for r in records) else "DATUM_UNVERIFIED",
                "reason":"Independent foundation bearing and resistance withheld: overlapping pad footprint with "+", ".join(r["other_foundation_id"] for r in records)+". Verify separate elevations or model a combined footing. Frame reactions retained.",
                "foundation_footprint_conflicts":records,"gov_ur":None,"cases":{}}
    foundations = {
        f.id: hold_overlap(f) if f.id in conflicts else hold_xz() if any(supports[x].port_id in xz_ports for x in f.support_ids)
        else foundation_screen(f, [supports[x] for x in f.support_ids], reactions, uls, sls, model.code_basis, soil_solve=soil_solve)
        for f in model.foundations
    }
    from core.published_supplement import is_elastic_reference
    def hold_elastic():
        return {"status":"NOT_EVALUATED","reason":"Published elastic-reference carrier; local resistance not qualified"}
    from core.us_code_basis import US_CODE
    if model.code_basis==US_CODE:
        from core.us_aci_foundation_binding import evaluate as evaluate_aci_foundation
        for f in model.foundations:
            if f.id in conflicts or any(supports[x].port_id in xz_ports for x in f.support_ids):continue
            value=evaluate_aci_foundation(model,f,reactions,physical_equilibrium)
            if value is not None:foundations[f.id]=value
    from core.workbench_sleeper_transfer import assess_linked_sleeper
    sleepers = {
        s.id: {"status":"NOT_EVALUATED","code_basis":US_CODE,"reason":"US-code sleeper design not qualified"} if model.code_basis==US_CODE else hold_elastic() if is_elastic_reference(s.section) else assess_linked_sleeper(model,s,reactions,uls,sls,sections,physical_equilibrium, soil_solve=soil_solve) if any(sp.sleeper_id==s.id for sp in model.supports) and isinstance(model.metadata.get("sleeper_reaction_transfer_reviews"),dict) and model.metadata["sleeper_reaction_transfer_reviews"].get(s.id) is not None else sleeper_screen(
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
            soil_solve=soil_solve,
        )
        for s in model.sleepers
    }

    if model.code_basis==US_CODE:
        from core.us_aci_sleeper_binding import evaluate as evaluate_aci_sleeper
        for s in model.sleepers:
            value=evaluate_aci_sleeper(model,s)
            if value is not None:sleepers[s.id]=value

    # Map support port -> attached structural column/hanger member for connection screening
    port_member: dict[str, Any] = {}
    for m in model.members:
        if m.role in {"column", "post", "hanger"}:
            port_member.setdefault(m.ni_port, m)
            port_member.setdefault(m.nj_port, m)
    connections: dict[str, Any] = {}
    for sp in model.supports:
        if model.code_basis==US_CODE:
            from core.us_aci_group_binding import evaluate_aci_support_group
            aci=evaluate_aci_support_group(model,sp,reactions)
            from core.us_aci_base_binding import evaluate as evaluate_base_limits
            isolated=evaluate_base_limits(model,sp,reactions,physical_equilibrium=physical_equilibrium)
            if aci is not None or isolated is not None:
                if aci is not None and isolated is not None:
                    aci.update(aci_base_limit_cases=isolated["aci_base_limit_cases"])
                    aci["status"]="FAIL" if "FAIL" in (aci["status"],isolated["status"]) else "NOT_EVALUATED"
                    aci["gov_ur"]=max((v for v in (aci.get("gov_ur"),isolated.get("gov_ur")) if v is not None),default=None)
                connections[sp.id]=aci if aci is not None else isolated
                continue
        if sp.baseplate:
            connections[sp.id] = hold_xz() if sp.port_id in xz_ports else hold_elastic() if any(is_elastic_reference(m.section) and sp.port_id in (m.ni_port,m.nj_port) for m in model.members) else _connection_screen(
                sp, port_member.get(sp.port_id), reactions.get(sp.port_id, {}), sections,
                model.code_basis, model.grade, model.weld_leg_mm,
            )

    families = {"foundations": foundations, "sleepers": sleepers, "connections": connections}
    return {
        "status": component_status(*(row for family in families.values() for row in family.values())),
        **families,
        "coverage_by_family": {name: dict(Counter(_reported_status(r) for r in family.values()))
                               for name, family in families.items()},
        "coverage": "Separate foundation, sleeper, and selective connection screens; NOT_EVALUATED fields do not count as completed design",
    }
