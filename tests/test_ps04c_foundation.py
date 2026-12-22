import math
import pytest
from core.foundation_detail import foundation_weights,factored_weights,flexure,reinforcement_pair,local_punching
from core.contact_polygon import solve_contact
from core.bs8110_footing import design_pad_footing_bs8110,design_combined_goalpost_footing_bs8110
Z=dict(Fx_kn=0.,Fy_kn=0.,Fz_kn=0.,Mx_knm=0.,My_knm=0.,Mz_knm=0.)
@pytest.mark.parametrize("gwt",[None,.8,.5,.3,.15,0.])
def test_weight_and_water(gwt):
    w=foundation_weights(6,.5,.25,.7,.3,18,gwt,21)
    wet=0 if gwt is None else max(0,.3-gwt);u=0 if gwt is None else 9.81*6*max(0,.8-gwt)
    soil=5.75*(18*(.3-wet)+21*wet)
    assert w["soil_kn"]==pytest.approx(soil)
    assert w["water_uplift_kn"]==pytest.approx(u)
    value,detail=factored_weights(w,.9,1.2)
    assert value==pytest.approx(.9*(72+4.2+soil)-1.2*u)

@pytest.mark.parametrize("layout",[(12,12,100,200),(16,12,200,150),(20,16,150,125),(25,20,100,100)])
@pytest.mark.parametrize("mu",[0,100,200,350,600])
def test_actual_mat(layout,mu):
    b=reinforcement_pair(.5,50,layout)
    for ax,d,bar,sp in (("x",450-layout[0]/2,layout[0],layout[2]),("z",450-layout[0]-layout[1]/2,layout[1],layout[3])):
        assert b["d_"+ax+"_mm"]==pytest.approx(d)
        assert b["As_"+ax]==pytest.approx(math.pi*bar**2*250/sp)
        a,K=flexure(mu,d,.5,35,460);k=mu*1e6/(1000*d*d*35)
        assert K==pytest.approx(k)
        assert a==pytest.approx(max(650,mu*1e6/(.87*460*d*min(.95,.5+math.sqrt(max(0,.25-k/.9))))))

def test_pad_water_and_top_mat_failure():
    r=design_pad_footing_bs8110(Z|{"Fy_kn":-10},Z|{"Fy_kn":50},2,2,.5,200,gwt_depth_m=.0,
        soil_gamma_sat_kn_m3=21,uls_dead_factor=.9,uls_water_factor=1.2,
        top_bar_x_mm=10,top_bar_z_mm=10,top_spacing_x_mm=500,top_spacing_z_mm=500)
    assert r["Top reinforcement"]["As_x"]<r["Top reinforcement"]["As_req_x"]
    assert r["Status"]=="FAIL"
    assert r["Water and dead action basis"]["SLS_uplift_demand_kn"]==pytest.approx(4*.8*9.81+10)

@pytest.mark.parametrize("x",[0,1,1.6])
def test_punch_uniform_clipped(x):
    c=solve_contact(400,0,0,4,2)
    r=local_punching(c,4,2,x,.4,.2,100,0,0,10)
    half=.5;length=min(x+half,2)-max(x-half,-2)
    assert r["inside_soil_kn"]==pytest.approx(50*length)
    assert r["V_kn"]==pytest.approx(100-40*length)
    assert r["perimeter_m"]==pytest.approx(2*length+(1 if x+half>=2 else 2))

def test_strip_actual_transverse_top_bottom():
    r=Z|{"Fy_kn":100,"Mx_knm":15};p={"SLS":r,"ULS":r}
    ans=design_combined_goalpost_footing_bs8110(p,p,2,1.5,.6,.45,200,
        bar_x_mm=12,bar_z_mm=12,spacing_x_mm=400,spacing_z_mm=400,
        top_bar_x_mm=12,top_bar_z_mm=12,top_spacing_x_mm=400,top_spacing_z_mm=400)
    assert ans["ULS transverse states"][0]["moment_knm_m"]>0
    assert len(ans["ULS individual punching states"])==2
    assert ans["Status"]=="FAIL"

@pytest.mark.parametrize("count",[4,8,12])
def test_starter_actual_perimeter(count):
    from core.starter_bars import starter_screen
    s=starter_screen(450,dict(count=count,diameter_mm=20,cover_mm=40,link_mm=10),460,80,10,0)
    assert len(s["bar_centres_mm"])==count
    assert s["area_mm2"]==pytest.approx(count*math.pi*100)
    assert s["effective_depth_mm"]==390
    assert sum(x for x,y in s["bar_centres_mm"])==pytest.approx(0)
    assert sum(y for x,y in s["bar_centres_mm"])==pytest.approx(0)
