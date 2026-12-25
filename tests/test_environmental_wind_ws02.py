"""Native independent mechanical witnesses for bounded project input wind."""
import copy,json,math,subprocess
from pathlib import Path
import pytest
from core.solve_api import solve_json
from core.workbench_schema import ProjectModel
from core.workbench_solver import solve_workbench_v2
from core.environmental_wind_contract import environmental_wind_errors
from core.bs_sections import BS_SECTIONS
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope="module")
def cases():
    return json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/wind_ws02_fixtures.mjs")],cwd=ROOT,text=True))
def test_project_wind_actual_solver_and_closed_form(cases):
    # Uniform lateral side loads on 3m cantilevers. Independent from generator
    # receipt: q=p*C*approved physical projected breadth; PL and qL^4/8EI.
    results=[]
    for idx,c in enumerate(cases[:4]):
        m=c["model"];out=json.loads(solve_json(json.dumps(m)));r=out["result"];eq=r["equilibrium_by_combo"]
        assert all(x["status"]=="PASS" for x in eq.values())
        sec=BS_SECTIONS[m["members"][0]["section"]]
        sign=-1 if idx==2 else 1
        breadth=sec.D if idx==3 else sec.D
        q=sign*1.25*1.2*breadth;I=sec.Iyy if idx==3 else sec.Ixx
        F=q*3;M=-q*3**2/2 # applied global Mz about base
        dy=q*3**4/(8*205e6*I)
        reaction=r["reactions"]["N0"]["SLS_combos"]["S_WIND"]
        tip=r["node_displacements_all"]["S_WIND"][c["tip"]][0]
        assert reaction["Fx_kn"]==pytest.approx(-F,rel=1e-8,abs=1e-9)
        assert reaction["Mz_knm"]==pytest.approx(-M,rel=1e-8,abs=1e-9)
        assert tip==pytest.approx(dy,rel=1e-7,abs=1e-10)
        assert r["analysis_status"] in {"REVIEW","FAIL","NOT_EVALUATED"}
        assert r["environmental_assessment"]["status"]=="PROJECT_INPUT_WIND_SCREENING_ONLY"
        # Four Gauss panels: quarter stations lie on integration-panel boundaries.
        # The discrete loads exactly conserve shear and moment of all downstream
        # panels there. Interior jumps remain the documented approximation.
        for member in m["members"]:
            for row in r["members"][member["id"]]["combo_forces"]["U_WIND"]["signed_station_actions"]:
                at=member["yi_m"]+row["x_m"];remaining=3-at
                a=row["section"]
                assert math.hypot(a["Vy_kn"],a["Vz_kn"])==pytest.approx(abs(q)*remaining,rel=1e-7,abs=1e-9)
                assert math.hypot(a["M_major_knm"],a["M_minor_knm"])==pytest.approx(abs(q)*remaining**2/2,rel=1e-7,abs=1e-9)
        results.append((F,M,tip))
    assert results[0]==pytest.approx(results[1],rel=1e-8,abs=1e-10)
    assert results[2]==pytest.approx(tuple(-x for x in results[0]),rel=1e-8,abs=1e-10)

def test_invalid_or_duplicate_generated_actions_refused_direct_native(cases):
    m=cases[0]["model"];i=len(m["interface_loads"])-1
    for change in [
        lambda x:x["interface_loads"][i]["actions_by_case"]["ENVW_TEST"].update(FX=123),
        lambda x:x["interface_loads"].append(copy.deepcopy(x["interface_loads"][i])),
        lambda x:x["metadata"].pop("environmental_wind_receipts"),
        lambda x:x["members"][0].update(rotation_deg=12),
        lambda x:x["metadata"]["environmental_load_basis"]["wind"].update(value=4),
        lambda x:x["metadata"]["environmental_wind_receipts"][0]["members"][0]["section"].update(D=8),
    ]:
        bad=copy.deepcopy(m);change(bad)
        assert environmental_wind_errors(bad,require_combinations=False)
        with pytest.raises(ValueError,match="Environmental wind HOLD"):ProjectModel.from_dict(bad)
    missing=copy.deepcopy(m);missing["load_combinations"]=None
    with pytest.raises(ValueError,match="Environmental wind HOLD"):solve_workbench_v2(ProjectModel.from_dict(missing))

def test_strength_service_no_double_factor_and_no_silent_omission(cases):
    for level in ("SERVICE","STRENGTH"):
        m=copy.deepcopy(cases[0]["model"])
        m["metadata"]["environmental_load_basis"]["wind"]["load_level"]=level
        m["metadata"]["environmental_wind_receipts"][0]["basis_snapshot"]["wind"]["load_level"]=level
        # Original both ULS/SLS cases are now inadmissible without re-review.
        assert environmental_wind_errors(m)
        if level=="SERVICE":
            m["load_combinations"]["ULS"]={"U0":{"D":1}}
        else:
            m["load_combinations"]["SLS"]={"S0":{"D":1}}
            assert not environmental_wind_errors(m)
            m["load_combinations"]["ULS"]["U_WIND"]["ENVW_TEST"]=1.3
            assert environmental_wind_errors(m);continue
        assert not environmental_wind_errors(m)


def test_zoned_member_pressure_actual_native_resultants(cases):
    m=cases[4]["model"];out=json.loads(solve_json(json.dumps(m)))["result"]
    q=1.25*1.2*.1683;F=q*1.5+2*q*1.5;M=-(q*1.5*.75+2*q*1.5*2.25)
    rec=out["reactions"]["N0"]["SLS_combos"]["S_WIND"]
    assert rec["Fx_kn"]==pytest.approx(-F,rel=1e-8,abs=1e-9)
    assert rec["Mz_knm"]==pytest.approx(-M,rel=1e-8,abs=1e-9)
    assert out["equilibrium_by_combo"]["S_WIND"]["status"]=="PASS"
    bad=copy.deepcopy(m);bad["metadata"]["environmental_wind_receipts"][0]["inputs"]["member_exposure_overrides"]["M1"]["multiplier"]=3
    assert environmental_wind_errors(bad)
