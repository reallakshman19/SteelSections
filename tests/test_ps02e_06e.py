"""Historical workbook replay and physical rotation, joint and plate falsifiers."""
import json,math
from dataclasses import replace
from pathlib import Path
import numpy as np
import pytest
from core.empirical_reference import from_dict,evaluate_legacy_reference
from core.frame_solver import SupportInput,build_and_solve
from core.analysis_settings import AnalysisSettings
from core.bs_sections import BS_SECTIONS as S
from core.plate2d import solve_plate
from core.bs5950_baseplate import design_baseplate_bs5950,_map_anchor_forces
from empirical_component_replay import comp
from ps05b_frame_reference import model_data,reference
from ps05c_end_reference import recover

CASES=json.loads((Path(__file__).parent/"fixtures/empirical-five.json").read_text())
@pytest.mark.parametrize("case",CASES,ids=[x["type"] for x in CASES])
def test_workbook_and_calc(case):
    r=evaluate_legacy_reference(from_dict(case["input"]))
    for v in case["rows"]:
        if isinstance(v["original"],(float,int)):
            assert r["cells"][v["cell"]]==pytest.approx(v["original"],rel=1e-9,abs=1e-9)
            assert r["cells"][v["cell"]]==pytest.approx(v["recalculated"],rel=1e-9,abs=1e-9)
    assert comp(case)["max_error_pct"]<1e-6

@pytest.mark.parametrize("factor",[0.,.5,1.,3.,10.])
def test_historical_flags_case_specific(factor):
    x=from_dict(CASES[1]["input"])
    r=evaluate_legacy_reference(replace(x,vertical_kn=x.vertical_kn*factor,horizontal_kn=x.horizontal_kn*factor,transverse_kn=x.transverse_kn*factor))
    for check in r["checks"]:
        assert check["status"]==("OK" if check["value"]<=check["limit"] else "FAIL")
    assert r["cells"]["Q30"]==("OK" if r["cells"]["P30"]<=1 else "FAIL")
    assert r["cells"]["Q75"]==("OK" if r["cells"]["P75"]<=1 else "FAIL")

def test_reference_validation_and_isolation():
    x=from_dict(CASES[0]["input"])
    with pytest.raises(ValueError):evaluate_legacy_reference(replace(x,offset_m=.5))
    with pytest.raises(ValueError):evaluate_legacy_reference(replace(x,kg_per_kn=0))
    with pytest.raises(ValueError):evaluate_legacy_reference(replace(x,vertical_kn=-1))
    assert evaluate_legacy_reference(x)["basis"].endswith("no design status credit")

@pytest.mark.parametrize("sec",[s.name for s in S.values() if s.section_type=="EA"])
@pytest.mark.parametrize("theta",[-45.,0.,45.,90.])
def test_equal_angle_principal_compliance(sec,theta):
    x=SupportInput("Cantilever",1.,1.,sec,sec,1.2,.7,0.,include_self_weight=False,load_offset_ratio=1.,
                   analysis=AnalysisSettings(section_rotation_json=json.dumps({"beam":theta})))
    r=build_and_solve(x);case=r["sls_combo"];s=S[sec];a=math.radians(theta)
    q=np.array([-1.2,.7]);rot=np.array([[math.cos(a),math.sin(a)],[-math.sin(a),math.cos(a)]])
    predicted=rot.T@((rot@q)/np.array([s.Ixx,s.Iyy]))/(3*205e6)
    tip=max(r["node_disp_sls"],key=lambda n:np.linalg.norm(r["node_disp_sls"][n]))
    np.testing.assert_allclose(r["node_disp_sls"][tip][1:3],predicted,rtol=1e-7,atol=1e-9)
    end=next(iter(r["member_local_end_actions"][case].values()))
    np.testing.assert_allclose([end[4],end[5]],[(rot@q)[1],-(rot@q)[0]],atol=1e-8)

@pytest.mark.parametrize("typ",["Goalpost","Inverted Goalpost"])
@pytest.mark.parametrize("mode",["rigid","major_pin","biaxial_pin"])
def test_portal_joint_end_release(typ,mode):
    cfg=AnalysisSettings(portal_joint_json=json.dumps({"left":mode,"right":mode}),
                         section_rotation_json='{"beam": 25, "post": -15, "hanger": -15}')
    x=SupportInput(typ,1.,2.,"UC 152x152x30","SHS 100x100x6.3",8,5,4,10,2,load_offset_ratio=.25,analysis=cfg)
    r=build_and_solve(x);topo,ms,E,G,combos=model_data(x)
    for name,f in combos.items():
        rx,d=reference(x,topo,ms,E,G,f);ends=recover(x,topo,ms,E,G,f,d)
        for n,val in rx.items():
            actual=(r["reactions"][n]["ULS_combos"]|r["reactions"][n]["SLS_combos"])[name]
            np.testing.assert_allclose(val,[actual[k] for k in ("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")],atol=1e-7)
        for n,val in ends.items():
            np.testing.assert_allclose(val,r["member_local_end_actions"][name][n],atol=1e-7)
            for dof in ms[n].get("joint_release_local_dofs",[]):assert abs(val[dof])<1e-7
    assert all(c["status"]!="ERROR" for c in r["elastic_stability"]["cases"].values())

@pytest.mark.parametrize("ori",["floor_post","overhead_hanger","wall_bracket"])
@pytest.mark.parametrize("theta",[-35,0,45,90])
def test_anchor_plane_rotation(ori,theta):
    rx=dict(Fx_kn=8.,Fy_kn=40.,Fz_kn=-5.,Mx_knm=6.,My_knm=2.,Mz_knm=-4.)
    a=_map_anchor_forces(rx,ori);b=_map_anchor_forces(rx,ori,section_rotation_deg=theta)
    angle=math.radians(theta*(-1 if ori=="overhead_hanger" else 1))
    R=np.array([[math.cos(angle),math.sin(angle)],[-math.sin(angle),math.cos(angle)]])
    for keys in (("Vx_signed_kn","Vy_signed_kn"),("first_x_knm","first_y_knm")):
        np.testing.assert_allclose([b[k] for k in keys],R@[a[k] for k in keys],atol=1e-10)
    assert b["normal_signed_kn"]==a["normal_signed_kn"] and b["T_signed_knm"]==a["T_signed_knm"]

COORDS=[(-.13,-.16),(-.13,.16),(.13,-.16),(.13,.16)]
@pytest.mark.parametrize("t",[.015,.025,.05])
@pytest.mark.parametrize("N,Mx,My",[(-40,0,0),(30,8,5),(0,-8,3),(100,0,0)])
def test_plate_2d_equilibrium(t,N,Mx,My):
    r=solve_plate(.35,.42,t,205e6,.3,COORDS,N,Mx,My,2e6,2e5,.15,.18,6)
    assert max(map(abs,r["residual_force_moments"]))<1e-4
    assert min(r["tensions_kn"])>=0 and r["peak_pressure_kpa"]>=0
    if Mx==My==0:assert max(r["tensions_kn"])-min(r["tensions_kn"])<1e-4

def test_plate_uniform_and_mirror():
    r=solve_plate(.35,.42,.025,205e6,.3,COORDS,100,0,0,2e6,2e5,.35,.42,6)
    assert r["peak_pressure_kpa"]==pytest.approx(100/.35/.42,rel=1e-6)
    assert r["max_elastic_bending_stress_mpa"]<1e-6
    a=solve_plate(.35,.42,.025,205e6,.3,COORDS,-30,2,4,2e6,2e5,.15,.18,6)
    b=solve_plate(.35,.42,.025,205e6,.3,COORDS,-30,-2,-4,2e6,2e5,.15,.18,6)
    np.testing.assert_allclose(a["tensions_kn"],b["tensions_kn"][::-1],atol=1e-5)

def test_plate_integration_preserves_demands():
    rx=dict(Fx_kn=8.,Fy_kn=40.,Fz_kn=-5.,Mx_knm=6.,My_knm=2.,Mz_knm=-4.)
    opts=dict(anchor_orientation="overhead_hanger",bolt_dia="M16",embed_depth_mm=100,fcu_mpa=25,
              concrete_contact_k_kn_m3=2e6,anchor_axial_k_kn_m=2e5,eta_hst3_concrete="cracked",eta_gamma_concrete=1.5,
              eta_group_detail=dict(member_thickness_mm=350,minimum_member_thickness_mm=150,minimum_edge_mm=60,minimum_spacing_mm=60,psi_re_N=1))
    s=S["UC 152x152x30"];a=design_baseplate_bs5950(rx,s,**opts)
    b=design_baseplate_bs5950(rx,s,**opts,flexible_plate_2d=dict(elastic_modulus_mpa=205000,poisson_ratio=.3,patch_B_mm=150,patch_L_mm=150,divisions=6))
    assert b["Gov. UR"]>=a["Gov. UR"]
    assert b["2D flexible plate contact screen"]["bending_ur"]>0
    eta=b["ETA group reference"]
    assert eta["governing_screen"]>=eta["linear_concrete_interaction_screen"]>=eta["shear_reference"]["governing_screen"]

@pytest.mark.parametrize("size,hef",[("M16",100),("M20",120),("M24",125)])
@pytest.mark.parametrize("concrete",["cracked","uncracked"])
@pytest.mark.parametrize("edge",[75,125,250,400])
def test_eta_concurrent_linear_envelope(size,hef,concrete,edge):
    rx=dict(Fx_kn=8.,Fy_kn=30.,Fz_kn=-3.,Mx_knm=4.,My_knm=1.,Mz_knm=-5.)
    r=design_baseplate_bs5950(rx,S["UC 152x152x30"],anchor_orientation="overhead_hanger",bolt_dia=size,embed_depth_mm=hef,fcu_mpa=25,
          pedestal_edge_mm=edge,concrete_contact_k_kn_m3=2e6,anchor_axial_k_kn_m=2e5,eta_hst3_concrete=concrete,eta_gamma_concrete=1.5,
          eta_group_detail=dict(member_thickness_mm=350,minimum_member_thickness_mm=150,minimum_edge_mm=60,minimum_spacing_mm=60,psi_re_N=1))
    eta=r["ETA group reference"]
    tn=max(max(t["cone_ur"],t["splitting_screen_ur"]) for t in eta["states"])
    sv=max(eta["shear_reference"]["pryout"]["ur"],*(s["ur"] for s in eta["shear_reference"]["edges"]))
    assert eta["linear_concrete_interaction_screen"]==pytest.approx(tn+sv)
    assert r["Gov. UR"]>=tn+sv

@pytest.mark.parametrize("n",[4,8])
@pytest.mark.parametrize("N",[-150,0.,150.,300.,600.])
def test_rc_independent_strip_integration(n,N):
    from core.starter_bars import starter_screen
    from core.rc_section import uniaxial_capacity
    from scipy.optimize import brentq
    from scipy.integrate import quad
    b=450.;dia=20.;fcu=35.;fy=460.;a=math.pi*dia**2/4
    pts=starter_screen(b,dict(count=n,diameter_mm=dia,cover_mm=40,link_mm=10),fy,0,0,0)["bar_centres_mm"]
    # Independently integrate displaced circular concrete over each bar.
    def response(x):
        depth=min(.9*x,b);Fc=.45*fcu*b*depth;Mc=Fc*(b/2-depth/2)
        for px,py in pts:
            y=b/2-py;stress=np.clip(700*(1-y/x),-.87*fy,.87*fy)
            r=dia/2;upper=min(r,max(-r,depth-y))
            displaced=quad(lambda z:2*math.sqrt(max(0.,r*r-z*z)),-r,upper,epsabs=1e-7)[0]
            f=a*stress-.45*fcu*displaced;Fc+=f;Mc+=f*py
        return Fc/1000,Mc/1e6
    x=brentq(lambda x:response(x)[0]-N,.001,1e8)
    actual=uniaxial_capacity(b,pts,dia,fcu,fy,N,1)
    assert actual["M_Rd_knm"]==pytest.approx(response(x)[1],rel=1e-7)
