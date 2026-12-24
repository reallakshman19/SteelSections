"""Public JRC building reference observations; artificial project-input load transfers only."""
from decimal import Decimal as D
from pathlib import Path
import copy,json,subprocess
import pytest
from core.environmental_wind_contract import environmental_wind_errors
from core.environmental_seismic_contract import environmental_seismic_errors
from core.solve_api import solve_json

ROOT=Path(__file__).resolve().parents[1]
IDS=("P33","P21","TOTAL_BASE_SHEAR","ONE_FRAME_EXPLICIT_STOREYS")

def generate():
    return json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/ws09_jrc_reference_project_inputs.mjs")],cwd=ROOT,text=True))

@pytest.fixture(scope="module")
def witnesses():
    return generate()

def verify_case(witnesses,index):
    w=witnesses[index];m=w["model"];p=w["plan"];assert w["id"]==IDS[index]
    refs={}
    if index<2:
        # Compute this public example's displayed intermediates independently.
        # Not an EN1991 calculator; no inferred wind speed, terrain or rack drag.
        v,I,printed= [("36.9",".15","1744.56"),("34.5",".17","1629.16")][index]
        pressure_pa=(1+7*D(I))*D(".5")*D("1.25")*D(v)**2
        delta=pressure_pa-D(printed)
        assert abs(delta)<D(".01")  # display comparison only, not solver tolerance
        f=float(pressure_pa/1000*D(".1683")*3)
        expected=[-f,0,0,0,0,1.5*f]
        assert p["total_force_kN"]==pytest.approx([f,0,0],rel=1e-12)
        assert not environmental_wind_errors(m)
        stale=copy.deepcopy(m);stale["metadata"]["environmental_load_basis"].update(profile_id="EUROCODE_PROJECT",edition="EN1991-1-4:2005 (intent)")
        assert environmental_wind_errors(stale)
        refs={"reference_pressure_pa_exact":str(pressure_pa),"printed_pressure_pa":printed,"display_difference_pa":str(delta),"synthetic_projected_area_m2":.5049,"reference_force_kN":f}
        scope="PROJECT_INPUT_WIND_SCREENING_ONLY"
    elif index==2:
        # Source printed whole-building scalar; not individual frame load.
        exact=D("3060")*D("1.04")*D(".85");f=float(exact)
        assert exact.quantize(D("1"))==D("2705")
        expected=[0,0,-f,-3*f,0,0]
        assert p["total_force_kN"]==pytest.approx([0,0,f],rel=1e-12)
        assert p["mass_register"]["total_mass_kg"]==3060000 and p["mass_register"]["excluded_member_ids"]==["M0"]
        assert not environmental_seismic_errors(m)
        stale=copy.deepcopy(m);stale["metadata"]["environmental_load_basis"].update(profile_id="EUROCODE_PROJECT",edition="EN1998-1 (intent)")
        assert environmental_seismic_errors(stale)
        refs={"whole_building_scalar_reference_kN":str(exact),"source_printed_kN":"2705","surrogate_application_height_m":3}
        scope="PROJECT_INPUT_STATIC_SEISMIC_SCREENING_ONLY"
    else:
        # Independent arithmetic on the six explicit printed storey forces, not
        # recalculation of the EC distribution, frame period or torsional scaling.
        loads=list(map(D,["27.9","55.8","83.7","111.6","139.5","167.5"]))
        total=sum(loads);moment=sum(f*D("2.9")*(i+1) for i,f in enumerate(loads))
        assert total==D("586.0") and moment==D("7364.55")
        expected=[-float(total),0,0,0,0,float(moment)]
        assert len(m["interface_loads"])==6 and "environmental_load_basis" not in m["metadata"]
        for i,row in enumerate(m["interface_loads"]):
            assert row["xyz_m"]==[0,float(D("2.9")*(i+1)),0] and row["actions_by_case"]["JRC_REF"]["FX"]==float(loads[i])
        refs={"one_frame_reference_sum_kN":str(total),"independent_surrogate_overturning_kNm":str(moment),"source_explicit_load_count":6}
        scope="GENERIC_EXPLICIT_POINT_ACTION_REFERENCE_ONLY"
    if index<3:
        assert m["metadata"]["environmental_load_basis"]["profile_id"]=="PROJECT_INPUT"
        assert len(set(w["held"]))==6
    payload=json.loads(solve_json(json.dumps(m)));r=payload["result"]
    if index<3:assert r["environmental_assessment"]["status"]==scope and r["analysis_status"]!="PASS"
    else:assert not r.get("environmental_assessment"),"generic point actions must not masquerade as code qualification"
    reaction=r["reactions"]["N0"]["ULS_combos"]["U_REF"]
    keys=("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")
    actual=[reaction[k] for k in keys]
    assert actual==pytest.approx(expected,rel=1e-9,abs=1e-8)
    assert r["equilibrium_by_combo"]["U_REF"]["status"]=="PASS"
    return payload,{"id":w["id"],**refs,"expected_base_reaction":expected,"actual_base_reaction":actual,"input_sha256":payload["input_sha256"],"held_profiles":w["held"],"scope":scope,"equilibrium":r["equilibrium_by_combo"]["U_REF"],"analysis_status":r["analysis_status"]}

@pytest.mark.parametrize("index",range(4),ids=IDS)
def test_source_reference_transfer_only(witnesses,index):
    verify_case(witnesses,index)
