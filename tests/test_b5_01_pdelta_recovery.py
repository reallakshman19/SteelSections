"""Independently reproduce the B5-01 failure class on a synthetic public Bentley model.
No private model or proprietary section rows are used. Keep the physical equilibrium falsifier.
"""
from dataclasses import replace
import math
import numpy as np
import pytest
from core.workbench_schema import ProjectModel
from core.member_deflection import pdelta_element_translation
from core.workbench_shear_frame import solve_shear_frame
import core.workbench_solver as ws

from b5_public_benchmark import public_b5_model
RAW=public_b5_model()
H=0.400339945373445
P=133.446648457815
REF_X_M=1.14538*.0254
REF_M=61.36*4.4482216152605*.0254


def test_public_benchmark_endpoint_recovery_and_unchanged_physical_falsifier(monkeypatch):
    witness={}
    original=ws.frame_peak_translation
    def read(fe,combos):
        c=next(iter(combos))
        sub=next(iter(fe.members["M1"].sub_members.values()))
        L=sub.L()
        d=sub.d(c).ravel()
        sub.deflection("dx",0,c)
        witness["raw_linear_segment_m"]=-float(sub.SegmentsZ[0].deflection(L))
        witness["raw_pynite_pdelta_m"]=-float(sub.SegmentsZ[0].deflection(L,True))
        witness["discrete_end"] = pdelta_element_translation(sub,c,1.)
        witness["geom_axial"] = abs(sub.section.A*sub.material.E/L*(d[6]-d[0]))
        return original(fe,combos)
    monkeypatch.setattr(ws,"frame_peak_translation",read)
    r=ws.solve_workbench_v2(ProjectModel.from_dict(RAW))
    node=np.array(r["node_displacements_all"]["B5-01-S"]["P2"])
    np.testing.assert_allclose(witness["discrete_end"],node[:3],atol=1e-12,rtol=0)
    assert node[0]==pytest.approx(.028923491765252943,rel=1e-9)
    assert witness["raw_linear_segment_m"]==pytest.approx(.0361755181519739,rel=1e-8)
    assert witness["raw_pynite_pdelta_m"]==pytest.approx(.02064757007243513,rel=1e-8)
    assert r["max_defl_mm"]==pytest.approx(1000*np.linalg.norm(node[:3]),rel=1e-10)
    assert r["deflection_peak"]["node"]=="P2"
    assert r["deflection_peak"]["coverage"]=="DISCRETE_MESH_REVIEW"
    rbase=r["reactions"]["P1"]["ULS_combos"]["B5-01"]
    assert rbase["Mz_knm"]==pytest.approx(6.911086861675207,rel=1e-9)
    eq=r["equilibrium_by_combo"]["B5-01"]
    # Explicit axial strain based Kg force differs from the physical axial
    # resultant; lateral force shortening lever is absent in the reference
    # configuration. These account for the retained moment residual.
    assert witness["geom_axial"]==pytest.approx(133.47270373284894,rel=1e-8)
    expected=(witness["geom_axial"]-P)*node[0]-H*node[1]
    assert eq["moment_residual_knm"][2]==pytest.approx(expected,abs=2e-7)
    assert eq["moment_norm_knm"]==pytest.approx(.0013489474973220617,rel=1e-8)
    assert eq["moment_tolerance_knm"]==pytest.approx(3.050590383745651e-7)
    assert eq["status"]=="FAIL"
    assert r["frame_analysis_status"]=="FAIL"


def test_port_and_exact_member_endpoint_same_actual_mechanics():
    m=ProjectModel.from_dict(RAW)
    a=ws.solve_workbench_v2(m)
    ld=replace(m.interface_loads[0],target_type="port",target_id="P2",station_ratio=None)
    b=ws.solve_workbench_v2(replace(m,interface_loads=(ld,)))
    np.testing.assert_allclose(a["node_displacements_all"]["B5-01"]["P2"],
                               b["node_displacements_all"]["B5-01"]["P2"],atol=1e-10)
    assert a["reactions"]["P1"]["ULS"]["Mz_knm"]==pytest.approx(b["reactions"]["P1"]["ULS"]["Mz_knm"],abs=1e-8)
    assert a["equilibrium_by_combo"]["B5-01"]["status"]==b["equilibrium_by_combo"]["B5-01"]["status"]=="FAIL"


def test_eb_explicit_comparison_exact_source_hypothesis_and_refinement():
    opt={"method":"corotational_eb","combination":"B5-01","subdivisions":8,"shear_areas":{},"use_aisc_gross_web":False}
    a=solve_shear_frame(RAW,opt)
    b=solve_shear_frame(RAW,{**opt,"subdivisions":16})
    assert all(r["equilibrium"]["status"]=="PASS" and r["status"]=="REVIEW_ONLY"
               for r in (a,b))
    assert "Euler–Bernoulli" in b["scope"]
    assert b["section_properties"]["M1"]["Av_m2"] is None
    x=b["node_displacements_m_rad"]["P2"][0]
    p=a["node_displacements_m_rad"]["P2"][0]
    assert abs(x-REF_X_M)/REF_X_M<=.01
    assert abs(b["support_reactions_kn_knm"]["SUP1"][2]-REF_M)/REF_M<=.005
    assert abs(x-p)/x<.005
    with pytest.raises(ValueError,match="omits shear"):
        solve_shear_frame(RAW,{**opt,"use_aisc_gross_web":True})
    with pytest.raises(ValueError,match="omits shear"):
        solve_shear_frame(RAW,{**opt,"shear_areas":{RAW["members"][0]["section"]:{"major_mm2":1200,"minor_mm2":1400,"source":"synthetic"}}})


def test_discrete_field_endpoints_and_signed_rotations():
    class Sub:
        Releases=[False]*12
        def L(self):return 2.
        def d(self,c):return np.array([.01,.02,.03,0,.004,.005,.04,.05,.06,0,.007,.008]).reshape(-1,1)
        def T(self):
            T=np.eye(12);T[:3,:3]=np.array([[0,1,0],[-1,0,0],[0,0,1]])
            return T
    sub=Sub();T=sub.T()[:3,:3].T
    start=pdelta_element_translation(sub,"C",0);end=pdelta_element_translation(sub,"C",1)
    np.testing.assert_allclose(start,T@np.array([.01,.02,.03]),atol=1e-14)
    np.testing.assert_allclose(end,T@np.array([.04,.05,.06]),atol=1e-14)
    p=pdelta_element_translation(sub,"C",.5)
    # Independently evaluate midpoint Hermite weights: .5,.25,.5,-.25.
    np.testing.assert_allclose(p,T@np.array([.025,.5*.02+.25*.005+.5*.05-.25*.008,
                                           .5*.03-.25*.004+.5*.06+.25*.007]),atol=1e-14)
    sub.Releases[5]=True
    with pytest.raises(ValueError,match="released-member"):
        pdelta_element_translation(sub,"C",.5)
