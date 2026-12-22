import math
import numpy as np
import pytest
from core.eta_reference import hst3_reference
from core.weld_path import evaluate_weld_path
from core.anchor_group import tension_eccentricity
from core.bs5950_baseplate import design_baseplate_bs5950
from core.bs_sections import BS_SECTIONS as S

# DIBt ETA-98/0001 20-Jul-2023 tables C2/C4: exact published resistance inputs;
# independent calculated design resistances below, project gamma=1.5 test only.
@pytest.mark.parametrize("size,hef,nt,vs,np_c,np_u",[("M16",100,76/1.4,55.3/1.25,18,38.6/1.5),("M20",120,124.2/1.4,83.9/1.25,35/1.5,49.9/1.5),("M24",125,127/1.41,94/1.5,40/1.5,40)])
@pytest.mark.parametrize("condition",["cracked","uncracked"])
@pytest.mark.parametrize("n,v",[(0,0),(10,5),(20,40),(100,80)])
def test_eta_steel_pullout(size,hef,nt,vs,np_c,np_u,condition,n,v):
    r=hst3_reference(size,hef,25,condition,1.5,n,v)
    p=np_c if condition=="cracked" else np_u
    assert (r["steel_N_Rd_kn"],r["steel_V_Rd_kn"],r["pullout_N_Rd_kn"])==pytest.approx((nt,vs,p))
    assert r["governing_screen"]==pytest.approx(max(n/nt+v/vs,n/p))

@pytest.mark.parametrize("orientation",[0,30,90,135,180])
@pytest.mark.parametrize("case",[(30,0,0,0,0,0),(0,8,-4,0,0,0),(0,0,0,5,-3,0),(10,8,-4,5,-3,2)])
def test_actual_weld_path(orientation,case):
    # Rectangular weld group rotated about the origin; line rectangle analytical moments.
    r=math.radians(orientation);R=np.array([[math.cos(r),-math.sin(r)],[math.sin(r),math.cos(r)]])
    raw=np.array([[-80,-30],[80,-30],[80,30],[-80,30]])
    xy=raw@R.T;segments=[[xy[i].tolist(),xy[(i+1)%4].tolist()] for i in range(4)]
    N,Vx,Vy,Mx,My,T=case;th=5.
    A=th*2*(160+60);Ix=th*(160*60**2/2+60**3/6);Iy=th*(60*160**2/2+160**3/6)
    m=R.T@np.array([Mx,My]);v=R.T@np.array([Vx,Vy])
    expected=max(math.sqrt((N*1000/A+m[0]*1e6*y/Ix-m[1]*1e6*x/Iy)**2+math.hypot(v[0]*1000/A-T*1e6*y/(Ix+Iy),v[1]*1000/A+T*1e6*x/(Ix+Iy))**2) for x,y in raw)
    out=evaluate_weld_path({"segments_mm":segments,"reference_mm":[0,0]},th,220,*case)
    assert out["maximum_stress_mpa"]==pytest.approx(expected)

def test_weld_duplicate_and_reference_shift():
    path={"segments_mm":[[[-50,-25],[50,-25]],[[-50,25],[50,25]]],"reference_mm":[10,0]}
    # 10kN axial at x=10 induces My=-.1kNm about centroid.
    a=evaluate_weld_path(path,5,220,10,0,0,0,0,0)
    b=evaluate_weld_path(path|{"reference_mm":[0,0]},5,220,10,0,0,0,-.1,0)
    assert a["Weld UR"]==pytest.approx(b["Weld UR"])
    with pytest.raises(ValueError):evaluate_weld_path(path|{"segments_mm":path["segments_mm"]*2},5,220,10,0,0,0,0,0)

@pytest.mark.parametrize("axis",[None,"x","y"])
@pytest.mark.parametrize("sign",[-1,1])
def test_lug_vector_equilibrium(axis,sign):
    p=design_baseplate_bs5950(dict(Fx_kn=6*sign,Fy_kn=30,Fz_kn=20*sign,Mx_knm=0,My_knm=5,Mz_knm=0),S["UC 152x152x30"],
        use_shear_lug=True,lug_transfer_axis=axis,lug_grout_gap_mm=25)
    v=p["Bolt shear vectors (screen)"];d=p["Lug transfer (screen)"]
    assert sum(x["Vx_kn"] for x in v)==pytest.approx(0 if axis=="x" else 20*sign)
    assert sum(x["Vy_kn"] for x in v)==pytest.approx(0 if axis=="y" else 6*sign)
    assert sum(x["x_m"]*x["Vy_kn"]-x["y_m"]*x["Vx_kn"] for x in v)==pytest.approx(5)
    assert d["lug_force_kn"]==pytest.approx(20 if axis=="x" else 6 if axis=="y" else 0)

def test_eccentric_tension_group():
    p=[(-100,-100),(-100,100),(100,-100),(100,100)]
    a=tension_eccentricity(p,[10,10,30,30],600)
    assert a["ex"]==50 and a["ey"]==0 and a["psi_ec_N"]==pytest.approx(6/7)
    assert tension_eccentricity(p,[0,0,30,30],600)["psi_ec_N"]==1

@pytest.mark.parametrize("t",[15.,25.,40.])
@pytest.mark.parametrize("kb",[1e5,5e5])
def test_plate_strip_reference(t,kb):
    from core.plate_strip_reference import plate_strip_reference
    b,L,E,F=100.,60.,205000.,20.
    r=plate_strip_reference(dict(strip_width_mm=b,cantilever_mm=L,elastic_modulus_mpa=E),t,275,F,kb)
    assert r["strip_tip_mm"]==pytest.approx(F*1000*L**3/(3*E*b*t**3/12))
    assert r["elastic_bending_mpa"]==pytest.approx(6*F*1000*L/(b*t*t))
    assert r["plate_to_anchor_compliance_ratio"]==pytest.approx(kb*L**3/(3*E*b*t**3/12))
