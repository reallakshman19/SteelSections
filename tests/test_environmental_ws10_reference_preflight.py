"""IS 875:2015 public example and superseded 2015 seismic scalar reference ONLY."""
from decimal import Decimal as D
from pathlib import Path
import copy,json,subprocess
import pytest
from core.environmental_wind_contract import environmental_wind_errors
from core.environmental_seismic_contract import environmental_seismic_errors
from core.solve_api import solve_json

ROOT=Path(__file__).resolve().parents[1]
IDS=("UNRESTRICTED_PRESSURE","REDUCED_PRESSURE","LEGACY_MINIMUM_SCALAR")

def generate():
    return json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/ws10_is_reference_project_inputs.mjs")],cwd=ROOT,text=True))

@pytest.fixture(scope="module")
def witnesses():
    return generate()

def verify_case(witnesses,index):
    w=witnesses[index];m=w["model"];p=w["plan"];assert w["id"]==IDS[index]
    assert m["metadata"]["environmental_load_basis"]["profile_id"]=="PROJECT_INPUT"
    assert len(set(w["held"]))==6 and "IS_INDUSTRIAL_PROJECT" in w["held"]
    if index<2:
        # Only this worked example's numeric observations; no generalized IS
        # speed/pressure computation, hazard, coefficients or floor applicability.
        v=D("47")*D("1.05");peak=D(".6")*v*v/1000;reduced=peak*D(".9")**3
        assert peak.quantize(D(".001"))==D("1.461") and reduced.quantize(D(".001"))==D("1.065")
        assert peak*D(".7")<reduced
        q=peak if index==0 else reduced;sign=1 if index==0 else -1
        f=float(q*D(".1683")*3)
        assert p["total_force_kN"]==pytest.approx([sign*f,0,0],rel=1e-12)
        expected=[-sign*f,0,0,0,0,sign*f*1.5]
        assert not environmental_wind_errors(m)
        stale=copy.deepcopy(m);stale["metadata"]["environmental_load_basis"].update(profile_id="IS_INDUSTRIAL_PROJECT",edition="IS875 Part3:2015 intent")
        assert environmental_wind_errors(stale)
        refs={"vendor_example_pressure_kPa":str(q),"printed_pressure_kPa":str(q.quantize(D(".001"))),"synthetic_projected_area_m2":.5049,"expected_applied_force_kN":sign*f}
        scope="PROJECT_INPUT_WIND_SCREENING_ONLY"
    else:
        # Historical *dynamic source* minimum scalar only: no spectrum/modal
        # calculation, no use as current industrial 2024 or project factor.
        weight=sum(map(D,["49.035","98.07","98.07"]))
        f=weight*D(".0275")
        assert f==D("6.7423125") and f.quantize(D(".0001"))==D("6.7423")
        assert p["mass_register"]["excluded_member_ids"]==["M0"]
        assert p["mass_register"]["total_mass_kg"]==pytest.approx(float(weight*1000)/m["analysis"]["gravity_m_s2"],rel=1e-12)
        assert p["total_force_kN"]==pytest.approx([0,0,float(f)],rel=1e-12)
        expected=[0,0,-float(f),-3*float(f),0,0]
        assert not environmental_seismic_errors(m)
        stale=copy.deepcopy(m);stale["metadata"]["environmental_load_basis"].update(profile_id="IS_INDUSTRIAL_PROJECT",edition="IS 1893 Part 4:2024")
        assert environmental_seismic_errors(stale), "legacy reference must not be relabelled current"
        assert "2015 historical witness only; not 2024" in m["metadata"]["environmental_load_basis"]["edition"]
        refs={"legacy_2015_total_weight_kN":str(weight),"legacy_scalar_reference_kN":str(f),"published_vendor_minimum_kN":"6.7423","ratio_numerator_discrepancy_quarantined":True,"current_2024_qualification":"HOLD"}
        scope="PROJECT_INPUT_STATIC_SEISMIC_SCREENING_ONLY"
    payload=json.loads(solve_json(json.dumps(m)));r=payload["result"]
    assert r["environmental_assessment"]["status"]==scope and r["analysis_status"]!="PASS"
    reaction=r["reactions"]["N0"]["ULS_combos"]["U_REF"]
    actual=[reaction[k] for k in ("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")]
    assert actual==pytest.approx(expected,rel=1e-9,abs=1e-8)
    assert r["equilibrium_by_combo"]["U_REF"]["status"]=="PASS"
    return payload,{"id":w["id"],**refs,"expected_base_reaction":expected,"actual_base_reaction":actual,"input_sha256":payload["input_sha256"],"held_profiles":w["held"],"scope":scope,"equilibrium":r["equilibrium_by_combo"]["U_REF"],"analysis_status":r["analysis_status"]}

@pytest.mark.parametrize("index",range(3),ids=IDS)
def test_source_reference_transfer_only(witnesses,index):
    verify_case(witnesses,index)
