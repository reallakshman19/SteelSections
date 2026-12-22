import math
import pytest
from core.rc_section import anchorage,uniaxial_capacity,biaxial_screen
from core.starter_bars import starter_screen
from core.foundation_detail import combined_punching
from core.contact_polygon import solve_contact
from core.bs8110_footing import design_combined_goalpost_footing_bs8110

@pytest.mark.parametrize("dia",[12,16,20,25])
@pytest.mark.parametrize("kind,links,beta",[("plain",True,.28),("type1",True,.4),("type2",True,.5),("type2",False,.28),("type1",False,.28)])
def test_development_hand(dia,kind,links,beta):
    a=anchorage(dia,.87*460,35,dict(bar_type=kind,links_qualified=links,pedestal_available_mm=450,footing_available_mm=350))
    expect=dia*.87*460/(4*beta*math.sqrt(35))
    assert a["required_straight_mm"]==pytest.approx(expect)
    assert a["footing_ur"]==pytest.approx(expect/350)

@pytest.mark.parametrize("n",[4,8,12])
@pytest.mark.parametrize("N",[-100,0,100,400])
def test_rc_uniaxial_independent_symmetry(n,N):
    pts=starter_screen(450,dict(count=n,diameter_mm=20,cover_mm=40,link_mm=10),460,0,0,0)["bar_centres_mm"]
    rx=uniaxial_capacity(450,pts,20,35,460,N,0);rz=uniaxial_capacity(450,pts,20,35,460,N,1)
    assert rx["M_Rd_knm"]==pytest.approx(rz["M_Rd_knm"])
    assert rx["M_Rd_knm"]>0
    as_=n*math.pi*20**2/4
    assert rx["axial_bounds_kn"]==pytest.approx([-as_*.87*460/1000,(.45*35*(450**2-as_)+as_*.87*460)/1000])
    r=biaxial_screen(450,pts,20,35,460,N,10,-20)
    assert r["linear_biaxial_ur"]==pytest.approx(max(N/rx["axial_bounds_kn"][1] if N>=0 else N/rx["axial_bounds_kn"][0],30/rx["M_Rd_knm"]))

@pytest.mark.parametrize("spacing",[.45,.7,.9,1.2,1.4])
@pytest.mark.parametrize("width",[1.1,2.4])
def test_union_punching_force_and_area(spacing,width):
    L=3.;ped=.4;d=.35;half=ped/2+1.5*d
    N1,N2=80.,100.;dead=5.
    # Uniform soil field independently imposed, not derived from punching.
    c=solve_contact(60*L*width,0,0,L,width)
    out=combined_punching(c,L,width,spacing,ped,d,[(N1,0,0),(N2,0,0)],dead)
    assert out is not None
    a=min(L,spacing+2*half);b=min(width,2*half);area=a*b
    perimeter=(2*b if a<L else 0)+(2*a if b<width else 0)
    assert out["inside_soil_kn"]==pytest.approx(60*area)
    assert out["perimeter_m"]==pytest.approx(perimeter)
    assert out["V_kn"]==pytest.approx(N1+N2+(dead-60)*area)
    assert out["first_x_knm"]==pytest.approx((N2-N1)*spacing/2,abs=1e-9)

@pytest.mark.parametrize("gwt",[None,0.,.15,.5,.9,1.5])
def test_strip_site_groundwater_and_group(gwt):
    def r(N):return dict(Fy_kn=N,Fx_kn=0.,Fz_kn=0.,Mx_knm=0.,My_knm=0.,Mz_knm=0.)
    p={"SLS":r(80),"ULS":r(110)}
    out=design_combined_goalpost_footing_bs8110(p,p,leg_spacing_m=.9,B_width_m=1.4,overhang_m=.8,h_m=.5,q_allow_kpa=180,
        gwt_depth_m=gwt,soil_gamma_sat_kn_m3=20,uls_dead_factor=1.1,uls_water_factor=1.4,overburden_m=.25)
    assert out["ULS overlapping punching states"]
    w=out["Water and dead action basis"]
    assert w["water_uplift_kn"]==pytest.approx(0 if gwt is None else 9.81*1.4*2.5*max(0,.75-gwt))
