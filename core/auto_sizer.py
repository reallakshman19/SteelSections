from __future__ import annotations

from dataclasses import replace
import math

from core.bs_sections import BS_SECTIONS, BSSection, filter_sections_by_type
from core.bs5950_check import evaluate_member_combos_bs5950
from core.bs5950_welds import check_fillet_weld_bs5950
from core.frame_solver import SupportInput, build_and_solve, build_frame_topology


def estimate_support_steel_weight_kg(
    inp: SupportInput,
    sections: dict[str, BSSection] | None = None,
) -> float:
    """Compute total structural steel weight (kg) of the support frame from its topology."""
    sec_db = sections or BS_SECTIONS
    topo = build_frame_topology(inp)
    nodes = topo["nodes"]
    total_kg = 0.0
    for meta in topo["members"].values():
        x1, y1, z1 = nodes[meta["ni"]]
        x2, y2, z2 = nodes[meta["nj"]]
        L_m = math.sqrt((x2 - x1) ** 2 + (y2 - y1) ** 2 + (z2 - z1) ** 2)
        total_kg += L_m * sec_db[meta["section"]].mass_kg_m
    return round(total_kg, 2)


def auto_size_member_from_forces(
    forces: dict,
    candidate_sections: dict[str, BSSection],
    grade: str = "S275",
    target_ur: float = 0.85,
    use_exact_m_factors: bool = True,
) -> dict | None:
    """Return the lightest section from candidate_sections with Gov. UR <= target_ur."""
    ranked = sorted(candidate_sections.values(), key=lambda s: s.mass_kg_m)
    for sec in ranked:
        chk = evaluate_member_combos_bs5950(sec, forces, grade=grade, use_exact_m_factors=use_exact_m_factors)
        if chk["Gov. UR"] <= target_ur:
            return {"section": sec.name, "mass_kg_m": sec.mass_kg_m, "check": chk}
    return None


def auto_size_support(
    inp: SupportInput,
    post_families: list[str] | None = None,
    beam_families: list[str] | None = None,
    grade: str = "S275",
    target_ur: float = 0.85,
    use_exact_m_factors: bool = True,
    weld_leg_mm: float = 8.0,
    sections: dict[str, BSSection] | None = None,
) -> dict:
    """Two-pass PyNite-coupled minimum-weight auto-sizer verifying post, beam, brace, weld & deflection."""
    sec_db = sections or BS_SECTIONS
    post_pool = filter_sections_by_type(sec_db, post_families or ["UC", "SHS", "CHS"])
    beam_pool = filter_sections_by_type(sec_db, beam_families or ["UB", "SHS", "RHS", "PFC"])

    if not post_pool or not beam_pool:
        return {"found": False, "message": "Select at least one post family and one beam family."}

    base_wt = estimate_support_steel_weight_kg(inp, sec_db)
    init_res = build_and_solve(inp, sec_db)

    post_mems = [m for m in init_res["members"].values() if m["role"] in {"post", "hanger"}]
    beam_mems = [m for m in init_res["members"].values() if m["role"] == "beam"]

    post_sorted = sorted(post_pool.values(), key=lambda s: s.mass_kg_m)
    beam_sorted = sorted(beam_pool.values(), key=lambda s: s.mass_kg_m)

    p_idx = 0
    if post_mems:
        gov_post_f = max(post_mems, key=lambda x: x["Mx_knm"] + x["My_knm"] + 0.2 * x["F_comp_kn"])
        p_pick = auto_size_member_from_forces(gov_post_f, post_pool, grade, target_ur, use_exact_m_factors)
        p_idx = next((i for i, s in enumerate(post_sorted) if s.name == p_pick["section"]), len(post_sorted) - 1) if p_pick else len(post_sorted) - 1

    b_idx = 0
    if beam_mems:
        gov_beam_f = max(beam_mems, key=lambda x: x["Mx_knm"] + x["My_knm"] + 0.2 * x["Vy_kn"])
        b_pick = auto_size_member_from_forces(gov_beam_f, beam_pool, grade, target_ur, use_exact_m_factors)
        b_idx = next((i for i, s in enumerate(beam_sorted) if s.name == b_pick["section"]), len(beam_sorted) - 1) if b_pick else len(beam_sorted) - 1

    electrode = "E35" if grade.upper() == "S275" else "E42"
    best_solution = None

    for _ in range(20):
        cand_post = post_sorted[min(p_idx, len(post_sorted) - 1)].name
        cand_beam = beam_sorted[min(b_idx, len(beam_sorted) - 1)].name
        cand_inp = replace(inp, post_section=cand_post, beam_section=cand_beam)
        cand_res = build_and_solve(cand_inp, sec_db)

        post_ur = 0.0
        beam_ur = 0.0
        brace_ur = 0.0
        for m_data in cand_res["members"].values():
            chk = evaluate_member_combos_bs5950(
                sec_db[m_data["section"]], m_data, grade=grade, use_exact_m_factors=use_exact_m_factors
            )
            if m_data["role"] in {"post", "hanger"}:
                post_ur = max(post_ur, chk["Gov. UR"])
            elif m_data["role"] == "beam":
                beam_ur = max(beam_ur, chk["Gov. UR"])
            elif m_data["role"] == "brace":
                brace_ur = max(brace_ur, chk["Gov. UR"])

        c_beams = [m for m in cand_res["members"].values() if m["role"] == "beam"]
        gb = max(c_beams, key=lambda x: x["Mx_knm"] + x["My_knm"])
        jw = check_fillet_weld_bs5950(
            sec_db[gb["section"]], max(gb["F_comp_kn"], gb["F_tens_kn"]),
            gb["Vy_kn"], gb["Vz_kn"], gb["Mx_knm"], gb["My_knm"], gb["T_knm"],
            leg_mm=weld_leg_mm, electrode=electrode,
        )
        weld_ur = jw["Weld UR"]

        max_ur = max(post_ur, beam_ur, brace_ur)
        defl_ok = cand_res["defl_ok"]
        cand_wt = estimate_support_steel_weight_kg(cand_inp, sec_db)

        if max_ur <= target_ur and weld_ur <= 1.0 and defl_ok:
            best_solution = {
                "found": True,
                "post_section": cand_post,
                "beam_section": cand_beam,
                "post_ur": round(post_ur, 3),
                "beam_ur": round(beam_ur, 3),
                "brace_ur": round(brace_ur, 3),
                "weld_ur": round(weld_ur, 3),
                "max_ur": round(max_ur, 3),
                "max_defl_mm": round(cand_res["max_defl_mm"], 2),
                "defl_limit_mm": round(cand_res["defl_limit_mm"], 1),
                "steel_weight_kg": cand_wt,
                "baseline_weight_kg": base_wt,
                "weight_savings_kg": round(base_wt - cand_wt, 2),
                "weight_savings_pct": round(100.0 * (base_wt - cand_wt) / max(base_wt, 1e-6), 1),
            }
            break

        stepped = False
        if post_mems and post_ur > target_ur and p_idx < len(post_sorted) - 1:
            p_idx += 1
            stepped = True
        if beam_mems and (beam_ur > target_ur or weld_ur > 1.0) and b_idx < len(beam_sorted) - 1:
            b_idx += 1
            stepped = True
        if not stepped and not defl_ok:
            if beam_mems and b_idx < len(beam_sorted) - 1:
                b_idx += 1
                stepped = True
            if post_mems and p_idx < len(post_sorted) - 1:
                p_idx += 1
                stepped = True
        if not stepped:
            break

    if best_solution is None:
        return {
            "found": False,
            "message": "No section combination in selected families met target UR, weld, and deflection limits.",
            "baseline_weight_kg": base_wt,
        }
    return best_solution
