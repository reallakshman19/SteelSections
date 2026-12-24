"""F02 raw parser must never convert indeterminate physical inputs silently."""
import copy
import json
from pathlib import Path
import pytest
from core.workbench_schema import ProjectModel, SupportAssembly
from core.workbench_raw_contract import raw_contract_errors
from core.solve_api import solve_json
from core.workbench_validation import validate_contract

FIXTURE=Path(__file__).parent/"fixtures/pipe-reactions/reviewed-wall-model.json"

def base():
    data=json.loads(FIXTURE.read_text())
    l=data["interface_loads"][0]
    l["id"]="MANUAL";l["actions_by_case"]={"D":l["actions_by_case"]["PCD_1c45cdcd_SUS"]}
    data["metadata"].pop("pipe_reaction_imports")
    data["load_combinations"]={"ULS":{"U":{"D":1}},"SLS":{"S":{"D":1}}}
    return data

MISSING=object()
@pytest.mark.parametrize("path,value",[
    (["supports",0,"restraint_6dof"],MISSING),
    (["supports",0,"restraint_6dof"],None),
    (["supports",0,"restraint_6dof"],[1,1,1,1,1,1]),
    (["code_basis"],MISSING),(["grade"],MISSING),(["grade"],"unknown"),
    (["units"],MISSING),(["axes"],MISSING),(["axes"],{"X":"vertical"}),
    (["interface_loads",0,"actions_by_case","D","FY"],True),
    (["interface_loads",0,"actions_by_case","D","FY"],"-8"),
    (["interface_loads",0,"actions_by_case","D","FY"],None),
    (["interface_loads",0,"action_reference"],MISSING),
    (["interface_loads",0,"eccentricity_xyz_m"],MISSING),
    (["interface_loads",0,"station_ratio"],"0.1"),
    (["load_combinations"],MISSING),
    (["load_combinations","ULS","U","D"],True),
    (["load_combinations","ULS","U","D"],"1"),
    (["supports",0,"spring_stiffness_6dof"],{"DX":True}),
    (["members",0,"xj_m"],"2"),
    (["members",0,"rotated_90"],"false"),
    (["analysis","elastic_modulus_mpa"],True),
    (["metadata","include_self_weight"],"false"),
    (["analysis","combinations_json"],'{"ULS":{"U":{"D":true}},"SLS":{"S":{"D":1}}}'),
])
def test_bad_raw_input_is_held_before_any_canonical_conversion(path,value):
    raw=base()
    node=raw
    for part in path[:-1]:node=node[part]
    if value is MISSING:del node[path[-1]]
    else:node[path[-1]]=value
    issue="$/" + "/".join(map(str,path))
    assert any(p.startswith(issue) for p,_ in raw_contract_errors(raw))
    with pytest.raises(ValueError,match="Raw workbench input HOLD"):ProjectModel.from_dict(raw)
    with pytest.raises(ValueError,match="Raw workbench input HOLD"):solve_json(json.dumps(raw))

def test_raw_valid_models_preserve_zero_and_explicit_null_zero_datum():
    raw=base()
    assert raw_contract_errors(raw)==[]
    assert validate_contract(ProjectModel.from_dict(raw))==[]
    raw["interface_loads"][0]["action_reference"]=None;raw["interface_loads"][0]["eccentricity_xyz_m"]=[0,0,0]
    raw["interface_loads"][0]["actions_by_case"]["D"]["FY"]=0
    assert raw_contract_errors(raw)==[]
    model=ProjectModel.from_dict(raw)
    assert model.interface_loads[0].actions_by_case["D"]["FY"]==0

def test_standalone_support_parser_holds_omitted_restraint():
    raw=base()["supports"][0];raw.pop("restraint_6dof")
    with pytest.raises(ValueError,match="six explicit Booleans"):SupportAssembly.from_dict(raw)
