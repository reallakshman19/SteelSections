"""Independent closed-form and load-reversal holdouts for continuous SLS recovery."""
import json
import math
import pytest
from dataclasses import replace
from core.analysis_settings import AnalysisSettings
from core.frame_solver import SupportInput, build_and_solve, PipeLoad
from core.bs_sections import BS_SECTIONS
from core.bs5950_check import evaluate_member_combos_bs5950
from core.auto_sizer import auto_size_support

CFG=AnalysisSettings(portal_joint_json=json.dumps({"left":"major_pin","right":"major_pin"}))
BASE=SupportInput("Goalpost",.2,3.,"UC 254x254x89","SHS 60x60x5",15.,0.,0.,
                  include_self_weight=False,load_offset_ratio=.08,analysis=CFG)

def peak_simple_point(p,ratio):
    L=BASE.width_m
    a=L*min(ratio,1-ratio)
    x=L-math.sqrt((L*L-a*a)/3)
    I=BS_SECTIONS[BASE.beam_section].Ixx
    # Exact simply-supported downward transverse displacement; post compression
    # in the actual frame is separately retained (small, not assumed rigid).
    return 1000*p*a*(L-x)*(L*L-a*a-(L-x)**2)/(6*L*205e6*I)

@pytest.mark.parametrize("ratio",[.08,.18,.3,.42,.58,.7,.82,.92])
@pytest.mark.parametrize("p",[5.,10.,15.,18.])
def test_point_load_extrema(ratio,p):
    r=build_and_solve(replace(BASE,load_offset_ratio=ratio,fy_vertical_kn=p))
    hand=peak_simple_point(p,ratio)
    assert r["max_defl_mm"] == pytest.approx(hand,rel=.01)
    assert r["defl_ok"] == (hand <= r["defl_limit_mm"])
    peak=r["deflection_peak"]
    assert math.hypot(*peak["global_mm"])==pytest.approx(r["max_defl_mm"])
    assert peak["member"] and 0<peak["station_m"]<3.

def test_retained_false_pass_and_autosizer():
    r=build_and_solve(BASE)
    assert r["max_defl_mm"]==pytest.approx(18.839881966553236,rel=.001)
    assert r["defl_limit_mm"]==15 and not r["defl_ok"]
    allowed={s:BS_SECTIONS[s] for s in (BASE.post_section,BASE.beam_section)}
    result=auto_size_support(BASE,post_families=["UC"],beam_families=["SHS"],sections=allowed,
                             target_ur=1.)
    assert not result["found"]

@pytest.mark.parametrize("support_type",["Goalpost","Inverted Goalpost"])
@pytest.mark.parametrize("mode",["rigid","major_pin","biaxial_pin"])
def test_signed_reversal_and_release(support_type,mode):
    cfg=replace(CFG,portal_joint_json=json.dumps({"left":mode,"right":mode}))
    inp=replace(BASE,support_type=support_type,analysis=cfg,fy_vertical_kn=4.,fz_friction_kn=1.)
    a=build_and_solve(inp)
    b=build_and_solve(replace(inp,fz_friction_kn=-1.))
    assert a["max_defl_mm"]==pytest.approx(b["max_defl_mm"],rel=1e-8,abs=1e-7)
    assert a["max_defl_mm"]>=max(math.hypot(*vec)*1000 for vec in a["node_disp_sls"].values())-1e-8

def test_euler_actual_material_config():
    inp=replace(BASE,analysis=replace(CFG,elastic_modulus_mpa=100000.))
    a=build_and_solve(inp)
    m=next(v for v in a["members"].values() if v["role"]=="beam")
    sec=BS_SECTIONS[m["section"]]; check=evaluate_member_combos_bs5950(sec,m)
    assert check["Elastic Euler y (kN)"]==pytest.approx(math.pi**2*100e6*sec.Iyy/m["Le_y_m"]**2)
    assert check["FEA E (MPa)"]==100000.
    assert "nominal" in check["Review warnings"]

@pytest.mark.parametrize("typ",["T-Post","Cantilever","L-Type"])
def test_all_support_types_real_sls(typ):
    inp=replace(BASE,support_type=typ,analysis=AnalysisSettings(),height_m=.9,width_m=1.,
                load_offset_ratio=.7,fy_vertical_kn=1.,fz_friction_kn=.2)
    a=build_and_solve(inp); b=build_and_solve(replace(inp,fy_vertical_kn=2.,fz_friction_kn=.4))
    assert b["max_defl_mm"]==pytest.approx(2*a["max_defl_mm"],rel=1e-8)
