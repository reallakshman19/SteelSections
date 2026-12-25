import json
from pathlib import Path
import pytest
from core.us_asce_wind import wind_pressure
from core.design_api import design_json
D=json.loads((Path(__file__).parents[1]/"data/us_asce_wind_benchmarks_r01.json").read_text())

@pytest.mark.parametrize("c",D["cases"])
def test_published_pressure(c):
    r=wind_pressure(**c["input"]);v=r["steps"][c["quantity"]]
    assert v==pytest.approx(c["independent_psf"],abs=1e-10)
    assert abs(v/c["expected_psf"]-1)<.0015
    assert not r["engineering_qualified"] and r["project_load_status"]=="NOT_EVALUATED"
    assert json.loads(design_json(json.dumps({"command":"us_asce_wind_check","input":c["input"]})))==r
    assert json.loads(design_json('{"command":"us_asce_wind_catalogue"}'))==D

@pytest.mark.parametrize("index,change",[(0,{"kd":.85}),(0,{"kzt":None}),(0,{"kzt":.8}),(0,{"speed":1e308}),(0,{"speed":0}),(0,{"speed":True}),(0,{"ke":float("nan")}),(2,{"kzt":1}),(3,{"kd":1.1}),(3,{"kvt":1.1}),(6,{"kvt":None}),(6,{"area":0}),(6,{"confirmed":False}),(6,{"source_reference":""})])
def test_reject_outside_scope(index,change):
    with pytest.raises(ValueError):
        wind_pressure(**{**D["cases"][index]["input"],**change})

def test_si_force_preview_and_directionality_once():
    c=D["cases"][6]["input"]
    r=wind_pressure(**{**c,"units":"SI","speed":50,"area":2})
    assert r["steps"]["velocity_pressure"]==pytest.approx(1532.5)
    assert r["steps"]["force_magnitude"]==pytest.approx(2*1532.5*.85*1.1*1.5)
    assert r["direction"]=="UPLIFT" and r["units"]["force"]=="N"
    h=wind_pressure(**{**D["cases"][3]["input"],"area":25})
    assert h["steps"]["velocity_pressure"]==pytest.approx(31.70304)
    assert h["steps"]["force_magnitude"]==pytest.approx(1280.01024)
    assert h["direction"]=="HORIZONTAL_DECLARED_DIRECTION_REQUIRED"
