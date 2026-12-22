"""Signed footing demand and explicit anchored connection resistance."""
from dataclasses import replace

import pytest
from core.bs_sections import BS_SECTIONS
from core.workbench_foundation import _connection_screen, foundation_screen
from core.workbench_schema import FoundationSpec, PhysicalMember, SupportAssembly


ULS={"U":{"D":1.}}
SLS={"S":{"D":1.}}
EC="EUROCODE_EN1993_EN1992"


def reaction(fy=200.,fx=0.,mx=0.,mz=0.):
    return {"Fx_kn":fx,"Fy_kn":fy,"Fz_kn":0.,"Mx_knm":mx,"My_knm":0.,"Mz_knm":mz}


def test_combined_midspan_is_top_tension_and_sensitive_to_top_bars():
    f=FoundationSpec("F","n_column_combined",("A","B"),center_xz_m=(1.5,0.),B_m=4.6,L_m=1.8,h_m=.55,
        pedestal_m=.45,pedestal_h_m=.4,overburden_m=0.,q_allow_kpa=250.,mu_soil=.45,
        uls_dead_factor=1.4,uls_water_factor=1.4,
        rebar_layout={"bar_x_mm":20.,"bar_z_mm":20.,"spacing_x_mm":100.,"spacing_z_mm":100.,
                     "top_bar_x_mm":6.,"top_bar_z_mm":6.,"top_spacing_x_mm":500.,"top_spacing_z_mm":500.})
    supports=[SupportAssembly("A","PA",(0.,0.,0.),foundation_id="F"),
              SupportAssembly("B","PB",(3.,0.,0.),foundation_id="F")]
    rx={s.port_id:{"ULS_combos":{"U":reaction()},"SLS_combos":{"S":reaction()}} for s in supports}
    weak=foundation_screen(f,supports,rx,ULS,SLS,EC)["structural_design"]
    strong=foundation_screen(replace(f,rebar_layout={**f.rebar_layout,"top_bar_x_mm":25.,"top_bar_z_mm":25.,
        "top_spacing_x_mm":100.,"top_spacing_z_mm":100.}),supports,rx,ULS,SLS,EC)["structural_design"]
    # The uniform slab weight cancels in net pressure; the two concentrated
    # factored pedestal weights remain in both soil reaction and column actions.
    column=200.+1.4*.45**2*.4*24.
    hand=(column*1.5-(2.*column/4.6)*4.6**2/8)/1.8
    assert weak["signed_top_face"]["x"]["demand_knm_per_m"]==pytest.approx(hand)
    assert weak["signed_top_face"]["x"]["ur"]>strong["signed_top_face"]["x"]["ur"]
    assert weak["strip_force_residual_kn"]<1e-7
    assert strong["Pedestal UR"] is None


def test_anchor_opt_in_explicit_project_strength_not_generic_default():
    resistance={"reference":"Hand-check control","individual_tension_kn":.1,"individual_shear_kn":.1,
                "group_tension_kn":.1,"group_shear_kn":.1}
    support=SupportAssembly("S","B",(0.,0.,0.),baseplate={"plate_B_mm":400.,"plate_L_mm":400.,
        "plate_t_mm":30.,"plate2d_mode":"off","project_anchor_resistance":resistance})
    member=PhysicalMember("M","B","T",0,0,0,0,3,0,"UC 152x152x30","column")
    r=_connection_screen(support,member,{"ULS_combos":{"weak":reaction(-10.,5.),"other":reaction()}},
                         BS_SECTIONS,"BS5950_BS8110_LEGACY","S275",8.)
    # Preserve this explicit weak-anchor falsifier in the legacy BS screen.
    # The EC branch does not reuse legacy bolt demand/resistance.
    assert r["status"]=="FAIL"
    assert r["gov_ur"]==pytest.approx(150.)
    assert set(r["analytical_by_combo"])=={"weak","other"}
    assert r["detail"]["Project resistance screen"]["reference"]=="Hand-check control"
