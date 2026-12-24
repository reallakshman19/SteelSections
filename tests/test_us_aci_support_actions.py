import json
from pathlib import Path
import pytest
from core.solve_api import solve_json
from core.us_aci_support_actions import isolated_group_action
BASE=Path(__file__).parent/"fixtures/us-g2-major-control.json"
def actual_reaction(actions):
    raw=json.loads(BASE.read_text());raw["interface_loads"][0].update(target_type="port",target_id="A",xyz_m=[0.,0.,0.],actions_by_case={"L":actions})
    result=json.loads(solve_json(json.dumps(raw)))["result"]
    assert all(x["status"]=="PASS" for x in result["equilibrium_by_combo"].values())
    return result["reactions"]["A"]["ULS_combos"]["G2-ULS"]
@pytest.mark.parametrize("mode,axis,value,edge,expected",[("TENSION","FY",10,"+X",10),("SHEAR","FX",8,"+X",8),("SHEAR","FZ",-8,"-Z",8)])
def test_actual_concurrent_signed_reaction_transfer(mode,axis,value,edge,expected):
    r=actual_reaction({axis:value});a=isolated_group_action(r,mode=mode,edge_direction=edge,confirmed_sole_concentric_path=True)
    assert a["anchor_group_demand_kn"]==pytest.approx(expected) and not a["engineering_qualified"]
@pytest.mark.parametrize("mode,actions,edge",[("TENSION",{"FY":-10},"+X"),("TENSION",{"FY":10,"FX":1},"+X"),("SHEAR",{"FX":-8},"+X"),("SHEAR",{"FX":8,"FZ":1},"+X"),("SHEAR",{"FX":8,"FY":-1},"+X"),("SHEAR",{"FX":8,"MZ":1},"+X")])
def test_actual_signed_reaction_refuses_wrong_or_combined_scope(mode,actions,edge):
    r=actual_reaction(actions)
    with pytest.raises(ValueError):isolated_group_action(r,mode=mode,edge_direction=edge,confirmed_sole_concentric_path=True)
