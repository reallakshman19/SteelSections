"""Reserved imported absolute state solve boundary, no kernel/default changes."""
from dataclasses import replace
from copy import deepcopy
import json
from pathlib import Path
import pytest
from core.workbench_schema import ProjectModel, InterfaceLoad
from core.workbench_validation import validate_contract, ACTIONS

BASE=Path(__file__).resolve().parents[1]/"data/examples/T1_2Tier_Rack_BS5950.json"
A="PCD_1c45cdcd_SUS"
B="PCD_1c45cdcd_OPE1"
def model():
    # The exact reviewed synthetic original exporter fixture replaces the
    # previously unreceipted stand-in. Keep two states for the existing tests.
    raw=json.loads((BASE.parents[2]/"tests/fixtures/pipe-reactions/reviewed-wall-model.json").read_text())
    for l in raw["interface_loads"]:
        l["actions_by_case"].pop("PCD_1c45cdcd_HYD")
    for r in raw["metadata"]["pipe_reaction_imports"]:
        r["rows"]=[x for x in r["rows"] if x["sourceCase"]!="HYD"]
        for l in r["loadSnapshots"]:l["actions_by_case"].pop("PCD_1c45cdcd_HYD")
    raw["metadata"]["include_self_weight"]=True
    raw["load_combinations"]={"ULS":{"U1":{A:1.5,"D":1.2},"U2":{B:1.5,"D":1.2}},"SLS":{"S1":{A:1,"D":1},"S2":{B:1,"D":1}}}
    return ProjectModel.from_dict(raw)


def test_explicit_separate_cases_pass_and_existing_models_unchanged():
    m=model()
    assert validate_contract(m)==[]
    assert validate_contract(ProjectModel.from_dict(json.loads(BASE.read_text())))==[]
    off=replace(m,metadata={**m.metadata,"include_self_weight":False},load_combinations={"ULS":{"U1":{A:1},"U2":{B:1}},"SLS":{"S1":{A:1},"S2":{B:1}}})
    assert validate_contract(off)==[]

@pytest.mark.parametrize("combos,match",[
    (None,"explicit separate"),
    ({"ULS":{"U1":{A:1,B:1,"D":1}},"SLS":{"S1":{A:1,"D":1},"S2":{B:1,"D":1}}},"two absolute"),
    ({"ULS":{"U1":{A:1,"D":1}},"SLS":{"S1":{A:1,"D":1},"S2":{B:1,"D":1}}},"ULS combinations must"),
    ({"ULS":{"U1":{A:-1,"D":1},"U2":{B:1,"D":1}},"SLS":{"S1":{A:1,"D":1},"S2":{B:1,"D":1}}},"must be positive"),
    ({"ULS":{"U1":{A:1},"U2":{B:1,"D":1}},"SLS":{"S1":{A:1,"D":1},"S2":{B:1,"D":1}}},"one positive steel self-weight"),
])
def test_holds_incomplete_or_incorrect_absolute_combinations(combos,match):
    assert any(match in x for x in validate_contract(replace(model(),load_combinations=combos)))

def test_blank_component_and_missing_node_case_held_not_zero():
    m=model();l=m.interface_loads[0]
    partial=replace(l,actions_by_case={A:{"FY":-3},B:l.actions_by_case[B]})
    assert any("all six concurrent" in x for x in validate_contract(replace(m,interface_loads=(partial,))))
    absent=replace(l,id="PCD-fixture-N2",actions_by_case={A:l.actions_by_case[A]})
    assert any("common absolute case basis" in x for x in validate_contract(replace(m,interface_loads=(l,absent))))

def test_double_steel_weight_D_H_is_held():
    m=model();l=m.interface_loads[0]
    additional=replace(l,id="other",actions_by_case={"H":{"FY":-1}})
    combos={**m.load_combinations,"ULS":{"U1":{A:1,"D":1,"H":1},"U2":{B:1,"D":1}}}
    assert any("one positive steel self-weight" in x for x in validate_contract(replace(m,interface_loads=(l,additional),load_combinations=combos)))

def test_other_actions_must_be_separate_from_imported_source_record():
    m=model();l=m.interface_loads[0]
    extra=replace(l,actions_by_case={**l.actions_by_case,"D":{"FY":-3}})
    assert any("other actions need separate loads" in x for x in validate_contract(replace(m,interface_loads=(extra,))))
