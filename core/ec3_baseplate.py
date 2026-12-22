"""Bounded first-generation EN 1993-1-8 floor baseplate compression screen.

SCI P364 (2009), Examples 19–20, pp. 201–213:
https://steelconstruction.info/upload/Wiki-Files/5/50/Sci_p364.pdf
Only concrete-side compression and plate effective width are evaluated. This
does not establish connection resistance: no tension T-stub, flange/web
resistance, prying, welds, shear transfer or EN 1992-4 anchorage is inferred.
"""
from __future__ import annotations

from collections.abc import Mapping
from math import cos, hypot, isfinite, radians, sin, sqrt
from typing import Any

EC_BASE = "EUROCODE_EN1993_EN1992"
BASIS = ("EN 1993-1-8:2005 6.2.5 / 6.2.8.3, EN 1992-1-1:2004 6.7; "
         "SCI P364 (2009) Examples 19–20 compression component screen only")
MISSING_FULL = ("Complete EC column base unassessed: flange/web resistance, tension T-stub, "
                "EN 1992-4 anchorage, shear transfer, torsion and welds are not checked.")
_ACTION_KEYS = ("Fx_kn", "Fy_kn", "Fz_kn", "Mx_knm", "My_knm", "Mz_knm")


def _number(obj: Mapping, key: str, *, positive: bool = False) -> float:
    value = obj[key]
    if isinstance(value, bool):
        raise ValueError(f"{key} must be numeric")
    value = float(value)
    if not isfinite(value) or (positive and value <= 0.):
        raise ValueError(f"{key} must be finite" + (" and positive" if positive else ""))
    return value


def _empty(reason: str, combo: str, **details: Any) -> dict:
    return {"Status": "NOT_EVALUATED", "Gov. UR": None, "Gov. Combo": combo,
            "code_basis": EC_BASE, "basis": BASIS, "reason": reason, **details}


def evaluate_ec3_baseplate_case(
    reaction: Mapping, section: Any, plate: Mapping, *,
    orientation: str = "floor_post", rotated_90: bool = False,
    rotation_deg: float = 0., combo: str = "ULS",
) -> dict:
    """Check an explicitly specified centred, unstiffened UB/UC floor base.

    `ec3_compression` intentionally has no tuning/default factors: its values
    must be tied to the project's code edition, National Annex, materials and
    foundation bearing-spread verification. The optional measured column
    perimeter is paired with the catalog area; otherwise a sharp-corner
    I-section contained within the actual section is used.
    """
    try:
        if orientation != "floor_post" or section.section_type not in {"UB", "UC"}:
            return _empty("EC compression screen supports centred UB/UC floor posts only.", combo)
        mode = str(plate.get("plate2d_mode", "auto")).lower()
        if mode in {"always", "on", "2d_flexible"} or str(plate.get("plate_analysis", "")).lower() == "2d_flexible":
            return _empty("Explicit flexible plate request is outside the EC compression screen.", combo)
        fx, n, fz, mx, torsion, mz = (_number(reaction, k) for k in _ACTION_KEYS)
        spin = float(rotation_deg)
        if not isfinite(spin) or (rotated_90 and spin):
            raise ValueError("Invalid or conflicting plate rotation")
        angle = radians(spin + (90. if rotated_90 else 0.))
        mmajor = cos(angle) * mz + sin(angle) * mx
        mminor = -sin(angle) * mz + cos(angle) * mx
        actions = {"compression_kn": n, "major_moment_knm": mmajor, "minor_moment_knm": mminor,
                   "shear_kn": hypot(fx, fz), "torsion_knm": torsion}
        if n < 0. or abs(mminor) > 1.e-8 or abs(torsion) > 1.e-8:
            return _empty("Net uplift, minor-axis/biaxial moment or torsion is outside the EC compression screen.", combo, actions=actions)
        if n == 0. and abs(mmajor) <= 1.e-8:
            return _empty("No positive compression demand; shear/anchor/weld checks not evaluated.", combo, actions=actions)
        ec = plate.get("ec3_compression")
        if not isinstance(ec, Mapping) or not str(ec.get("basis_reference") or "").strip():
            return _empty("Supply explicit baseplate.ec3_compression inputs and basis_reference; no BS fallback.", combo, actions=actions)
        b, h, tw, tf = (float(getattr(section, k)) * 1000. for k in ("B", "D", "t", "T"))
        if not all(isfinite(v) and v > 0. for v in (b, h, tw, tf)) or not (tw < b and 2. * tf < h):
            raise ValueError("Invalid UB/UC geometry")
        B, L, t = (_number(plate, k, positive=True) for k in ("plate_B_mm", "plate_L_mm", "plate_t_mm"))
        c_geometry = min((B - b) / 2., (L - h) / 2., (h - 2. * tf) / 2.)
        if c_geometry < 0.:
            return _empty("Column cross-section overhangs plate; centred contained bearing scope not met.", combo, actions=actions)
        fck, fy, grout_strength, grout_t, alpha, gc, gm, spread = (
            _number(ec, k, positive=True) for k in ("fck_mpa", "plate_fy_mpa", "grout_fck_mpa",
                "grout_thickness_mm", "alpha_cc", "gamma_c", "gamma_m0", "sqrt_ac1_ac0"))
        if not 0. < alpha <= 1. or gc < 1. or gm < 1. or not 1. <= spread <= 3.:
            raise ValueError("EC factors outside declared screen bounds (alpha_cc ≤ 1; gammas ≥ 1; 1 ≤ sqrt(Ac1/Ac0) ≤ 3)")
        if grout_strength < 0.2 * fck or grout_t > 0.2 * min(B, L):
            return _empty("Grout strength/thickness does not establish beta_j = 2/3 within this scope.", combo, actions=actions)
        fjd = (2. / 3.) * (alpha * fck / gc) * spread
        c_per_t = sqrt(fy / (3. * fjd * gm))
        c_by_thickness = t * c_per_t
        c_available = min(c_by_thickness, c_geometry)
        if abs(mmajor) <= 1.e-8:
            if ec.get("column_perimeter_mm") is not None:
                perimeter = _number(ec, "column_perimeter_mm", positive=True)
                area = float(section.A) * 1.e6
                if not (0. < perimeter <= 4. * b + 2. * h - 2. * tw + 1.e-8 and 0. < area <= b * h):
                    raise ValueError("Explicit column perimeter/area inconsistent with the UB/UC envelope")
                area_basis = "Catalog column area and project-sourced perimeter (P364 Ex19)"
            else:
                area = 2. * b * tf + (h - 2. * tf) * tw
                perimeter = 4. * b + 2. * h - 2. * tw
                area_basis = "Contained sharp-corner I-section geometry (no root-fillet credit)"
            branch_rows = [("column", n, area, perimeter)]
            mode_label = "axial full column"
        else:
            z = h - tf
            delta = mmajor * 1000. / z
            flange_actions = {"left_kn": n / 2. - delta, "right_kn": n / 2. + delta, "lever_arm_mm": z}
            if min(flange_actions["left_kn"], flange_actions["right_kn"]) < 0.:
                return _empty("Compression-only T-stub force split would require tension; no anchor force/resistance inferred.",
                              combo, actions=actions, compression_only_force_trial=flange_actions)
            area_basis = "Two flange T-stubs; web contribution omitted (P364 Ex20)"
            branch_rows = [("left", flange_actions["left_kn"], b * tf, 2. * (b + tf)),
                           ("right", flange_actions["right_kn"], b * tf, 2. * (b + tf))]
            mode_label = "uniaxial full compression"
        parts = {}
        for name, demand, A0, perimeter in branch_rows:
            target = max(0., demand * 1000. / fjd - A0)
            c_required = 2. * target / (perimeter + sqrt(perimeter**2 + 16. * target))
            area_eff = A0 + perimeter * c_available + 4. * c_available**2
            resistance = fjd * area_eff / 1000.
            parts[name] = {"demand_kn": demand, "resistance_kn": resistance,
                           "effective_area_mm2": area_eff, "c_required_mm": c_required,
                           "plate_t_required_mm": c_required / c_per_t, "ur": demand / resistance}
        ur = max(v["ur"] for v in parts.values())
        scoped = {"status": "FAIL" if ur > 1. else "REVIEW", "ur": ur, "mode": mode_label,
                  "fjd_mpa": fjd, "c_by_thickness_mm": c_by_thickness, "c_geometry_limit_mm": c_geometry,
                  "c_effective_mm": c_available, "parts": parts, "area_basis": area_basis,
                  "basis_reference": str(ec["basis_reference"])}
        if len(parts) == 2:
            scoped["lever_arm_mm"] = h - tf
        row = _empty(MISSING_FULL, combo, actions=actions, compression_screen=scoped)
        if ur > 1.:
            row.update({"Status": "FAIL", "Gov. UR": ur})
        return row
    except (AttributeError, KeyError, ValueError, TypeError, OverflowError, ZeroDivisionError) as exc:
        return _empty(f"EC compression input or reaction incomplete: {exc}", combo)


def evaluate_ec3_baseplate_combos(reactions: Mapping, section: Any, plate: Mapping, **axis: Any) -> tuple[str | None, dict]:
    """Evaluate concurrent ULS reactions only, never silently discard failed/unassessed nodes."""
    rows = {}
    by_node = {}
    for node, pack in reactions.items():
        # A legacy ULS aggregate is not a concurrent action vector. Require
        # individually identified combinations; no componentwise envelope.
        uls = pack.get("ULS_combos") or {}
        by_node[node] = {name: evaluate_ec3_baseplate_case(r, section, plate, combo=name, **axis)
                         for name, r in uls.items()}
        for name, row in by_node[node].items():
            rows[node, name] = row
    if not rows:
        return None, _empty("No concurrent ULS reactions available.", "ULS", by_node=by_node)
    key = max(rows, key=lambda k: (rows[k]["Status"] == "FAIL",
        rows[k].get("compression_screen", {}).get("ur", -1.)))
    return key[0], dict(rows[key], by_node=by_node)
