import json
from pathlib import Path
from core.workbench_schema import ProjectModel
from core.workbench_solver import solve_workbench_v2

def model():
    r=json.loads((Path(__file__).parent/"fixtures/shear-frame-cantilever.json").read_text())["model"]
    r["interface_loads"][0]["actions_by_case"]={"D":{"FY":-1},"L":{"FY":-2},"ZERO":{"FY":0}}
    return r

def test_omitted_nonzero_live_case_is_not_accepted_but_solve_remains_available():
    raw=model();raw["load_combinations"]={}
    r=solve_workbench_v2(ProjectModel.from_dict(raw))
    rec=r["load_case_coverage"]
    assert rec["status"]=="NOT_EVALUATED" and rec["policy"]=="LEGACY_GENERATED_POLICY"
    assert rec["omitted_from_all"]==["L"] and rec["actual_nonzero_cases"]==["D","L"]
    assert r["analysis_status"] in {"FAIL","NOT_EVALUATED"}
    assert all(e["status"]=="PASS" for e in r["equilibrium_by_combo"].values())

def test_explicit_live_factor_changes_actual_reaction_and_complete_membership():
    raw=model()
    r=solve_workbench_v2(ProjectModel.from_dict(raw))
    assert r["load_case_coverage"]["omitted_from_all"]==["L"]
    raw["load_combinations"]={"ULS":{"U":{"D":1.35,"L":1.5}},"SLS":{"S":{"D":1.,"L":1.}}}
    r=solve_workbench_v2(ProjectModel.from_dict(raw))
    rec=r["load_case_coverage"]
    assert rec["status"]=="PASS" and rec["omitted_from_all"]==[]
    assert rec["combination_membership"]["ULS"]["L"]==["U"]
    assert abs(r["reactions"]["A"]["ULS_combos"]["U"]["Fy_kn"]-4.35)<1e-8
    assert abs(r["reactions"]["A"]["SLS_combos"]["S"]["Fy_kn"]-3.)<1e-8

def test_staad_primary_live_case_retained_even_if_combination_omitted():
    from core.staad_export import export_staad
    raw=model();raw["load_combinations"]={}
    result=export_staad(raw)
    mapping=result["mapping"]
    assert mapping["load_case_coverage"]["omitted_from_all"]==["L"]
    assert not mapping["reconciliation"]["comparison_eligible"]
    live=next(c for c in mapping["primary_cases"] if c["source_name"]=="L")
    assert live["force_kN"]==[0.,-2.,0.]
    raw["load_combinations"]={"ULS":{"U":{"D":1.35,"L":1.5}},"SLS":{"S":{"D":1.,"L":1.}}}
    mapping=export_staad(raw)["mapping"]
    assert mapping["load_case_coverage"]["status"]=="PASS"
    assert mapping["reconciliation"]["comparison_eligible"]
