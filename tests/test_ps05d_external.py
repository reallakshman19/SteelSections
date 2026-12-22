"""Exercise comparison transport using actual native deck results, not STAAD claims."""
import csv,json
import pytest
from ps05b_frame_reference import fixtures
from ps05c_end_reference import run as native_run
from scripts.compare_external_actions import compare,flatten
TOL={"kN":1e-7,"kNm":1e-7,"m":1e-7,"rad":1e-7}
@pytest.fixture(scope="module")
def actions(tmp_path_factory):
    p=tmp_path_factory.mktemp("actual-native")
    native_run(p)
    return p
def native_rows(ref):
    rows=[]
    for c,o in ref["expected_independent"].items():
        n=o["name"];actual=ref["pynite"]
        native={"expected_independent":{c:{
            "reactions":{node:[(pack["ULS_combos"]|pack["SLS_combos"])[n][k] for k in ("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")] for node,pack in actual["reactions"].items()},
            "displacements_m_rad":actual["displacements"][n],"member_end_actions_local":actual["end_actions"][n]}},
            "node_ids":ref["node_ids"],"member_ids":ref["member_ids"]}
        rows.extend([*k,v] for k,v in flatten(native).items())
    return rows
def write(p,rows):
    with p.open("w",newline="") as f:
        w=csv.writer(f);w.writerow(["kind","case","id","end","component","value"]);w.writerows(rows)
def test_actual_normalized_native(actions,tmp_path):
    for f in sorted(actions.glob("[0-9]*.json")):
        ref=json.loads(f.read_text());p=tmp_path/(f.stem+".csv");write(p,native_rows(ref))
        assert compare(ref,p,TOL,1e-7)["status"]=="PASS"
@pytest.mark.parametrize("fault",["sign","missing","extra","duplicate","nonfinite","unit","end"])
def test_falsifiers(actions,tmp_path,fault):
    ref=json.loads(next(actions.glob("[0-9]*.json")).read_text());rows=native_rows(ref)
    i=next(i for i,r in enumerate(rows) if r[0]=="member_end" and abs(r[-1])>1.)
    if fault=="sign":rows[i][-1]*=-1
    elif fault=="missing":rows.pop(i)
    elif fault=="extra":rows.append(["reaction","999","999","","FX",1])
    elif fault=="duplicate":rows.append(rows[i][:])
    elif fault=="nonfinite":rows[i][-1]=float("nan")
    elif fault=="unit":rows[i][-1]*=1000
    else:rows[i][3]="unknown"
    p=tmp_path/"modified-native.csv";write(p,rows)
    if fault in ("duplicate","nonfinite"):
        with pytest.raises(ValueError):compare(ref,p,TOL,1e-7)
    else:assert compare(ref,p,TOL,1e-7)["status"]=="FAIL"
