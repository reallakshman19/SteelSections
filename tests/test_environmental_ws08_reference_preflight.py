"""FEMA P-1051 2016 §17.2: source arithmetic and scalar project-input transfer ONLY."""
from decimal import Decimal as D
import copy,json,subprocess
from pathlib import Path
import pytest
from core.environmental_seismic_contract import environmental_seismic_errors

ROOT=Path(__file__).resolve().parents[1]
SOURCE="https://www.wbdg.org/FFC/DHS/fema_p_1051_design_examples_2015.pdf#page=882"

CASE_ROWS=[(0,"36","3.5",".42",".171","6.2","Fx_kn"),(1,"432","3.25",".24",".185","79.9","Fz_kn")]

def generate():
    return json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/ws08_fema_reference_project_inputs.mjs")],cwd=ROOT,text=True))

@pytest.fixture(scope="module")
def reference_witnesses():
    return generate()

def verify_case(reference_witnesses,index,weight,system,period,printed_c,printed_v,axis):
    # Independent Decimal arithmetic for exactly the publicly documented inputs,
    # not a general code evaluator: the source gives a governing coefficient
    # and both other comparators for these two observations.
    w,r,t=D(weight),D(system),D(period)
    c=D(".4")/(r/D("1.5"))
    assert D(".0264")<c<D(".18")/(t*r/D("1.5"))
    exact_kip=c*w
    assert exact_kip.quantize(D(".1"))==D("6.2" if index==0 else "79.8")
    # Separate paper-rounding convention; do not relax our exact numeric test.
    assert (D(printed_c)*w).quantize(D(".1"))==D(printed_v)
    f=float(exact_kip*D("4.4482216152605"))
    witness=reference_witnesses[index];m=witness["model"];p=witness["plan"]
    assert m["metadata"]["environmental_load_basis"]["profile_id"]=="PROJECT_INPUT"
    assert len(witness["holds"])==6 and len(set(witness["holds"]))==6
    assert SOURCE in m["metadata"]["environmental_load_basis"]["authority_ref"]
    assert not environmental_seismic_errors(m)
    stale=copy.deepcopy(m);stale["metadata"]["environmental_load_basis"].update(profile_id="ASCE_7_16",edition="ASCE/SEI 7-16")
    assert environmental_seismic_errors(stale), "source-only relabel must not become an evaluated code profile"
    assert p["mass_register"]["excluded_member_ids"]==["M0"]
    assert p["mass_register"]["total_mass_kg"]==pytest.approx(float(w*D("4.4482216152605")*1000)/m["analysis"]["gravity_m_s2"],rel=1e-12)
    assert p["total_force_kN"][0 if index==0 else 2]==pytest.approx(f,rel=1e-12)
    from core.solve_api import solve_json
    payload=json.loads(solve_json(json.dumps(m)));result=payload["result"]
    assert result["environmental_assessment"]["status"]=="PROJECT_INPUT_STATIC_SEISMIC_SCREENING_ONLY"
    assert result["analysis_status"]!="PASS"
    reaction=result["reactions"]["N0"]["ULS_combos"]["U_REF"]
    assert reaction[axis]==pytest.approx(-f,abs=1e-8)
    assert result["equilibrium_by_combo"]["U_REF"]["status"]=="PASS"
    return payload,{"id":witness["id"],"exact_reference_kip":str(exact_kip),"printed_kip":printed_v,"exact_reference_kN":f,"actual_reaction_kN":reaction[axis],"input_sha256":payload["input_sha256"],"held_profiles":witness["holds"],"scope":result["environmental_assessment"]["status"],"equilibrium":result["equilibrium_by_combo"]["U_REF"]}

@pytest.mark.parametrize("index,weight,system,period,printed_c,printed_v,axis", CASE_ROWS)
def test_reference_scalar_transfer_not_elf_qualification(reference_witnesses,index,weight,system,period,printed_c,printed_v,axis):
    verify_case(reference_witnesses,index,weight,system,period,printed_c,printed_v,axis)
