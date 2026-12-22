"""Sleeper physical invariance and one-sided load/capacity controls."""
import math

import pytest
from core.analysis_settings import AnalysisSettings
from core.bs_sections import BS_SECTIONS
from core.workbench_schema import InterfaceLoad, SleeperSpec
from core.workbench_sleeper import _rc_sleeper_capacity, sleeper_screen

U={"U":{"D":1.}}
S={"S":{"D":1.}}


@pytest.mark.parametrize("angle",[0.,math.pi/2,math.pi/4])
@pytest.mark.parametrize("kind",["pedestal_rc","pedestal_steel","ground_winkler_rc"])
@pytest.mark.parametrize("sign",[-1.,1.])
def test_rotated_signed_moment_and_transverse_demand(angle,kind,sign):
    a,b=math.cos(angle),math.sin(angle)
    p=(4*a,0.,4*b); c=(2*a,0.,2*b)
    sl=SleeperSpec("S",kind,(0.,0.,0.),p,section="UB 254x146x37",pedestal_stations_m=(0.,4.),
        concrete_E_mpa=25000.,unit_weight_kn_m3=24.,soil_k_kn_m3=25000.,mu_soil=.4,
        pedestal_restraints={"axial":"none","transverse":"both","torsion":"none"} if kind.startswith("pedestal") else None,
        rebar_layout={"faces":{k:{"bar_mm":20.,"count":6} for k in ("bottom","top","side_positive","side_negative")}})
    ld=InterfaceLoad("L","Load","sleeper","S",c,station_ratio=.5,action_reference="target",
        actions_by_case={"D":{"FY":-40.,"FX":-sign*10*b,"FZ":sign*10*a,"MX":-sign*20*b,"MZ":sign*20*a}})
    r=sleeper_screen(sl,[ld],U,S,BS_SECTIONS,AnalysisSettings(),include_self_weight=False)["cases"]["U"]
    assert abs(r["force_residual_kn"])<1e-6
    assert abs(r["moment_residual_knm"])<1e-6
    if kind.startswith("pedestal"):
        assert r["left_reaction_kn"]==pytest.approx(20.+sign*5.)
        assert r["right_reaction_kn"]==pytest.approx(20.-sign*5.)
        assert r["max_abs_moment_knm"]==pytest.approx(50.)
        assert r["lateral_moment_knm"]==pytest.approx(10.)
        assert r["axial_demand_kn"]==pytest.approx(0.,abs=1e-9)
    else:
        assert r["lateral_moment_knm"] is None
        assert r["sliding_ur"]==pytest.approx(10./16.)
        assert r["other_actions_not_evaluated"]


@pytest.mark.parametrize("code",["EUROCODE_EN1993_EN1992","BS5950_BS8110_LEGACY"])
def test_side_bars_and_unknown_side_resistance_are_distinct(code):
    legacy={"bar_mm":12.,"n_bars_tension":3}
    raw=_rc_sleeper_capacity(.4,.45,40.,35.,460.,0.,0.,70.,0.,code,legacy)
    assert raw["status"]=="NOT_EVALUATED"
    assert raw["faces"]["side_positive"]["As_prov_mm2"] is None
    explicit={**legacy,"faces":{"side_positive":{"bar_mm":12.,"count":3}}}
    r=_rc_sleeper_capacity(.4,.45,40.,35.,460.,0.,0.,70.,0.,code,explicit)
    assert r["faces"]["side_positive"]["upper_capacity_knm"]==pytest.approx(
        3*math.pi*6**2*(460./1.15 if code.startswith("EUROCODE") else .87*460.)*354./1e6)
    assert r["status"]=="FAIL"
