"""Real generated source receipts and independent cantilever wind statics; no ASCE hazard inference."""
import copy,json,subprocess
from pathlib import Path
import pytest
from core.us_code_basis import us_basis_gaps
from core.workbench_schema import ProjectModel,validate_solve_ready
from core.solve_api import solve_json
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope="module")
def fixtures():return json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/r14_us_wind_levels.mjs")],cwd=ROOT,text=True))
@pytest.mark.parametrize("i",range(3))
def test_source_level_required_groups_and_native_equilibrium(fixtures,i):
    f=fixtures[i];raw=f["model"];level=f["level"];m=ProjectModel.from_dict(raw)
    assert not us_basis_gaps(m)
    validate_solve_ready(m)
    r=json.loads(solve_json(json.dumps(raw)))["result"]
    # 1.25 kPa * 1.2 * 0.1683 m * 3 m, base moment at 1.5 m.
    F=1.25*1.2*.1683*3
    for g,combs in raw["load_combinations"].items():
        for c,fs in combs.items():
            actual=r["reactions"]["N0"][g+"_combos"][c]
            assert actual["Fx_kn"]==pytest.approx(-F*fs.get("ENVW_TEST",0),abs=1e-7)
            assert actual["Mz_knm"]==pytest.approx(F*1.5*fs.get("ENVW_TEST",0),abs=1e-7)
            assert actual["Fy_kn"]==pytest.approx(5*fs.get("D",0),abs=1e-7)
            assert r["equilibrium_by_combo"][c]["status"]=="PASS"
    assert r["us_code_receipt"]["engineering_qualified"] is False
    if level!="CHARACTERISTIC":
        opposite="SLS" if level=="STRENGTH" else "ULS";bad=copy.deepcopy(raw);next(iter(bad["load_combinations"][opposite].values()))["ENVW_TEST"]=1
        assert any("US_LOAD_LEVEL" in x for x in us_basis_gaps(ProjectModel.from_dict(bad)))
        with pytest.raises(ValueError):validate_solve_ready(ProjectModel.from_dict(bad))
        forged=copy.deepcopy(raw);forged["metadata"]["environmental_wind_receipts"][0]["basis_snapshot"]["wind"]["source_ref"]="altered"
        with pytest.raises(ValueError): ProjectModel.from_dict(forged) # raw source guard refuses stale/forged provenance
    else:
        bad=copy.deepcopy(raw);del next(iter(bad["load_combinations"]["SLS"].values()))["ENVW_TEST"]
        assert any("US_LOAD_COVERAGE" in x for x in us_basis_gaps(ProjectModel.from_dict(bad)))
