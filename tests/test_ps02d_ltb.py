import math,json
from dataclasses import replace
import numpy as np
import pytest
from scipy.linalg import eigh
from numpy.polynomial.legendre import Legendre,leggauss
from core.bs_sections import BS_SECTIONS as S
from core.open_section_warping import sectorial_properties
from core.ltb_solver import coupled_modes,DOFS
from core.frame_solver import build_and_solve,SupportInput

F=dict(lateral="fixed",slope="free",twist="fixed",warping="free")
C=dict(F,slope="fixed")
U=dict.fromkeys(DOFS,"free")
E=205e6;G=E/2.6
SHAPES=["UC 152x152x30","UB 203x133x25","UC 203x203x46","UB 305x165x40"]

def props(name):
    s=S[name];g=sectorial_properties(s);return s,g["Cw_m6"],(s.Ixx+s.Iyy)/s.A

@pytest.mark.parametrize("name",SHAPES)
@pytest.mark.parametrize("L,M,P",[(2,50,0),(4,-50,0),(6,50,20),(3,30,-40)])
def test_fork_modes_closed_form(name,L,M,P):
    s,cw,r2=props(name);actual=coupled_modes(L,E,G,s.Iyy,s.J,cw,r2,[(0,M,P),(L,M,P)],F,F,elements=20)
    refs=[]
    for n in range(1,10):
        k=n*math.pi/L;A=E*s.Iyy*k*k;B=G*s.J+E*cw*k*k
        # Determinant = 0; use symmetric 2x2 signed eigenvalue instead of FE.
        Q=np.array([[P/A,M/math.sqrt(A*B)],[M/math.sqrt(A*B),P*r2/B]])
        refs.extend(1/v for v in np.linalg.eigvalsh(Q) if v>0)
    assert actual==pytest.approx(sorted(refs)[:3],rel=.0015)

def ritz_cantilever(L,E,G,s,cw,warp_fixed,load_height=0):
    # Integrate v'' analytically out of potential energy for constant M.
    # Independent global polynomial basis for twist only.
    xi,w=leggauss(40);x=(xi+1)*L/2
    pol=[]
    for n in range(11):
        # Legendre domain conversion preserves original polynomial; use explicit
        # shifted x coordinate and dimensionless root powers instead.
        p=Legendre.basis(n).convert(kind=np.polynomial.Polynomial)
        q=p(np.polynomial.Polynomial([-1,2/L]))*np.polynomial.Polynomial([0,1/L])**(2 if warp_fixed else 1)
        pol.append(q)
    v=np.array([p(x) for p in pol]);d=np.array([p.deriv()(x) for p in pol]);dd=np.array([p.deriv(2)(x) for p in pol])
    W=w*L/2;K=G*s.J*(d*W)@d.T+E*cw*(dd*W)@dd.T;H=(v*W)@v.T/(E*s.Iyy)
    from scipy.optimize import brentq
    p=np.array([p(L) for p in pol]);Q=load_height*np.outer(p,p)
    f=lambda a:eigh(K-a*a*H-a*Q,subset_by_index=[0,0],eigvals_only=True)[0]
    hi=1.
    while f(hi)>0:hi*=2
    return brentq(f,0,hi)

@pytest.mark.parametrize("name",SHAPES[:2])
@pytest.mark.parametrize("warp",[False,True])
def test_cantilever_independent_ritz(name,warp):
    s,cw,r2=props(name);L=3.
    expect=ritz_cantilever(L,E,G,s,cw,warp)
    a=coupled_modes(L,E,G,s.Iyy,s.J,cw,r2,[(0,1,0),(L,1,0)],dict(C,warping="fixed" if warp else "free"),U,elements=24)[0]
    assert a==pytest.approx(expect,rel=.003)

@pytest.mark.parametrize("h",[-.3,-.15,0,.15,.3])
def test_load_height_sensitivity(h):
    s,cw,r2=props(SHAPES[1]);L=2.5
    a=coupled_modes(L,E,G,s.Iyy,s.J,cw,r2,[(0,1,0),(L,1,0)],C,U,[(L,h)],elements=24)[0]
    assert a==pytest.approx(ritz_cantilever(L,E,G,s,cw,False,h),rel=.003)

@pytest.mark.parametrize("shape",["UB","UC","PFC"])
@pytest.mark.parametrize("index",[0,1,2,3])
def test_sharp_sectorial_independent(shape,index):
    s=[s for s in S.values() if s.section_type==shape][index];g=sectorial_properties(s);h=s.D-s.T
    if shape!="PFC":
        expect=s.T*s.B**3*h**2/24
        assert g["Cw_m6"]==pytest.approx(expect)
        assert g["shear_center_x_from_centroid_m"]==pytest.approx(0.,abs=1e-12)
    else:
        b=s.B-s.t/2
        ew=3*s.T*b*b/(s.t*h+6*s.T*b)
        centroid=s.T*b*b/(s.t*h+2*s.T*b)
        assert g["shear_center_x_from_centroid_m"]==pytest.approx(-ew-centroid)
        # analytical variance of sectorial coordinate (top/bottom flange, web).
        cw=s.t*ew**2*h**3/12+2*s.T*h*h/4*(b**3/3-ew*b*b+ew*ew*b)
        assert g["Cw_m6"]==pytest.approx(cw)

@pytest.mark.parametrize("typ,span,rest",[("Goalpost","Beam",(F,F)),("Inverted Goalpost","Beam",(F,F)),("Cantilever","Arm",(C,U)),("L-Type","Arm",(C,U)),("T-Post","Arm_R",(C,U))])
def test_actual_concurrent_span(typ,span,rest):
    inp=SupportInput(typ,2.5,1.8,SHAPES[0],SHAPES[1],35,10,8,45,4)
    cfg=replace(inp.analysis,ltb_profiles_json=json.dumps({span:{"start":rest[0],"end":rest[1]}}))
    r=build_and_solve(replace(inp,analysis=cfg))["coupled_member_ltb"]
    assert r["alpha_cr"]>0 and len(r["spans"][span]["cases"])==5
    assert r["spans"][span]["length_m"]==pytest.approx(.9 if typ=="T-Post" else 1.8)

def test_rigid_body_and_config_rejected():
    s,cw,r2=props(SHAPES[0])
    with pytest.raises(ValueError):coupled_modes(2,E,G,s.Iyy,s.J,cw,r2,[(0,1,0),(2,1,0)],U,U)
