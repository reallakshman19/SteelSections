"""Frozen analytical and objective finite-pin falsifiers; no calibration."""
import copy, json, math
import numpy as np
import pytest
from scipy.spatial.transform import Rotation
from core.workbench_corot_joints_3d import PIN_METHOD, pin_kinematics, solve_corotational_joints_3d
from core.workbench_corot_3d import solve_corotational_3d
from core.design_api import design_json
from test_workbench_shear_3d import setup,SEC,E,G
from test_corotational_joints_3d import opt,plain,support_at
from test_spatial_eb_qualification import phys

BALL=[False]*3+[True]*3
BIAX=[False]*4+[True]*2

def pinopt(n=4):return {**opt(n),"method":PIN_METHOD}
def solve(m,n=4):return solve_corotational_joints_3d(m,pinopt(n))

def biax_beam(P=.08,Q=.03,legacy=False,fix_tip=True):
    # Transverse midpoint point loads in both principal planes.
    # The legacy preset overrides stored flags, not the other way around.
    m=plain(setup((4.,0.,0.),load=(0.,-P,Q,0.,0.,0.),member_load=True))
    m["interface_loads"][0].update(station_ratio=.5,xyz_m=[2.,0.,0.])
    m["members"][0]["releases_j"]=BIAX.copy()
    m["supports"].append(support_at(m,"B",[True,True,True,True,fix_tip,fix_tip]))
    if legacy:
        m["members"][0].update(pinned=True,releases_i=[False]*6,releases_j=[False]*6)
        m["supports"][0]["restraint_6dof"]=[True,True,True,False,False,False]
    return m

def ball_spring():
    m=plain(setup((2.,0.,0.),load=(0.,-.15,.05,0.,0.,0.)))
    m["members"][0]["releases_j"]=BALL.copy()
    m["supports"].append(support_at(m,"B",[False]*6,{"RX":30.,"RY":40.,"RZ":50.}))
    ld=copy.deepcopy(m["interface_loads"][0]);ld.update(id="COUPLE",actions_by_case={"D":{"MX":6.}})
    m["interface_loads"].append(ld)
    return m

@pytest.mark.parametrize("dimensions",[2,3])
def test_finite_pin_kinematics_virtual_work_and_objectivity(dimensions):
    Q0=Rotation.from_rotvec([.11,-.06,.08]);axes=Q0.apply(np.eye(3))[-dimensions:]
    theta=np.array([.13,.06,-.1]);values=np.array([.19,-.14,.09])[:dimensions]
    end,D,B,sp=pin_kinematics(theta,axes,values)
    Q=Rotation.from_rotvec(theta);R=Rotation.from_rotvec(end)
    if dimensions==2:
        expected=Q*Rotation.from_rotvec(axes[0]*values[0])*Rotation.from_rotvec(axes[1]*values[1])
        assert (expected.inv()*R).magnitude()<1e-12
        # Noncommuting proof: swapping axes is measurably different.
        wrong=Q*Rotation.from_rotvec(axes[1]*values[1])*Rotation.from_rotvec(axes[0]*values[0])
        assert (wrong.inv()*R).magnitude()>.01
    else:
        assert end==pytest.approx(axes.T@values,abs=1e-14)
        assert D==pytest.approx(np.zeros((3,3)),abs=1e-14)
    x=np.r_[theta,values];M=np.array([2.3,-.7,1.4])
    def evaluate(v):return Rotation.from_rotvec(pin_kinematics(v[:3],axes,v[3:])[0])
    # Independent spatial differential via rotation composition, not J_l.
    delta=1e-6
    gradient=[]
    for d in np.eye(len(x))*delta:
        gradient.append(M@(evaluate(x+d)*evaluate(x-d).inv()).as_rotvec()/(2*delta))
    from core.workbench_corot_3d import left_jacobian
    assert np.array(gradient)==pytest.approx(M@left_jacobian(end)@np.column_stack((D,B)),abs=1e-8)
    assert M@sp==pytest.approx(np.array(gradient)[3:],abs=1e-8)
    H=Rotation.from_rotvec([-.04,.09,.03])
    # Superpose a physical finite rotation on both end and joint.
    newtheta=(H*Q).as_rotvec()
    v2=values if dimensions==2 else axes@(H*R).as_rotvec()
    e2,*_=pin_kinematics(newtheta,axes,v2)
    assert (Rotation.from_rotvec(e2).inv()*H*R).magnitude()<1e-12

@pytest.mark.parametrize("legacy",[False,True])
def test_biaxial_point_force_hand_solution_and_pin_override(legacy):
    P=.08;Q=.03;L=4.
    m=biax_beam(P,Q,legacy);r=solve(m);phys(r)
    assert r["status"]=="REVIEW_ONLY" and r["defl_ok"] is None
    assert r["engineering_status"]["deflection"]["status"]=="NOT_EVALUATED"
    mid=next(v for v in r["convergence"]["mesh_member_stations"]["M"] if v["station_ratio"]==.5)
    c=L**3/(48 if legacy else 768/7)
    assert mid["translation_m"][1]==pytest.approx(-P*c/(E*SEC.Ixx),rel=3e-4)
    assert mid["translation_m"][2]==pytest.approx(Q*c/(E*SEC.Iyy),rel=3e-4)
    b=r["support_reactions_kn_knm"]["SB"]
    frac=.5 if legacy else 5/16
    assert b[1]==pytest.approx(P*frac,rel=3e-4)
    assert b[2]==pytest.approx(-Q*frac,rel=3e-4)
    hs=r["convergence"]["hinge_witness"]
    assert len(hs)==(5 if legacy else 2)
    assert all(h["status"]=="PASS" and abs(h["released_axis_moment_knm"])<1e-7 for h in hs)
    tip=[h for h in hs if h["end"]=="j"]
    assert abs(tip[0]["coordinate_rad"])>1e-7 and abs(tip[1]["coordinate_rad"])>1e-7
    if legacy:
        assert "not axial-only" in r["section_properties"]["M"]["pin_release_basis"]
        assert r["node_rotation_status"]["A"]["status"]=="CHART_ONLY"
        assert r["section_properties"]["M"]["release_start"]==BALL
        assert r["section_properties"]["M"]["release_end"]==BIAX

def test_free_spherical_tip_and_independent_rotational_support_energy():
    m=ball_spring();original=copy.deepcopy(m)
    r=json.loads(design_json(json.dumps({"command":"workbench_shear_frame","workbench":m,"options":pinopt(4)})));phys(r)
    assert original==m and r["legacy_result_unchanged"]
    assert r["node_displacements_m_rad"]["B"][3:]==pytest.approx([.2,0,0],abs=1e-9)
    assert r["support_reactions_kn_knm"]["SB"][3:]==pytest.approx([-6,0,0],abs=1e-7)
    m["supports"].pop();m["interface_loads"].pop();m["members"][0]["releases_j"]=[False]*6
    ref=solve_corotational_3d(m,{**pinopt(4),"method":"corotational_eb_3d"})
    assert r["node_displacements_m_rad"]["B"][:3]==pytest.approx(ref["node_displacements_m_rad"]["B"][:3],abs=1e-10)
    hs=r["convergence"]["hinge_witness"];assert len(hs)==3
    assert all(h["relative_angle_rad"] is None and h["status"]=="PASS" for h in hs)
    assert hs[0]["member_end_rotation_vector_rad"]==pytest.approx(ref["node_displacements_m_rad"]["B"][3:],abs=1e-10)

@pytest.mark.parametrize("release",[BALL,BIAX])
def test_oblique_free_tip_gauge_is_chart_not_restraint(release):
    m=plain(setup((1.2,2.1,-.8),rotation=37.,load=(1.,.08,.05,0,0,0)))
    ref=solve_corotational_3d(m,{**pinopt(2),"method":"corotational_eb_3d"})
    m["members"][0]["releases_j"]=release.copy();r=solve(m,2);phys(r)
    end=r["convergence"]["hinge_witness"][0]["member_end_rotation_vector_rad"]
    assert r["node_displacements_m_rad"]["B"][:3]+end==pytest.approx(ref["node_displacements_m_rad"]["B"],abs=1e-9)
    assert r["node_rotation_status"]["B"]["status"]=="CHART_ONLY"
    assert r["convergence"]["inactive_unloaded_rotation_gauges"][0]["removed_rotation_coordinates"]==sum(release)

def test_pin_falsifiers_never_mask_torsion_or_translational_mechanisms():
    m=biax_beam(legacy=True)
    m["supports"][1]["restraint_6dof"]=[True,True,True,False,False,False]
    with pytest.raises(ValueError,match="STIFFNESS"):solve(m)
    m=biax_beam(legacy=True);m["supports"][1]["restraint_6dof"][1]=False
    with pytest.raises(ValueError,match="STIFFNESS"):solve(m)
    m=biax_beam();m["members"][0]["releases_j"]=[False]*3+[True,True,False]
    with pytest.raises(ValueError,match="requires MY and MZ"):solve(m)
    m=biax_beam();m["members"][0]["releases_j"]=[False,True,False,False,True,True]
    with pytest.raises(ValueError,match="translational releases"):solve(m)
    m=biax_beam(legacy=True);m["members"][0].update(pinned=False,releases_i=BALL.copy(),releases_j=BALL.copy())
    with pytest.raises(ValueError,match="double axial/torsional release"):solve(m)
    m=ball_spring();m["supports"].pop()
    with pytest.raises(ValueError,match="gauge is loaded"):solve(m)
    m=biax_beam();m["interface_loads"][0].update(station_ratio=1.,xyz_m=[4.,0.,0.],actions_by_case={"D":{"MY":1}})
    with pytest.raises(ValueError,match="released member-end offset/couple"):solve(m)
