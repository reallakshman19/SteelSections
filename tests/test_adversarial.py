"""Independent falsifiers; run against original and proposed screening patch."""
import math
from dataclasses import replace
import numpy as np
import pandas as pd
import pytest
from core.frame_solver import SUPPORT_TYPES, SupportInput, PipeLoad, build_frame_topology, build_and_solve
from core.bs_sections import BS_SECTIONS as S
from core.bs5950_check import compute_m_x_table26,check_member_bs5950
from core.bs5950_baseplate import design_baseplate_bs5950
from core.bs8110_footing import solve_rectangular_bearing,design_pad_footing_bs8110,evaluate_pad_footing_combos_bs8110,design_combined_goalpost_footing_bs8110
from core.batch_designer import run_batch_design
from core.bs5950_welds import _weld_group_properties_mm
from core.report_generator import generate_html_report,generate_pdf_report

B=SupportInput("L-Type",2,1,"UC 152x152x30","UB 203x133x30",20,8,5,load_offset_ratio=1,include_self_weight=False)
Z=dict(Fx_kn=0.,Fy_kn=0.,Fz_kn=0.,Mx_knm=0.,My_knm=0.,Mz_knm=0.)
C="ULS2: 1.2D + 1.2T + 1.2W"

@pytest.mark.parametrize("typ,rot,br",[(t,r,b) for t in SUPPORT_TYPES for r in (False,True) for b in ([False] if t=="Cantilever" else [False,True])])
def test_equilibrium(typ,rot,br):
    inp=replace(B,support_type=typ,rotate_post_90=rot,use_knee_brace=br,load_offset_ratio=.75)
    ans=build_and_solve(inp);tp=build_frame_topology(inp)
    f=np.zeros(3);m=np.zeros(3)
    for n,p in tp["applied_loads"]:
        v=np.array([p.fx_lateral_kn,-p.fy_vertical_kn,p.fz_friction_kn]);f+=v;m+=np.cross(tp["nodes"][n],v)
    for n,pack in ans["reactions"].items():
        r=pack["SLS_combos"][ans["sls_combo"]]
        v=np.array([r["Fx_kn"],r["Fy_kn"],r["Fz_kn"]]);f+=v
        m+=np.array([r["Mx_knm"],r["My_knm"],r["Mz_knm"]])+np.cross(tp["nodes"][n],v)
    np.testing.assert_allclose(f,0,atol=1e-7);np.testing.assert_allclose(m,0,atol=1e-7)

def test_l_type_rotation_and_torque():
    for rot in (False,True):
        r=build_and_solve(replace(B,rotate_post_90=rot))
        p=r['members']['Post_1']['combo_forces'][C]
        assert p['F_comp_kn']==pytest.approx(24)
        assert p['T_knm']==pytest.approx(9.6)
        assert (p['Mx_knm'],p['My_knm'])==pytest.approx((19.2,36) if rot else (36,19.2))

def test_lug_retains_torsional_bolt_force():
    r=build_and_solve(B)["reactions"]["N_BASE"]["ULS_combos"][C]
    v=design_baseplate_bs5950(r,S[B.post_section],use_shear_lug=True)
    # No undocumented lug face can remove either direct shear component.
    assert v["Fs_bolt (kN)"]==pytest.approx(9.6/(4*math.hypot(.13,.13))+math.hypot(9.6,6)/4,abs=.01)
    explicit=design_baseplate_bs5950(r,S[B.post_section],use_shear_lug=True,lug_transfer_axis="x",lug_grout_gap_mm=25.)
    assert explicit["Fs_bolt (kN)"]==pytest.approx(9.6/(4*math.hypot(.13,.13))+6/4,abs=.01)

def test_brace_is_axial_only():
    r=build_and_solve(replace(B,use_knee_brace=True))
    assert abs(r["members"]["Brace_1"]["T_knm"]) < 1e-7

def test_exact_triangular_corner():
    q,_,area=solve_rectangular_bearing(100,48,96,2,1)
    assert q==pytest.approx(46875,rel=1e-8)
    assert area==pytest.approx(.32,rel=1e-8)

def test_table26():
    assert compute_m_x_table26(100,0)==pytest.approx(.6)
    assert compute_m_x_table26(100,50)==pytest.approx(.8)
    assert compute_m_x_table26(100,-100)==pytest.approx(.4)

def test_pad_sliding_not_lost():
    high={**Z,"Fy_kn":200};slide={**Z,"Fx_kn":30}
    p={"N":{"SLS":high,"ULS":high,"SLS_combos":{"high":high,"slide":slide},"ULS_combos":{"u":high}}}
    ans=evaluate_pad_footing_combos_bs8110(p,B_m=2,L_m=2,h_m=.45,q_allow_kpa=250)
    assert ans["Status"]=="FAIL"

def test_strip_translation_sign():
    r={**Z,"Fy_kn":100,"Fx_kn":-15,"Mz_knm":14.25}
    pack={"SLS":r,"ULS":r}
    v=design_combined_goalpost_footing_bs8110(pack,pack,2,2,.5,.45,250)
    # P=300.086? use independent weights: area=6, pad=64.8, ped=4.86, soil=30.213;
    p=200+6*.45*24+2*.45**2*.5*24+(6-2*.45**2)*.3*18
    # Mz at footing underside = 2*(14.25 - (-15)*.95) = 57 kNm
    assert v["q_max (kPa)"]==pytest.approx(p/6+57/(2*3**2/6),abs=.06)

def test_impossible_plate_not_pass():
    b=design_baseplate_bs5950(Z,S["UC 305x305x97"],plate_B_mm=200,plate_L_mm=200)
    assert b["Status"]!="PASS"

def test_anchor_small_moment_does_not_erase_uplift():
    u={**Z,"Fy_kn":80}
    a=design_baseplate_bs5950(u,S[B.post_section],anchor_orientation="overhead_hanger")
    b=design_baseplate_bs5950({**u,"Mz_knm":.001},S[B.post_section],anchor_orientation="overhead_hanger")
    assert b["Cone Breakout UR"]>=a["Cone Breakout UR"]-1e-6

def test_invalid_grade_does_not_abort_batch():
    row=dict(support_tag="BAD",support_type="Cantilever",height_m=2,width_m=1,post_section=B.post_section,beam_section=B.beam_section,fy_vertical_kn=20,grade="INVALID")
    out=run_batch_design(pd.DataFrame([row,{**row,"support_tag":"NEXT","grade":"S275"}]))
    assert len(out)==2 and out.iloc[0]["Overall"].startswith("ERROR")

def test_nan_pipe_is_not_valid():
    with pytest.raises(ValueError): build_frame_topology(replace(B,pipe_loads=(PipeLoad("bad",.5,float("nan")),)))

def test_endpoint_load_not_shifted():
    tp=build_frame_topology(replace(B,support_type="Goalpost",pipe_loads=(PipeLoad("at column",0,10),)))
    n,_=tp["applied_loads"][0];assert tp["nodes"][n][0]==0

def test_i_weld_line_integration():
    sec=S[B.post_section];D,Bw,t,T=[x*1000 for x in [sec.D,sec.B,sec.t,sec.T]]
    h=D-2*T
    # Explicit polygon centerline; use independent segment integration.
    coords=[(-Bw/2,-D/2),(Bw/2,-D/2),(Bw/2,-h/2),(t/2,-h/2),(t/2,h/2),(Bw/2,h/2),(Bw/2,D/2),(-Bw/2,D/2),(-Bw/2,h/2),(-t/2,h/2),(-t/2,-h/2),(-Bw/2,-h/2)]
    a=5.6;A=Ix=Iy=0
    for (x,y),(u,v) in zip(coords,coords[1:]+coords[:1]):
        l=math.hypot(u-x,v-y)*a;A+=l;Ix+=l*(y*y+y*v+v*v)/3;Iy+=l*(x*x+x*u+u*u)/3
    assert _weld_group_properties_mm(sec,a)==pytest.approx((A,Ix/(D/2),Iy/(Bw/2),Ix+Iy))

def test_html_and_pdf_12_members():
    rows=[{"Member":f"M{i}","Section":"long"*25,"Gov. Combo":"X"*150,"Status":"PASS","Gov. UR":.5,"calc_steps":["trace <script>"]} for i in range(12)]
    assert "<script>" not in generate_html_report({"Project":"<script>"},rows,[],None,None,None)
    assert generate_pdf_report({"Project":"x"*200},rows,[],None,None,None).startswith(b"%PDF")

def test_bs5950_minor_interaction():
    from core.bs5950_check import perry_robertson_pc
    s=S[B.post_section]
    pcy=perry_robertson_pc(275,1/s.ryy,5.5)*1000*s.A
    forces=dict(Mx_knm=0,My_knm=10,Vy_kn=0,Vz_kn=0,F_comp_kn=.5*pcy,Le_x_m=1,Le_y_m=1,L_ltb_m=1)
    v=check_member_bs5950(s,forces)
    # Cl 4.8.3.3.2 (b), uniform minor-axis moment, pure compression + minor bend.
    mcy=275000*min(s.Syy,1.2*s.Zyy)
    assert v["Gov. UR"] >= .5+(10/mcy)*1.5-1e-8

def test_cantilever_without_post_pool():
    from core.auto_sizer import auto_size_support
    s=replace(B,support_type="Cantilever",fy_vertical_kn=1,fz_friction_kn=0,fx_lateral_kn=0)
    result=auto_size_support(s,[],["UB"],sections={B.beam_section:S[B.beam_section]})
    assert result["found"]
