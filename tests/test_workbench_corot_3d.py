"""Independent rigid-objectivity, energy, planar limit and spatial statics."""
import copy,math
import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from core.workbench_corot_3d import internal,basic,tangent,solve_corotational_3d
from core.workbench_shear_frame import solve_shear_frame
from core.workbench_shear_3d import solve_spatial_shear
from test_workbench_shear_3d import SEC,E,G,AY,AZ,opts,setup
from test_workbench_shear_frame import model as planar_model,opts as planar_opts

def element():
    return {"L":2.,"axes":np.eye(3),"E":E,"G":G,"A":SEC.A,"J":SEC.J,"Iy":SEC.Iyy,"Iz":SEC.Ixx,"Ay":AY,"Az":AZ}

def test_objectivity_and_exact_energy_gradient():
    e=element();r=np.array([.15,-.11,.17]);Q=Rotation.from_rotvec(r).as_matrix();t=np.array([.4,.2,-.3])
    u=np.r_[t,r,Q@[2.,0.,0.]-[2.,0.,0.]+t,r]
    f,energy,_=internal(e,u);assert energy<1e-20;assert np.max(abs(f))<1e-7
    v=np.array([.001,.002,.003,.02,-.03,.01,-.002,.01,-.012,-.01,.04,-.03])
    f,energy,_=internal(e,v);df=[]
    for i in range(12):
        h=np.eye(12)[i]*1e-6
        df.append((internal(e,v+h)[1]-internal(e,v-h)[1])/2e-6)
    assert np.max(abs(np.array(df)-f))/np.max(abs(f))<1e-7
    K=tangent(e,v)
    assert np.max(abs(K-K.T))<1e-8

def test_small_load_3d_linear_limit():
    m=setup(point=(1.2,2.,3.),rotation=29.,load=(.0002,-.0003,.0005,.0001,.0002,-.0001))
    o=opts("corotational_3d");o["subdivisions"]=2
    r=solve_corotational_3d(m,o);linear=solve_spatial_shear(m,opts())
    a=np.array(r["node_displacements_m_rad"]["B"]);b=np.array(linear["node_displacements_m_rad"]["B"])
    # Nonlinear correction scales quadratically with load; the initial
    # finite load differs 3.4e-9, so independently test the asymptotic limit
    # at one tenth load without relaxing the frozen 1e-9 comparison.
    err=np.max(abs(a-b))
    for key in m["interface_loads"][0]["actions_by_case"]["D"]:m["interface_loads"][0]["actions_by_case"]["D"][key]*=.1
    small=solve_corotational_3d(m,o);small_linear=solve_spatial_shear(m,opts())
    err2=np.max(abs(np.array(small["node_displacements_m_rad"]["B"])-small_linear["node_displacements_m_rad"]["B"]))
    assert err2<1e-9 and err2<err/30
    assert r["equilibrium"]["status"]=="PASS"
    assert max(abs(x) for x in r["equilibrium"]["residual_fx_fy_fz_mx_my_mz"])<1e-6

def test_planar_limit_same_mesh():
    m=planar_model(L=2,P=5,axial=-50)
    o=planar_opts("corotational",4);r=solve_shear_frame(m,o)
    o["method"]="corotational_3d";z=solve_corotational_3d(m,o)
    assert np.array(z["node_displacements_m_rad"]["B"])[[0,1,5]]==pytest.approx(r["node_displacements_m_rad"]["B"],abs=2e-7,rel=1e-6)
    assert z["equilibrium"]["status"]=="PASS"

def test_spatial_combined_loads_current_resultants():
    from shear_3d_external_reference import fixture
    m,o=fixture();m["members"][1]["releases_j"]=[False]*6
    # Separate concurrent signed physical actions: explicit project loads,
    # not a code generator claim.
    m["interface_loads"][0]["actions_by_case"]["W"]={"FX":2.5,"FZ":1.2}
    m["interface_loads"][1]["actions_by_case"]["E"]={"FX":-1.2,"FZ":2.2,"MY":.2}
    m["load_combinations"]["ULS"]["C"]={"D":1.2,"W":1.,"E":.8}
    o.update(method="corotational_3d",subdivisions=2)
    z=solve_corotational_3d(m,o);eq=z["equilibrium"];assert eq["status"]=="PASS"
    total=np.zeros(6);origin=np.array(eq["moment_datum_xyz_m"])
    for node in z["convergence"]["mesh_equilibrium_witness"]:
        p=np.array(node["current_xyz_m"])-origin
        v=np.array(node["applied_fx_fy_fz_mx_my_mz"])+node["reaction_fx_fy_fz_mx_my_mz"]
        total+=np.r_[v[:3],v[3:]+np.cross(p,v[:3])]
    assert np.max(abs(total))<1e-6
    assert z["combination_factors"]=={"D":1.2,"W":1.,"E":.8}

def test_unsupported_release_and_unstable_refusal():
    m=setup(released=True,member_load=True,load=(0,2,3,0,0,0))
    with pytest.raises(ValueError,match="releases"):solve_corotational_3d(m,opts("corotational_3d"))
    m=setup(load=(-1e7,.01,0,0,0,0))
    with pytest.raises(ValueError):solve_corotational_3d(m,opts("corotational_3d"))

def test_slender_euler_buckling_screen_and_supercritical_refusal():
    L=10.;I=min(SEC.Iyy,SEC.Ixx);Pcr=math.pi**2*E*I/(4*L*L)
    m=setup(point=(L,0.,0.),load=(-.2*Pcr,0.,.001,0.,0.,0.))
    o=opts("corotational_3d");o["subdivisions"]=8
    r=solve_corotational_3d(m,o);v=r["convergence"]["linearized_buckling_screen"]
    assert v["status"]=="ESTIMATE_ONLY"
    assert v["elastic_load_factor"]==pytest.approx(5.,rel=.015)
    m=setup(point=(L,0.,0.),load=(-1.1*Pcr,0.,.001,0.,0.,0.))
    with pytest.raises(ValueError):solve_corotational_3d(m,o)
