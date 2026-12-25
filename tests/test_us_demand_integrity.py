"""Actual paired named ULS, keep raw US diagnostic without claiming assessed demand."""
import json,pytest
from pathlib import Path
from core.solve_api import solve_json
from core.us_h_binding import prepare_h_binding
from core.workbench_schema import ProjectModel

def paired_model(overload=False):
    r=json.loads((Path(__file__).parent/"fixtures/us-member-f3-control.json").read_text());r["metadata"]["analysis_method"]="p_delta"
    r["project_id"]="US_H1_paired_physical_equilibrium"
    r["interface_loads"][0]["actions_by_case"]={"L":{"FX":-80,"MY":15,"MZ":25,"FY":-8,"FZ":10},"B":{"FX":-5}}
    r["load_combinations"]={"ULS":{"UNBALANCED":{"L":1},"BALANCED":{"B":1}},"SLS":{"SVC-L":{"L":1},"SVC-B":{"B":1}}}
    bindings={}
    for case in ("UNBALANCED","BALANCED"):
        bindings[case]=prepare_h_binding(ProjectModel.from_dict(r),"M",case,axial_compression_kn=1000,axial_tension_kn=1000,
            major_available_knm=30 if overload else 500,minor_available_knm=30 if overload else 500,section_reference="TEST source",capacity_reference="test declared constant strengths",chapter_c_reference="PDelta arithmetic transport only; not Chapter C qualification",confirmed=True)
    r["design_opts"]["us_h_bindings"]={"M":bindings}
    return r

def test_actual_unbalanced_and_balanced_detached_receipts():
    for overload in (False,True):
        r=json.loads(solve_json(json.dumps(paired_model(overload))));result=r["result"];eq=result["equilibrium_by_combo"]
        assert eq["UNBALANCED"]["status"]=="FAIL" and eq["BALANCED"]["status"]=="PASS"
        assert result["p_delta_convergence_by_combo"]["UNBALANCED"]["status"]=="CONVERGED"
        receipts={x["combo_id"]:x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.H1"}
        bad=receipts["UNBALANCED"];good=receipts["BALANCED"]
        assert bad["utilization"] is None and bad["evaluation"]=="NOT_EVALUATED" and bad["demand_integrity_status"]=="PHYSICAL_EQUILIBRIUM_FAIL"
        assert bad["diagnostic_utilization"]>0 and bad["status"]==("FAIL" if overload else "NOT_EVALUATED")
        assert good["status"]=="REVIEW" and good["evaluation"]=="EVALUATED" and good["utilization"]==pytest.approx(.0025,abs=1e-10)
        cases=result["steel_design"]["members"]["M"]["case_checks"]
        assert cases["UNBALANCED"]["Gov. UR"] is None and cases["UNBALANCED"]["Diagnostic Gov. UR"]==bad["diagnostic_utilization"]
        assert cases["BALANCED"]["Gov. UR"]==good["utilization"]
