"""P363/AD340 numeric spot-checks and dimensional/elastic falsifiers."""
import math
from dataclasses import replace
import pytest
from core.bs_sections import BS_SECTIONS as S
from core.bs5950_check import check_member_bs5950,compute_torsional_stresses_mpa,class4_strength_reduction_factor
F=dict(Vy_kn=0.,Vz_kn=0.,Mx_knm=0.,My_knm=0.,F_comp_kn=0.,F_tens_kn=0.,T_knm=0.,L_m=2.,Le_x_m=2.,Le_y_m=2.,L_ltb_m=2.)

@pytest.mark.parametrize("name",S)
def test_catalogue_dimensional_identity(name):
    s=S[name]
    assert s.source.startswith("SCI P363") and int(s.source_line)>0
    assert s.rxx==pytest.approx(math.sqrt(s.Ixx/s.A),rel=.006)
    assert s.ryy==pytest.approx(math.sqrt(s.Iyy/s.A),rel=.006)
    assert s.mass_kg_m==pytest.approx(7850*s.A,rel=.007)
    if s.section_type=="EA":
        assert s.Ixx>s.Iyy and s.rxx>s.ryy and s.Sxx==s.Zxx and s.Syy==s.Zyy

# Independently selected SCI published values, converted from cm², cm⁴.
@pytest.mark.parametrize("name,A,Ix,Iy,J",[
    ("UC 152x152x30",38.3,1750,560,10.5),("UB 254x146x37",47.2,5540,571,15.3),
    ("PFC 200x75x23",29.9,1960,170,11.1),("EA 75x75x8",11.4,93.8,24.5,2.65),
    ("SHS 100x100x6.3",23.2,336,336,534),("RHS 250x150x8",60.8,5110,2300,5020),
    ("CHS 168.3x8",40.3,1300,1300,2600)])
def test_source_spot_check(name,A,Ix,Iy,J):
    s=S[name]
    assert [s.A*1e4,s.Ixx*1e8,s.Iyy*1e8,s.J*1e8]==pytest.approx([A,Ix,Iy,J])

def test_angle_principal_axis_and_elastic_resistance():
    s=S["EA 75x75x8"]
    assert (s.rxx,s.ryy)==pytest.approx((.0286,.0146))
    assert (s.Zxx,s.Zyy)==pytest.approx((17.7e-6,8.10e-6))
    r=check_member_bs5950(s,F)
    assert r["Mcx (kNm)"]==pytest.approx(275000*17.7e-6)
    assert r["Mcy (kNm)"]==pytest.approx(275000*8.10e-6)
    assert r["Elastic Euler y (kN)"]==pytest.approx(math.pi**2*205e6*24.5e-8/4)
    assert r["Status"]=="REVIEW"

@pytest.mark.parametrize("name",[n for n in S if n.startswith("CHS")])
def test_chs_exact_torsion_against_annulus(name):
    s=S[name];d=s.D-2*s.t
    J=math.pi*(s.D**4-d**4)/32
    tau,*_=compute_torsional_stresses_mpa(s,5)
    exact=5e3*s.D/2/J/1e6
    assert tau==pytest.approx(exact,rel=.006)

def test_slender_web_and_chs_compression_reduction():
    s=replace(S["UB 254x146x37"],D=.5,t=.002,T=.02)
    assert class4_strength_reduction_factor(s,275,True)<.04
    c=replace(S["CHS 168.3x8"],D=.3,B=.3,t=.003,T=.003)
    assert class4_strength_reduction_factor(c,275,True)==pytest.approx(.64)
    assert class4_strength_reduction_factor(c,275,False)==1

@pytest.mark.parametrize("name",["UC 152x152x30","EA 75x75x8","RHS 250x150x10"])
def test_euler_bound_and_longer_length(name):
    s=S[name]
    r=check_member_bs5950(s,{**F,"F_comp_kn":4})
    long=check_member_bs5950(s,{**F,"F_comp_kn":4,"Le_x_m":6,"Le_y_m":6,"L_ltb_m":6})
    assert long["Pc_y (kN)"]<r["Pc_y (kN)"]
    assert long["Pc_y (kN)"]<long["Elastic Euler y (kN)"]
