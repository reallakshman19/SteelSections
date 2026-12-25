"""Independent source-field, integral and actual native PyNite line-load checks."""
import math
import numpy as np
import pytest
from Pynite import FEModel3D
from core.member_line_load import LineIntensity

@pytest.mark.parametrize("a,b,wa,wb",[(0.,1.,-4.,-4.),(.25,.75,-4.,-4.),(.25,.75,-2.,-6.),(0.,1.,-4.,4.)])
def test_native_line_force_moment_and_independent_integral(a,b,wa,wb):
    L=4.;load=LineIntensity(a,b,(0,wa,0),(0,wb,0),"global")
    fe=FEModel3D();fe.add_node("A",0,0,0);fe.add_node("B",L,0,0)
    fe.add_material("S",210e6,80e6,.3,77);fe.add_section("R",.01,1e-4,1e-4,1e-5)
    fe.add_member("M","A","B","S","R");fe.def_support("A",True,True,True,True,True,True)
    load.apply_to_pynite(fe,"M","D");fe.add_load_combo("U",{"D":1.})
    fe.analyze_linear()
    # Independent exact Simpson integral of vector intensity and x*q(x).
    x0,x1=L*a,L*b;ell=x1-x0;xm=(x0+x1)/2;wm=(wa+wb)/2
    F=ell*(wa+4*wm+wb)/6
    M=ell*(x0*wa+4*xm*wm+x1*wb)/6
    np.testing.assert_allclose(load.resultants((0,0,0),(L,0,0)),([0,F,0],[0,0,M]),atol=1e-11)
    assert fe.nodes["A"].RxnFY["U"]==pytest.approx(-F,abs=1e-9)
    assert fe.nodes["A"].RxnMZ["U"]==pytest.approx(-M,abs=1e-9)
    if a==0 and b==1 and wa==wb:
        assert fe.nodes["B"].DY["U"]==pytest.approx(wa*L**4/(8*210e6*1e-4),rel=1e-8)
    assert not fe.members["M"].PtLoads and fe.members["M"].DistLoads

def test_clip_and_opposite_sign_zero_resultant_retains_couple():
    load=LineIntensity(.2,.9,(1,-4,2),(-1,4,-2),"global")
    i=(6,7,8);j=(10,7,8)
    F,M=load.resultants(i,j)
    assert math.hypot(*F)<1e-12 and math.hypot(*M)>1.
    x=(8,7,8)
    f0,m0=load.clip_to_subspan(0,.5).resultants(i,x)
    f1,m1=load.clip_to_subspan(.5,1).resultants(x,j)
    np.testing.assert_allclose(f0+f1,F,atol=1e-12)
    np.testing.assert_allclose(m0+m1,M,atol=1e-12)

def test_local_rotated_basis_signed_components():
    R=np.array([[0,-1,0],[1,0,0],[0,0,1]])
    load=LineIntensity(0,1,(0,-2,0),(0,-2,0),"local")
    F,M=load.resultants((0,0,0),(0,3,0),R)
    np.testing.assert_allclose(F,[6,0,0])
    np.testing.assert_allclose(M,[0,0,-9])
    with pytest.raises(ValueError):load.global_ends(np.diag([-1,1,1]))

@pytest.mark.parametrize("args",[(0,0,(0,1,0),(0,1,0),"global"),(0,1,(0,1,0),(0,1,0),"projected"),(0,1,(0,float("nan"),0),(0,1,0),"local"),(0,1,(0,True,0),(0,1,0),"global")])
def test_invalid_data_not_coerced(args):
    with pytest.raises(ValueError):LineIntensity(*args)

@pytest.mark.parametrize("endpoints",[((2,0,1),(5,0,5)),((5,0,5),(2,0,1))])
def test_actual_local_axes_on_oblique_and_reversed_horizontal_member(endpoints):
    i,j=endpoints
    ux=(np.asarray(j)-np.asarray(i))/5
    uy=np.array([0.,1.,0.]);uz=np.cross(ux,uy)
    R=np.column_stack((ux,uy,uz))
    q0=(1.,-4.,2.);q1=(-2.,-6.,-1.)
    load=LineIntensity(.2,.8,q0,q1,"local")
    fe=FEModel3D();fe.add_node("A",*i);fe.add_node("B",*j)
    fe.add_material("S",210e6,80e6,.3,77);fe.add_section("R",.01,1e-4,1e-4,1e-5)
    fe.add_member("M","A","B","S","R");fe.def_support("A",True,True,True,True,True,True)
    np.testing.assert_allclose(fe.members["M"].T()[:3,:3].T,R,atol=1e-12)
    load.apply_to_pynite(fe,"M","D");fe.add_load_combo("U",{"D":1.})
    fe.analyze_linear()
    # Independent Simpson integral about fixed i-end, not the same analytical implementation.
    w0=R@q0;w1=R@q1;wm=(w0+w1)/2;ell=3.
    F=ell*(w0+4*wm+w1)/6
    M=ell*(np.cross(ux,w0)+4*np.cross(2.5*ux,wm)+np.cross(4*ux,w1))/6
    n=fe.nodes["A"]
    np.testing.assert_allclose([n.RxnFX["U"],n.RxnFY["U"],n.RxnFZ["U"]],-F,atol=1e-9)
    np.testing.assert_allclose([n.RxnMX["U"],n.RxnMY["U"],n.RxnMZ["U"]],-M,atol=1e-9)
