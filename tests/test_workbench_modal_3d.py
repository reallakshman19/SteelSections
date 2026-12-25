"""Reference modal and spectrum tests (no assumed hazard or code factors)."""
import copy,math
import numpy as np
import pytest
from core.workbench_modal_3d import solve_modal_3d,cqc,peak
from test_workbench_shear_3d import setup,opts,E,G,SEC,AY,AZ

def tip_model():
    m=setup(load=(0,0,0,0,0,0))
    # Only UY and RZ active at tip; rotational inertia absent, statically
    # condense RZ to exact tip flexibility of Timoshenko cantilever.
    m["supports"]=list(m["supports"])+[{"id":"SB","port_id":"B","xyz_m":[2.,0.,0.],"orientation":"floor_post","restraint_6dof":[True,False,True,True,True,False]}]
    return m

def config(**kw):
    o=opts("modal_spectrum_3d");o["subdivisions"]=1
    o["modal"]={"include_steel_mass":False,"additional_masses":{"B":1000.},"source":"Analytic synthetic mass and spectrum","mode_count":3,"damping_ratio":.05,"modal_combination":"CQC","directional_combination":"SRSS","participation_target":.9,"spectra":{"Y":[[0.,2.],[100.,2.]]},**kw}
    return o

def test_single_mass_frequency_and_spectral_response():
    r=solve_modal_3d(tip_model(),config());flex=2**3/(3*E*SEC.Ixx)+2/(G*AY)
    omega=math.sqrt(1/flex) # 1000 kg = 1 kN s²/m
    assert r["modes"][0]["frequency_hz"]==pytest.approx(omega/(2*math.pi),rel=1e-10)
    assert len(r["modes"])==1 and r["participation"]["Y"]["cumulative_fraction"]==pytest.approx(1.)
    spec=r["spectrum_directions"]["Y"]
    assert spec["base_shear_peak_kn"]==pytest.approx(2.)
    assert spec["node_peak_m_rad"]["B"][1]==pytest.approx(2*flex)
    assert spec["support_peak_kn_knm"]["SA"][1]==pytest.approx(2.)
    assert spec["support_peak_kn_knm"]["SA"][5]==pytest.approx(4.)
    assert spec["modal_force_balance_max_kn"]<1e-7
    assert spec["modal_moment_balance_max_knm"]<1e-7

def test_cqc_equal_and_widely_separated_modes():
    rho=cqc([10,10,.001,1000],.05)
    assert rho[0,1]==pytest.approx(1.)
    assert rho[2,3]<1e-8
    assert peak([2.,3.],cqc([10,10],.05))==pytest.approx(5.)
    assert peak([2.,3.],np.eye(2))==pytest.approx(math.sqrt(13))

def test_modal_mass_refusals_and_spectrum_coverage():
    for o in (config(additional_masses={"invalid":10}),config(additional_masses={}),config(spectra={"Y":[[10,2],[20,2]]}),config(spectra={"Y":[[1,2],[0,2]]})):
        with pytest.raises(ValueError):solve_modal_3d(tip_model(),o)

def test_spatial_participation_and_directionality():
    from shear_3d_external_reference import fixture
    m,o=fixture();o["method"]="modal_spectrum_3d";o["subdivisions"]=2
    o["modal"]={"include_steel_mass":True,"additional_masses":{"B":350.,"C":400.,"E":500.},"source":"Synthetic reviewed test register","mode_count":60,"damping_ratio":.05,"modal_combination":"CQC","directional_combination":"100/30","participation_target":.9,
      "spectra":{"X":[[0,2],[100,2]],"Z":[[0,3],[100,3]]}}
    r=solve_modal_3d(m,o);assert r["mass_orthogonality_max_error"]<1e-8
    assert r["participation"]["X"]["cumulative_fraction"]==pytest.approx(1.,abs=1e-8)
    assert r["participation"]["Z"]["cumulative_fraction"]==pytest.approx(1.,abs=1e-8)
    a=np.array(r["spectrum_directions"]["X"]["node_peak_m_rad"]["E"]);b=np.array(r["spectrum_directions"]["Z"]["node_peak_m_rad"]["E"])
    assert r["directional_peak"]["node_peak_m_rad"]["E"]==pytest.approx(np.maximum(a+.3*b,b+.3*a))
    assert r["spectrum_qualification"]=="REVIEW_ONLY"
    assert all(v["modal_moment_balance_max_knm"]<1e-7 for v in r["spectrum_directions"].values())
    o["modal"]["mode_count"]=1
    r=solve_modal_3d(m,o);assert r["spectrum_qualification"]=="HOLD_INSUFFICIENT_PARTICIPATION"
