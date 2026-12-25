import copy,json,math
from pathlib import Path
import pytest
from core.workbench_schema import ProjectModel,validate_solve_ready
from core.us_member_binding import prepare_member_binding, actual_geometry,FIELDS
from core.us_code_basis import us_basis_gaps
from core.template_converter import solve_workbench_v2
from core.us_h1b16 import evaluate_case

BASE=Path(__file__).parent/"fixtures"
KIP=4.4482216152605;KSI=6.894757293168361;KIPFT=KIP*.3048
EXPECTED=json.loads((BASE/"us-member-h1b16-expected.json").read_text())
def model():
    return json.loads((BASE/"us-member-h1b16-control.json").read_text())
def bound(q=None,**changes):
    q=copy.deepcopy(q or model());m=ProjectModel.from_dict(q)
    sec=validate_solve_ready(m)["sections"][m.members[0].section]
    g=actual_geometry(sec);src="Bentley H1.B and SULB nominal geometry";e=m.analysis.elastic_modulus_mpa
    kw=dict(kind="H1B16",fy_mpa=50*KSI,e_mpa=e,geometry={k:g[k] for k in FIELDS["H1B16"]},
        section_reference=src,material_reference=src,clear_web_ratio=23.59,clear_web_reference=src,
        lx_eff_mm=4267.2,ly_eff_mm=4267.2,lz_eff_mm=4267.2,lb_mm=4267.2,restraint_reference=src,
        g_mpa=e/2.6,cw_mm6=18220*25.4**6,w_property_reference=src,w_scope_reference=src,declared_cb=1.,
        declared_cb_reference=src,asd_case_id="B505-ASD",confirmed=True)
    kw.update(changes)
    q["design_opts"]["us_member_bindings"]={"M":{"B505-LRFD":{"H1B16":prepare_member_binding(m,"M","B505-LRFD",**kw)}}}
    return q
def get_pair(r):
    return r["steel_design"]["members"]["M"]["additional_member_case_checks"]["B505-LRFD"]["H1B16"]
def check_reference(r):
    pair=get_pair(r)
    assert pair["Status"]=="REVIEW",pair
    assert pair["Governing method"]=="ASD" and pair["Independent governing source case"]=="B505-ASD"
    assert r["steel_design"]["status"]=="NOT_EVALUATED"
    assert r["steel_design"]["members"]["M"]["Gov. Combo"]=="B505-ASD"
    case_checks=r["steel_design"]["members"]["M"]["case_checks"]
    for method,case in (("LRFD","B505-LRFD"),("ASD","B505-ASD")):
        assert case_checks[case]["Gov. Combo"]==case
        assert case_checks[case]["Independent source check method"]==method
        assert case_checks[case]["Gov. UR"]==pytest.approx(EXPECTED["cases"][method]["ur_declared"])
    for method,rec in pair["method_comparisons"].items():
        x=EXPECTED["cases"][method];a=rec["resistance"];st=rec["governing_station"];s=st["section"]
        assert rec["ur"]==pytest.approx(x["ur_declared"],rel=1e-9)
        assert rec["ur"]==pytest.approx(EXPECTED["vendor"][method.lower()],abs=.005)
        assert rec["gradient_diagnostic_governing_station"]["gradient_diagnostic"]["ur"]==pytest.approx(x["ur_gradient_diagnostic"],rel=1e-9)
        assert a["major_available_knm"]/KIPFT==pytest.approx(x["major_declared_cb_cap_kipft"],rel=1e-9)
        assert a["minor_available_knm"]/KIPFT==pytest.approx(x["minor_cap_kipft"],rel=1e-9)
        assert a["major_gradient_diagnostic_available_knm"]/KIPFT==pytest.approx(x["major_actual_gradient_diagnostic_cap_kipft"],rel=1e-9)
        assert a["axial"]["classification"]["flexure_flange"]["class"]=="NONCOMPACT"
        assert a["axial"]["governing_mode"]=="FLEXURAL_Y"
        assert [row["lrfd_kn" if method=="LRFD" else "asd_kn"]/KIP for row in a["axial"]["modes"].values()]==pytest.approx(x["axial_capacities_kip"],rel=1e-9)
        assert st["x_m"]==0 and st["check"]["clause"]=="H1-1a"
        assert [s["N_compression_kn"]/KIP,s["M_major_knm"]/KIPFT,-s["M_minor_knm"]/KIPFT]==pytest.approx(x["actions_kip_kipft"],rel=1e-9)
        assert a["cb_gradient_diagnostic"]==pytest.approx(5/3,rel=1e-9)
        assert r["equilibrium_by_combo"][rec["case_id"]]["status"]=="PASS"
        for port,ex in zip(("A","B"),(x["top_reaction_kip"],x["bottom_reaction_kip"])):
            rxn=r["reactions"][port]["ULS_combos" if method=="LRFD" else "SLS_combos"][rec["case_id"]]
            assert [rxn[k]/KIP for k in ("Fx_kn","Fy_kn","Fz_kn")]==pytest.approx(ex,abs=1e-8)
def test_bentley_reference_and_scope():
    r=solve_workbench_v2(ProjectModel.from_dict(bound()));check_reference(r)
def test_default_coverage_guard_and_explicit_groups():
    q=model(); q["design_opts"]["us_code_basis"].pop("independent_action_sets_reference")
    assert any("US_LOAD_COVERAGE" in g for g in us_basis_gaps(ProjectModel.from_dict(q)))
    q=model();q["load_combinations"]["SLS"]["B505-ASD"]["ULT"]=1
    assert any("US_ALTERNATIVE_ACTION_SETS" in g for g in us_basis_gaps(ProjectModel.from_dict(q)))
    q=model();q["load_combinations"]["SLS"]["B505-ASD"]["SERV"]=1.5
    assert any("US_ALTERNATIVE_ACTION_SETS" in g for g in us_basis_gaps(ProjectModel.from_dict(q)))
@pytest.mark.parametrize("kw",[{"confirmed":False},{"declared_cb":1.67},{"asd_case_id":"B505-LRFD"},{"lb_mm":4000},{"clear_web_ratio":50}])
def test_binding_refuses_incomplete_or_unsupported(kw):
    with pytest.raises(ValueError):bound(**kw)
def test_stale_and_unity_failure():
    q=bound();q["interface_loads"][0]["actions_by_case"]["ULT"]["FY"]*=1.2
    r=solve_workbench_v2(ProjectModel.from_dict(q));assert get_pair(r)["Status"]=="NOT_EVALUATED"
    q=model();q["interface_loads"][0]["actions_by_case"]["SERV"]["FY"]*=1.8
    r=solve_workbench_v2(ProjectModel.from_dict(bound(q)));a=get_pair(r);assert a["Status"]=="FAIL" and a["method_comparisons"]["ASD"]["status"]=="FAIL"
def test_low_high_branch_and_actual_rotated_axes():
    q=model();q["interface_loads"][0]["actions_by_case"]["ULT"]["FY"]=-100*KIP
    r=solve_workbench_v2(ProjectModel.from_dict(bound(q)));assert get_pair(r)["method_comparisons"]["LRFD"]["governing_station"]["check"]["clause"]=="H1-1b"
    q=model();q["members"][0]["rotated_90"]=True
    r=solve_workbench_v2(ProjectModel.from_dict(bound(q)));a=get_pair(r)["method_comparisons"]["LRFD"]["governing_station"]["section"]
    assert abs(a["M_major_knm"])/KIPFT==pytest.approx(80)
    assert abs(a["M_minor_knm"])/KIPFT==pytest.approx(250)
def test_exported_registry_separate_actual_cases():
    from core.solve_api import solve_json
    o=json.loads(solve_json(json.dumps(bound())))
    check_reference(o["result"])
    assert "us_h1b16.py" in o["clause_registry"]["evaluator_source_sha256"]
    rows=[r for r in o["clause_registry"]["receipts"] if r["check_id"]=="US.H1B16"]
    assert {r["combo_id"] for r in rows}=={"B505-LRFD","B505-ASD"}
    for r in rows:
        assert r["status"]=="REVIEW" and r["source"]["physical_equilibrium_status"]=="PASS"
        assert r["utilization"]==pytest.approx(EXPECTED["cases"][r["source"]["method"]]["ur_declared"])
        assert r["station"]["x_m"]==0
