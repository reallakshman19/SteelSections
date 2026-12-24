"""Independent analytical, source, release and STAAD text reconciliation."""
import json,math,os,hashlib
from pathlib import Path
import numpy as np
import pytest
from core.bs_sections import BS_SECTIONS
from core.workbench_schema import ProjectModel,JointPort,PhysicalMember,SupportAssembly,InterfaceLoad
from core.workbench_shear_3d import solve_spatial_shear,matrices,shape_3d
from core.design_api import design_json
from core.spatial_axes import member_axes
SEC=next(s for s in BS_SECTIONS.values() if s.section_type=="UB");E=205e6;G=E/2.6
AY=SEC.A*.35;AZ=SEC.A*.55
def opts(method="linear_shear_3d"):
    return {"method":method,"combination":"C","shear_areas":{SEC.name:{"major_mm2":AY*1e6,"minor_mm2":AZ*1e6,"source":"Synthetic analytical reference; not catalogue values"}}}
def setup(point=(2.,0.,0.),rotation=0.,rotated=False,load=(3,4,5,1,2,3),released=False,member_load=False,spring=False):
    a=(0.,0.,0.);b=tuple(point);axes=member_axes(a,b,rotation)
    local=np.array(load,float);glob=np.r_[axes.T@local[:3],axes.T@local[3:]]
    ports=(JointPort("A",a),JointPort("B",b))
    m=PhysicalMember("M","A","B",*a,*b,SEC.name,"beam",rotation_deg=rotation,rotated_90=rotated,pinned=released)
    if released:
        supports=(SupportAssembly("SA","A",a,restraint_6dof=(True,True,True,False,False,False)),SupportAssembly("SB","B",b,restraint_6dof=(True,True,True,False,False,False)))
    else:supports=(SupportAssembly("SA","A",a),)
    if spring:supports+=(SupportAssembly("SB","B",b,restraint_6dof=(False,)*6,spring_stiffness_6dof={"DY":150.,"RZ":200.}),)
    station=.4
    ld=InterfaceLoad("P","load","member" if member_load else "port","M" if member_load else "B",tuple(float(station*x) for x in b) if member_load else b,station_ratio=station if member_load else None,action_reference="target",actions_by_case={"D":{k:float(x) for k,x in zip(("FX","FY","FZ","MX","MY","MZ"),glob)}})
    return ProjectModel(project_id="SHEAR-3D",joint_ports=ports,members=(m,),supports=supports,interface_loads=(ld,),load_combinations={"ULS":{"C":{"D":1.}},"SLS":{"S":{"D":1.}}},metadata={"include_self_weight":False,"analysis_method":"linear"}).to_dict()

@pytest.mark.parametrize("point",[(2.,0.,0.),(0.,2.,0.),(0.,-2.,0.),(1.2,2.1,-.8)])
@pytest.mark.parametrize("rotated",[False,True])
def test_spatial_cantilever_all_six_analytic(point,rotated):
    theta=37.;load=np.array([3,4,5,1,2,3]);m=setup(point,theta,rotated,load)
    r=solve_spatial_shear(m,opts());T=member_axes([0,0,0],point,theta);L=np.linalg.norm(point)
    Iy,Iz=(SEC.Ixx,SEC.Iyy) if rotated else (SEC.Iyy,SEC.Ixx);Ay,Az=(AZ,AY) if rotated else (AY,AZ)
    fx,fy,fz,mx,my,mz=load
    want=[fx*L/(E*SEC.A),fy*(L**3/(3*E*Iz)+L/(G*Ay))+mz*L**2/(2*E*Iz),fz*(L**3/(3*E*Iy)+L/(G*Az))-my*L**2/(2*E*Iy),
          mx*L/(G*SEC.J),-fz*L**2/(2*E*Iy)+my*L/(E*Iy),fy*L**2/(2*E*Iz)+mz*L/(E*Iz)]
    d=np.array(r["node_displacements_m_rad"]["B"]);local=np.r_[T@d[:3],T@d[3:]]
    assert local==pytest.approx(want,rel=1e-9,abs=1e-12)
    assert r["equilibrium"]["status"]=="PASS"
    force=T.T@load[:3];moment=T.T@load[3:]+np.cross(point,force)
    assert r["support_reactions_kn_knm"]["SA"]==pytest.approx(-np.r_[force,moment],abs=1e-7)

def test_pinned_beam_interior_biaxial_force_and_released_end_actions():
    m=setup(released=True,member_load=True,load=(0,10,20,0,0,0))
    r=solve_spatial_shear(m,opts())
    assert r["equilibrium"]["status"]=="PASS"
    assert r["support_reactions_kn_knm"]["SA"]==pytest.approx([0,-6,-12,0,0,0],abs=1e-8)
    assert r["support_reactions_kn_knm"]["SB"]==pytest.approx([0,-4,-8,0,0,0],abs=1e-8)
    act=r["member_actions"]["M"];assert act["released_force_residual_max"]<1e-8
    assert act["local_end_actions"][3:6]==pytest.approx([0,0,0],abs=1e-8)
    assert act["local_end_actions"][10:]==pytest.approx([0,0],abs=1e-8)
    assert len(r["convergence"]["inactive_unloaded_rotation_gauges"])==6
    # Actual internal released end rotations are not set to global zero.
    assert np.linalg.norm(act["local_member_end_displacements"][3:6])>0

def test_unloaded_gauge_not_loaded_or_translation_removal():
    m=setup(released=True,load=(0,0,0,0,0,3))
    with pytest.raises(ValueError,match="gauge"):solve_spatial_shear(m,opts())
    m=setup(released=True,load=(0,0,0,0,0,0))
    m["supports"][1]["restraint_6dof"]=[True,False,True,False,False,False]
    with pytest.raises(ValueError,match="STIFFNESS"):solve_spatial_shear(m,opts())

def test_rotational_spring_with_staad_degree_and_nonspring_tokens_first():
    m=setup(load=(0,0,0,0,0,2),spring=True);r=solve_spatial_shear(m,opts())
    # Spring DY contributes to the coupled beam tip rotation through the
    # exact two-coordinate flexibility matrix; independently solve its 2×2 system.
    L=2.;flex=np.array([[L**3/(3*E*SEC.Ixx)+L/(G*AY),L**2/(2*E*SEC.Ixx)],[L**2/(2*E*SEC.Ixx),L/(E*SEC.Ixx)]])
    u=np.linalg.solve(np.eye(2)+flex@np.diag([150.,200.]),flex@[0.,2.])
    assert np.array(r["node_displacements_m_rad"]["B"])[[1,5]]==pytest.approx(u,rel=1e-9)
    mp=r["staad_comparison"]["mapping"];sp=mp["supports"][1]
    assert sp["springs"]["RZ"]["staad_per_m_or_degree"]==pytest.approx(200*math.pi/180)
    line=next(s for s in r["staad_comparison"]["std_text"].splitlines() if s.startswith("2 FIXED BUT"))
    assert line.index("MX")<line.index("KFY")<line.index("KMZ")

def test_stiffness_and_shape_3d_endpoint_rigid_modes():
    K=matrices(2,E,G,SEC.A,SEC.J,SEC.Iyy,SEC.Ixx,AY,AZ)
    for j in range(3):
        d=np.r_[np.eye(3)[j],np.zeros(3),np.eye(3)[j],np.zeros(3)]
        assert np.max(abs(K@d))<1e-7
    for t in (0,1):
        h=shape_3d(2,E,G,SEC.Iyy,SEC.Ixx,AY,AZ,t)
        assert h[:,6*t:6*t+6]==pytest.approx(np.eye(6));assert h[:,6*(1-t):6*(1-t)+6]==pytest.approx(np.zeros((6,6)))

def test_member_concentrated_couple_and_release_resultant():
    m=setup(point=(2.,0.,0.),member_load=True,load=(0,0,0,0,3,2))
    r=solve_spatial_shear(m,opts());L=2;l=.4*L
    d=r["node_displacements_m_rad"]["B"]
    assert d[1]==pytest.approx(2*l*(2*L-l)/(2*E*SEC.Ixx))
    assert d[2]==pytest.approx(-3*l*(2*L-l)/(2*E*SEC.Iyy))
    assert r["equilibrium"]["status"]=="PASS"

def parse_deck(text):
    # Independent small, deliberately strict parser for emitted subset. Does
    # not call exporter, solver stiffness helpers or mapping.
    joined=[];buf=""
    for raw in text.splitlines():
        assert len(raw)<=79;line=raw.strip()
        if line.endswith(" -"):buf+=line[:-2]+" ";continue
        joined.append(buf+line);buf=""
    assert not buf;assert "SET SHEAR" not in joined
    nodes={};members={};props={};refs={};rel={};section="";external=[]
    for line in joined:
        if line in ("JOINT COORDINATES","MEMBER INCIDENCES","MEMBER PROPERTY","CONSTANTS","MEMBER RELEASE","SUPPORTS","JOINT LOAD","MEMBER LOAD"):section=line;continue
        w=line.split()
        if line.startswith("REF "):refs[int(w[-1])]=np.array(list(map(float,w[1:4])));continue
        if line.startswith(("LOAD ","PERFORM ","PRINT ","PDELTA ","FINISH")):section=""
        if not w or not w[0].isdigit():continue
        i=int(w[0])
        if section=="JOINT COORDINATES":nodes[i]=np.array(list(map(float,w[1:])))
        elif section=="MEMBER INCIDENCES":members[i]=tuple(map(int,w[1:]))
        elif section=="MEMBER PROPERTY":assert w[1]=="PRIS";props[i]={k:float(v) for k,v in zip(w[2::2],w[3::2])}
        elif section=="MEMBER RELEASE":rel[i,w[1]]=w[2:]
        elif section in ("JOINT LOAD","MEMBER LOAD"):external.append((section,w))
    return nodes,members,props,refs,rel,external

def test_independent_deck_parser_roundtrip():
    m=setup(point=(1.2,2.,3.),rotation=44.,member_load=True,load=(3,4,5,1,2,3))
    result=solve_spatial_shear(m,opts());exp=result["staad_comparison"];std=exp["std_text"];mp=exp["mapping"]
    assert hashlib.sha256(std.encode("ascii")).hexdigest()==mp["std_sha256"]
    nodes,mem,props,refs,rels,external=parse_deck(std)
    p=mp["members"][0]
    assert props[1]==pytest.approx({k:p[s] for k,s in zip(("AX","IX","IY","IZ","AY","AZ"),("A_m2","J_m4","Iy_m4","Iz_m4","Ay_m2","Az_m2"))},rel=1e-10)
    a,b=mem[1];x=nodes[b]-nodes[a];x/=np.linalg.norm(x);y=refs[1]-nodes[a];y-=x*(y@x);y/=np.linalg.norm(y);z=np.cross(x,y)
    assert np.array([x,y,z])==pytest.approx(np.asarray(p["axes_rows"]),abs=1e-10)
    # Independently sum point actions from actual text.
    total=np.zeros(6)
    for section,w in external:
        assert section=="MEMBER LOAD"
        f=np.zeros(3);M=np.zeros(3);axis="XYZ".index(w[2][-1]);v=float(w[3])
        (f if w[1]=="CON" else M)[axis]=v
        pt=nodes[a]+x*float(w[4]);total+=np.r_[f,M+np.cross(pt,f)]
    assert total==pytest.approx(-np.array(result["support_reactions_kn_knm"]["SA"]),abs=1e-7)
    m=setup(released=True,member_load=True,load=(0,10,20,0,0,0))
    exp=solve_spatial_shear(m,opts())["staad_comparison"];rels=parse_deck(exp["std_text"])[4]
    assert rels[1,"START"]==["MX","MY","MZ"] and rels[1,"END"]==["MY","MZ"]

def test_two_step_spatial_reference_and_legacy_unchanged():
    m=setup(load=(-10,4,5,0,0,0));saved=json.dumps(m)
    linear=solve_spatial_shear(m,opts());ref=solve_spatial_shear(m,opts("two_step_reference_3d"))
    assert ref["convergence"]["updates"]==2 and abs(ref["node_displacements_m_rad"]["B"][1])>abs(linear["node_displacements_m_rad"]["B"][1])
    assert "PDELTA 2 ANALYSIS SMALLDELTA" in ref["staad_comparison"]["std_text"]
    assert "LOAD COMB" not in ref["staad_comparison"]["std_text"]
    assert json.dumps(m)==saved and ref["legacy_result_unchanged"]

def test_b1_source_if_supplied():
    csv=os.environ.get("AISC_BENCHMARK_CSV")
    if not csv:pytest.skip("Private pinned AISC extract not bundled")
    import tempfile
    from bentley_b1_reference import freeze,project,PUBLISHED_UX,PUBLISHED_REACTIONS,KIP,FT,IN
    with tempfile.TemporaryDirectory() as tmp:
        doc,digest,sec=freeze(Path(csv),Path(tmp));m=project(doc,digest,sec,"linear")
    r=solve_spatial_shear(m,{"method":"two_step_reference_3d","combination":"B1","use_aisc_gross_web":True})
    ux=np.array([r["node_displacements_m_rad"][str(4*i+1)][0] for i in range(1,11)])/IN
    rx=np.array([r["support_reactions_kn_knm"]["BASE"+str(i)] for i in range(1,5)])[:,[0,1,5]]/[KIP,KIP,KIP*FT]
    uy=np.array([r["node_displacements_m_rad"][str(4*i+1)][1] for i in range(1,11)])/IN
    rz=np.array([r["node_displacements_m_rad"][str(4*i+1)][5] for i in range(1,11)])
    assert np.max(abs(ux-np.array(PUBLISHED_UX)))<.000005
    assert np.max(abs(uy-np.array([-.03236,-.05711,-.08857,-.11821,-.15114,-.18037,-.21244,-.23784,-.25973,-.26998])))<.000005
    assert np.max(abs(rz-np.array([-.00489,-.00505,-.00526,-.00526,-.00599,-.00583,-.00576,-.00526,-.00516,-.00483])))<.000005
    assert np.max(abs(rx-np.array(PUBLISHED_REACTIONS)))<.005
    assert r["equilibrium"]["status"]=="FAIL"

def test_frozen_independent_opensees_spatial_frame():
    fixture=json.loads((Path(__file__).parent/"fixtures/shear-3d-opensees-reference.json").read_text())
    r=solve_spatial_shear(fixture["model"],fixture["options"]);ref=fixture["reference"]
    assert r["equilibrium"]["status"]=="PASS"
    for n,v in ref["nodes"].items():assert r["node_displacements_m_rad"][n]==pytest.approx(v,abs=1e-9)
    for n,v in ref["reactions"].items():assert r["support_reactions_kn_knm"][n]==pytest.approx(v,abs=1e-7)
    for n,v in ref["member_actions"].items():assert r["member_actions"][n]["local_end_actions"]==pytest.approx(v,abs=1e-7)
    assert abs(r["member_actions"]["BC"]["local_end_actions"][11])<1e-8

def test_released_axial_end_and_bilateral_support_spring():
    m=setup(load=(12,0,0,0,0,0))
    m["members"][0]["releases_j"]=[True,False,False,False,False,False]
    m["supports"]=list(m["supports"]);m["supports"].append(SupportAssembly("SB","B",(2.,0.,0.),restraint_6dof=(False,)*6,spring_stiffness_6dof={"DX":1200.}).__dict__)
    r=solve_spatial_shear(m,opts())
    assert r["node_displacements_m_rad"]["B"][0]==pytest.approx(.01)
    assert r["support_reactions_kn_knm"]["SB"][0]==pytest.approx(-12.)
    assert r["member_actions"]["M"]["local_end_actions"][6]==pytest.approx(0.,abs=1e-9)
    assert r["equilibrium"]["status"]=="PASS"

def test_skew_released_transverse_direction_and_rotation_recovery():
    point=(1.,2.,3.);m=setup(point=point,rotation=29.,member_load=True,load=(0,0,10,0,0,0))
    # Local z translation and y rotation released at B. All global joint
    # coordinates held; the member endpoint is free in these two coordinates.
    m["members"][0]["releases_j"]=[False,False,True,False,True,False]
    m["supports"]=list(m["supports"]);m["supports"].append(SupportAssembly("SB","B",point).__dict__)
    r=solve_spatial_shear(m,opts());f=r["member_actions"]["M"]
    assert f["local_end_actions"][8]==pytest.approx(0.,abs=1e-8)
    assert f["local_end_actions"][10]==pytest.approx(0.,abs=1e-8)
    assert abs(f["local_member_end_displacements"][8])>1e-7
    assert r["equilibrium"]["status"]=="PASS"
