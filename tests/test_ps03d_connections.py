import math
import pytest
from core.flexible_plate import strip_contact
from core.eta_group import group_reference,shear_reference
from core.plate_contact import compatible_plate
from core.bs5950_baseplate import design_baseplate_bs5950
from core.bs_sections import BS_SECTIONS as S
from core.anchor_group import bolt_shear_vectors

PTS=[(-100,-100),(-100,100),(100,-100),(100,100)]
DETAIL=dict(member_thickness_mm=350.,minimum_member_thickness_mm=150.,minimum_edge_mm=60.,minimum_spacing_mm=60.,psi_re_N=1.)

@pytest.mark.parametrize("t",[.015,.025,.05])
@pytest.mark.parametrize("N,M",[(-40,0),(30,8),(0,-8),(100,0)])
def test_flexible_equilibrium(t,N,M):
    x=[-.13,-.13,.13,.13]
    a=strip_contact(.35,.35,t,205e6,x,N,M,2e6,2e5,24)
    assert a["compression_kn"]-sum(a["tensions_kn"])==pytest.approx(N,abs=5e-5)
    assert a["compression_first_knm"]-sum(p*f for p,f in zip(x,a["tensions_kn"]))==pytest.approx(M,abs=2e-5)
    assert min(a["tensions_kn"])>=0 and a["peak_pressure_kpa"]>=0
    if M==0:assert max(a["tensions_kn"])-min(a["tensions_kn"])<1e-4
    if N>0 and M==0:assert sum(a["tensions_kn"])==pytest.approx(0.,abs=1e-5)

def test_prying_relative_to_rigid():
    x=[-.13,-.13,.13,.13];coords=[(-.13,-.13),(-.13,.13),(.13,-.13),(.13,.13)]
    r=compatible_plate(.35,.35,coords,-40,0,0,2e6,2e5)
    a=strip_contact(.35,.35,.015,205e6,x,-40,0,2e6,2e5,24)
    b=strip_contact(.35,.35,.05,205e6,x,-40,0,2e6,2e5,24)
    assert sum(r["tensions_kn"])==pytest.approx(40)
    assert sum(a["tensions_kn"])>46 and a["compression_kn"]>6
    assert sum(b["tensions_kn"])==pytest.approx(40,abs=1e-4)

@pytest.mark.parametrize("size,hef,ksp",[("M16",100,38.6),("M20",120,49.9),("M24",125,60.)])
@pytest.mark.parametrize("concrete,k",[("cracked",7.7),("uncracked",11.)])
@pytest.mark.parametrize("edge",[75.,125.,250.,400.])
def test_group_edge_area_reference(size,hef,ksp,concrete,k,edge):
    half=1.5*hef;clip=(-100-edge,100+edge,-100-edge,100+edge)
    r=group_reference(size,hef,concrete,1.5,PTS,[10]*4,clip,DETAIL)
    all4=next(v for v in r["states"] if len(v["anchors"])==4)
    # Four equal anchors with overlapping squares: rectangular union.
    ratio=(200+2*min(edge,half))**2/(2*half)**2
    assert all4["area_ratio"]==pytest.approx(ratio)
    assert all4["cone_Rd_kn"]==pytest.approx(k*math.sqrt(20)*hef**1.5/1500*ratio*min(.7+.3*edge/half,1))
    sp=(1.9 if size=="M20" else 1.5)*hef
    assert all4["split_Rd_kn"]==pytest.approx(ksp/1.5*(200+2*min(edge,sp))**2/(2*sp)**2*min(.7+.3*edge/sp,1))
    assert all4["N_kn"]==40 and all4["psi_ec"]==1

@pytest.mark.parametrize("direction",[(10,0,0),(0,10,0),(0,0,2),(-5,5,1)])
def test_eta_shear_edge_and_pryout(direction):
    vectors=bolt_shear_vectors([(x/1000,y/1000) for x,y in PTS],*direction)
    r=shear_reference("M16",100,"cracked",1.5,PTS,vectors,(-200,200,-200,200),DETAIL)
    # edge projected length 400 mm, height 150, individual reference 45000 mm².
    edge=r["edges"][0];c=100;ratio=400*150/(4.5*c*c)
    basic=1.7*16**(.1*math.sqrt(100/c))*100**(.1*(16/c)**.2)*math.sqrt(20)*c**1.5/1500
    # worst possible along-row eccentricity is 100.
    assert edge["Rd_kn"]==pytest.approx(basic*ratio*.9/(1+200/300))
    assert edge["V_kn"]==pytest.approx(sum(math.hypot(v["Vx_kn"],v["Vy_kn"]) for v in vectors))
    assert r["pryout"]["Rd_kn"]>0

def test_installation_warning_and_actual_integration():
    rx=dict(Fx_kn=8.,Fy_kn=40.,Fz_kn=-5.,Mx_knm=6.,My_knm=2.,Mz_knm=-4.)
    bp=design_baseplate_bs5950(rx,S["UC 152x152x30"],anchor_orientation="overhead_hanger",bolt_dia="M16",embed_depth_mm=100,fcu_mpa=25.,
        concrete_contact_k_kn_m3=2e6,anchor_axial_k_kn_m=2e5,eta_hst3_concrete="cracked",eta_gamma_concrete=1.5,
        eta_group_detail=DETAIL|{"minimum_edge_mm":110.},flexible_plate_strip={"axis":"x","elastic_modulus_mpa":205000})
    assert bp["Status"]=="FAIL" and not bp["ETA group reference"]["installation_minima_met"]
    assert bp["Flexible plate contact screen"]["tensions_kn"]
    assert bp["Gov. UR"]>=bp["ETA group reference"]["governing_screen"]
