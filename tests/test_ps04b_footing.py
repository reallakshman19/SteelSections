"""Exact soil force integrals versus hand and independent midpoint quadrature."""
import math
import numpy as np
import pytest
from core.contact_polygon import solve_contact
from core.footing_actions import pressure_integrals,footing_strip_demands,punching_demand
from core.bs8110_footing import design_pad_footing_bs8110
Z=dict(Fx_kn=0.,Fy_kn=0.,Fz_kn=0.,Mx_knm=0.,My_knm=0.,Mz_knm=0.)

@pytest.mark.parametrize("B,L",[(2,2),(2,3),(3,1.8)])
@pytest.mark.parametrize("rx,rz",[(0,0),(.08,.07),(.32,-.27),(-.45,.42)])
def test_integrated_pressure_equilibrium(B,L,rx,rz):
    P=100.;MX=P*L*rz;MZ=P*B*rx
    c=solve_contact(P,MX,MZ,B,L)
    assert pressure_integrals(c,B,L,-B/2,B/2,-L/2,L/2)==pytest.approx((P,MZ,MX),abs=2e-6)
    # independent midpoint integration over a non-centered subrectangle
    nx=ny=700;x0,x1=-B*.1,B*.4;y0,y1=-L*.5,L*.1
    x=x0+(np.arange(nx)+.5)*(x1-x0)/nx;y=y0+(np.arange(ny)+.5)*(y1-y0)/ny
    a,b,d=c.pressure_coefficients;q=np.maximum(a+2*b*x[None,:]/B+2*d*y[:,None]/L,0)
    area=(x1-x0)*(y1-y0)/(nx*ny)
    exact=pressure_integrals(c,B,L,x0,x1,y0,y1)
    assert exact==pytest.approx((q.sum()*area,(q*x).sum()*area,(q*y[:,None]).sum()*area),abs=.004)

@pytest.mark.parametrize("B,L",[(2,2),(2,3),(3,1.8)])
def test_uniform_strip_and_punching_hand_calc(B,L):
    c=solve_contact(100*B*L,0,0,B,L);ped=.5;dx,dz=.3,.33
    r=footing_strip_demands(c,B,L,ped,dx,dz)
    assert r["x"]["moment_knm_m"]==pytest.approx(50*((B-ped)/2)**2)
    assert r["z"]["shear_kn_m"]==pytest.approx(100*((L-ped)/2-dz))
    p=punching_demand(c,B,L,ped,1.5*.3)
    assert p["outside_kn"]==pytest.approx(100*(B*L-1.4**2))
    assert p["perimeter_m"]==pytest.approx(5.6)

def test_nonuniform_worst_edge_and_cuts_beyond_boundary():
    c=solve_contact(300,8,20,2,2.5)
    d=footing_strip_demands(c,2,2.5,.5,.3,.35)
    # q= P/area + 12*MZ*x/(L*B³) + 12*MX*y/(B*L³)
    q0=60;ax=12*20/(2.5*2**3);az=12*8/(2*2.5**3)
    w=.75;face=.25
    expected=(q0+ax*face+az*1.25)*w*w/2+ax*w**3/3
    assert d["x"]["moment_knm_m"]==pytest.approx(expected)
    assert d["x"]["moment_knm_m"]>d["x"]["full_width_average_moment_knm_m"]
    assert footing_strip_demands(c,2,2.5,.5,1.4,1.4)["x"]["shear_kn_m"]==0
    clip=punching_demand(c,2,2.5,.5,.9)
    assert clip["clipped"] and clip["perimeter_m"]==pytest.approx(4)

def test_actual_as_depth_and_failure():
    r=design_pad_footing_bs8110(Z|{"Fy_kn":100},Z|{"Fy_kn":140},2,2.5,.45,200,
        bar_x_mm=12,bar_z_mm=20,spacing_x_mm=400,spacing_z_mm=200)
    b=r["Bottom reinforcement"]
    assert (b["d_x_mm"],b["d_z_mm"])==pytest.approx((394,378))
    assert b["As_prov_x"]==pytest.approx(math.pi*12**2/4*1000/400)
    assert b["As_prov_x"]<b["As_req_x"] and r["Status"]=="FAIL"
    with pytest.raises(ValueError):
        design_pad_footing_bs8110(Z,Z,2,2,.45,200,bar_x_mm=12)

def test_bearing_envelope_distinct_from_governing_uls():
    from core.bs8110_footing import evaluate_pad_footing_combos_bs8110
    r=evaluate_pad_footing_combos_bs8110({"N":{"SLS_combos":{"light":Z|{"Fy_kn":40},"heavy":Z|{"Fy_kn":120}},
          "ULS_combos":{"high":Z|{"Fy_kn":160,"Mz_knm":75}}}},B_m=2,L_m=2,h_m=.45,q_allow_kpa=200)
    assert r["Bearing governing state"]=="N:heavy"
    assert r["Worst SLS bearing (kPa)"]>=r["q_max (kPa)"]
