"""Independent equilibrium, symmetry and closed-form compatible anchor falsifiers."""
import math
import numpy as np
import pytest
from core.plate_contact import compatible_plate
from core.anchor_group import bolt_coordinates
from core.bs5950_baseplate import design_baseplate_bs5950,_map_anchor_forces
from core.bs_sections import BS_SECTIONS as S
B,L=.35,.4
KC,KB=3e6,2e5
Z=dict(Fx_kn=0.,Fy_kn=0.,Fz_kn=0.,Mx_knm=0.,My_knm=0.,Mz_knm=0.)

def check_balance(r,pts,P,X,Y):
    t=r["tensions_kn"]
    assert min(t)>=0 and r["peak_pressure_kpa"]>=0
    assert r["compression_kn"]-sum(t)==pytest.approx(P,abs=5e-6)
    assert r["compression_first_x_knm"]-sum(x*f for (x,y),f in zip(pts,t))==pytest.approx(X,abs=1e-6)
    assert r["compression_first_y_knm"]-sum(y*f for (x,y),f in zip(pts,t))==pytest.approx(Y,abs=1e-6)

@pytest.mark.parametrize("n",[4,6])
@pytest.mark.parametrize("P,X,Y",[(80,0,0),(-80,0,0),(0,8,0),(80,7,12),(-80,7,-9),(200,-20,-36),(0,0,0),(-200,-55,65)])
@pytest.mark.parametrize("kc,kb",[(KC,KB),(KC/100,KB*10),(KC*10,KB/100)])
def test_force_moment_balance(n,P,X,Y,kc,kb):
    pts=bolt_coordinates(.25,.3,n)
    r=compatible_plate(B,L,pts,P,X,Y,kc,kb)
    check_balance(r,pts,P,X,Y)

def test_closed_form_compression_tension_and_bending():
    pts=bolt_coordinates(.25,.3,4)
    r=compatible_plate(B,L,pts,80,1,2,KC,KB)
    expect=80/(B*L)+6/(B*L)*(1/B+2/L)
    assert r["peak_pressure_kpa"]==pytest.approx(expect)
    assert sum(r["tensions_kn"])==0 and r["contact_area_pct"]==100
    r=compatible_plate(B,L,pts,-80,1,2,KC,KB)
    expected=[20-1*x/sum(x*x for x,y in pts)-2*y/sum(y*y for x,y in pts) for x,y in pts]
    assert r["tensions_kn"]==pytest.approx(expected)
    assert r["compression_kn"]==0

@pytest.mark.parametrize("orientation,a,b,n",[
 ("floor_post",[0,0,1],[1,0,0],[0,1,0]),
 ("overhead_hanger",[0,0,1],[-1,0,0],[0,-1,0]),
 ("wall_bracket",[0,0,-1],[0,1,0],[1,0,0])])
@pytest.mark.parametrize("rot",[False,True])
def test_signed_vectors_orientation(orientation,a,b,n,rot):
    orig=Z|dict(Fx_kn=4.,Fy_kn=8.,Fz_kn=-7.,Mx_knm=-2.,My_knm=3.,Mz_knm=11.)
    F=np.array([4,8,-7]);M=np.array([-2,3,11])
    a,b,n=map(np.array,(a,b,n))
    if rot and orientation!="wall_bracket":a,b=b,-a
    r=_map_anchor_forces(orig,orientation,rot)
    assert np.cross(a,b)==pytest.approx(n)
    assert [r["Vx_signed_kn"],r["Vy_signed_kn"],r["normal_signed_kn"]]==pytest.approx([F@a,F@b,F@n])
    assert [r["first_y_knm"],-r["first_x_knm"],r["T_signed_knm"]]==pytest.approx([M@a,M@b,M@n])

def test_reflection_and_per_bolt_project_resistance():
    pts=bolt_coordinates(.25,.3,4)
    r=compatible_plate(B,L,pts,25,7,9,KC,KB)
    mirror=compatible_plate(B,L,pts,25,-7,-9,KC,KB)
    assert mirror["tensions_kn"]==pytest.approx(r["tensions_kn"][::-1])
    assert mirror["peak_pressure_kpa"]==pytest.approx(r["peak_pressure_kpa"])
    bp=design_baseplate_bs5950(Z|dict(Fy_kn=80.,Mz_knm=10.,Mx_knm=-6.),S["UC 152x152x30"],
      concrete_contact_k_kn_m3=KC,anchor_axial_k_kn_m=KB,
      project_anchor_resistance=dict(reference="Test project evaluated design resistance",individual_tension_kn=2,
       individual_shear_kn=10,group_tension_kn=3,group_shear_kn=20))
    assert bp["Compatible contact"] and bp["Project resistance screen"]["individual_tension_ur"]>1
    assert bp["Status"]=="FAIL"

def test_invalid_stiffness_and_geometry():
    with pytest.raises(ValueError):compatible_plate(B,L,bolt_coordinates(.25,.3,4),10,0,0,0,KB)
    with pytest.raises(ValueError):design_baseplate_bs5950(Z,S["UC 152x152x30"],concrete_contact_k_kn_m3=KC)
    assert design_baseplate_bs5950(Z,S["UC 152x152x30"])["Compatible contact"] is None
