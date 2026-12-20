from __future__ import annotations

import pandas as pd

from core.bs_sections import BS_SECTIONS
from core.frame_solver import SUPPORT_TYPES, SupportInput, build_and_solve, get_anchor_orientation
from core.bs5950_check import evaluate_member_combos_bs5950
from core.bs5950_welds import check_fillet_weld_bs5950
from core.bs5950_baseplate import evaluate_baseplate_combos_bs5950
from core.bs8110_footing import (
    design_combined_goalpost_footing_bs8110,
    evaluate_pad_footing_combos_bs8110,
)
from core.auto_sizer import estimate_support_steel_weight_kg


def _parse_bool(val, default: bool = False) -> bool:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return default
    if isinstance(val, bool):
        return val
    return str(val).strip().lower() in {"1", "true", "yes", "y"}


def _parse_opt_float(val) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip()
    if not s or s.lower() in {"none", "nan", "n/a", "-"}:
        return None
    return float(s)


def parse_batch_row_to_input(row: pd.Series) -> tuple[SupportInput, dict]:
    """Parse and validate one schedule row into a SupportInput plus baseplate/footing options."""
    tag = str(row.get("support_tag", "UNKNOWN")).strip()
    stype = str(row.get("support_type", "")).strip()
    if stype not in SUPPORT_TYPES:
        raise ValueError(f"[{tag}] Unknown support_type '{stype}'. Valid: {SUPPORT_TYPES}")

    post_sec = str(row.get("post_section", "")).strip()
    beam_sec = str(row.get("beam_section", "")).strip()
    if post_sec not in BS_SECTIONS:
        raise ValueError(f"[{tag}] Unknown post_section '{post_sec}' in BS catalog.")
    if beam_sec not in BS_SECTIONS:
        raise ValueError(f"[{tag}] Unknown beam_section '{beam_sec}' in BS catalog.")

    use_brace = _parse_bool(row.get("use_knee_brace", False)) and (stype != "Cantilever")
    brace_raw = row.get("brace_section", "EA 75x75x8")
    brace_sec = "EA 75x75x8" if (brace_raw is None or (isinstance(brace_raw, float) and pd.isna(brace_raw)) or not str(brace_raw).strip()) else str(brace_raw).strip()
    if use_brace and brace_sec not in BS_SECTIONS:
        raise ValueError(f"[{tag}] Unknown brace_section '{brace_sec}' in BS catalog.")

    footing_mode_raw = row.get("footing_mode", "Isolated Pads")
    footing_mode = "Isolated Pads" if (footing_mode_raw is None or (isinstance(footing_mode_raw, float) and pd.isna(footing_mode_raw)) or not str(footing_mode_raw).strip()) else str(footing_mode_raw).strip()

    inp = SupportInput(
        support_type=stype,
        height_m=float(row["height_m"]),
        width_m=float(row["width_m"]),
        post_section=post_sec,
        beam_section=beam_sec,
        fy_vertical_kn=float(row["fy_vertical_kn"]),
        fz_friction_kn=float(row.get("fz_friction_kn", 0.0) or 0.0),
        fx_lateral_kn=float(row.get("fx_lateral_kn", 0.0) or 0.0),
        fy_hydrotest_kn=float(row.get("fy_hydrotest_kn", 0.0) or 0.0),
        fx_seismic_kn=float(row.get("fx_seismic_kn", 0.0) or 0.0),
        load_offset_ratio=float(row.get("load_offset_ratio", 0.5) or 0.5),
        use_knee_brace=use_brace,
        brace_offset_m=float(row.get("brace_offset_m", 0.45) or 0.45),
        brace_section=brace_sec,
    )
    opts = {
        "tag": tag,
        "grade": str(row.get("grade", "S275")).strip() or "S275",
        "use_shear_lug": _parse_bool(row.get("use_shear_lug", False)),
        "gwt_depth_m": _parse_opt_float(row.get("gwt_depth_m", None)),
        "footing_mode": footing_mode,
        "B_pad_m": float(row.get("B_pad_m", 1.8) or 1.8),
        "L_pad_m": float(row.get("L_pad_m", 1.8) or 1.8),
        "h_pad_m": float(row.get("h_pad_m", 0.45) or 0.45),
        "q_allow_kpa": float(row.get("q_allow_kpa", 150.0) or 150.0),
    }
    return inp, opts


def run_batch_design(df: pd.DataFrame) -> pd.DataFrame:
    """Run 3D PyNite + BS 5950 + BS 8110 checks across a schedule DataFrame with row-level error handling."""
    results = []
    for idx, row in df.iterrows():
        try:
            inp, opts = parse_batch_row_to_input(row)
        except Exception as exc:
            results.append({
                "Support Tag": str(row.get("support_tag", f"Row_{idx+1}")),
                "Typology": str(row.get("support_type", "?")),
                "Knee Brace": "-",
                "Post": str(row.get("post_section", "?")),
                "Beam": str(row.get("beam_section", "?")),
                "Steel Wt (kg)": None,
                "Max Steel UR": None,
                "Joint Weld UR": None,
                "SLS Defl (mm)": None,
                "Baseplate UR": None,
                "Soil q_max (kPa)": "N/A",
                "Footing Status": "ERROR",
                "Overall": f"ERROR: {exc}",
            })
            continue

        tag = opts["tag"]
        grade = opts["grade"]
        stype = inp.support_type

        res = build_and_solve(inp)
        wt_kg = estimate_support_steel_weight_kg(inp)

        steel_urs = [
            evaluate_member_combos_bs5950(BS_SECTIONS[m_data["section"]], m_data, grade)["Gov. UR"]
            for m_data in res["members"].values()
        ]
        max_steel_ur = max(steel_urs)

        beam_cands = [m for m in res["members"].values() if m["role"] == "beam"]
        gov_beam = max(beam_cands, key=lambda x: x["Mx_knm"] + x["My_knm"])
        electrode = "E35" if grade.upper() == "S275" else "E42"
        jw = check_fillet_weld_bs5950(
            sec=BS_SECTIONS[gov_beam["section"]],
            axial_kn=max(gov_beam["F_comp_kn"], gov_beam["F_tens_kn"]),
            shear_y_kn=gov_beam["Vy_kn"],
            shear_z_kn=gov_beam["Vz_kn"],
            moment_x_knm=gov_beam["Mx_knm"],
            moment_y_knm=gov_beam["My_knm"],
            torque_knm=gov_beam["T_knm"],
            leg_mm=8.0,
            electrode=electrode,
        )

        anchor_sec = BS_SECTIONS[inp.beam_section if stype == "Cantilever" else inp.post_section]
        _, bp = evaluate_baseplate_combos_bs5950(
            res["reactions"],
            anchor_sec,
            plate_grade=grade,
            use_shear_lug=opts["use_shear_lug"],
            anchor_orientation=get_anchor_orientation(stype),
            rotate_post_90=inp.rotate_post_90,
        )

        ft_status = "N/A"
        q_max = None
        if stype in {"T-Post", "Goalpost", "L-Type"}:
            if stype == "Goalpost" and opts["footing_mode"].lower().startswith("combined"):
                ft = design_combined_goalpost_footing_bs8110(
                    res["reactions"]["N_B1"],
                    res["reactions"]["N_B2"],
                    leg_spacing_m=inp.width_m,
                    B_width_m=opts["B_pad_m"],
                    overhang_m=min(opts["L_pad_m"], 1.0),
                    h_m=opts["h_pad_m"],
                    q_allow_kpa=opts["q_allow_kpa"],
                    gwt_depth_m=opts["gwt_depth_m"],
                )
            else:
                ft = evaluate_pad_footing_combos_bs8110(
                    res["reactions"],
                    B_m=opts["B_pad_m"],
                    L_m=opts["L_pad_m"],
                    h_m=opts["h_pad_m"],
                    q_allow_kpa=opts["q_allow_kpa"],
                    gwt_depth_m=opts["gwt_depth_m"],
                )
            ft_status = ft["Status"]
            q_max = ft["q_max (kPa)"]

        overall = (
            "PASS"
            if (
                max_steel_ur <= 1.0
                and jw["Status"] == "PASS"
                and bp["Status"] == "PASS"
                and ft_status in {"PASS", "N/A"}
            )
            else "FAIL"
        )
        results.append({
            "Support Tag": tag,
            "Typology": stype,
            "Knee Brace": "Yes" if inp.use_knee_brace else "No",
            "Post": inp.post_section,
            "Beam": inp.beam_section,
            "Steel Wt (kg)": wt_kg,
            "Max Steel UR": round(max_steel_ur, 3),
            "Joint Weld UR": jw["Weld UR"],
            "SLS Defl (mm)": round(res["max_defl_mm"], 2),
            "Baseplate UR": bp["Gov. UR"],
            "Soil q_max (kPa)": q_max if q_max is not None else "N/A",
            "Footing Status": ft_status,
            "Overall": overall,
        })
    return pd.DataFrame(results)
