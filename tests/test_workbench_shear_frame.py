"""Independent numerical and refusal tests for opt-in shear-flexible analysis."""
import json, math, os
from pathlib import Path
import numpy as np
import pytest
from core.bs_sections import BS_SECTIONS
from core.workbench_schema import ProjectModel,JointPort,PhysicalMember,SupportAssembly,InterfaceLoad
from core.workbench_shear_frame import beam_stiffness,shape,corot_element,solve_shear_frame
from core.design_api import design_json
SECTION=next(n for n,s in BS_SECTIONS.items() if s.section_type=="UB")
SEC=BS_SECTIONS[SECTION]; AV=SEC.A*.35; MINOR=SEC.A*.55
E=205000000.; G=E/2.6

def model(L=2.,P=10.,angle=0.,rotated=False,simply=False,member_force=False,spring=None,axial=0.):
    c,s=math.cos(angle),math.sin(angle); a=(0.,0.,0.);b=(L*c,L*s,0.)
    ports=(JointPort("A",a),JointPort("B",b))
    m=PhysicalMember("M","A","B",*a,*b,SECTION,"beam",rotated_90=rotated)
    f={"FX":P*s+axial*c,"FY":-P*c+axial*s}
    loads=[]
    if member_force:
        # Four Gauss points exactly integrate a uniform transverse load.
        for i,(x,w) in enumerate(zip(*np.polynomial.legendre.leggauss(4))):
            t=float((1+x)/2); xyz=tuple(t*v for v in b)
            loads.append(InterfaceLoad(str(i),"uniform equivalent","member","M",xyz,station_ratio=t,action_reference="target",actions_by_case={"D":{k:float(v*L*w/2) for k,v in f.items()}}))
    else:loads.append(InterfaceLoad("P","tip","port","B",b,action_reference="target",actions_by_case={"D":f}))
    if simply:
        supports=(SupportAssembly("SA","A",a,restraint_6dof=(True,True,True,True,True,False)),
                  SupportAssembly("SB","B",b,restraint_6dof=(False,True,True,True,True,False)))
    else:
        supports=(SupportAssembly("SA","A",a),)
    if spring:supports+=(SupportAssembly("SB","B",b,restraint_6dof=(False,False,True,True,True,False),spring_stiffness_6dof={"DY":spring}),)
    return ProjectModel(project_id="SHEAR-TEST",joint_ports=ports,members=(m,),supports=supports,
      interface_loads=tuple(loads),metadata={"include_self_weight":False,"analysis_method":"linear"},
      load_combinations={"ULS":{"C":{"D":1.}},"SLS":{"S":{"D":1.}}}).to_dict()

def opts(method="linear_shear",n=2):
    return {"method":method,"combination":"C","shear_areas":{SECTION:{"major_mm2":AV*1e6,"minor_mm2":MINOR*1e6,"source":"Synthetic independent test areas, not catalogue claims"}},"subdivisions":n}

@pytest.mark.parametrize("L",[.4,2,20])
@pytest.mark.parametrize("rotated",[False,True])
def test_cantilever_closed_form(L,rotated):
    m=model(L=L,rotated=rotated)
    r=solve_shear_frame(m,opts()); av=MINOR if rotated else AV; I=SEC.Iyy if rotated else SEC.Ixx
    assert r["node_displacements_m_rad"]["B"][1]==pytest.approx(-10*(L**3/(3*E*I)+L/(G*av)),rel=1e-9)
    assert r["node_displacements_m_rad"]["B"][2]==pytest.approx(-10*L**2/(2*E*I),rel=1e-9)
    assert r["support_reactions_kn_knm"]["SA"]==pytest.approx([0,10,10*L],abs=1e-8)
    assert r["equilibrium"]["status"]=="PASS"

def test_rotated_axis_global_signs():
    L=2;theta=.71;m=model(L=L,angle=theta)
    r=solve_shear_frame(m,opts());d=r["node_displacements_m_rad"]["B"]
    y=-10*(L**3/(3*E*SEC.Ixx)+L/(G*AV))
    assert d[:2]==pytest.approx([-math.sin(theta)*y,math.cos(theta)*y],rel=1e-9)
    assert r["equilibrium"]["status"]=="PASS"

def test_uniform_load_rotations_and_reactions():
    L=2;w=10;r=solve_shear_frame(model(L=L,P=w,simply=True,member_force=True),opts())
    assert r["node_displacements_m_rad"]["A"][2]==pytest.approx(-w*L**3/(24*E*SEC.Ixx),rel=1e-9)
    assert r["node_displacements_m_rad"]["B"][2]==pytest.approx(w*L**3/(24*E*SEC.Ixx),rel=1e-9)
    assert r["support_reactions_kn_knm"]["SA"]==pytest.approx([0,w*L/2,0],abs=1e-8)
    assert r["support_reactions_kn_knm"]["SB"]==pytest.approx([0,w*L/2,0],abs=1e-8)
    assert r["equilibrium"]["status"]=="PASS"

def test_bilateral_spring_tip():
    k=500; L=2;r=solve_shear_frame(model(L=L,spring=k),opts())
    flex=L**3/(3*E*SEC.Ixx)+L/(G*AV)
    y=-10*flex/(1+k*flex)
    assert r["node_displacements_m_rad"]["B"][1]==pytest.approx(y,rel=1e-9)
    assert r["support_reactions_kn_knm"]["SB"][1]==pytest.approx(-k*y,rel=1e-9)
    assert r["equilibrium"]["status"]=="PASS"

def test_timoshenko_no_shear_limit_and_shape_endpoints():
    L=2.;k=beam_stiffness(L,E,G,SEC.A,SEC.Ixx,None)
    kk=beam_stiffness(L,E,G,SEC.A,SEC.Ixx,1e20)
    assert np.allclose(k,kk,rtol=1e-12,atol=1e-12)
    for phi in (0.,.5,20):
        assert np.allclose(shape(L,phi,0)[:,:3],np.eye(3)) and np.allclose(shape(L,phi,0)[:,3:],0)
        assert np.allclose(shape(L,phi,1)[:,3:],np.eye(3)) and np.allclose(shape(L,phi,1)[:,:3],0)

def test_corotational_tangent_and_rigid_rotation():
    p=np.array([0.,0.]);q=np.array([2.,.2]);u=np.array([.01,-.02,.04,-.01,.03,-.01])
    par=(E,G,SEC.A,SEC.Ixx,AV)
    f,K=corot_element(p,q,u,*par)
    fd=np.empty((6,6))
    for j in range(6):
        h=np.eye(6)[j]*1e-6
        fd[:,j]=(corot_element(p,q,u+h,*par)[0]-corot_element(p,q,u-h,*par)[0])/2e-6
    assert np.max(abs(fd-K))/np.max(abs(K))<1e-8
    theta=.12;rot=np.array([[math.cos(theta),-math.sin(theta)],[math.sin(theta),math.cos(theta)]])
    rigid=np.r_[rot@p-p+[.1,.2],theta,rot@q-q+[.1,.2],theta]
    assert np.max(abs(corot_element(p,q,rigid,*par)[0]))<1e-7

def test_corotational_physical_equilibrium_and_mesh_refinement():
    m=model(L=2,P=5,axial=-50)
    values=[]
    for n in (1,2,4,8,16):
        r=solve_shear_frame(m,opts("corotational",n))
        assert r["equilibrium"]["status"]=="PASS"
        assert r["convergence"]["status"]=="CONVERGED_MESH_MODEL"
        assert max(abs(v) for v in r["equilibrium"]["residual_fx_fy_mz"])<1e-6
        witness=r["convergence"]["mesh_equilibrium_witness"]
        origin=np.array(r["equilibrium"]["moment_datum_xy_m"])
        balance=np.zeros(3)
        for node in witness:
            x,y=np.array(node["current_xy_m"])-origin
            fx,fy,mz=np.array(node["applied_fx_fy_mz"])+node["reaction_fx_fy_mz"]
            balance+=[fx,fy,mz+x*fy-y*fx]
        assert np.max(abs(balance))<1e-6
        values.append(r["node_displacements_m_rad"]["B"][1])
    assert abs(values[-1]-values[-2])<1e-5
    r=solve_shear_frame(m,opts("two_step_reference"))
    assert r["convergence"]["updates"]==2
    assert r["convergence"]["status"]=="FINITE_REFERENCE_NOT_CONVERGED"

@pytest.mark.parametrize("kind",["missing_area","out_of_plane","out_of_plane_cancelled","release","arbitrary_rotation","unreviewed_combo","directional_spring","nonplanar","mechanism"])
def test_scope_refusals(kind):
    m=model();o=opts()
    if kind=="missing_area":o["shear_areas"]={}
    if kind=="out_of_plane":m["interface_loads"][0]["actions_by_case"]["D"]["FZ"]=1
    if kind=="out_of_plane_cancelled":m["interface_loads"][0]["actions_by_case"]["T"]={"FZ":1}
    if kind=="release":m["members"][0]["releases_j"]=(False,False,False,False,False,True)
    if kind=="arbitrary_rotation":m["members"][0]["rotation_deg"]=10
    if kind=="unreviewed_combo":o["combination"]="missing"
    if kind=="directional_spring":
        m=model(spring=10);m["supports"][1]["spring_directions"]={"DY":"+"}
    if kind=="nonplanar":
        m["joint_ports"][1]["xyz_m"]=(2,0,1);m["members"][0]["zj_m"]=1;m["interface_loads"][0]["xyz_m"]=(2,0,1)
    if kind=="mechanism":m["supports"][0]["restraint_6dof"]=(False,False,True,True,True,False)
    with pytest.raises(ValueError):solve_shear_frame(m,o)

def test_unstable_reference_refused():
    m=model(L=5.,P=.1,axial=-1e6)
    with pytest.raises(ValueError,match="STIFFNESS"):
        solve_shear_frame(m,opts("two_step_reference"))

def test_transport_and_no_legacy_mutation():
    m=model();saved=json.dumps(m,sort_keys=True)
    before=json.loads(design_json(json.dumps({"command":"workbench_solve","workbench":m})))
    r=json.loads(design_json(json.dumps({"command":"workbench_shear_frame","workbench":m,"options":opts()})))
    after=json.loads(design_json(json.dumps({"command":"workbench_solve","workbench":m})))
    assert r["schema"]=="steel-sections/shear-frame-candidate/v1" and r["legacy_result_unchanged"]
    assert saved==json.dumps(m,sort_keys=True)
    for key in ("node_displacements_all","reactions","members"):
        assert before["result"][key]==after["result"][key]

def test_private_b1_parity_and_physical_balance():
    path=os.environ.get("B1_SHEAR_MODEL")
    if not path:pytest.skip("Verified PR63 private B1 model required; not bundled")
    m=json.loads(Path(path).read_text())
    from bentley_b1_reference import PUBLISHED_UX,PUBLISHED_REACTIONS,KIP,FT,IN
    o={"method":"two_step_reference","combination":"B1","use_aisc_gross_web":True}
    r=solve_shear_frame(m,o)
    x=np.array([r["node_displacements_m_rad"][str(i*4+1)][0] for i in range(1,11)])/IN
    assert np.max(abs(x-np.array(PUBLISHED_UX)))<.000005
    base=np.array([r["support_reactions_kn_knm"]["BASE"+str(i)] for i in range(1,5)])/[KIP,KIP,KIP*FT]
    assert np.max(abs(base-np.array(PUBLISHED_REACTIONS)))<.005
    assert r["equilibrium"]["status"]=="FAIL" # reference parity is not physical equilibrium
    outputs=[]
    for n in (1,2,4):
        q=solve_shear_frame(m,{**o,"method":"corotational","subdivisions":n})
        assert q["equilibrium"]["status"]=="PASS"
        outputs.append(q["node_displacements_m_rad"]["41"][0])
    assert abs(outputs[-1]-outputs[-2])/outputs[-1]<.001

@pytest.mark.parametrize("couple",[False,True])
def test_actual_interior_station_load_closed_form(couple):
    L=2.;a=.75;P=10.;m=model(L=L)
    m["interface_loads"][0].update(target_type="member",target_id="M",xyz_m=(a,0.,0.),station_ratio=a/L,
        actions_by_case={"D":{"MZ":-P} if couple else {"FY":-P}})
    r=solve_shear_frame(m,opts())
    want=(-P*a*(2*L-a)/(2*E*SEC.Ixx) if couple else -P*(a*a*(3*L-a)/(6*E*SEC.Ixx)+a/(G*AV)))
    assert r["node_displacements_m_rad"]["B"][1]==pytest.approx(want,rel=1e-9)
    assert r["equilibrium"]["status"]=="PASS"
