"""Independent hand/geometry oracles; no fabricated STAAD output."""
import math
from dataclasses import replace
import numpy as np
import pytest
from core.bs_sections import BS_SECTIONS as S
from core.bs5950_check import (check_member_bs5950, classify_section_bs5950,
    perry_robertson_pc, compute_torsional_stresses_mpa)
from core.bs5950_baseplate import design_baseplate_bs5950, _map_anchor_forces
from core.anchor_group import bolt_coordinates, bolt_shear_vectors, projected_area
from core.bs5950_welds import _weld_group_properties_mm, check_fillet_weld_bs5950
from core.contact_polygon import solve_contact
from core.strip_actions import strip_actions
from core.input_rows import parse_pipe_rows

ZERO=dict(Fx_kn=0.,Fy_kn=0.,Fz_kn=0.,Mx_knm=0.,My_knm=0.,Mz_knm=0.)
FORCE=dict(Vy_kn=0.,Vz_kn=0.,Mx_knm=0.,My_knm=0.,F_comp_kn=0.,F_tens_kn=0.,T_knm=0.,L_m=1.,Le_x_m=1.,Le_y_m=1.,L_ltb_m=1.)
# 7 families x 5 stresses: direct axial tension and elastic upper bound on
# cross-sectional bending; same dimensional identities independent of code.
FAMILIES=["UC","UB","PFC","SHS","RHS","CHS","EA"]
@pytest.mark.parametrize("family",FAMILIES)
@pytest.mark.parametrize("ratio",[.1,.3,.7,.9999,1.0001])
def test_steel_axial_tension(family,ratio):
    s=next(s for s in S.values() if s.section_type==family and s.T<=.016)
    r=check_member_bs5950(s,{**FORCE,"F_tens_kn":ratio*275000*s.A})
    assert r["Gov. UR"]==pytest.approx(ratio,rel=1e-10)
    assert (r["Status"]=="FAIL")== (ratio>1)

def test_catalogue_inventory_and_ea_uncertainty():
    assert len(S)==89 and sum(s.section_type=="EA" for s in S.values())==7
    for sec in S.values():
        assert sec.A>0 and sec.J>0 and sec.mass_kg_m>0
        if sec.section_type=="EA":
            assert "Principal-axis" in check_member_bs5950(sec,FORCE)["Review warnings"]

def test_chs_compression_and_rhs_shear():
    s=replace(next(s for s in S.values() if s.section_type=="CHS"),D=.3,t=.003,T=.003)
    assert classify_section_bs5950(s,275).startswith("Class 3")
    assert classify_section_bs5950(s,275,True).startswith("Class 4")
    r=next(s for s in S.values() if s.section_type=="RHS")
    ans=check_member_bs5950(r,FORCE)
    assert ans["Av_y (m2)"]==pytest.approx(r.A*r.D/(r.D+r.B))
    assert ans["Av_z (m2)"]==pytest.approx(r.A*r.B/(r.D+r.B))
    stressed=check_member_bs5950(r,{**FORCE,"Vz_kn":.9*165000*ans["Av_z (m2)"],"My_knm":1})
    assert stressed["Mcy (kNm)"]<ans["Mcy (kNm)"]

@pytest.mark.parametrize("orientation",["floor_post","overhead_hanger","wall_bracket"])
@pytest.mark.parametrize("rotation",[False,True])
@pytest.mark.parametrize("normal",[-80.,80.])
def test_anchor_normal_orientations(orientation,rotation,normal):
    force={**ZERO, "Fx_kn" if orientation=="wall_bracket" else "Fy_kn":normal}
    m=_map_anchor_forces(force,orientation,rotation)
    compression=normal>0 if orientation!="overhead_hanger" else normal<0
    assert m["Fc_kn"]== (80 if compression else 0)
    assert m["Ft_net_kn"]== (0 if compression else 80)

@pytest.mark.parametrize("count",[4,6])
@pytest.mark.parametrize("torque",[-9.6,0,9.6])
@pytest.mark.parametrize("vx,vy",[(0,0),(6,-11)])
def test_anchor_shear_equilibrium(count,torque,vx,vy):
    points=bolt_coordinates(.26,.38,count)
    b=bolt_shear_vectors(points,vx,vy,torque)
    assert sum(v["Vx_kn"] for v in b)==pytest.approx(vx,abs=1e-12)
    assert sum(v["Vy_kn"] for v in b)==pytest.approx(vy,abs=1e-12)
    assert sum(v["x_m"]*v["Vy_kn"]-v["y_m"]*v["Vx_kn"] for v in b)==pytest.approx(torque,abs=1e-12)

def test_projection_clipped_and_disjoint():
    assert projected_area([(0,0),(1,0)],1,(-5,5,-5,5))==6
    assert projected_area([(0,0),(1,0)],1,(0,1,-.5,.5))==1
    assert projected_area([(0,0),(3,0)],1,(-5,5,-5,5))==8

@pytest.mark.parametrize("family",["UC","UB","RHS","SHS","CHS"])
@pytest.mark.parametrize("axial",[20.,-35.])
@pytest.mark.parametrize("throat",[2.8,5.6])
def test_weld_axial_reference(family,axial,throat):
    s=next(s for s in S.values() if s.section_type==family)
    D,B,t=s.D*1000,s.B*1000,s.t*1000
    length=math.pi*D if family=="CHS" else 2*(D+B) if family in {"RHS","SHS"} else 4*B-2*t+2*D
    area=length*throat
    assert _weld_group_properties_mm(s,throat)[0]==pytest.approx(area)
    d=check_fillet_weld_bs5950(s,axial,0,0,0,0,leg_mm=throat/.7)
    assert d["Weld UR"]==pytest.approx(abs(axial)*1000/(area*220))

# 30 independent uniform/full-contact, uniaxial triangular and corner oracles.
@pytest.mark.parametrize("B,L",[(2.,1.),(1.,2.),(3.,3.)])
@pytest.mark.parametrize("sx,sz",[(1,1),(-1,1),(1,-1),(-1,-1)])
def test_contact_corner(B,L,sx,sz):
    P=100.; ex=sx*.48*B;ez=sz*.48*L
    ans=solve_contact(P,P*ez,P*ex,B,L)
    assert ans.status=="EQUILIBRIUM"
    assert ans.q_max==pytest.approx(6*P/(.08*B*.08*L),rel=1e-7)
    assert ans.area_pct==pytest.approx(.32,rel=1e-7)
    assert ans.residual<1e-8

@pytest.mark.parametrize("B,L",[(2.,1.),(1.,2.),(3.,3.)])
@pytest.mark.parametrize("ex,ez",[(0,0),(.05,.05),(-.05,.05),(.25,0),(0,-.25),(.30,.10)])
def test_contact_general(B,L,ex,ez):
    P=100.;r=solve_contact(P,P*ez*L,P*ex*B,B,L)
    assert r.status=="EQUILIBRIUM" and r.residual<1e-8
    if abs(ex)+abs(ez)<=1/6:
        assert r.q_max==pytest.approx(P/(B*L)*(1+6*(abs(ex)+abs(ez))))
    elif ez==0 or ex==0:
        assert r.q_max==pytest.approx(2*P/(B*L*.75))
    else:
        # independent high-order Gauss quadrature on x intervals split by zero line.
        c,a,b=r.pressure_coefficients
        breaks=sorted(set([-1.,1.]+[x for z in [-1.,1.] if a and -1<(x:=-(c+b*z)/a)<1]))
        g,w=np.polynomial.legendre.leggauss(8);force=mx=mz=0.
        for u,v in zip(breaks,breaks[1:]):
            for x,wx in zip((g+1)*(v-u)/2+u,w*(v-u)/2):
                cuts=sorted(set([-1.,1.]+[z for z in [-(c+a*x)/b] if -1<z<1]))
                for lo,hi in zip(cuts,cuts[1:]):
                    for z,wz in zip((g+1)*(hi-lo)/2+lo,w*(hi-lo)/2):
                        q=max(0,c+a*x+b*z)*wx*wz*B*L/4
                        force+=q;mx+=q*z*L/2;mz+=q*x*B/2
        assert (force,mx,mz)==pytest.approx((P,P*ez*L,P*ex*B),abs=1e-7)

def test_no_contact_and_strip_jump():
    assert solve_contact(-1,0,0,2,1).status=="NO_EQUILIBRIUM"
    r=strip_actions(4,2,2,40,[(100,7),(80,-4)])
    assert r["status"]=="EQUILIBRIUM" and r["end_residual"]<1e-7
    left,right=[r for r in r["rows"] if r["x_m"]==-1]
    assert right["V_kn"]-left["V_kn"]==pytest.approx(-100)
    assert right["M_knm"]-left["M_knm"]==pytest.approx(7)

def test_pipe_grid_no_silent_partial():
    assert not parse_pipe_rows([{"label":None,"offset_ratio":float("nan")}])
    with pytest.raises(ValueError): parse_pipe_rows([{"label":"broken","offset_ratio":.5}])
    assert parse_pipe_rows([{"offset_ratio":0,"fy_vertical_kn":10,"fz_friction_kn":float("nan")}])[0].offset_ratio==0

@pytest.mark.parametrize("B,L",[(1.8,2.4),(2.4,1.8),(2.,2.),(3.,2.)])
@pytest.mark.parametrize("N",[25.,60.,100.,180.,240.])
def test_pad_uniform_bearing_and_depth(B,L,N):
    from core.bs8110_footing import design_pad_footing_bs8110
    r={**ZERO,"Fy_kn":N}
    h=.5;ped=.45;hp=.5;soil=.3
    W=B*L*h*24+ped**2*hp*24+(B*L-ped**2)*soil*18
    out=design_pad_footing_bs8110(r,r,B,L,h,250.)
    # Exact uniform dry SLS contact (rounded display), and flexure screen
    # based on uniform gross ULS bearing and full cantilever outstand.
    assert out["q_max (kPa)"]==pytest.approx((N+W)/(B*L),abs=.051)
    assert out["Contact Area (%)"]==100.
    mu=(N+1.4*W)/(B*L)*max((B-ped)/2,(L-ped)/2)**2/2
    assert out["Mu (kN·m/m)"]==pytest.approx(mu,abs=.0051)

def test_empty_explicit_pipe_list_rejected():
    from core.frame_solver import SupportInput, build_frame_topology
    with pytest.raises(ValueError,match="empty"):
        build_frame_topology(SupportInput("Goalpost",2,2,"UC 152x152x30","UB 203x133x25",10,0,0,pipe_loads=()))

def test_batch_csv_zero_and_row_error():
    from core.batch_transport import projects_from_csv
    template={"input":{"support_type":"L-Type","pipe_loads":None},"design":{"baseplate":{},"footing":{}}}
    data="support_tag,support_type,height_m,width_m,beam_section,fy_vertical_kn,load_offset_ratio\nA,L-Type,2,1,UB 203x133x25,10,0\nB,L-Type,bad,1,UB 203x133x25,10,0\n"
    p=projects_from_csv(data,template)
    assert p[0]["input"]["load_offset_ratio"]==0 and p[1]["parse_error"]
@pytest.mark.parametrize("family",["EA","PFC"])
@pytest.mark.parametrize("throat",[2.8,5.6])
def test_open_weld_line_area(family,throat):
    s=next(s for s in S.values() if s.section_type==family)
    D,B,t,T=(v*1000 for v in (s.D,s.B,s.t,s.T))
    perimeter=2*(B+D) if family=="EA" else 2*D+4*B-2*t
    a,zx,zy,j=_weld_group_properties_mm(s,throat)
    assert a==pytest.approx(perimeter*throat)
    assert min(zx,zy,j)>0
