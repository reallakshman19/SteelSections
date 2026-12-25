"""Source coefficient witness from FEMA P-2192 V1 pp145–147 and signed FE replay."""
from dataclasses import replace
from pathlib import Path
import json,pytest
from core.us_asce_combinations import TYPES
from core.us_asce_seismic import EXCLUDED,generate_seismic_strength,assess_applied_seismic
from core.workbench_schema import ProjectModel
from core.solve_api import solve_json
from core.design_api import design_json
def inputs(**changes):
    basic={k:[] for k in TYPES};basic["D"]=[["D"]];basic["L"]=[["L"]]
    out=dict(active_case_ids=["D","L","Q+","Q-"],basic_patterns=basic,absent_types=[k for k in TYPES if not basic[k]],special_absent=list(EXCLUDED),
       confirmed=True,project_reference="FEMA P-2192-V1 §4.5.1.2–1.6 coefficient witness, printed pp145–147",
       horizontal_basis="RAW_QE_ORDINARY",horizontal_patterns=[["Q+"],["Q-"]],horizontal_reference="FEMA redundancy witness rho=1.0",
       vertical_basis="DERIVED_SDS_D",vertical_cases=[],vertical_reference="ASCE §12.4.2.2; FEMA SDS 1.10",sdc="D",
       rho=1.,sds=1.10,live_reduction=True,live_lo_psf=40.,garage_or_public_assembly=False,live_reference="FEMA residential Lo 40 psf")
    out.update(changes);return out

def subset(r,stage="ORDINARY_SEISMIC"):return [v["factors"] for v in r["rows"] if v["stage"]==stage]

def test_actual_published_fema_coefficient_witness():
    i=inputs();r=generate_seismic_strength(**i);assert r==json.loads(design_json(json.dumps({"command":"us_asce_seismic_generate","input":i})))
    assert r["vertical_D_multiplier"]==pytest.approx(.22);assert r["horizontal_multiplier"]==1
    assert r["ordinary_apply_eligible"] and not r["engineering_qualified"]
    rows=subset(r)
    for name in ["Q+","Q-"]:
        assert {"D":1.42,"L":.5,name:1.} in rows
        assert {"D":.68,name:1.} in rows
        assert {"D":1.42,name:1.} in rows
    assert all(not ({"Q+","Q-"}<=set(v)) for v in rows)
    assert all("Q+" not in v["factors"] and "Q-" not in v["factors"] for v in r["rows"] if v["stage"]=="BASIC_NON_SEISMIC")
    assert any("12.4.4" in x for x in r["warnings"])
    w=json.loads(design_json('{"command":"us_asce_seismic_witness"}'));assert all(x["exact_match"] for x in w["coefficient_controls"]) and w["vertical_match"] and w["horizontal_match"] and not w["engineering_qualified"]

@pytest.mark.parametrize("delta",[{"rho":None},{"rho":1.5},{"omega0":2.5},{"sds":None},{"sav":.5},{"vertical_cases":["L"]},{"horizontal_reference":""},{"live_lo_psf":101},{"garage_or_public_assembly":True},{"special_absent":[]},{"capacity_limited_required":True},{"horizontal_patterns":[["Q+"],["Q+"]]}])
def test_wrong_scope_refused(delta):
    with pytest.raises(ValueError):generate_seismic_strength(**inputs(**delta))

def test_explicit_ev_eh_no_double_factor_and_overstrength_preview_only():
    q=inputs(active_case_ids=["D","L","Eh+","Eh-","Ev"],horizontal_patterns=[["Eh+"],["Eh-"]],horizontal_basis="FACTORED_EH",rho=None,
        vertical_basis="EXPLICIT_DOWNWARD_EV",vertical_cases=["Ev"],sds=None,live_reduction=False,live_lo_psf=None,garage_or_public_assembly=None,live_reference=None)
    r=generate_seismic_strength(**q)
    assert {"D":1.2,"Eh+":1.,"Ev":1.,"L":1.} in subset(r)
    assert {"D":.9,"Eh+":1.,"Ev":-1.} in subset(r)
    with pytest.raises(ValueError):generate_seismic_strength(**{**q,"rho":1.3})
    b=inputs(horizontal_basis="RAW_QE_OVERSTRENGTH",rho=None,omega0=2.5,capacity_limited_required=False)
    r=generate_seismic_strength(**b)
    assert not r["ordinary_apply_eligible"]
    assert {"D":1.42,"L":.5,"Q+":2.5} in subset(r,"OVERSTRENGTH_OR_CAPACITY_LIMITED")
    with pytest.raises(ValueError):generate_seismic_strength(**{**b,"capacity_limited_required":True})

def test_other_source_branches_are_explicit_diagnostics():
    base=inputs()
    for basis,expected in (("FACTORED_EMH",1.0),("CAPACITY_LIMITED_ECL",1.0)):
        g=generate_seismic_strength(**{**base,"horizontal_basis":basis,"rho":None,"capacity_limited_required":basis=="CAPACITY_LIMITED_ECL"})
        assert g["horizontal_multiplier"]==expected and not g["ordinary_apply_eligible"]
        with pytest.raises(ValueError):generate_seismic_strength(**{**base,"horizontal_basis":basis,"rho":None,"omega0":2.5,"capacity_limited_required":basis=="CAPACITY_LIMITED_ECL"})
    g=generate_seismic_strength(**{**base,"vertical_basis":"DERIVED_SAV_D","sds":None,"sav":.8})
    assert g["vertical_D_multiplier"]==pytest.approx(.24)
    assert {"D":1.44,"L":.5,"Q+":1.} in subset(g)
    g=generate_seismic_strength(**{**base,"sdc":"B","vertical_basis":"SDC_B_ZERO","sds":None})
    assert {"D":1.2,"L":.5,"Q+":1.} in subset(g)
    assert {"D":.9,"Q+":1.} in subset(g)
    with pytest.raises(ValueError):generate_seismic_strength(**{**base,"vertical_basis":"SDC_B_ZERO","sds":None})
def test_wind_and_seismic_are_separate_and_snow_companion():
    i=inputs();i["basic_patterns"]["W"]=[["W+"]];i["basic_patterns"]["S"]=[["S"]];i["active_case_ids"]+=["W+","S"];i["absent_types"]=[k for k in TYPES if not i["basic_patterns"][k]]
    r=generate_seismic_strength(**i)
    assert any("W+" in row["factors"] for row in r["rows"] if row["stage"]=="BASIC_NON_SEISMIC")
    assert {"D":1.42,"L":.5,"Q+":1.,"S":.15} in subset(r)
    assert all("W+" not in a for a in subset(r))

def test_actual_native_combined_signed_loads_and_stale_guard():
    p=Path(__file__).parent/"fixtures/us-source-reference-cantilever.json";raw=json.loads(p.read_text());action=raw["interface_loads"][0]["actions_by_case"];action.update({"Q+":{"FZ":4.},"Q-":{"FZ":-4.}})
    raw["load_combinations"]["SLS"]={"SERVICE-QPLUS":{"D":1,"L":1,"Q+":1},"SERVICE-QMINUS":{"D":1,"L":1,"Q-":1}}
    model=ProjectModel.from_dict(raw);i=inputs();g=generate_seismic_strength(**i)
    model=replace(model,load_combinations={"ULS":g["combinations"],"SLS":model.load_combinations["SLS"]},
                  design_opts={**model.design_opts,"us_asce_seismic_receipt":{"input":i,"factors_sha256":g["factors_sha256"]}})
    env=json.loads(solve_json(model.to_json()));r=env["result"]
    assert env["clause_registry"]["asce_seismic_factor_receipt"]["status"]=="EXACT_ORDINARY_SEISMIC_FACTOR_REPLAY"
    for row in g["rows"]:
        f=row["factors"];actual=r["reactions"]["A"]["ULS_combos"][row["case_id"]]
        vertical=10*f.get("D",0)+20*f.get("L",0);hz=-4*f.get("Q+",0)+4*f.get("Q-",0)
        assert actual["Fy_kn"]==pytest.approx(vertical,abs=1e-6)
        assert actual["Fz_kn"]==pytest.approx(hz,abs=1e-6)
        assert abs(actual["Mz_knm"])==pytest.approx(2*abs(vertical),abs=1e-5)
        assert abs(actual["My_knm"])==pytest.approx(2*abs(hz),abs=1e-5)
    assert all(c["status"]=="PASS" for c in r["equilibrium_by_combo"].values())
    change=replace(model,load_combinations={**model.load_combinations,"ULS":{**g["combinations"],"EXTRA":{"D":2}}})
    assert assess_applied_seismic(change)["status"]=="STALE_ASCE_SEISMIC_FACTOR_REFERENCE"
