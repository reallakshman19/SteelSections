from __future__ import annotations

from dataclasses import replace
import math

from core.bs_sections import BS_SECTIONS, BSSection, filter_sections_by_type
from core.bs5950_check import evaluate_member_combos_bs5950
from core.bs5950_welds import evaluate_joint_welds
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
        if chk.get("Status") not in {"FAIL", "ERROR"} and chk["Gov. UR"] <= target_ur:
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
    candidate_sections: dict[str, BSSection] | None = None,
) -> dict:
    """Two-pass PyNite-coupled minimum-weight auto-sizer verifying post, beam, brace, weld & deflection."""
    sec_db = sections or BS_SECTIONS
    pool_db = sec_db if candidate_sections is None else candidate_sections
    post_pool = filter_sections_by_type(pool_db, ["UC", "SHS", "CHS"] if post_families is None else post_families) if post_families != [] else {}
    beam_pool = filter_sections_by_type(pool_db, ["UB", "SHS", "RHS", "PFC"] if beam_families is None else beam_families) if beam_families != [] else {}
    if inp.support_type == "Cantilever":
        post_pool = {inp.post_section: sec_db[inp.beam_section]}

    if not post_pool or not beam_pool:
        return {"found": False, "message": "Select at least one post family and one beam family."}

    base_wt = estimate_support_steel_weight_kg(inp, sec_db)
    # Each candidate has a different stiffness and force distribution. Rank by actual
    # topology mass and verify the full model rather than walking independent indices.
    pairs = [replace(inp, post_section=p, beam_section=b) for p in post_pool for b in beam_pool]
    pairs.sort(key=lambda model: estimate_support_steel_weight_kg(model, sec_db))
    electrode = "E35" if grade.upper() == "S275" else "E42"
    best_solution = None

    for evaluated,cand_inp in enumerate(pairs,1):
        cand_post, cand_beam = cand_inp.post_section, cand_inp.beam_section
        cand_res = build_and_solve(cand_inp, sec_db)

        post_ur = 0.0
        beam_ur = 0.0
        brace_ur = 0.0
        review_warnings = []
        failed_member = False
        for m_data in cand_res["members"].values():
            chk = evaluate_member_combos_bs5950(
                sec_db[m_data["section"]], m_data, grade=grade, use_exact_m_factors=use_exact_m_factors
            )
            failed_member |= chk.get("Status") in {"FAIL", "ERROR"}
            if chk.get("Review warnings"): review_warnings.append(chk["Review warnings"])
            if m_data["role"] in {"post", "hanger"}:
                post_ur = max(post_ur, chk["Gov. UR"])
            elif m_data["role"] == "beam":
                beam_ur = max(beam_ur, chk["Gov. UR"])
            elif m_data["role"] == "brace":
                brace_ur = max(brace_ur, chk["Gov. UR"])

        jw=evaluate_joint_welds(cand_res["members"],sec_db,weld_leg_mm,electrode)
        weld_ur=jw["Weld UR"]
        max_ur = max(post_ur, beam_ur, brace_ur)
        defl_ok = cand_res["defl_ok"] is True
        cand_wt = estimate_support_steel_weight_kg(cand_inp, sec_db)

        if not failed_member and max_ur <= target_ur and weld_ur <= 1.0 and defl_ok and cand_res["elastic_stability"]["status"] not in {"FAIL", "ERROR"} and cand_res["elastic_stability"].get("coverage_complete", False) and cand_res["coupled_member_ltb"]["status"]!="FAIL":
            best_solution = {
                "found": True,
                "evaluated_pairs": evaluated, "candidate_pairs": len(pairs),
                "review_warnings": sorted(set(review_warnings+["Check actual joint welds, design load combinations, anchors and foundations separately."])),
                "post_section": cand_post,
                "beam_section": cand_beam,
                "post_ur": round(post_ur, 3),
                "beam_ur": round(beam_ur, 3),
                "brace_ur": round(brace_ur, 3),
                "weld_ur": round(weld_ur, 3),
                "max_ur": max_ur,
                "max_defl_mm": round(cand_res["max_defl_mm"], 2),
                "deflection_peak":cand_res["deflection_peak"],
                "defl_limit_mm": round(cand_res["defl_limit_mm"], 1),
                "elastic_stability":cand_res["elastic_stability"],
                "steel_weight_kg": cand_wt,
                "baseline_weight_kg": base_wt,
                "weight_savings_kg": round(base_wt - cand_wt, 2),
                "weight_savings_pct": round(100.0 * (base_wt - cand_wt) / max(base_wt, 1e-6), 1),
            }
            break

    if best_solution is None:
        return {
            "found": False,
            "message": "No section combination in selected families met target UR, weld, deflection and evaluated stability limits.",
            "baseline_weight_kg": base_wt,
        }
    return best_solution
