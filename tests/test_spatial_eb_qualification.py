"""Independent falsifiers for the optional spatial finite-rotation EB route.

Reference limits are frozen before external runs: same-mesh Bentley 1% X,
0.5% M; analytical axial/torsion 1e-6 relative; force/moment balance uses
unaltered physical tolerances; all three spatial directions retained.
"""
import copy,json,math
import numpy as np
import pytest
from scipy.optimize import brentq
from scipy.spatial.transform import Rotation
from core.workbench_corot_3d import solve_corotational_3d,internal,external
from core.design_api import design_json
from core.workbench_shear_frame import solve_shear_frame
from test_workbench_shear_3d import setup,SEC,E,G
from b5_public_benchmark import public_b5_model

def eb(sub=2,combo="C"):
    return {"method":"corotational_eb_3d","combination":combo,"subdivisions":sub,"shear_areas":{},"use_aisc_gross_web":False}

def phys(r):
    total=np.zeros(6);origin=np.array(r["equilibrium"]["moment_datum_xyz_m"])
    for n in r["convergence"]["mesh_equilibrium_witness"]:
        x=np.array(n["current_xyz_m"])-origin
        a=np.array(n["applied_fx_fy_fz_mx_my_mz"])+n["reaction_fx_fy_fz_mx_my_mz"]
        total+=np.r_[a[:3],a[3:]+np.cross(x,a[:3])]
    assert r["equilibrium"]["status"]=="PASS"
    assert np.all(abs(total)<=np.array(r["equilibrium"]["tolerance_fx_fy_fz_mx_my_mz"]))
    return total

def test_b5_same_mesh_spatial_vs_planar_and_public_reference():
    m=public_b5_model();r=solve_corotational_3d(m,eb(16,"B5-01"))
    p=solve_shear_frame(m,{**eb(16,"B5-01"),"method":"corotational_eb"})
    assert r["method"]=="corotational_eb_3d"
    assert all(v["Ay_m2"] is None and v["Az_m2"] is None for v in r["section_properties"].values())
    assert r["node_displacements_m_rad"]["P2"][0:2]==pytest.approx(p["node_displacements_m_rad"]["P2"][0:2],abs=1e-8,rel=1e-7)
    x=r["node_displacements_m_rad"]["P2"][0];mz=r["support_reactions_kn_knm"]["SUP1"][5]
    assert abs(x/(1.14538*.0254)-1)<.01
    assert abs(mz/(61.36*.0254*4.4482216152605)-1)<.005
    phys(r)
    assert r["legacy_result_unchanged"] and r["staad_comparison"]["status"]=="UNAVAILABLE"
    assert r["defl_ok"] is None and r["engineering_status"]["deflection"]["status"]=="NOT_EVALUATED" and r["engineering_status"]["equilibrium"]["status"]=="PASS"

def test_oblique_pure_axial_and_torsion_independent_closed_form():
    point=np.array([1.2,2.1,-.8]);L=np.linalg.norm(point);axis=point/L
    N=25.;theta=.08;T=theta*G*SEC.J/L
    m=setup(tuple(map(float,point)),rotation=37.,load=(N,0,0,T,0,0))
    r=solve_corotational_3d(m,eb(2))
    out=np.array(r["node_displacements_m_rad"]["B"])
    assert out[:3]==pytest.approx(axis*N*L/(E*SEC.A),rel=1e-6,abs=1e-10)
    assert out[3:]==pytest.approx(axis*theta,rel=1e-6,abs=1e-10)
    assert r["support_reactions_kn_knm"]["SA"]==pytest.approx(-np.r_[N*axis,T*axis],abs=1e-7)
    phys(r)

@pytest.mark.parametrize("station",[1.,.37])
def test_rotating_eccentric_dead_force_pair_exact_torsion(station):
    # Force +Fz at a material Y offset and -Fz at the target give zero
    # resultant force. Only torsion remains; Mx=F*r*cos(theta).
    # Solve theta=F*r*L/(GJ)*cos(theta) independently, not from FE.
    L=2.;arm=.2;amplitude=.18;F=amplitude*G*SEC.J/(L*station*arm)
    m=json.loads(json.dumps(setup((L,0,0),load=(0,0,F,0,0,0))))
    ld=m["interface_loads"][0];ld["action_reference"]="interface";ld["eccentricity_xyz_m"]=[0,arm,0]
    if station<1.:
        ld.update(target_type="member",target_id="M",station_ratio=station,xyz_m=[L*station,0,0])
    m["interface_loads"].append({**copy.deepcopy(ld),"id":"COUNTER","action_reference":"target","eccentricity_xyz_m":[0,0,0],"actions_by_case":{"D":{"FZ":-F}}})
    theta=brentq(lambda t:t-amplitude*math.cos(t),0,amplitude)
    r=solve_corotational_3d(m,eb(4))
    out=np.array(r["node_displacements_m_rad"]["B"])
    assert out[:3]==pytest.approx([0,0,0],abs=2e-9)
    assert out[3:]==pytest.approx([theta,0,0],abs=2e-8)
    expected=F*arm*math.cos(theta)
    assert r["support_reactions_kn_knm"]["SA"]==pytest.approx([0,0,0,-expected,0,0],abs=1e-7)
    w=r["convergence"]["eccentric_interface_witness"][0]
    assert w["current_arm_xyz_m"]==pytest.approx([0,arm*math.cos(theta),arm*math.sin(theta)],abs=2e-8)
    assert w["moment_at_current_target_knm"]==pytest.approx([expected,0,0],abs=1e-7)
    assert w["current_interface_xyz_m"][0]==pytest.approx(L*station,abs=1e-8)
    assert r["member_actions"]["M"]["global_end_actions_current"][3]==pytest.approx(-expected,abs=1e-7)
    assert abs(expected-F*arm)>1e-3 # falsifies static undeformed r x F substitution
    phys(r)

def test_eccentric_generalized_load_is_independent_energy_gradient():
    u=np.array([.012,-.01,.006,.11,-.04,.08]);a=np.array([.2,-.1,.16]);F=np.array([1.3,-.8,.6])
    ext,parts=external(np.r_[F,[0.,0.,0.]],u,True,[(0,a,F)])
    def work(x):return F@(x[:3]+Rotation.from_rotvec(x[3:]).apply(a)-a)
    numerical=np.array([(work(u+v*1e-6)-work(u-v*1e-6))/2e-6 for v in np.eye(6)])
    assert ext==pytest.approx(numerical,abs=1e-8)
    assert parts[0][1]==pytest.approx(parts[0][1].T,abs=1e-8)

def test_bilateral_translation_spring_and_refusals():
    # Axial exact compatibility with a global bilateral support spring.
    m=json.loads(json.dumps(setup((2.,0,0),load=(12,0,0,0,0,0))))
    sp=copy.deepcopy(m["supports"][0]);sp.update(id="SB",port_id="B",xyz_m=[2.,0,0],restraint_6dof=[False]*6,spring_stiffness_6dof={"DX":15000.},spring_directions={})
    m["supports"].append(sp)
    r=solve_corotational_3d(m,eb(2));u=12/(E*SEC.A/2+15000)
    assert r["node_displacements_m_rad"]["B"][0]==pytest.approx(u,rel=1e-7)
    assert r["support_reactions_kn_knm"]["SB"][0]==pytest.approx(-15000*u,rel=1e-7)
    assert r["support_reactions_kn_knm"]["SA"][0]==pytest.approx(-12+15000*u,abs=1e-7)
    phys(r)
    assert r["convergence"]["translation_spring_witness"][0]["reaction_kn"][0]==pytest.approx(-15000*u,rel=1e-7)
    m["supports"][1]["spring_stiffness_6dof"]={"RZ":20.}
    with pytest.raises(ValueError,match="rotational support springs"):solve_corotational_3d(m,eb())
    m["supports"][1]["spring_stiffness_6dof"]={"DX":20.};m["supports"][1]["spring_directions"]={"DX":"+"}
    with pytest.raises(ValueError,match="Directional springs"):solve_corotational_3d(m,eb())
    m=setup();m["members"][0]["releases_j"]=[False,False,False,False,False,True]
    with pytest.raises(ValueError,match="releases"):solve_corotational_3d(m,eb())
    with pytest.raises(ValueError,match="omits shear"):solve_corotational_3d(setup(),{**eb(),"use_aisc_gross_web":True})

def test_gravity_refinement_and_near_critical_hold():
    # Horizontal cantilever with self-mass, no point force: trapezoid mesh
    # converges toward the independent continuous EB gravity solution.
    L=4.;m=setup((L,0,0),load=(0,0,0,0,0,0));m["metadata"]["include_self_weight"]=True
    w=SEC.mass_kg_m*m["analysis"]["gravity_m_s2"]/1000
    exact=-w*L**4/(8*E*SEC.Ixx)
    a=solve_corotational_3d(m,eb(4));b=solve_corotational_3d(m,eb(8))
    va=a["node_displacements_m_rad"]["B"][1];vb=b["node_displacements_m_rad"]["B"][1]
    assert abs(vb-exact)<abs(va-exact)
    assert abs(vb/exact-1)<.02
    assert b["support_reactions_kn_knm"]["SA"][1]==pytest.approx(w*L,abs=1e-7)
    phys(b)
    L=10.;pcr=math.pi**2*E*SEC.Iyy/(4*L*L)
    m=setup((L,0,0),load=(-.5*pcr,0,.0005,0,0,0))
    r=solve_corotational_3d(m,eb(8))
    assert r["convergence"]["linearized_buckling_screen"]["elastic_load_factor"]==pytest.approx(2.,rel=.002)
    phys(r)
    m=setup((L,0,0),load=(-1.05*pcr,0,.0005,0,0,0))
    with pytest.raises(ValueError,match="buckling"):solve_corotational_3d(m,eb(8))

def test_transport_dispatch_and_input_unchanged():
    m=setup((2.,0,0),load=(2.,0,0,0,0,0));before=copy.deepcopy(m)
    r=json.loads(design_json(json.dumps({"command":"workbench_shear_frame","workbench":m,"options":eb(1)})))
    assert r["method"]=="corotational_eb_3d" and r["status"]=="REVIEW_ONLY"
    assert m==before
    finer=solve_corotational_3d(m,eb(2))
    assert r["input_sha256"]==finer["input_sha256"] and r["analysis_input_sha256"]!=finer["analysis_input_sha256"]
