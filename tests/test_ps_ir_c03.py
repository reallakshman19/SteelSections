"""Retained Stage 2 12-state plate matrix, signed equilibrium and mesh falsifiers."""
import itertools
import numpy as np
import pytest
from core.plate2d import solve_plate,plate2d_screen,_matrices
COORDS=[(-.13,-.16),(-.13,.16),(.13,-.16),(.13,.16)]
def args(t,loads,n):return (.35,.42,t,205e6,.3,COORDS,*loads,2e6,2e5,.15,.18,n)

@pytest.mark.parametrize("t", [.015,.025,.05])
@pytest.mark.parametrize("loads",[(-40,0,0),(30,8,5),(0,-8,3),(100,0,0)])
@pytest.mark.parametrize("n",[3,6,12])
def test_retained_dense_sparse_matrix(t,loads,n):
    a=solve_plate(*args(t,loads,n),solver="dense",return_fields=True)
    b=solve_plate(*args(t,loads,n),solver="sparse",return_fields=True)
    for key in ("tensions_kn","compression_kn","compression_first_knm","peak_pressure_kpa",
                "max_elastic_bending_stress_mpa","max_displacement_mm","residual_force_moments"):
        np.testing.assert_allclose(a[key],b[key],rtol=1e-9,atol=1e-7)
    assert max(abs(x) for x in b["residual_force_moments"])<1e-6
    assert min(b["fields"]["pressure_kpa"])>=0
    assert len(b["fields"]["nodes_xy_m"])==b["nodes"]
    assert len(b["fields"]["elements"])==b["elements"]
    assert b["fields"]["elements"]==a["fields"]["elements"]
    np.testing.assert_allclose(a["fields"]["w_mm"],b["fields"]["w_mm"],rtol=1e-9,atol=1e-7)

@pytest.mark.parametrize("solver",["dense","sparse"])
def test_uniform_and_duplicate(solver):
    a=list(args(.025,(100,0,0),6));a[-3:-1]=[.35,.42]
    r=solve_plate(*a,solver=solver)
    assert r["peak_pressure_kpa"]==pytest.approx(100/(.35*.42),rel=1e-6)
    assert r["max_displacement_mm"]==pytest.approx(100/(.35*.42)/2e6*1000,rel=1e-6)
    a[5]=COORDS+[COORDS[0]]
    with pytest.raises(ValueError,match="Duplicate"):solve_plate(*a,solver=solver)

def test_mirror_and_patch_curvature():
    a=solve_plate(*args(.025,(-30,2,4),6),solver="sparse")
    b=solve_plate(*args(.025,(-30,-2,-4),6),solver="sparse")
    assert a["tensions_kn"]==pytest.approx(b["tensions_kn"][::-1],abs=1e-7)
    hx,hy=.12,.17;k=.005;xy=np.array([[0,0],[hx,0],[hx,hy],[0,hy]])
    u=np.ravel(np.c_[k*xy[:,0]**2/2,k*xy[:,0],np.zeros(4)])
    for xi,eta in itertools.product([-1/np.sqrt(3),1/np.sqrt(3)],repeat=2):
        _,B,S=_matrices(xi,eta,hx,hy)
        np.testing.assert_allclose(B@u,[k,0,0],atol=1e-12)
        np.testing.assert_allclose(S@u,[0,0],atol=1e-12)

def test_review_when_no_refinement():
    spec=dict(elastic_modulus_mpa=205000,poisson_ratio=.3,patch_B_mm=150,patch_L_mm=180,divisions=3,solver="sparse")
    res=plate2d_screen(spec,.35,.42,.025,COORDS,dict(normal_signed_kn=30,first_x_knm=8,first_y_knm=5),2e6,2e5,275)
    assert res["mesh_refinement"]["status"]=="REVIEW"
    assert res["coarse_screen"]["solver"]=="sparse"
    with pytest.raises(ValueError):solve_plate(*args(.025,(100,0,0),6),solver="unsupported")
