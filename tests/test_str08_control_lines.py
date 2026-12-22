"""STR-08: external JRC values and independent geometry, load and section oracles."""
import math
from dataclasses import replace
import numpy as np
import pytest
from core.contact_polygon import Contact,solve_contact
from core.foundation_punching import control_line,ec2_concrete_screen
from core.rc_section import uniaxial_capacity,biaxial_screen
from core.workbench_foundation import foundation_screen
from core.workbench_schema import FoundationSpec,SupportAssembly

@pytest.mark.parametrize("a",[0.,.1,.25,.5])
@pytest.mark.parametrize("rounded",[True,False])
def test_uniform_closed_control_area_and_force(a,rounded):
    B,L,ped,d=5.,6.,.5,.25
    c=solve_contact(3000,0,0,B,L)
    out=control_line(c,B,L,.1,-.3,ped,d,a,400,0,0,12,rounded=rounded)
    area=ped**2+4*ped*a+(math.pi if rounded else 4)*a*a
    per=4*ped+(2*math.pi if rounded else 8)*a
    assert out["inside_area_m2"]==pytest.approx(area,rel=.001)
    assert out["perimeter_m"]==pytest.approx(per,rel=.001)
    assert out["V_kn"]==pytest.approx(400-88*area,rel=.001)
    assert out["v_affine_peak_mpa"]==pytest.approx(out["v_mean_mpa"],abs=1e-10)
    assert max(map(abs,out["affine_residual"]))<1e-10

@pytest.mark.parametrize("corner",[False,True])
@pytest.mark.parametrize("rounded",[True,False])
def test_exact_free_edge_at_pedestal_face(corner,rounded):
    B=L=4.;ped=.4;a=.3;d=.25
    c=solve_contact(1600,0,0,B,L)
    x=B/2-ped/2;z=L/2-ped/2 if corner else 0
    o=control_line(c,B,L,x,z,ped,d,a,500,0,0,0,rounded=rounded)
    # Footprint touches right free edge; at corner it touches top as well.
    # Offset perimeter available: three straight sides + two half? Quarter arcs
    # at the two non-edge corners; at corner one quarter arc.
    if rounded:
        per=(2*ped+math.pi*a/2) if corner else (3*ped+math.pi*a)
        area=ped**2+(2 if corner else 3)*ped*a+(math.pi/4 if corner else math.pi/2)*a*a
    else:
        per=(2*(ped+a)) if corner else (2*(ped+a)+(ped+2*a))
        area=(ped+a)**2 if corner else (ped+a)*(ped+2*a)
    assert o["clipped"]
    assert o["perimeter_m"]==pytest.approx(per,rel=.001)
    assert o["inside_area_m2"]==pytest.approx(area,rel=.001)
    assert o["inside_pressure_kn"]==pytest.approx(100*area,rel=.001)

def test_JRC_published_slab_values():
    # JRC89037 p72: 500 mm square column, 164 mm mean depth, V=705kN, beta=1.15.
    # Zero soil for the slab reference, compare reference beta externally (not fabricated in app).
    c=Contact(0,0,0,(0,0,0),(),0,"EQUILIBRIUM")
    face=control_line(c,5,5,0,0,.5,.164,0,705,0,0,0)
    outer=control_line(c,5,5,0,0,.5,.164,.328,705,0,0,0)
    assert outer["perimeter_m"]==pytest.approx(4.061,rel=.001)
    assert face["v_mean_mpa"]*1.15==pytest.approx(2.47,rel=.003)
    assert outer["v_mean_mpa"]*1.15==pytest.approx(1.22,rel=.003)
    # Published example uses alpha_cc=1 rather than the app's declared 0.85;
    # do not compare two different NA material factors as if equivalent.
    assert ec2_concrete_screen(face,25,.01,True)["resistance_mpa"]==pytest.approx(3.6*.85)

def test_JRC_B2_footing_pressure_and_inner_line():
    # JRC89037 Table 4.2.1 p108-110: N=5780.18 kN, 2m square; 27 kPa self-weight.
    P=5780.18;c=solve_contact(P,0,0,2,2)
    assert c.q_max==pytest.approx(1445,rel=.001)
    o=control_line(c,2,2,0,0,.5,.736,0,P-27*4,0,0,27)
    assert o["inside_pressure_kn"]==pytest.approx(P/16)
    assert o["V_kn"]==pytest.approx((P/4-27)*3.75)
    q=control_line(c,2,2,0,0,.5,.736,2*.736,P-27*4,0,0,27)
    assert q["clipped"] and q["perimeter_m"]==pytest.approx(0)
    assert q["V_kn"]==pytest.approx(0,abs=1e-8)
    assert q["v_mean_mpa"] is None
    # An intermediate perimeter remains available; don't treat missing 2d as passing.
    a=control_line(c,2,2,0,0,.5,.736,.5*.736,P-27*4,0,0,27)
    assert a["perimeter_m"]>0 and a["V_kn"]>0

@pytest.mark.parametrize("sign",[1,-1])
def test_signed_first_moment_and_affine_equilibrium(sign):
    B=L=4.;P=800.;d=.3;ped=.4
    c=solve_contact(P,sign*100,sign*150,B,L)
    r=control_line(c,B,L,0,0,ped,d,.4,P,sign*-100,sign*150,0)
    # For centred symmetric region integral of affine pressure first moments has same sign.
    area=r["inside_area_m2"]
    assert r["inside_pressure_kn"]==pytest.approx(P/(B*L)*area)
    px,pz=r["inside_pressure_first_moments_knm"]
    assert math.copysign(1,px)==sign and math.copysign(1,pz)==sign
    assert r["net_first_moments_knm"]==pytest.approx([sign*150-px,sign*100-pz])
    assert max(map(abs,r["affine_residual"]))<1e-9
    assert r["v_affine_peak_mpa"]>r["v_mean_mpa"]
    assert ec2_concrete_screen(r,28,.008)["status"]=="NOT_EVALUATED"

@pytest.mark.parametrize("N",[-300.,0.,700.])
@pytest.mark.parametrize("axis",[0,1])
def test_ec2_section_against_independent_bar_center_oracle(N,axis):
    from scipy.optimize import brentq
    b=400.;dia=20.;fcu=35.;fy=500.;pts=[(x,z) for x in (-140.,140.) for z in (-140.,140.)]
    area=math.pi*dia**2/4;fyd=fy/1.15;fc=.85*.8*fcu/1.5
    # Independent point-area block approximation; compare away from bar/block transition.
    def fn(x):
        h=min(b,.8*x);F=fc*b*h;M=F*(b/2-h/2)
        for pos in pts:
            y=pos[axis]
            stress=np.clip(200000*.0035*(1-(b/2-y)/x),-fyd,fyd)
            force=area*(stress-(fc if b/2-y<h else 0))
            F+=force;M+=force*y
        return F/1000,M/1e6
    x=brentq(lambda xx:fn(xx)[0]-N,1e-5,1e8)
    got=uniaxial_capacity(b,pts,dia,fcu,fy,N,axis,basis="EC2")
    assert got["M_Rd_knm"]==pytest.approx(fn(x)[1],rel=.03)
    assert got["axial_bounds_kn"][0]==pytest.approx(-4*area*fyd/1000)

@pytest.mark.parametrize("sign",[1.,-1.])
def test_actual_pedestal_base_and_explicit_starter(sign):
    f=FoundationSpec("F","isolated_pad",("S",),B_m=3.,L_m=3.,h_m=.5,pedestal_m=.4,pedestal_h_m=.6,
        q_allow_kpa=1000.,mu_soil=.5,overburden_m=0.,uls_dead_factor=1.2,uls_water_factor=1.,
        rebar_layout={"bar_x_mm":16.,"bar_z_mm":16.,"spacing_x_mm":100.,"spacing_z_mm":100.,
            "starter_layout":{"count":4,"diameter_mm":20.,"cover_mm":40.,"link_mm":10.}})
    s=SupportAssembly("S","P",(0,0,0),foundation_id="F")
    r={"Fy_kn":500.,"Fx_kn":10*sign,"Fz_kn":20*sign,"Mx_knm":-12*sign,"Mz_knm":6*sign,"My_knm":0.}
    ans=foundation_screen(f,[s],{"P":{"ULS_combos":{"U":r},"SLS_combos":{"S":r}}},{"U":{"D":1}},{"S":{"D":1}},"EUROCODE_EN1993_EN1992")
    audit=ans["control_line_audit"]["cases"]["U"]["S"]
    ped=audit["pedestal_base"]
    assert ped["N_kn"]==pytest.approx(500+1.2*.4**2*.6*24)
    assert ped["Mx_knm"]==pytest.approx(0) and ped["Mz_knm"]==pytest.approx(0)
    assert ped["section"]["linear_biaxial_ur"]>0
    assert len(audit["control_lines"])==6
    no=foundation_screen(replace(f,rebar_layout=None),[s],{"P":{"ULS_combos":{"U":r},"SLS_combos":{"S":r}}},{"U":{"D":1}},{"S":{"D":1}},"EUROCODE_EN1993_EN1992")
    assert no["control_line_audit"]["cases"]["U"]["S"]["pedestal_base"]["status"]=="NOT_EVALUATED"
    assert all(x["concrete_screen"]["ur"] is None for x in no["control_line_audit"]["cases"]["U"]["S"]["control_lines"])

@pytest.mark.parametrize("sign",[1.,-1.])
def test_partial_contact_integrals_against_independent_grid(sign):
    B=L=4.;N=800.;c=solve_contact(N,sign*740,sign*780,B,L)
    assert c.status=="EQUILIBRIUM" and c.area_pct<100
    x=sign*.9;z=sign*.9;ped=.5;d=.3;a=.6
    r=control_line(c,B,L,x,z,ped,d,a,N,-sign*740,sign*780,0)
    # independent midpoint integration; actual pressure with positive clipping.
    q=(np.arange(900)+.5)*B/900-B/2
    X,Z=np.meshgrid(q,q,indexing="ij");cx=np.maximum(abs(X-x)-ped/2,0);cz=np.maximum(abs(Z-z)-ped/2,0)
    mask=cx*cx+cz*cz<=a*a
    p=np.maximum(0,c.pressure_coefficients[0]+c.pressure_coefficients[1]*2*X/B+c.pressure_coefficients[2]*2*Z/L)*mask
    A=B*L/900**2
    assert r["inside_pressure_kn"]==pytest.approx(p.sum()*A,rel=.002)
    assert r["inside_pressure_first_moments_knm"]==pytest.approx([float((p*X).sum()*A),float((p*Z).sum()*A)],rel=.003)
    assert r["clipped"] is False
