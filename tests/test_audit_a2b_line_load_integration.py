"""Native schema, case coverage, workbench linear FEA and STAAD source transfer."""
import copy,json,math
from pathlib import Path
import numpy as np
import pytest
from core.workbench_schema import ProjectModel,compute_model_hashes
from core.solve_api import solve_json
from core.staad_export import export_staad
from staad_reference_parser import parse_std,compare_parsed

def model(a=0,b=1,w0=(0,-4,0),w1=(0,-4,0),axes="global"):
    r=json.loads((Path(__file__).parent/"fixtures/shear-frame-cantilever.json").read_text())["model"]
    r["interface_loads"]=[];r["load_combinations"]={"ULS":{"U":{"L":1}},"SLS":{"S":{"L":1}}}
    r["metadata"]["include_self_weight"]=False
    r["member_line_loads"]=[{"id":"DL1","member_id":"M","start_ratio":a,"end_ratio":b,"axes":axes,
        "actions_by_case":{"L":{"start_kn_m":list(w0),"end_kn_m":list(w1)}}}]
    return r

@pytest.mark.parametrize("a,b,w0,w1",[(0,1,-4,-4),(.25,.75,-4,-4),(.25,.75,-2,-6),(0,1,-4,4)])
def test_solved_workbench_and_native_export(a,b,w0,w1):
    raw=model(a,b,(0,w0,0),(0,w1,0))
    ans=json.loads(solve_json(json.dumps(raw)));r=ans["result"]
    member=raw["members"][0];L=math.dist([member[k+"i_m"] for k in "xyz"],[member[k+"j_m"] for k in "xyz"])
    x0,x1=L*a,L*b;mid=(x0+x1)/2;wm=(w0+w1)/2
    F=(x1-x0)*(w0+4*wm+w1)/6;M=(x1-x0)*(x0*w0+4*mid*wm+x1*w1)/6
    assert r["reactions"]["A"]["ULS_combos"]["U"]["Fy_kn"]==pytest.approx(-F,abs=1e-8)
    assert r["reactions"]["A"]["ULS_combos"]["U"]["Mz_knm"]==pytest.approx(-M,abs=1e-8)
    assert r["equilibrium_by_combo"]["U"]["status"]=="PASS"
    assert r["load_case_coverage"]["status"]=="PASS"
    ex=export_staad(raw);m=ex["mapping"];p=parse_std(ex["std_text"])
    source=m["member_line_loads"][0]
    np.testing.assert_allclose(source["force_kN"],[0,F,0],atol=1e-10)
    assert source["moment_kNm"][2]==pytest.approx(M,abs=1e-10)
    assert " TRAP GY " in ex["std_text"] if w0!=w1 else " UNI GY " in ex["std_text"]
    assert " CON " not in ex["std_text"]
    compare_parsed(ex,ans)

def test_load_only_hash_and_legacy_omission():
    raw=model();old=copy.deepcopy(raw);old.pop("member_line_loads")
    a=compute_model_hashes(ProjectModel.from_dict(raw));b=compute_model_hashes(ProjectModel.from_dict(old))
    assert a["geometry_sha256"]==b["geometry_sha256"] and a["stiffness_sha256"]==b["stiffness_sha256"]
    assert a["load_sha256"]!=b["load_sha256"] and a["canonical_sha256"]!=b["canonical_sha256"]
    assert "member_line_loads" not in ProjectModel.from_dict(old).to_dict()
    assert ProjectModel.from_dict(ProjectModel.from_dict(raw).to_dict())==ProjectModel.from_dict(raw)

def test_unsupported_optional_and_invalid_record_blocks_not_drops():
    from core.workbench_shear_3d import solve_spatial_shear
    raw=model()
    with pytest.raises(ValueError,match="Member line loads"):solve_spatial_shear(raw,{"method":"linear_shear_3d","combination":"U"})
    raw["member_line_loads"][0]["actions_by_case"]["L"]["start_kn_m"][1]="-4"
    with pytest.raises(ValueError,match="Line load"):ProjectModel.from_dict(raw)


def test_actual_rotated_oblique_local_source_and_export():
    raw=model(.2,.8,(1,-4,2),(-2,-6,-1),"local")
    member=raw["members"][0];a=(2,1,3);b=(5,1,7)
    for j,p in enumerate(raw["joint_ports"]):
        if p["id"]=="A":p["xyz_m"]=list(a)
        if p["id"]=="B":p["xyz_m"]=list(b)
    for s in raw["supports"]:
        if s["port_id"]=="A":s["xyz_m"]=list(a)
    for k,x,y in zip("xyz",a,b):
        member[k+"i_m"]=x;member[k+"j_m"]=y
    member["rotation_deg"]=30.
    ans=json.loads(solve_json(json.dumps(raw)));r=ans["result"];ex=export_staad(raw)
    # Independent rotate global horizontal axes 30 degrees about oblique x.
    ux=np.array([.6,0,.8]);uy=np.array([0,1.,0]);uz=np.cross(ux,uy)
    R=np.column_stack((ux,math.cos(math.pi/6)*uy+math.sin(math.pi/6)*uz,-math.sin(math.pi/6)*uy+math.cos(math.pi/6)*uz))
    w0=R@[1,-4,2];w1=R@[-2,-6,-1];wm=(w0+w1)/2
    F=3*(w0+4*wm+w1)/6
    M=3*(np.cross(ux,w0)+4*np.cross(2.5*ux,wm)+np.cross(4*ux,w1))/6
    actual=r["reactions"]["A"]["ULS_combos"]["U"]
    np.testing.assert_allclose([actual[x] for x in ("Fx_kn","Fy_kn","Fz_kn")],-F,atol=1e-8)
    np.testing.assert_allclose([actual[x] for x in ("Mx_knm","My_knm","Mz_knm")],-M,atol=1e-8)
    assert r["equilibrium_by_combo"]["U"]["status"]=="PASS"
    compare_parsed(ex,ans)


def test_live_case_not_automatically_mapped_and_preserves_raw_line():
    raw=model();raw["load_combinations"]={}
    ans=json.loads(solve_json(json.dumps(raw)));r=ans["result"]
    assert r["load_case_coverage"]["omitted_from_all"]==["L"]
    ex=export_staad(raw)
    assert ex["mapping"]["member_line_loads"][0]["case"]=="L"
    assert ex["mapping"]["reconciliation"]["comparison_eligible"] is False


def test_array_native_geometry_guard_holds_changed_axis():
    from dataclasses import replace
    from core.workbench_arrays import _validate_line_load_geometry_edit
    m=ProjectModel.from_dict(model());changed=replace(m.members[0],xj_m=m.members[0].xj_m+1.)
    with pytest.raises(ValueError,match="review line load"):
        _validate_line_load_geometry_edit(m,[changed])
    moved=replace(m.members[0],xi_m=m.members[0].xi_m+1.,xj_m=m.members[0].xj_m+1.)
    _validate_line_load_geometry_edit(m,[moved])
