"""Frozen independent OpenSees industrial-style reference, plus nonlinear statics."""
from pathlib import Path
import json
import numpy as np
import pytest
from core.workbench_shear_3d import solve_spatial_shear
from core.workbench_corot_3d import solve_corotational_3d
from core.workbench_modal_3d import solve_modal_3d
fixtures=json.loads((Path(__file__).parent/"fixtures/roadmap-industrial-reference.json").read_text())

@pytest.mark.parametrize("fixture",fixtures,ids=[f["model"]["project_id"] for f in fixtures])
def test_independent_spatial_industrial(fixture):
    m,o,ref=(fixture[k] for k in ("model","options","opensees"));r=solve_spatial_shear(m,o)
    for k,field in [("nodes","node_displacements_m_rad"),("reactions","support_reactions_kn_knm"),("member_actions","member_actions")]:
        val=r[field]
        if k=="member_actions":val={name:v["local_end_actions"] for name,v in val.items()}
        for n,v in ref[k].items():assert val[n]==pytest.approx(v,abs=1e-6)
    assert r["equilibrium"]["status"]=="PASS"
    if any(any(x["releases_j"]) for x in m["members"]):
        with pytest.raises(ValueError,match="releases"):solve_corotational_3d(m,{**o,"method":"corotational_3d"})
    else:
        r=solve_corotational_3d(m,{**o,"method":"corotational_3d","subdivisions":1})
        assert r["equilibrium"]["status"]=="PASS"
        assert max(abs(v) for v in r["equilibrium"]["residual_fx_fy_fz_mx_my_mz"])<1e-6
    if "modal_reference_hz" in fixture:
        opt={**o,"method":"modal_spectrum_3d","modal":{"include_steel_mass":False,"additional_masses":{"E":300.,"F":300.,"G":300.,"H":300.,"J":1500.},"source":"Synthetic reviewed equipment mass","mode_count":6,"damping_ratio":.05,"modal_combination":"CQC","directional_combination":"SRSS","spectra":{"X":[[0,2],[100,2]],"Z":[[0,2],[100,2]]}}}
        modal=solve_modal_3d(m,opt)
        assert [v["frequency_hz"] for v in modal["modes"]]==pytest.approx(fixture["modal_reference_hz"],rel=1e-6)
        assert modal["participation"]["Y"]["status"]=="HOLD_INSUFFICIENT_MASS" # unrequested vertical direction not qualified
