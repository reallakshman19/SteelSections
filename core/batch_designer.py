from __future__ import annotations
from core.member_orientation import attached_plate_rotation

import pandas as pd

from core.bs_sections import BS_SECTIONS
from core.frame_solver import SUPPORT_TYPES, SupportInput, build_and_solve, get_anchor_orientation
from core.bs5950_check import evaluate_member_combos_bs5950
from core.bs5950_welds import evaluate_joint_welds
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


def _number(row,key,default):
    value=row.get(key,default)
    return float(default if value is None or pd.isna(value) or str(value).strip()=="" else value)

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
    if stype != "Cantilever" and post_sec not in BS_SECTIONS:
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

    modes={"isolated pads":"Isolated Pads","combined strip":"Combined Strip"}
    if footing_mode.casefold() not in modes:
        raise ValueError(f"[{tag}] footing_mode must be Isolated Pads or Combined Strip")
    footing_mode=modes[footing_mode.casefold()]
    combined_overhang_m = _parse_opt_float(row.get("combined_overhang_m"))
    combined = stype == "Goalpost" and footing_mode.lower().startswith("combined")
    if combined_overhang_m is not None:
        import math
        if not combined or not math.isfinite(combined_overhang_m) or combined_overhang_m <= 0:
            raise ValueError(f"[{tag}] combined_overhang_m is a positive explicit Goalpost Combined Strip dimension")

    inp = SupportInput(
        support_type=stype,
        height_m=float(row["height_m"]),
        width_m=float(row["width_m"]),
        post_section=post_sec,
        beam_section=beam_sec,
        fy_vertical_kn=float(row["fy_vertical_kn"]),
        fz_friction_kn=_number(row,"fz_friction_kn",0.0),
        fx_lateral_kn=_number(row,"fx_lateral_kn",0.0),
        fy_hydrotest_kn=_number(row,"fy_hydrotest_kn",0.0),
        fx_seismic_kn=_number(row,"fx_seismic_kn",0.0),
        load_offset_ratio=_number(row,"load_offset_ratio",0.5),
        use_knee_brace=use_brace,
        brace_offset_m=_number(row,"brace_offset_m",0.45),
        brace_section=brace_sec,
    )
    opts = {
        "tag": tag,
        "grade": str(row.get("grade", "S275")).strip() or "S275",
        "use_shear_lug": _parse_bool(row.get("use_shear_lug", False)),
        "gwt_depth_m": _parse_opt_float(row.get("gwt_depth_m", None)),
        "footing_mode": footing_mode,
        "B_pad_m": _number(row,"B_pad_m",1.8),
        "L_pad_m": _number(row,"L_pad_m",1.8),
        "combined_overhang_m": combined_overhang_m,
        "h_pad_m": _number(row,"h_pad_m",0.45),
        "q_allow_kpa": _number(row,"q_allow_kpa",150.0),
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

        try:
            tag = opts["tag"]
            grade = opts["grade"]
            stype = inp.support_type

            res = build_and_solve(inp)
            wt_kg = estimate_support_steel_weight_kg(inp)

            steel_checks = [
                evaluate_member_combos_bs5950(BS_SECTIONS[m_data["section"]], m_data, grade)
                for m_data in res["members"].values()
            ]
            max_steel_ur = max(c["Gov. UR"] for c in steel_checks)

            electrode = "E35" if grade.upper() == "S275" else "E42"
            jw = evaluate_joint_welds(res["members"],BS_SECTIONS,8.,electrode)

            anchor_sec = BS_SECTIONS[inp.beam_section if stype == "Cantilever" else inp.post_section]
            _, bp = evaluate_baseplate_combos_bs5950(
                res["reactions"],
                anchor_sec,
                plate_grade=grade,
                use_shear_lug=opts["use_shear_lug"],
                anchor_orientation=get_anchor_orientation(stype),
                rotate_post_90=inp.rotate_post_90,section_rotation_deg=attached_plate_rotation(inp),
            )

            ft_status = "N/A"
            q_max = None
            if stype in {"T-Post", "Goalpost", "L-Type"}:
                if stype == "Goalpost" and opts["footing_mode"].lower().startswith("combined"):
                    if opts["combined_overhang_m"] is None:
                        ft = {"Status":"NOT_EVALUATED: explicit combined_overhang_m required", "q_max (kPa)":None}
                    else:
                        ft = design_combined_goalpost_footing_bs8110(
                            res["reactions"]["N_B1"],
                            res["reactions"]["N_B2"],
                            leg_spacing_m=inp.width_m,
                            B_width_m=opts["B_pad_m"],
                            overhang_m=opts["combined_overhang_m"],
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

            statuses = [c["Status"] for c in steel_checks] + [jw["Status"],bp["Status"],ft_status]
            overall = "FAIL" if "FAIL" in statuses or res["defl_ok"] is False or res["elastic_stability"]["status"]=="FAIL" or res["coupled_member_ltb"]["status"]=="FAIL" else "NOT_EVALUATED" if res.get("defl_ok") is None else "REVIEW"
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
                "Stability Status": res["elastic_stability"]["status"],
                "Stability Note": res["elastic_stability"].get("message", ""),
                "Overall": overall,
            })
        except Exception as exc:
            results.append({"Support Tag":opts["tag"],"Typology":inp.support_type,"Overall":f"ERROR: {exc}"})
    return pd.DataFrame(results)
