"""Independent audit F01 regression: provenance is not equilibrium."""
import copy
import json
from pathlib import Path
import pytest
from core.workbench_schema import ProjectModel
from core.workbench_validation import validate_contract

FIXTURE=Path(__file__).parent/"fixtures/pipe-reactions/reviewed-wall-model.json"
CASE="PCD_1c45cdcd_SUS"

def model():
    return json.loads(FIXTURE.read_text())

def errors(raw):
    return validate_contract(ProjectModel.from_dict(raw))

def test_valid_original_has_exact_source_actions():
    raw=model()
    assert errors(raw)==[]
    assert raw["interface_loads"][0]["actions_by_case"][CASE]["FY"]==pytest.approx(-0.5666792181749885)
    from core.workbench_solver import solve_workbench_v2
    solved=solve_workbench_v2(ProjectModel.from_dict(raw))
    assert all(x["status"]=="PASS" for x in solved["equilibrium_by_combo"].values())

@pytest.mark.parametrize("change",["copy","vector","offset","datum","target","no_history","duplicate_receipt","edited_receipt","raw_vector","case_name","source_digest","source_status","target_moment","missing_row","wrong_sha"])
def test_source_custody_held(change):
    raw=model()
    load=raw["interface_loads"][0]
    rec=raw["metadata"]["pipe_reaction_imports"][0]
    if change=="copy":
        clone=copy.deepcopy(load);clone["id"]+="~LOAD";raw["interface_loads"].append(clone)
    elif change=="vector":load["actions_by_case"][CASE]["FY"]*=2
    elif change=="offset":load["eccentricity_xyz_m"][0]+=.001
    elif change=="datum":load["action_reference"]="target"
    elif change=="target":load["target_id"]="other"
    elif change=="no_history":del raw["metadata"]["pipe_reaction_imports"]
    elif change=="duplicate_receipt":raw["metadata"]["pipe_reaction_imports"].append(copy.deepcopy(rec))
    elif change=="edited_receipt":
        load["actions_by_case"][CASE]["FY"]*=2
        rec["loadSnapshots"][0]=copy.deepcopy(load)
    elif change=="raw_vector":rec["rows"][0]["rawSupportOnPipe_N_Nmm"][2]*=2
    elif change=="case_name":rec["rows"][0]["sourceCase"]="EXP"
    elif change=="source_digest":rec["source"]["sha256"]="invalid"
    elif change=="source_status":rec["rows"][0]["sourceStatus"]="STALE"
    elif change=="target_moment":rec["rows"][0]["targetMoment_kNm"][0]*=2
    elif change=="missing_row":rec["rows"].pop()
    elif change=="wrong_sha":rec["source"]["exportFreshness"]="STALE"
    assert any("Pipe source custody" in x for x in errors(raw))

def test_deleted_load_retains_history_without_live_reuse_and_ordinary_load_is_independent():
    raw=model();raw["interface_loads"]=[];raw["load_combinations"]=None
    assert errors(raw)==[]
    manual=copy.deepcopy(model()["interface_loads"][0])
    manual["id"]="TEST-MANUAL";manual["actions_by_case"]={"D":manual["actions_by_case"][CASE]}
    raw["interface_loads"]=[manual]
    assert errors(raw)==[]

def test_active_file_digest_collision_fails_even_if_short_job_fingerprint_matches():
    raw=model();rec=copy.deepcopy(raw["metadata"]["pipe_reaction_imports"][0]);load=copy.deepcopy(raw["interface_loads"][0])
    load["id"]+="~OTHER";rec["loadSnapshots"]=[load];rec["source"]["sha256"]="f"*64
    for row in rec["rows"]:row["loadId"]=load["id"];row["node"]="N2"
    raw["interface_loads"].append(load);raw["metadata"]["pipe_reaction_imports"].append(rec)
    assert any("multiple active source file digests" in x for x in errors(raw))

def test_hypothetical_study_is_distinct_and_may_be_edited_without_source_claim():
    raw=json.loads((FIXTURE.parent/"hypothetical-wall-model.json").read_text())
    assert errors(raw)==[]
    raw["interface_loads"][0]["actions_by_case"]["HYP_"+CASE]["FY"]*=2
    assert errors(raw)==[]
    mixed=copy.deepcopy(raw);mixed["interface_loads"].append(model()["interface_loads"][0])
    assert any("do not mix" in x for x in errors(mixed))
    wrong=copy.deepcopy(raw);wrong["load_combinations"]["ULS"]["ULS_"+CASE]["HYP_PCD_1c45cdcd_OPE1"]=1
    assert any("separate positive" in x for x in errors(wrong))
    unmarked=copy.deepcopy(raw);del unmarked["metadata"]["pipe_hypothetical_scenario"]
    assert any("separate named study" in x for x in errors(unmarked))

def test_actual_native_solve_api_rejects_unreviewed_copy():
    from core.solve_api import solve_json
    raw=model()
    clone=copy.deepcopy(raw["interface_loads"][0]);clone["id"]+="~LOAD";raw["interface_loads"].append(clone)
    with pytest.raises(ValueError,match="Pipe source custody"):
        solve_json(json.dumps(raw))

def test_native_audit_envelope_labels_hypothetical_and_actual_separately():
    from core.solve_api import solve_json
    first=json.loads(solve_json(json.dumps(model())))
    assert first["source_action_custody"]["status"]=="RECONCILED_ACTIVE_SOURCE_ACTIONS"
    raw=json.loads((FIXTURE.parent/"hypothetical-wall-model.json").read_text())
    second=json.loads(solve_json(json.dumps(raw)))
    assert second["source_action_custody"]["status"]=="HYPOTHETICAL_NOT_VERIFIED_SOURCE"
    assert second["result"]["equilibrium_by_combo"]==first["result"]["equilibrium_by_combo"]
