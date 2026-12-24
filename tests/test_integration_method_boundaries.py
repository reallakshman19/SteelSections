"""Integration falsifiers across the previously separate qualification stacks."""
import copy,json,subprocess
from pathlib import Path
import pytest
from core.solve_api import solve_json
from core.workbench_solver import solve_workbench_v2
from core.workbench_schema import ProjectModel
from core.design_api import design_json
from core.published_supplement import is_elastic_reference
from core.aisc_benchmark_sections import PREFIX
ROOT=Path(__file__).resolve().parents[1]

def test_generated_wind_guard_honors_canonical_method_not_only_wrapper():
    model=json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/wind_ws02_fixtures.mjs")],cwd=ROOT,text=True))[0]["model"]
    solved=json.loads(solve_json(json.dumps(model)))
    assert solved["result"]["environmental_assessment"]["status"]=="PROJECT_INPUT_WIND_SCREENING_ONLY"
    assert all(x["status"]=="PASS" for x in solved["result"]["equilibrium_by_combo"].values())
    assert solved["clause_registry"]["coverage_complete"] is False
    for wrapped in (False,True):
        bad=copy.deepcopy(model);bad["metadata"]["analysis_method"]="p_delta"
        request={"schema":bad["schema"],"model":bad} if wrapped else bad
        with pytest.raises(ValueError,match="Environmental wind HOLD"):
            solve_json(json.dumps(request))
        with pytest.raises(ValueError,match="Environmental wind HOLD"):
            solve_workbench_v2(ProjectModel.from_dict(bad))

def test_alternative_solver_isolation_keeps_clause_results_separate():
    fixture=json.loads((ROOT/"tests/fixtures/roadmap-industrial-reference.json").read_text())[0]
    result=json.loads(design_json(json.dumps({"command":"workbench_shear_frame","workbench":fixture["model"],"options":fixture["options"]})))
    assert result["equilibrium"]["status"]=="PASS"
    assert "clause_registry" not in result and "steel_design" not in result
    raw=json.loads((ROOT/"data/examples/US_ACI_square_pad.json").read_text())
    scoped=json.loads(solve_json(json.dumps(raw)))
    assert scoped["clause_registry"]["coverage_complete"] is False
    assert any(x["check_id"]=="US.ACI.PAD.PUNCHING" and x["utilization"]==pytest.approx(.2992590975784442) for x in scoped["clause_registry"]["receipts"])
    assert is_elastic_reference(PREFIX+"W12X26")
    assert is_elastic_reference("SUP-US01 | W24x62 | Nucor Skyline (elastic reference)")
