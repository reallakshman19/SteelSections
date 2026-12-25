"""Regression for industrial frame stability diagnostic; no solver defaults altered."""
import copy,json
import pytest
from industrial_source_preflight import run,projection,ROOT,SOURCES
from core.workbench_corot_joints_3d import PIN_METHOD,solve_corotational_joints_3d

def test_source_frames_full_and_axial_diagnostic(tmp_path):
    cases=run(tmp_path)
    assert len(cases)==8
    assert all(len(c["meshes"])==3 for c in cases)
    expected={
        (SOURCES[0],"U1"):(.91933,4.63813,"HOLD"),
        (SOURCES[0],"U2"):(1.07255,5.31937,"REVIEW"),
        (SOURCES[0],"S1"):(1.28706,6.49339,"REVIEW"),
        (SOURCES[0],"S2"):(2.10584,9.87379,"REVIEW"),
        (SOURCES[1],"U1"):(.44275,10.95838,"HOLD"),
        (SOURCES[1],"U2"):(.45916,53.65990,"HOLD"),
        (SOURCES[1],"S1"):(.61985,15.32987,"HOLD"),
        (SOURCES[1],"S2"):(.92981,102.99084,"HOLD"),
    }
    for c in cases:
        a,b,status=expected[c["source"],c["combination"]]
        r=c["meshes"][-1]
        assert r["initial_screen"]["elastic_load_factor"]==pytest.approx(a,rel=.0001)
        assert r["axial_only_diagnostic"]["elastic_load_factor"]==pytest.approx(b,rel=.0001)
        assert r["status"]==status
        assert r["initial_screen"]["elastic_load_factor"]==pytest.approx(c["meshes"][0]["initial_screen"]["elastic_load_factor"],rel=.001)

def test_preflight_does_not_solve_or_strip_foundations():
    source=json.loads((ROOT/"data/examples"/SOURCES[0]).read_bytes())
    before=copy.deepcopy(source)
    opt={"method":PIN_METHOD,"combination":"U1","subdivisions":1}
    with pytest.raises(ValueError):solve_corotational_joints_3d(source,opt,preflight_only=True)
    assert source==before
    model,_=projection(source);before=copy.deepcopy(model)
    pre=solve_corotational_joints_3d(model,opt,preflight_only=True)
    assert pre["status"]=="HOLD" and model==before and not pre["solved"]
    with pytest.raises(ValueError,match="buckling estimate"):
        solve_corotational_joints_3d(model,opt)
    assert model==before

def test_design_api_returns_non_solve_preflight():
    from core.design_api import design_json
    model,_=projection(json.loads((ROOT/"data/examples"/SOURCES[0]).read_bytes()))
    r=json.loads(design_json(json.dumps({"command":"workbench_spatial_stability_preflight","workbench":model,
                    "options":{"method":"spatial_stability_preflight","combination":"U1","subdivisions":1}})))
    assert r["status"]=="HOLD" and r["method"]==PIN_METHOD
    assert r["schema"]=="steel-sections/spatial-stability-preflight/v1"
    assert not r["solved"] and "node_displacements_m_rad" not in r
