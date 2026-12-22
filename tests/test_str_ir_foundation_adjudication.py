"""Independent Review F01/F02 and bearing basis falsifiers.

SCI P364 (2009) pp. 201–213, Ex19/20: 2635 kN on the 600-mm plate,
and 1380 kN + 185 kNm on the 40-mm plate. Do not conflate alternate
reviewer scratch dimensions with the values printed in this edition.
"""
from dataclasses import replace
from types import SimpleNamespace

import pytest

from core.bs5950_baseplate import design_baseplate_bs5950
from core.bs_sections import BS_SECTIONS
from core.contact_polygon import solve_contact
from core.ec3_baseplate import EC_BASE, evaluate_ec3_baseplate_case, evaluate_ec3_baseplate_combos
from core.foundation_punching import control_line, ec2_concrete_screen
from core.workbench_foundation import _connection_screen, assess_support_components, component_status, foundation_screen
from core.workbench_schema import FoundationSpec, PhysicalMember, ProjectModel, SupportAssembly


def _rx(n=0.0, mz=0.0, **changes):
    return dict(Fx_kn=0., Fy_kn=n, Fz_kn=0., Mx_knm=0., My_knm=0., Mz_knm=mz) | changes


SCI_SECTION = SimpleNamespace(section_type="UC", B=.3092, D=.3205, t=.0138, T=.0217, A=.0174)
PLATE = {"plate_B_mm": 600., "plate_L_mm": 600., "plate_t_mm": 35.,
         "ec3_compression": {"basis_reference": "SCI P364 (2009) Ex19/20; explicit test factors",
                             "fck_mpa": 25., "plate_fy_mpa": 265., "grout_fck_mpa": 25.,
                             "grout_thickness_mm": 35., "alpha_cc": .85, "gamma_c": 1.5,
                             "gamma_m0": 1., "sqrt_ac1_ac0": 1.5, "column_perimeter_mm": 1820.}}


def test_actual_stage2_eccentric_punching_lower_bound_fails():
    c = solve_contact(3500., 0., 400., 2.2, 2.2)
    line = control_line(c, 2.2, 2.2, 0., 0., .4, .35, .70, 3500., 0., 400., 0., rounded=True)
    r = ec2_concrete_screen(line, fck=25., rho=.005)
    assert r["ur"] == pytest.approx(1.4242, rel=2.e-4)
    assert r["status"] == "FAIL" and r["ur_kind"] == "mean stress lower bound"
    below = ec2_concrete_screen(line | {"v_mean_mpa": .5 * r["resistance_mpa"]}, fck=25., rho=.005)
    assert below["status"] == "NOT_EVALUATED" and below["ur"] == pytest.approx(.5)


@pytest.mark.parametrize("clipped,moments", [(True, (0., 0.)), (False, (1., 0.)), (True, (1., 0.))])
def test_clipped_or_eccentric_lower_bound_not_a_pass(clipped, moments):
    line = {"effective_depth_m": .35, "offset_m": .7, "V_kn": 100.,
            "net_first_moments_knm": moments, "clipped": clipped, "v_mean_mpa": 1.}
    r = ec2_concrete_screen(line, fck=25., rho=.005)
    assert r["status"] == "FAIL"
    assert ec2_concrete_screen(line | {"v_mean_mpa": r["resistance_mpa"]}, 25., .005)["status"] == "NOT_EVALUATED"
    assert ec2_concrete_screen(line, 25., None)["status"] == "NOT_EVALUATED"
    assert ec2_concrete_screen(line | {"V_kn": -100.}, 25., .005)["status"] == "NOT_EVALUATED"


@pytest.mark.parametrize("rows,expected", [
    ([], "NOT_EVALUATED"), ([{"status": "REVIEW"}], "REVIEW"),
    ([{"status": "REVIEW"}, {}], "NOT_EVALUATED"),
    ([{"status": "NOT_EVALUATED"}, {"status": "NOT_EVALUATED"}], "NOT_EVALUATED"),
    ([{"Status": "PASS"}, {"status": "ERROR"}], "ERROR"),
    ([{"status": "ERROR"}, {"Status": "FAIL"}], "FAIL"),
    ([{"Status": "FAIL", "status": "REVIEW"}], "FAIL"),
])
def test_rollup_distinguishes_failure_and_incomplete(rows, expected):
    assert component_status(*rows) == expected


def test_sci_ex19_axial_component_matches_printed_primary_source():
    r = evaluate_ec3_baseplate_case(_rx(2635., Fx_kn=100.), SCI_SECTION, PLATE)
    screen = r["compression_screen"]
    assert screen["fjd_mpa"] == pytest.approx(14.2, rel=.004)
    assert screen["parts"]["column"]["c_required_mm"] == pytest.approx(79., rel=.005)
    assert screen["parts"]["column"]["plate_t_required_mm"] == pytest.approx(31.6, rel=.005)
    assert screen["status"] == "REVIEW"
    assert r["Status"] == "NOT_EVALUATED" and r["Gov. UR"] is None
    assert "EN 1992-4 anchorage" in r["reason"] and "Allow 0.6fcu (MPa)" not in r
    thin = evaluate_ec3_baseplate_case(_rx(2635.), SCI_SECTION, PLATE | {"plate_t_mm": 27.})
    assert thin["Status"] == "FAIL" and thin["Gov. UR"] > 1.0


def test_sci_ex20_signed_compression_split_and_unqualified_tension():
    bp = PLATE | {"plate_t_mm": 40.}
    r = evaluate_ec3_baseplate_case(_rx(1380., 185.), SCI_SECTION, bp)
    screen = r["compression_screen"]; parts = screen["parts"]
    assert screen["lever_arm_mm"] == pytest.approx(298.8)
    assert parts["left"]["demand_kn"] == pytest.approx(71., rel=.003)
    assert parts["right"]["demand_kn"] == pytest.approx(1309., rel=.001)
    assert parts["right"]["c_required_mm"] == pytest.approx(85.2, rel=.003)
    assert screen["c_by_thickness_mm"] == pytest.approx(99.8, rel=.002)
    assert parts["right"]["demand_kn"] + parts["left"]["demand_kn"] == pytest.approx(1380.)
    rev = evaluate_ec3_baseplate_case(_rx(1380., -185.), SCI_SECTION, bp)
    assert rev["compression_screen"]["parts"]["right"] == parts["left"]
    t = evaluate_ec3_baseplate_case(_rx(1380., 250.), SCI_SECTION, bp)
    assert t["Status"] == "NOT_EVALUATED" and "compression_screen" not in t
    assert t["compression_only_force_trial"]["left_kn"] < 0 and "Ft_bolt (kN)" not in t


@pytest.mark.parametrize("changes,reason", [
    ({"ec3_compression": None}, "Supply explicit"), ({"plate_B_mm": 200.}, "overhangs"),
    ({"plate2d_mode": "always"}, "outside"), ({"plate_analysis": "2d_flexible"}, "outside"),
    ({"ec3_compression": PLATE["ec3_compression"] | {"grout_thickness_mm": 500.}}, "Grout"),
    ({"ec3_compression": PLATE["ec3_compression"] | {"sqrt_ac1_ac0": 4.}}, "factors"),
    ({"ec3_compression": PLATE["ec3_compression"] | {"plate_fy_mpa": True}}, "numeric"),
])
def test_ec_case_missing_or_unsupported_inputs_never_fall_back(changes, reason):
    r = evaluate_ec3_baseplate_case(_rx(1380.), SCI_SECTION, PLATE | changes)
    assert r["Status"] == "NOT_EVALUATED" and reason in r["reason"]
    assert r["Gov. UR"] is None


def test_concurrent_ec_reactions_fail_before_higher_incomplete_case():
    node, r = evaluate_ec3_baseplate_combos({
        "base1": {"ULS_combos": {"combined": _rx(1380., 185.)}},
        "base2": {"ULS_combos": {"pure_uplift": _rx(-10000.), "compression_failure": _rx(10000.)}},
    }, SCI_SECTION, PLATE)
    assert node == "base2" and r["Gov. Combo"] == "compression_failure"
    assert r["Status"] == "FAIL" and not r["by_node"]["base2"]["pure_uplift"].get("compression_screen")


def test_ec_to_bs_blending_rejected_by_direct_legacy_helper_and_workbench():
    sec = BS_SECTIONS["UC 152x152x30"]
    reaction = _rx(100.)
    with pytest.raises(ValueError, match="legacy BS basis"):
        design_baseplate_bs5950(reaction, sec, code_basis=EC_BASE)
    base = {"plate_B_mm": 350., "plate_L_mm": 350., "plate_t_mm": 25.}
    sp = SupportAssembly("S", "B", (0., 0., 0.), baseplate=base)
    m = PhysicalMember("M", "B", "T", 0, 0, 0, 0, 3, 0, sec.name, "column")
    rr = {"ULS_combos": {"U": reaction}}
    ec = _connection_screen(sp, m, rr, BS_SECTIONS, EC_BASE, "S275", 8.)
    bs = _connection_screen(sp, m, rr, BS_SECTIONS, "BS5950_BS8110_LEGACY", "S275", 8.)
    assert ec["status"] == "NOT_EVALUATED" and ec["gov_ur"] is None and ec["bolt_comb_ur"] is None
    assert bs["status"] in {"FAIL","REVIEW"} and "Allow 0.6fcu (MPa)" in bs["detail"]
    bound = replace(sp, baseplate=base | {"ec3_compression": {k:v for k,v in PLATE["ec3_compression"].items()
                                                           if k!="column_perimeter_mm"}})
    r = _connection_screen(bound, m, rr, BS_SECTIONS, EC_BASE, "S275", 8.)
    assert r["compression_screen"]["status"] == "REVIEW" and r["status"] == "NOT_EVALUATED"
    model = ProjectModel(code_basis=EC_BASE, supports=(sp,), members=(m,))
    out = assess_support_components(model, {}, {}, {}, BS_SECTIONS)
    assert out["status"] == "NOT_EVALUATED"
    assert out["coverage_by_family"]["connections"] == {"NOT_EVALUATED": 1}


def test_bearing_sls_vs_unassessed_uls_and_structural_status_keys(monkeypatch):
    f = FoundationSpec("P", "isolated_pad", ("S",), (0., 0.), 2., 2., .4, .4, .4,
                       q_allow_kpa=100., uls_dead_factor=1.35, uls_water_factor=1.)
    s = SupportAssembly("S","B",(0.,0.,0.),foundation_id="P")
    reactions={"B":{"ULS_combos":{"U":_rx(500.)},"SLS_combos":{"S":_rx(500.)}}}
    ul={"U":{"D":1.35}}; sl={"S":{"D":1.}}
    def bad_rc(*_a):
        raise ValueError("Invalid explicit structural input")
    monkeypatch.setattr("core.workbench_foundation._evaluate_general_foundation_rc", bad_rc)
    r=foundation_screen(f, [s], reactions, ul, sl, EC_BASE)
    assert r["status"]=="FAIL" and r["bearing_sls_status"]=="FAIL"
    assert r["structural_design"]["status"]==r["structural_design"]["Status"]=="NOT_EVALUATED"
    assert r["cases"]["S"]["bearing_ur_sls"] > 1.
    assert r["cases"]["U"]["bearing"]["status"] == "NOT_EVALUATED"
    assert "SLS allowable pressure" in r["cases"]["U"]["bearing"]["reason"]
    no_s=foundation_screen(f, [s], reactions, ul, {}, EC_BASE)
    assert no_s["bearing_sls_status"] == no_s["bearing_uls_status"] == "NOT_EVALUATED"


def test_legacy_optimizer_does_not_present_bs_section_search_as_ec(monkeypatch):
    import json
    from core import design_api
    from test_static_v2_and_falsifiers import _base_payload
    calls=[]
    def witness(*args,**kwargs):
        calls.append(args)
        return {"found":False,"message":"BS witness"}
    monkeypatch.setattr(design_api,"auto_size_support",witness)
    payload=_base_payload(code_basis=EC_BASE)|{"command":"optimize","optimize":{}}
    result=json.loads(design_api.design_json(json.dumps(payload)))
    assert result["status"]=="NOT_EVALUATED" and result["found"] is False and not calls
    assert result["code_basis"]==EC_BASE
    payload["design"]["code_basis"]="BS5950_BS8110_LEGACY"
    bs=json.loads(design_api.design_json(json.dumps(payload)))
    assert len(calls)==1 and bs["code_basis"]=="BS5950_BS8110_LEGACY"


def test_ec3_requires_concurrent_named_combos_not_legacy_envelope():
    node,result=evaluate_ec3_baseplate_combos({"base":{"ULS":_rx(2635.),"envelope_is_concurrent":False}},SCI_SECTION,PLATE)
    assert node is None and result["Status"]=="NOT_EVALUATED"
    assert result["Gov. UR"] is None and "No concurrent" in result["reason"]
