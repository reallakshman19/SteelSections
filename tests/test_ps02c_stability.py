"""Closed-form Euler, Vlasov and actual five built PyNite typologies."""
import math
import numpy as np
import pytest
from core.bs_sections import BS_SECTIONS as S
from core.frame_stability import _beam_stiffness,_beam_geometric,_largest_factor
from core.open_section_warping import fixed_free_warping,sectorial_properties
from core.frame_solver import SupportInput,build_and_solve,SUPPORT_TYPES

E=205e6;G=E/2.6
families={f:next(s for s in S.values() if s.section_type==f) for f in ["UC","UB","PFC","SHS","RHS","CHS","EA"]}
@pytest.mark.parametrize("family",families)
@pytest.mark.parametrize("ends,k",[(("fixed","free"),2),(("pinned","pinned"),1),(("fixed","pinned"),.69915566),(("fixed","fixed"),.5),(("tension","fixed"),None)])
def test_euler(family,ends,k):
    s=families[family];L=3.;n=12;P=15.;K=np.zeros((2*(n+1),)*2);Q=K.copy()
    # Extract one weak-axis plane; independently prescribe classical end conditions.
    ix=[2,4,8,10]
    for j in range(n):
        idx=np.arange(2*j,2*j+4);el=_beam_stiffness(L/n,E,G,s.A,s.Iyy,s.Ixx,s.J)
        geo=_beam_geometric(L/n,-P if k is None else P,-P if k is None else P)
        K[np.ix_(idx,idx)]+=el[np.ix_(ix,ix)];Q[np.ix_(idx,idx)]+=geo[np.ix_(ix,ix)]
    fixed=[0,1] if ends[0] in ("fixed","tension") else [0]
    if ends[1]=="fixed":fixed+= [2*n,2*n+1]
    elif ends[1]=="pinned":fixed+=[2*n]
    free=np.setdiff1d(np.arange(len(K)),fixed)
    alpha=_largest_factor(K[np.ix_(free,free)],Q[np.ix_(free,free)])
    if k is None: assert alpha is None
    else: assert alpha*P==pytest.approx(math.pi**2*E*s.Iyy/(k*L)**2,rel=.0005)

@pytest.mark.parametrize("typ",SUPPORT_TYPES)
def test_real_frame_mode(typ):
    r=build_and_solve(SupportInput(typ,2.5,1.8,"UC 152x152x30","UB 203x133x25",35,10.5,8,45,-4,
          use_knee_brace=typ!="Cantilever",include_self_weight=False,load_offset_ratio=.85))
    v=r["elastic_stability"]
    assert all(c["status"]!="ERROR" for c in v["cases"].values())
    for c in v["cases"].values():
        if c["frame_alpha_fine"] and c["frame_alpha_coarse"]:
            assert c["frame_alpha_fine"]<=c["frame_alpha_coarse"]*(1+1e-7)
            assert c["refinement_change_pct"]<5

@pytest.mark.parametrize("family",["UB","UC"])
@pytest.mark.parametrize("L",[.2,.5,1,2,4])
def test_fixed_free_vlasov(family,L):
    s=families[family];g=sectorial_properties(s);h=s.D-s.T
    # Four flange half-lines integral t*h^2*x^2/4 gives Cw.
    Cw=s.T*h*h*s.B**3/24
    w=h*s.B/4
    assert g["Cw_m6"]==pytest.approx(Cw)
    assert g["omega_max_m2"]==pytest.approx(w)
    a=math.sqrt(205000*Cw/(205000/2.6*s.J))
    r=fixed_free_warping(s,8.,L,205000,205000/2.6)
    assert r["root_bimoment_knm2"]==pytest.approx(8*a*math.tanh(L/a))
    assert r["root_sigma_mpa"]==pytest.approx(8*a*math.tanh(L/a)*w/Cw/1000)
    assert 0<r["tip_twist_rad"]<r["free_warping_st_venant_tip_twist_rad"]

def test_channel_shear_center_outside_back_web():
    s=families["PFC"];b=s.B-s.t/2;h=s.D-s.T
    # Thin-walled channel from moment of shear flow: pole behind web.
    e=3*s.T*b*b/(h*s.t+6*b*s.T)
    centroid=s.T*b*b/(h*s.t+2*b*s.T)
    g=sectorial_properties(s)
    assert g["shear_center_x_from_centroid_m"]==pytest.approx(-e-centroid)
    assert g["shear_center_y_from_centroid_m"]==pytest.approx(0,abs=1e-10)

def test_l_type_torsional_compliance_not_euler_failure():
    from dataclasses import replace
    inp=SupportInput("L-Type",2.5,1.8,"UC 152x152x30","UB 203x133x25",35,10.5,8,45,4)
    open_result=build_and_solve(inp)
    closed_result=build_and_solve(replace(inp,post_section="SHS 150x150x6.3"))
    c="ULS2: 1.2D + 1.2T + 1.2W"
    for model,r in ((inp,open_result),(replace(inp,post_section="SHS 150x150x6.3"),closed_result)):
        p=r["members"]["Post_1"]["combo_forces"][c]
        torque=1.2*10.5*.9
        assert p["T_knm"]==pytest.approx(torque)
        assert abs(p["st_venant_twist_increment_rad"])==pytest.approx(torque*2.5/(G*S[model.post_section].J))
    assert open_result["max_defl_mm"]>5000 and closed_result["max_defl_mm"]<150
    assert open_result["elastic_stability"]["alpha_cr"]>1 and not closed_result["defl_ok"]
