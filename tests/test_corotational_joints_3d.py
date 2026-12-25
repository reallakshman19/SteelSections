"""Independent hand solutions and finite-rotation hinge/spring falsifiers.
No calibration to candidate output; explicit limits before external runs.
"""
import copy,json,math
import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from core.workbench_corot_joints_3d import solve_corotational_joints_3d,end_kinematics,hinge_internal,hinge_tangent,METHOD
from core.workbench_corot_3d import solve_corotational_3d
from core.design_api import design_json
from test_workbench_shear_3d import setup,SEC,E,G
from test_workbench_corot_3d import element
from test_spatial_eb_qualification import phys

def opt(n=4):
    return {"method":METHOD,"combination":"C","subdivisions":n,"shear_areas":{},"use_aisc_gross_web":False}

def plain(m):return json.loads(json.dumps(m))

def support_at(m,port,fix,springs=None):
    s=copy.deepcopy(m["supports"][0]);node=next(x for x in m["joint_ports"] if x["id"]==port)
    s.update(id="S"+port,port_id=port,xyz_m=node["xyz_m"],restraint_6dof=list(fix),
             spring_stiffness_6dof=springs,spring_directions={})
    return s

def propped_beam(P=.08,L=4.,two_hinges=False,tip_spring=None):
    m=plain(setup((L,0.,0.),load=(0.,-P,0.,0.,0.,0.),member_load=True))
    m["interface_loads"][0].update(station_ratio=.5,xyz_m=[L/2,0,0])
    m["members"][0]["releases_j"]=[False,False,False,False,False,True]
    m["supports"].append(support_at(m,"B",[True,True,True,True,True,False],tip_spring))
    if two_hinges:
        m["members"][0]["releases_i"]=[False,False,False,False,False,True]
        m["supports"][0]["restraint_6dof"]=[True,True,True,True,True,False]
    return m

def torque_spring(theta=.2,L=2.,k=45.):
    T=theta*(G*SEC.J/L+k)
    m=plain(setup((L,0.,0.),load=(0.,0.,0.,T,0.,0.)))
    m["supports"].append(support_at(m,"B",[False]*6,{"RX":k}))
    return m,T

@pytest.mark.parametrize("double",[False,True])
def test_hand_beam_hinge_bending_reactions_and_gauge(double):
    L=4.;P=.08;m=propped_beam(P,L,double)
    r=solve_corotational_joints_3d(m,opt(4));phys(r)
    reactions=r["support_reactions_kn_knm"]
    B=P/2 if double else P*5/16;A=P-B
    assert reactions["SA"][1]==pytest.approx(A,rel=1e-4,abs=1e-8)
    assert reactions["SB"][1]==pytest.approx(B,rel=1e-4,abs=1e-8)
    assert reactions["SA"][5]==pytest.approx(0 if double else 3*P*L/16,rel=1e-4,abs=1e-7)
    assert abs(reactions["SB"][5])<1e-7
    witnesses=r["convergence"]["hinge_witness"]
    assert len(witnesses)==(2 if double else 1)
    assert all(h["status"]=="PASS" and abs(h["released_axis_moment_knm"])<1e-7 for h in witnesses)
    assert len(r["convergence"]["inactive_unloaded_rotation_gauges"])==(2 if double else 1)
    assert any(abs(h["relative_angle_rad"])>1e-7 for h in witnesses)
    mid=next(x for x in r["convergence"]["mesh_member_stations"]["M"] if x["station_ratio"]==.5)
    expected=-P*L**3/(E*SEC.Ixx)*(1/48 if double else 7/768)
    assert mid["translation_m"][1]==pytest.approx(expected,rel=1e-4,abs=1e-8)
    assert r["convergence"]["mesh_displacement_peak"]["max_mm"]>=1000*abs(mid["translation_m"][1])
    assert max(np.linalg.norm(x[:3]) for x in r["node_displacements_m_rad"].values())<1e-12
    assert r["engineering_status"]["deflection"]["status"]=="NOT_EVALUATED" and r["defl_ok"] is None

def test_rotational_spring_finite_torsion_exact_series_parallel_equilibrium():
    theta=.2;L=2.;k=45.;m,T=torque_spring(theta,L,k)
    r=solve_corotational_joints_3d(m,opt(4));phys(r)
    assert r["node_displacements_m_rad"]["B"][3]==pytest.approx(theta,abs=1e-8)
    assert r["support_reactions_kn_knm"]["SB"][3]==pytest.approx(-k*theta,abs=1e-7)
    assert r["support_reactions_kn_knm"]["SA"][3]==pytest.approx(-G*SEC.J/L*theta,abs=1e-7)
    assert r["support_reactions_kn_knm"]["SB"][3]+r["support_reactions_kn_knm"]["SA"][3]==pytest.approx(-T,abs=1e-7)
    witness=r["convergence"]["support_spring_witness"][0]
    assert witness["energy_knm"]==pytest.approx(.5*k*theta**2,abs=1e-8)
    assert witness["spatial_reaction_kn_knm"][3]==pytest.approx(-k*theta,abs=1e-7)

def test_hinge_spring_load_at_joint_does_not_transfer_released_torque():
    # Independent joint spring RZ carries an externally declared bound
    # moment. The coincident member end is revolute about that axis.
    P=.08;k=20.;M=2.;m=propped_beam(P=P,tip_spring={"RZ":k})
    p=copy.deepcopy(m["interface_loads"][0]);p.update(id="JOINT-MZ",target_type="port",target_id="B",station_ratio=None,
        xyz_m=[4.,0.,0.],actions_by_case={"D":{"MZ":M}});m["interface_loads"].append(p)
    r=solve_corotational_joints_3d(m,opt(4));phys(r)
    assert r["node_displacements_m_rad"]["B"][5]==pytest.approx(M/k,abs=1e-8)
    assert r["support_reactions_kn_knm"]["SB"][5]==pytest.approx(-M,abs=1e-7)
    assert r["convergence"]["inactive_unloaded_rotation_gauges"]==[]
    assert abs(r["convergence"]["hinge_witness"][0]["released_axis_moment_knm"])<1e-7
    assert abs(r["convergence"]["hinge_witness"][0]["relative_angle_rad"])>.05

def test_finite_hinge_objectivity_gradient_and_physical_projection():
    e={**element(),"Ay":None,"Az":None,"hinges":[(slice(9,12),np.array([0.,0.,1.]))]}
    v=np.array([.001,.002,.003,.02,-.03,.01,-.002,.01,-.012,-.01,.04,-.03,.07])
    g,U,R,w,end=hinge_internal(e,v)
    dg=np.array([(hinge_internal(e,v+d*1e-6)[1]-hinge_internal(e,v-d*1e-6)[1])/2e-6 for d in np.eye(len(v))])
    assert np.linalg.norm(g-dg)/np.linalg.norm(g)<1e-7
    axis=Rotation.from_rotvec(v[9:12]).apply([0,0,1.])
    assert g[-1]==pytest.approx(axis@w[9:12],abs=1e-10)
    K=hinge_tangent(e,v);assert np.max(abs(K-K.T))<1e-9
    Q=Rotation.from_rotvec([.10,-.06,.09]);t=np.array([.2,.1,-.35])
    x0=np.array([0.,0.,0.]);x1=np.array([e["L"],0.,0.])
    q=v.copy();q[:3]=Q.apply(x0+v[:3])+t-x0;q[6:9]=Q.apply(x1+v[6:9])+t-x1
    q[3:6]=(Q*Rotation.from_rotvec(v[3:6])).as_rotvec();q[9:12]=(Q*Rotation.from_rotvec(v[9:12])).as_rotvec()
    g2,U2,R2,w2,_=hinge_internal(e,q)
    assert U2==pytest.approx(U,rel=1e-10,abs=1e-10)
    for k in (0,3,6,9):assert w2[k:k+3]==pytest.approx(Q.apply(w[k:k+3]),rel=1e-8,abs=1e-7)
    assert g2[-1]==pytest.approx(g[-1],rel=1e-8,abs=1e-7)

def test_anisotropic_rotation_vector_spring_actual_spatial_virtual_work():
    # Three reference-global spring coefficients and mixed spatial loads.
    m=plain(setup((2.,0.,0.),rotation=23.,load=(2.,.2,.3,.2,.4,.7)))
    m["supports"].append(support_at(m,"B",[False]*6,{"RX":12.,"RY":17.,"RZ":31.}))
    r=solve_corotational_joints_3d(m,opt(4));phys(r)
    s=r["convergence"]["support_spring_witness"][0];theta=np.array(s["rotation_vector_rad"]);K=np.diag(s["stiffness_knm_rad"])
    Q=Rotation.from_rotvec(theta)
    def energy(w):
        v=(Rotation.from_rotvec(w)*Q).as_rotvec();return .5*v@K@v
    dU=np.array([(energy(d*1e-6)-energy(-d*1e-6))/2e-6 for d in np.eye(3)])
    assert s["spatial_reaction_kn_knm"][3:]==pytest.approx(-dU,abs=1e-9)
    assert s["energy_knm"]==pytest.approx(energy(np.zeros(3)),abs=1e-10)

def test_refusals_do_not_invent_restraints_or_hinge_actions():
    m=propped_beam();m["members"][0]["releases_j"]=[False,False,False,False,True,True]
    with pytest.raises(ValueError,match="only one explicit rotational release"):solve_corotational_joints_3d(m,opt())
    m=propped_beam();m["members"][0]["releases_j"]=[False,True,False,False,False,False]
    with pytest.raises(ValueError,match="only one explicit rotational release"):solve_corotational_joints_3d(m,opt())
    m=propped_beam();m["members"][0]["pinned"]=True
    with pytest.raises(ValueError,match="legacy pinned"):solve_corotational_joints_3d(m,opt())
    m=propped_beam();ld=m["interface_loads"][0];ld.update(target_type="port",target_id="B",station_ratio=None,xyz_m=[4.,0.,0.],actions_by_case={"D":{"MZ":1}})
    with pytest.raises(ValueError,match="gauge is loaded"):solve_corotational_joints_3d(m,opt())
    m=propped_beam();ld=m["interface_loads"][0];ld.update(station_ratio=1.,xyz_m=[4.,0.,0.],actions_by_case={"D":{"MZ":1}})
    with pytest.raises(ValueError,match="released member-end offset/couple"):solve_corotational_joints_3d(m,opt())
    m=propped_beam();m["supports"][1]["spring_stiffness_6dof"]={"RZ":20.};m["supports"][1]["spring_directions"]={"RZ":"+"}
    with pytest.raises(ValueError,match="Directional springs"):solve_corotational_joints_3d(m,opt())

def test_rigid_joint_parity_and_api_no_default_change():
    m=plain(setup((1.2,2.,.8),rotation=17.,load=(1.,.1,.2,.03,.04,.05)))
    old=solve_corotational_3d(m,{**opt(2),"method":"corotational_eb_3d"})
    snapshot=copy.deepcopy(m)
    new=json.loads(design_json(json.dumps({"command":"workbench_shear_frame","workbench":m,"options":opt(2)})))
    assert m==snapshot and new["legacy_result_unchanged"]
    assert new["node_displacements_m_rad"]["B"]==pytest.approx(old["node_displacements_m_rad"]["B"],abs=1e-10)
    assert new["support_reactions_kn_knm"]["SA"]==pytest.approx(old["support_reactions_kn_knm"]["SA"],abs=1e-8)
    assert new["convergence"]["hinge_dofs"]==0 and new["convergence"]["inactive_unloaded_rotation_gauges"]==[]

def test_hinged_mechanism_is_not_stiffness_stabilized():
    m=propped_beam(two_hinges=True);m["supports"][1]["restraint_6dof"][1]=False
    with pytest.raises(ValueError,match="STIFFNESS"):solve_corotational_joints_3d(m,opt(4))

def test_hinged_tip_euler_buckling_screen_and_supercritical_refusal():
    L=10.;pcr=math.pi**2*E*SEC.Iyy/(4*L**2)
    m=plain(setup((L,0.,0.),load=(-.4*pcr,0.,.0005,0.,0.,0.)))
    m["members"][0]["releases_j"]=[False,False,False,False,True,False]
    r=solve_corotational_joints_3d(m,opt(8));phys(r)
    assert r["convergence"]["linearized_buckling_screen"]["elastic_load_factor"]==pytest.approx(2.5,rel=.002)
    assert r["convergence"]["hinge_witness"][0]["status"]=="PASS"
    # An overloaded true translational instability cannot be removed as
    # the rotational chart gauge.
    m["interface_loads"][0]["actions_by_case"]["D"]["FX"]=-1.05*pcr
    with pytest.raises(ValueError,match="buckling"):solve_corotational_joints_3d(m,opt(8))


def test_oblique_unloaded_axis_chart_gauge_free_tip_exact_parity():
    # A genuinely oblique hinge with all joint rotations free and one
    # incident member changes only the joint chart convention, not the
    # free member-end physical orientation or translation.
    m=plain(setup((1.2,2.1,-.8),rotation=37.,load=(1.,.08,.05,0,0,0)))
    o=opt(4)
    old=solve_corotational_3d(m,{**o,"method":"corotational_eb_3d"})
    m["members"][0]["releases_j"]=[False,False,False,False,False,True]
    new=solve_corotational_joints_3d(m,o);phys(new)
    h=new["convergence"]["hinge_witness"][0]
    assert h["status"]=="PASS" and len(new["convergence"]["inactive_unloaded_rotation_gauges"])==1
    assert sum(abs(x)>1e-6 for x in h["reference_axis_xyz"])==3
    full=np.r_[new["node_displacements_m_rad"]["B"][:3],h["member_end_rotation_vector_rad"]]
    assert full==pytest.approx(old["node_displacements_m_rad"]["B"],abs=1e-9)
