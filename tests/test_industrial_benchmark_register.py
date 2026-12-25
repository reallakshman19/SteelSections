"""Every bundled industrial recipe runs unchanged against frozen evidence."""
import copy,json,math,pytest
from core.design_api import design_json
from core.industrial_benchmark_register import catalogue,model_download

def test_full_register_projection_and_all_recipes():
    cat=catalogue();assert len(cat["cases"])==2
    for c in cat["cases"]:
        raw=model_download(c["id"]);m=json.loads(raw["model_json"]);before=copy.deepcopy(m)
        assert raw["sha256"]==c["model_sha256"] and not m["foundations"]
        assert all(not s["foundation_id"] for s in m["supports"])
        for p in c["recipes"]:
            got=json.loads(design_json(json.dumps({"command":p["command"],"workbench":m,"options":p["options"]})))
            exp=p["expected"];tol=exp["tolerance_relative"]
            if p["command"]=="workbench_spatial_stability_preflight":
                assert not got["solved"] and not got["engineering_qualified"]
                assert got["status"]==exp["status"]
                assert got["initial_screen"]["elastic_load_factor"]==pytest.approx(exp["initial_load_factor"],rel=tol)
            else:
                assert got["spectrum_qualification"]==exp["status"]
                assert got["mass"]["total_kg"]==pytest.approx(exp["mass_kg"],rel=tol)
                assert got["modes"][0]["frequency_hz"]==pytest.approx(exp["first_frequency_hz"],rel=tol)
                for axis,v in exp["participation_fraction"].items():assert got["participation"][axis]["cumulative_fraction"]==pytest.approx(v,rel=tol)
            assert m==before
    with pytest.raises(ValueError):model_download("../unknown")
