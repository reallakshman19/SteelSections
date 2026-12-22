"""Independent weld/bolt elastic group and actual signed internal-joint tests."""
import math,json
from dataclasses import replace
import numpy as np
import pytest
from core.workbench_joint_connections import face_actions,weld_group,bolt_group,resistance_for
from core.workbench_schema import ProjectModel,JointPort,PhysicalMember,SupportAssembly,InterfaceLoad,compute_model_hashes
from core.workbench_solver import solve_workbench_v2

RECT=[[-100,-50,100,-50],[100,-50,100,50],[100,50,-100,50],[-100,50,-100,-50]]
BOLTS=[[-100,-50],[-100,50],[100,-50],[100,50]]
EC="EUROCODE_EN1993_EN1992"
BS="BS5950_BS8110_LEGACY"

def test_primary_JRC_weld_example():
    # JRC workshop slide 107, design resistance per unit effective length 1.57 kN/mm.
    spec={"type":"weld","reference":"JRC 2014 Example 7","fu_mpa":510,"beta_w":.9,"gamma_m2":1.25,
          "segments_uv_mm":[[-50,0,50,0]],"throat_mm":6}
    r=resistance_for(EC,spec,[0,100,0,0,0,0])
    assert r["resistance_mpa"]*6/1000==pytest.approx(1.57,rel=.002)
    assert r["peak_mpa"]==pytest.approx(100000/600)

def test_primary_FHWA_bolt_group_polar_sum():
    # FHWA LRFD steel girder worked example: 2 rows by 16, pitch and gage 3in, Ip=6192in².
    points=[[u*25.4,(i-7.5)*3*25.4] for u in (-1.5,1.5) for i in range(16)]
    r=bolt_group([0,0,0,10,0,0],points,100,100)
    assert r["J_mm2"]/25.4**2==pytest.approx(6192)
    assert max(map(abs,r["shear_equilibrium_residual_kn_knm"]))<1e-10

@pytest.mark.parametrize("sgn",[1,-1])
@pytest.mark.parametrize("action",[[30,20,-12,8,-6,12],[0,0,0,12,0,0],[40,0,0,0,0,0]])
def test_weld_independent_rectangle_hand_stress(sgn,action):
    v=np.array(action)*sgn;A=3600.;Iy=7000000.;Iz=20000000.;J=Iy+Iz
    # For horizontal u coordinate ±100 and vertical v ±50:
    # Iu = integral(v²)dA = 6*(2*200*50²+2*100³/12)=7e6
    # Iv = integral(u²)dA = 6*(2*100*100²+2*200³/12)=20e6
    forces=v[:3]*1000;mom=v[3:]*1e6
    expect=[]
    for u in (-100.,100.):
        for z in (-50.,50.):
            expect.append([forces[0]/A+mom[1]*z/Iy-mom[2]*u/Iz,forces[1]/A-mom[0]*z/J,forces[2]/A+mom[0]*u/J])
    r=weld_group(v.tolist(),RECT,6,250)
    assert r["peak_mpa"]==pytest.approx(max(np.linalg.norm(x) for x in expect))
    assert r["J_mm4"]==pytest.approx(J)
    assert r["equilibrium_residual_kn_knm"]==pytest.approx([0]*6,abs=1e-10)

@pytest.mark.parametrize("sgn",[1,-1])
def test_bolt_independent_shear_torque(sgn):
    r=bolt_group([0,sgn*60,sgn*-40,sgn*8,0,0],BOLTS,40,80)
    J=4*(100**2+50**2)
    for b,(u,v) in zip(r["bolts"],BOLTS):
        assert b["shear_uv_kn"]==pytest.approx([sgn*(15-8000*v/J),sgn*(-10+8000*u/J)])
    assert r["J_mm2"]==J and r["normal_equilibrium_residual_kn_knm"]==pytest.approx([0]*3)
    assert r["shear_equilibrium_residual_kn_knm"]==pytest.approx([0]*3,abs=1e-10)

def test_bolt_tensile_and_compressive_paths():
    r=bolt_group([80,20,0,0,1,2],BOLTS,50,80)
    assert all(b["tension_kn"]>=0 for b in r["bolts"])
    assert sum(b["tension_kn"] for b in r["bolts"])==pytest.approx(80)
    assert r["normal_equilibrium_residual_kn_knm"]==pytest.approx([0]*3,abs=1e-10)
    c=bolt_group([-80,20,0,0,1,2],BOLTS,50,80)
    assert c["status"]=="NOT_EVALUATED" and all(b["tension_kn"] is None for b in c["bolts"])
    assert bolt_group([0,400,0,0,0,0],BOLTS,50,80)["status"]=="FAIL"

def test_weld_geometry_rejects_overlap_and_rank_defect():
    with pytest.raises(ValueError,match="Overlapping"):weld_group([1,0,0,0,0,0],[[0,0,100,0],[50,0,150,0]],6,100)
    with pytest.raises(ValueError,match="Duplicate"):weld_group([1,0,0,0,0,0],[[0,0,100,0],[100,0,0,0]],6,100)
    with pytest.raises(ValueError,match="cannot equilibrate"):weld_group([1,0,0,0,10,0],[[0,0,100,0]],6,100)
    assert weld_group([300,0,0,0,0,0],RECT,6,10)["status"]=="FAIL"

@pytest.mark.parametrize("end",["i","j"])
@pytest.mark.parametrize("plane",["x","y","z"])
def test_signed_transport_oracle(end,plane):
    raw=[-40,-20,10,-3,-4,-5,40,20,-10,3,4,5]
    # j outward flips x and z; choose normal plane via cyclic right-handed permutation.
    base=np.array([40,20,-10,3,4,5] if end=="i" else [40,-20,-10,3,-4,5]).reshape(2,3)
    idx={"x":[0,1,2],"y":[1,2,0],"z":[2,0,1]}[plane]
    f,m=base[:,idx]
    off=np.array([50,100,-200])/1000
    assert face_actions(raw,end,plane,[50,100,-200])==pytest.approx(np.r_[f,m-np.cross(off,f)])

def fixture(direction=(1,0,0),code=EC):
    axis=np.asarray(direction,dtype=float);axis/=np.linalg.norm(axis)
    xyz=[tuple(map(float,x*axis)) for x in (0,2,4)]
    ports=tuple(JointPort(k,v) for k,v in zip(["A","B","C"],xyz))
    m1=PhysicalMember("M1","A","B",*xyz[0],*xyz[1],"UB 254x146x37","beam")
    m2=PhysicalMember("M2","B","C",*xyz[1],*xyz[2],"UB 254x146x37","beam")
    # FE hand oracle at B: force external F, M = Mc + (C-B)×F.
    F=np.array([4.,-10.,3.]);M=np.array([1.,2.,-3.])
    action=dict(zip(("FX","FY","FZ","MX","MY","MZ"),map(float,np.r_[F,M])))
    load=InterfaceLoad("L","External force/couple","port","C",xyz[2],action_reference="target",actions_by_case={"D":action})
    common={"port_id":"B","section":m1.section,"axis_xyz":axis.tolist(),"rotation_deg":0.,"rotated_90":False,"code_basis":code,
            "type":"weld","plane":"x","reference":"Controlled independent group geometry","throat_mm":6,"segments_uv_mm":RECT,
            "fu_mpa":510,"beta_w":.9,"gamma_m2":1.25,"allowable_mpa":250,"offset_nuv_mm":[0,0,0]}
    specs=[{**common,"member_id":"M1","end":"j"},{**common,"member_id":"M2","end":"i"}]
    model=ProjectModel(joint_ports=ports,members=(m1,m2),supports=(SupportAssembly("SA","A",xyz[0]),),
        interface_loads=(load,),code_basis=code,load_combinations={"ULS":{"U":{"D":1},"R":{"D":-1}},"SLS":{"S":{"D":1}}},
        metadata={"include_self_weight":False,"skip_steel_design":True},design_opts={"joint_connection_checks":specs})
    return model,F,M+np.cross(2*axis,F)

@pytest.mark.parametrize("direction",[(1,0,0),(0,1,0),(1,.7,1.3)])
@pytest.mark.parametrize("code",[EC,BS])
def test_real_frame_signed_connection_load_and_balance(direction,code):
    m,F,M=fixture(direction,code)
    r=solve_workbench_v2(m)
    j=r["component_design"]["joint_connections"]
    assert j["configured"]==2 and j["candidate_internal_member_ends"]==2
    assert all(c["status"] in {"REVIEW","FAIL"} for c in j["checks"])
    for rec in j["checks"]:
        for name,sign in (("U",1),("R",-1)):
            c=rec["cases"][name]
            bal=c["joint_balance"]
            assert bal["status"]=="PASS"
            contrib=next(v["global_member_on_node"] for v in bal["incident_members"] if v["member_id"]==rec["member_id"])
            assert contrib==pytest.approx(np.r_[F,M]*sign*(1 if rec["member_id"]=="M2" else -1),abs=1e-7)
            assert c["equilibrium_residual_kn_knm"]==pytest.approx([0]*6,abs=1e-8)
    assert r["equilibrium_by_combo"]["U"]["status"]=="PASS"

def test_binding_duplicates_missing_capacity_and_hashes():
    m,_,_=fixture()
    checks=m.design_opts["joint_connection_checks"]
    changed=replace(m,design_opts={"joint_connection_checks":[checks[0],{**checks[0],"throat_mm":10},{**checks[1],"axis_xyz":[0,1,0]}]})
    r=solve_workbench_v2(changed)["component_design"]["joint_connections"]
    assert all(s["status"]=="NOT_EVALUATED" for s in r["checks"])
    assert all("Duplicate" in s["reason"] for s in r["checks"][:2])
    assert "axis changed" in r["checks"][2]["reason"]
    h=compute_model_hashes(m);k=compute_model_hashes(changed)
    assert all(h[z]==k[z] for z in ("geometry_sha256","stiffness_sha256","load_sha256")) and h["canonical_sha256"]!=k["canonical_sha256"]
    assert ProjectModel.from_dict(m.to_dict()).design_opts==m.design_opts

@pytest.mark.parametrize("V",[130.,150.])
def test_SCI_P364_fin_plate_web_governing_negative_control(V):
    # Published Example 15 geometry & capacities, synthetic applied V bracket.
    # Plane n=+Z,u=+X,v=+Y. Applied downward V at u=+60mm.
    from core.workbench_joint_connections import directional_bearing
    pts=[[0.,-70.],[0.,0.],[0.,70.]]
    shear=.6*800*245/1.25/1000
    fin_v=2.5*min(45/(3*22),70/(3*22)-.25)*410*20*10/1.25/1000
    fin_u=2.5*(50/(3*22))*410*20*10/1.25/1000
    web_v=2.5*(70/(3*22)-.25)*410*20*6/1.25/1000
    web_u=2.5*(50/(3*22))*410*20*6/1.25/1000
    spec={"type":"bolt","reference":"SCI P364 Example 15","bolts_uv_mm":pts,"shear_capacity_kn":shear,"tension_capacity_kn":141.12,
          "bearing_parts":[{"name":"fin plate","u_pos":fin_u,"u_neg":fin_u,"v_neg":fin_v,"v_pos":None},
                           {"name":"beam web","u_pos":web_u,"u_neg":web_u,"v_neg":web_v,"v_pos":None}]}
    r=resistance_for(EC,spec,[0,0,-V,-V*.06,0,0])
    expected=[-V/3,V*.06*1000/140]
    assert r["bolts"][2]["shear_uv_kn"]==pytest.approx([expected[1],expected[0]])
    assert r["bolts"][0]["shear_uv_kn"]==pytest.approx([-expected[1],expected[0]])
    assert V/r["individual_shear_ur"]==pytest.approx(173.279,rel=.001)
    f,w=r["bearing"]["parts"]
    assert V/f["ur_lower_bound"]==pytest.approx(219.341,rel=.001)
    assert V/w["ur_lower_bound"]==pytest.approx(140.696,rel=.001)
    assert r["bolt_component_status"]=="REVIEW" and f["status"]=="REVIEW"
    assert r["status"]==("FAIL" if V==150 else "REVIEW")
    reverse=resistance_for(EC,spec,[0,0,V,V*.06,0,0])
    assert reverse["bearing"]["status"]=="NOT_EVALUATED"
    no=resistance_for(EC,{**spec,"bearing_parts":[]},[0,0,-V,-V*.06,0,0])
    assert no["status"]=="NOT_EVALUATED" and no["bearing"]["status"]=="NOT_EVALUATED"
