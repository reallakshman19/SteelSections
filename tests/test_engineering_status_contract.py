"""Independent status truth table, physical released-field audit, streamed export."""
import copy,json
from pathlib import Path
from types import SimpleNamespace
import numpy as np
from core.engineering_status import engineering_status,deflection_check,compatibility_defl_ok,equilibrium_summary
from core.workbench_schema import ProjectModel
from core.workbench_actions import equilibrium_receipt
from core.workbench_solver import solve_workbench_v2
from core.solve_api import solve_json,write_workbench_result,_case_demand_integrity
from b5_public_benchmark import public_b5_model
from test_workbench_shear_3d import setup

def test_deflection_truth_table_and_nullable_boolean():
    for peak,want,flag in [({"max_mm":4.},"PASS",True),({"max_mm":6.},"FAIL",False),
        ({"max_mm":4.,"coverage":"DISCRETE_MESH_REVIEW"},"REVIEW",None),
        ({"max_mm":6.,"coverage":"NODAL_ONLY_FOR_RELEASED_MEMBERS"},"FAIL",False),
        ({"max_mm":None},"NOT_EVALUATED",None)]:
        c=deflection_check(peak,5.)
        assert c["status"]==want and compatibility_defl_ok(c) is flag
    assert deflection_check({"max_mm":np.float64(4.)},np.float64(5.))["status"]=="PASS"

def test_status_aggregation_preserves_actual_failure_and_omits_diagnostic_max():
    a={"unverified":{"status":"NOT_EVALUATED","force_status":"PASS","moment_status":"NOT_EVALUATED","force_norm_kn":.000002,"moment_norm_knm":99.},
       "pass":{"status":"PASS","force_norm_kn":.000001,"moment_norm_knm":.000001}}
    one=equilibrium_summary(a,["pass","missing","unverified"])
    assert one["status"]=="NOT_EVALUATED" and one["counts"]["NOT_EVALUATED"]==2
    assert one["max_evaluated_moment_norm_knm"]==.000001 and one["max_evaluated_force_norm_kn"]==.000002
    a["true_fail"]={"status":"FAIL","force_status":"FAIL","moment_status":"NOT_EVALUATED","force_norm_kn":.1,"moment_norm_knm":100.}
    both=equilibrium_summary(a)
    assert both["status"]=="FAIL" and both["counts"]["FAIL"]==1 and not both["coverage_complete"]
    assert both["max_evaluated_moment_norm_knm"]==.000001
    assert equilibrium_summary({})["status"]=="NOT_EVALUATED"

def test_released_load_point_diagnostic_moment_not_fake_failure(monkeypatch):
    raw=setup((2.,0,0),released=True,member_load=True,load=(0,10.,0,0,0,0))
    m=ProjectModel.from_dict(raw)
    fe=SimpleNamespace(members={"M":SimpleNamespace(sub_members={"M":SimpleNamespace(Releases=[False]*5+[True]+[False]*6)})})
    # The independent force/resultant test knows exactly the two 6/4 kN
    # reactions. Force statics are independent of the withheld displacement.
    import core.workbench_actions as w
    monkeypatch.setattr(w,"_node_translation",lambda *a:np.zeros(3))
    monkeypatch.setattr(w,"_member_translation",lambda *a:np.array([.01,0,0]))
    def row(fy):return dict(Fx_kn=0.,Fy_kn=fy,Fz_kn=0.,Mx_knm=0.,My_knm=0.,Mz_knm=0.)
    def rx(a,b):return {"A":{"ULS_combos":{"C":row(a)},"SLS_combos":{}},"B":{"ULS_combos":{"C":row(b)},"SLS_combos":{}}}
    eq=equilibrium_receipt(m,rx(-6.,-4.),{"C":{"D":1.}}, {},deformed_fe=fe)["C"]
    assert eq["status"]=="NOT_EVALUATED" and eq["force_status"]=="PASS" and eq["moment_status"]=="NOT_EVALUATED"
    assert eq["moment_norm_knm"]>.09 and eq["diagnostic_moment_exceeds_tolerance"]
    fail=equilibrium_receipt(m,rx(-6.,-3.9),{"C":{"D":1.}}, {},deformed_fe=fe)["C"]
    assert fail["status"]=="FAIL" and fail["force_status"]=="FAIL" and fail["moment_status"]=="NOT_EVALUATED"

def test_actual_b5_raw_export_and_streamed_preview_keep_true_failure(tmp_path):
    raw=public_b5_model();r=solve_workbench_v2(ProjectModel.from_dict(raw))
    assert r["defl_ok"] is None and r["engineering_status"]["deflection"]["status"]=="REVIEW"
    assert r["engineering_status"]["equilibrium"]["status"]=="FAIL" and r["frame_analysis_status"]=="FAIL"
    result=json.loads(solve_json(json.dumps(raw)))["result"]
    assert result["defl_ok"] is None and result["engineering_status"]==r["engineering_status"]
    path=tmp_path/"report.json"
    preview=write_workbench_result(json.dumps({"workbench":raw,"analysis_method":"p_delta"}),str(path))
    if isinstance(preview,str):preview=json.loads(preview)
    # Exact streamed contract must travel in the small preview and full JSON.
    assert preview["summary"]["result"]["engineering_status"]==result["engineering_status"]
    exported = json.loads(path.read_text())["result"]
    assert exported["defl_ok"] is None
    convergence = preview["summary"]["result"]["p_delta_convergence_by_combo"]
    assert convergence and convergence == exported["p_delta_convergence_by_combo"]
    assert all(receipt["status"] == "CONVERGED" for receipt in convergence.values())
    assert "withheld" in exported["member_diagram_fields"]["basis"]

def test_unverified_uls_diagnostic_not_assessed_or_mislabeled_fail():
    def case(ur=.4):return {"Gov. UR":ur,"Status":"PASS","Gov. Combo":"H"}
    raw={"combination_factors":{"ULS":{"H":{}}},"equilibrium_by_combo":{"H":{"status":"NOT_EVALUATED"}},
         "steel_design":{"code_basis":"AISC360_ASCE7_ACI318","members":{"M":{**case(),"case_checks":{"H":case()}}}}}
    out=_case_demand_integrity(raw)["steel_design"];r=out["members"]["M"]
    assert r["Status"]=="NOT_EVALUATED" and r["Gov. UR"] is None
    assert r["demand_integrity_status"]=="PHYSICAL_EQUILIBRIUM_NOT_EVALUATED"
    assert out["demand_integrity_failed_cases"]==[] and out["demand_integrity_unverified_cases"]==["H"]
    assert raw["steel_design"]["members"]["M"]["Gov. UR"]==.4
    raw["steel_design"]["code_basis"]="EUROCODE_EN1993_EN1992"
    assert _case_demand_integrity(raw)["steel_design"]["members"]["M"]["Gov. UR"] is None


def test_actual_industrial_released_t3_force_verified_moment_unverified():
    raw=json.loads((Path(__file__).resolve().parents[1]/"data/examples/T3_Equipment_Combined_Footing_Plate2D_EC3.json").read_text())
    r=solve_workbench_v2(ProjectModel.from_dict(raw),analysis_method="p_delta")
    assert r["defl_ok"] is None and r["frame_analysis_status"]=="NOT_EVALUATED"
    d=r["engineering_status"]["deflection"];eq=r["engineering_status"]["equilibrium"]
    assert d["status"]=="REVIEW" and d["withheld_member_ids"]==["BR_N1","BR_S1"]
    assert eq["counts"]["NOT_EVALUATED"]==4 and eq["counts"]["FAIL"]==0
    assert eq["max_evaluated_moment_norm_knm"] is None
    assert all(v["force_status"]=="PASS" and v["moment_status"]=="NOT_EVALUATED" and v["diagnostic_moment_exceeds_tolerance"] for v in r["equilibrium_by_combo"].values())


def test_offline_shell_lists_all_web_modules():
    import re
    web=Path(__file__).resolve().parents[1]/"web"
    text=(web/"sw.js").read_text()
    shell=set(re.findall(r'"\./([^"]+)"',text.split("function isImmutableAsset")[0]))
    assert {p.name for p in web.glob("*.mjs")}<=shell
    assert "(runtime|wheels|web|data)" in text


def test_combined_serviceability_keeps_failure_and_incomplete_coverage_separate():
    from core.engineering_status import combined_serviceability_receipt
    absolute=deflection_check({"max_mm":6.},5.)
    fail={"status":"FAIL","cases":{"S":{"status":"FAIL","coverage":"CONTINUOUS"}}}
    held={"status":"NOT_EVALUATED","cases":{}}
    result=combined_serviceability_receipt(absolute,{"status":"FAIL","spans":[fail,held]},"FAIL")
    assert result["status"]=="FAIL" and not result["coverage_complete"]
    assert result["observed_exceeds_limit"] is True and compatibility_defl_ok(result) is False
    result=combined_serviceability_receipt(absolute,{"status":"FAIL","spans":[fail]},"FAIL")
    assert result["coverage_complete"] and result["status"]=="FAIL"
