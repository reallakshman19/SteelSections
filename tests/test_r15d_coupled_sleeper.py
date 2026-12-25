import copy,json
import numpy as np
import pytest
from core.workbench_coupled_sleeper import contact, snapshot, SCHEMA
from core.workbench_schema import ProjectModel
from core.solve_api import solve_json
from test_r15_sleeper_transfer import fixture

def test_frozen_two_seat_oracle():
    kf=500*np.array([[1.,-1.],[-1.,1.]])
    for p,w,q,r in [
      ([4,4],[4,4],[4,4],[4,4]),
      ([10,0],[20/3,10/3],[25/3,5/3],[20/3,10/3]),
      ([10,-6],[4,-2],[7,-3],[4,0]),
      ([-6,10],[-2,4],[-3,7],[0,4]),
      ([10,-5],[5,0],[7.5,-2.5],[5,0]),
      ([3,0],[2,1],[2.5,.5],[2,1]),
      ([7,-6],[1,-5],[4,-3],[1,0])]:
        u,R,_=contact(kf*2,p,[1000,1000])
        assert u*1000==pytest.approx(w,abs=1e-7)
        assert np.array(p)-kf@u==pytest.approx(q,abs=1e-7)
        assert R==pytest.approx(r,abs=1e-7)
    for p in ([2,-3],[10,-10]):
        with pytest.raises(ValueError):contact(kf*2,p,[1000,1000])

def review(raw,mesh=32):
    model=ProjectModel.from_dict(raw)
    raw["metadata"]["coupled_sleeper_studies"]={"SL":dict(schema=SCHEMA,confirmed=True,bilateral_seats=True,other_dof_separate=True,direct_loads_distinct=True,source="Synthetic test; separate restraint and bilateral seat declared",snapshot=snapshot(model,model.sleepers[0]),effective_ei_factor=1.,mesh_segments=mesh)}
    return raw

def run(raw):return json.loads(solve_json(json.dumps(raw)))["result"]

def test_native_actual_frame_settlement_and_stale():
    raw,_=fixture(0,0);base=run(raw);review(raw)
    result=run(raw)
    assert result["reactions"]==base["reactions"]
    receipt=result["coupled_sleeper_studies"]["SL"]
    assert receipt["status"]=="REVIEW_ONLY",receipt
    case=receipt["cases"]["S"];fine=case["fine"]
    assert fine["seat_force_down_kn"]==pytest.approx([10],abs=1e-6)
    assert fine["seat_settlement_m"][0]>0
    assert case["frame_nodes_m_rad"]["A"][1]==pytest.approx(-fine["seat_settlement_m"][0])
    assert case["frame_nodes_m_rad"]["B"][1] < -fine["seat_settlement_m"][0]
    assert abs(fine["force_residual_kn"])<1e-6 and abs(fine["moment_residual_knm"])<1e-6
    assert receipt["code_check_status"]=="NOT_EVALUATED"
    stale=copy.deepcopy(raw);stale["sleepers"][0]["soil_k_kn_m3"]*=2
    assert run(stale)["coupled_sleeper_studies"]["SL"]["status"]=="HOLD"

def portal():
    raw,_=fixture(0,0);a=raw["joint_ports"][0];b=raw["joint_ports"][1]
    c=copy.deepcopy(a);c.update(id="C",xyz_m=[2,0,0]);d=copy.deepcopy(b);d.update(id="D",xyz_m=[2,2,0]);raw["joint_ports"]=[a,b,c,d]
    m=raw["members"][0];m.update(role="column")
    n=copy.deepcopy(m);n.update(id="N",ni_port="C",nj_port="D",xi_m=2,yi_m=0,zi_m=0,xj_m=2,yj_m=2,zj_m=0)
    t=copy.deepcopy(m);t.update(id="T",ni_port="B",nj_port="D",xi_m=0,yi_m=2,zi_m=0,xj_m=2,yj_m=2,zj_m=0,role="beam",is_cantilever=False)
    raw["members"]=[m,n,t]; sp=copy.deepcopy(raw["supports"][0]);sp.update(id="SC",port_id="C",xyz_m=[2,0,0]);raw["supports"]=list(raw["supports"])+[sp]
    raw["sleepers"][0].update(p1_xyz_m=[-.5,0,0],p2_xyz_m=[2.5,0,0],soil_k_kn_m3=1000.)
    raw["grid"]={"x_stations_m":[0,2],"y_elevations_m":[0,2],"z_stations_m":[0]}
    return raw

def test_native_two_seat_indeterminate_portal():
    raw=portal();base=run(raw);review(raw,64)
    r=run(raw);o=r["coupled_sleeper_studies"]["SL"];assert o["status"]=="REVIEW_ONLY",o
    c=o["cases"]["S"]
    assert abs(sum(c["fine"]["seat_force_down_kn"])-10)<1e-7
    assert max(abs(np.array(c["fine"]["seat_force_down_kn"])-c["rigid_frame_seat_force_down_kn"]))>.1
    assert max(abs(np.array(c["frame_force_residual_xyz_kn"])))<1e-6
    assert max(abs(np.array(c["frame_moment_residual_xyz_knm"])))<1e-6
    assert r["reactions"]==base["reactions"]



def rack():
    raw=portal();raw["project_id"]="R15D-SPATIAL-RACK-SYNTHETIC"
    ports=copy.deepcopy(raw["joint_ports"]);members=copy.deepcopy(raw["members"]);supports=copy.deepcopy(raw["supports"])
    for p in ports:p["id"]+="2";p["xyz_m"]=list(p["xyz_m"]);p["xyz_m"][2]=3.
    for m in members:
        m["id"]+="2";m["ni_port"]+="2";m["nj_port"]+="2";m["zi_m"]=m["zj_m"]=3.
    for sp in supports:
        sp["id"]+="2";sp["port_id"]+="2";sp["xyz_m"]=list(sp["xyz_m"]);sp["xyz_m"][2]=3.;sp["sleeper_id"]="SL2"
    raw["joint_ports"]+=ports;raw["members"]+=members;raw["supports"]+=supports
    for label,x in (("B",0.),("D",2.)):
        t=copy.deepcopy(raw["members"][2]);t.update(id="Tie"+label,ni_port=label,nj_port=label+"2",xi_m=x,xj_m=x,yi_m=2.,yj_m=2.,zi_m=0.,zj_m=3.,role="beam");raw["members"].append(t)
    s2=copy.deepcopy(raw["sleepers"][0]);s2.update(id="SL2",p1_xyz_m=[-.5,0,3],p2_xyz_m=[2.5,0,3],soil_k_kn_m3=3000.)
    raw["sleepers"].append(s2);l=copy.deepcopy(raw["interface_loads"][0]);l.update(id="P2",target_id="D2",xyz_m=[2.,2.,3.],actions_by_case={"D":{"FY":-8.,"FZ":2.}});raw["interface_loads"]=list(raw["interface_loads"])+[l]
    raw["grid"]["z_stations_m"]=[0,3]
    model=ProjectModel.from_dict(raw)
    raw["metadata"]["coupled_sleeper_studies"]={s.id:dict(schema=SCHEMA,confirmed=True,bilateral_seats=True,other_dof_separate=True,direct_loads_distinct=True,source="Synthetic spatial benchmark; distinct soil stiffness and explicit independent remaining restraints",snapshot=snapshot(model,s),effective_ei_factor=1.,mesh_segments=64) for s in model.sleepers}
    return raw

def test_simultaneous_spatial_rack():
    raw=rack();r=run(raw);o=r["coupled_sleeper_studies"];assert all(v["status"]=="REVIEW_ONLY" for v in o.values()),[(k,v["status"],[(c,z.get("reason"),z.get("mesh_relative_differences")) for c,z in v.get("cases",{}).items()]) for k,v in o.items()]
    kf=np.array(o["SL"]["frame_condensed_stiffness_kn_m"]);assert np.max(abs(kf[:2,2:]))>1
    assert o["SL"]["global_seat_order"]==["SA","SC","SA2","SC2"]
    assert sum(sum(v["cases"]["S"]["fine"]["seat_force_down_kn"]) for v in o.values())==pytest.approx(18,abs=1e-6)
    assert max(abs(np.array(o["SL"]["cases"]["S"]["frame_force_residual_xyz_kn"])))<1e-6
    assert max(abs(np.array(o["SL"]["cases"]["S"]["frame_moment_residual_xyz_knm"])))<1e-6
    stale=copy.deepcopy(raw);stale["sleepers"][1]["soil_k_kn_m3"]*=2
    assert all(v["status"]=="HOLD" for v in run(stale)["coupled_sleeper_studies"].values())
def test_light_seat_direction_cannot_be_hidden_by_global_norm():
    from core.workbench_coupled_sleeper import seat_mesh_direction
    coarse=[100.,-.5];fine=[100.,.5]
    assert max(abs(np.array(coarse)-fine))/max(map(abs,fine))==.01
    r=seat_mesh_direction(coarse,fine,["HEAVY","LIGHT"])
    assert r[0]["status"]=="REVIEW_DIRECTION_ONLY"
    assert r[1]["status"]=="MESH_SENSITIVE" and r[1]["coarse_direction"]=="TENSION" and r[1]["fine_direction"]=="COMPRESSION"
    assert seat_mesh_direction([.0001],[-.0001],["NEAR"])[0]["status"]=="REVIEW_DIRECTION_ONLY"
def test_relative_beam_coordinates_preserve_exact_element_energy():
    from core.workbench_coupled_sleeper import beam,strip_coordinate_transform
    xs,K,P,s,idx,trib,els=beam(3.,42875.,.4,1000.,12,[.5,2.5],[],0.)
    T,B=strip_coordinate_transform(xs,els)
    # Independently compare direct physical nodal element energy against
    # the transformed energy, using deterministic irregular displacement.
    rng=np.random.default_rng(612);z=rng.normal(size=len(P))*1e-4
    u=T@z
    assert float(u@K@u)==pytest.approx(float(z@B@z),rel=1e-9,abs=1e-9)
    assert np.allclose(B[:2],0.) and np.allclose(B[:,:2],0.)
    # Translation and rotation are exact rigid modes, not stabilizing springs.
    assert T[::2,0]==pytest.approx(np.ones(len(xs)))
    assert T[::2,1]==pytest.approx(xs)
    assert T[1::2,1]==pytest.approx(np.ones(len(xs)))
