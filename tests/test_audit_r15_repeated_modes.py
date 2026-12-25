"""Actual symmetric SHS cantilever and two valid eigenspace bases; no artificial stiffness perturbation."""
import math,numpy as np,pytest
from core import workbench_modal_3d as modal
from core.bs_sections import BS_SECTIONS
from test_workbench_shear_3d import setup,E
from test_workbench_modal_3d import config

def model():
    m=setup(point=(0.,2.,0.),load=(0,0,0,0,0,0)); m["members"][0]["section"]="SHS 100x100x8"
    m["supports"]=list(m["supports"]);m["supports"].append({"id":"SB","port_id":"B","xyz_m":[0.,2.,0.],"orientation":"floor_post","restraint_6dof":[False,True,False,False,True,False]})
    return m

def options(count,method):
    o=config(mode_count=count,modal_combination=method,formulation="euler_bernoulli",spectra={"X":[[0.,1.],[100.,1.]]});o["shear_areas"]={};return o

@pytest.mark.parametrize("count,method,expected",[(1,"CQC","HOLD_INCOMPLETE_REPEATED_MODE_CLUSTER"),(2,"SRSS","HOLD_BASIS_DEPENDENT_SRSS"),(2,"CQC","REVIEW_ONLY")])
def test_real_symmetric_frame_alternative_valid_bases(monkeypatch,count,method,expected):
    m=model();orig=modal.eigh
    r=[]
    for rotated in (False,True):
        def eigen(k,mass,**kw):
            vals,phi=orig(k,mass,**kw);assert len(vals)==2 and vals[0]==pytest.approx(vals[1],rel=1e-12)
            if rotated:phi=phi@np.array([[1.,-1.],[1.,1.]])/math.sqrt(2)
            # Verify both returned eigenbases are valid, not just shape-altered.
            np.testing.assert_allclose(k@phi,mass@phi@np.diag(vals),rtol=1e-9,atol=1e-9)
            np.testing.assert_allclose(phi.T@mass@phi,np.eye(2),atol=1e-12)
            return vals,phi
        monkeypatch.setattr(modal,"eigh",eigen);r.append(modal.solve_modal_3d(m,options(count,method)))
    assert all(v["spectrum_qualification"]==expected and v["legacy_result_unchanged"] for v in r)
    if count==1:
        assert all(not v["spectrum_directions"] and not v["mode_selection"]["cutoff_complete"] and v["participation"]["X"]["status"]==expected for v in r)
        assert r[1]["participation"]["X"]["cumulative_fraction"]==pytest.approx(.5)
    else:
        assert all(v["mode_selection"]["cutoff_complete"] and v["participation"]["X"]["cumulative_fraction"]==pytest.approx(1) for v in r)
        a,b=(v["spectrum_directions"]["X"] for v in r);flex=2**3/(3*E*BS_SECTIONS["SHS 100x100x8"].Ixx)
        if method=="CQC":
            for x in (a,b):
                assert x["base_shear_peak_kn"]==pytest.approx(1,abs=1e-10)
                assert x["node_peak_m_rad"]["B"][0]==pytest.approx(flex,rel=1e-9)
                assert x["node_peak_m_rad"]["B"][2]==pytest.approx(0,abs=1e-8)
        else:
            assert a["peak_qualification"]==b["peak_qualification"]=="DIAGNOSTIC_ONLY_BASIS_DEPENDENT_SRSS"
            assert b["base_shear_peak_kn"]==pytest.approx(1/math.sqrt(2))
            assert b["node_peak_m_rad"]["B"][2]==pytest.approx(flex/math.sqrt(2),rel=1e-9)
        assert all(x["modal_force_balance_max_kn"]<1e-7 and x["modal_moment_balance_max_knm"]<1e-7 for x in (a,b))

def test_separated_and_numerical_cluster_boundary():
    assert not modal.repeated_mode_clusters([1.,1.01,2.],1)
    assert modal.repeated_mode_clusters([1.,1.+5e-12,2.],1)[0]["cutoff_splits_cluster"]
    assert modal.repeated_mode_clusters([1.,1.,2.],2)[0]["cutoff_splits_cluster"] is False
    assert modal.peak([2,3],np.eye(2))==pytest.approx(math.sqrt(13))
