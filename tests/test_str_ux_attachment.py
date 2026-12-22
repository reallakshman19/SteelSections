"""Canonical explicit connection, load transport and native reaction falsifiers."""
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess

import numpy as np
import pytest

from core.bs_sections import BS_SECTIONS
from core.published_supplement import bindings
from core.workbench_schema import InterfaceLoad, JointPort, PhysicalMember, ProjectModel, SupportAssembly
from core.workbench_solver import solve_workbench_v2

ROOT=Path(__file__).resolve().parents[1]
COMBOS={"ULS":{"check":{"D":1.0}},"SLS":{"service":{"D":1.0}}}
NODE="""
import assert from 'node:assert/strict';
import fs from 'node:fs';
import {attachMember, globalInterfaceLoad} from './web/workbench-attachment.mjs';
import {createWorkbenchStore} from './web/workbench-store.mjs';
const {model,options,test}=JSON.parse(fs.readFileSync(0,'utf8'));
const initial=JSON.stringify(model);
if(test==='guards'){
 for(const bad of [{stationMm:1},{stationMm:1000},{faceOffsetMm:0.1},{rotationDeg:null},{direction:'+X'},{section:'  '}]){
  assert.throws(()=>attachMember(model,{...options,...bad}));
  assert.equal(JSON.stringify(model),initial);
 }
 const owned=structuredClone(model);owned.members[0].provenance.array_instance_id='ARR-01';
 assert.throws(()=>attachMember(owned,options),/Array-owned/);
 const pinned=structuredClone(model);pinned.members[0].pinned=true;
 assert.throws(()=>attachMember(pinned,options),/pin-ended/);
 const broken=structuredClone(model);broken.interface_loads[0].station_ratio=.2;
 assert.throws(()=>attachMember(broken,options),/explicit station/);
}
const res=attachMember(model,options);
assert.equal(JSON.stringify(model),initial);
if (options.location==='j') {
  assert.throws(()=>attachMember(res.model,options),/already occupies/);
}
const store=createWorkbenchStore(model);
store.applyCanonicalEdit(res.model,'attach_member');
const saved=structuredClone(store.getModel());
assert.equal(saved.revision,model.revision+1);
assert.ok(store.undo());assert.equal(JSON.stringify(store.getModel()),initial);
assert.ok(store.redo());assert.deepEqual(store.getModel(),saved);
store.replaceModel(JSON.parse(JSON.stringify(saved)));assert.deepEqual(store.getModel(),saved);
const tip=saved.joint_ports.find(p=>p.id===res.tipPortId);
const forcePoint=tip.xyz_m.map((x,i)=>x*1000+(i===2?20:0));
const raw={id:'TIP',label:'TIP',target_type:'port',target_id:tip.id,xyz_m:tip.xyz_m,
           actions_by_case:{D:{FX:2,FY:-5,FZ:1}}};
const face=globalInterfaceLoad(saved,raw,forcePoint);
assert.deepEqual(face.eccentricity_xyz_m,[0,0,.02]);
assert.deepEqual(face.xyz_m,tip.xyz_m);
assert.throws(()=>globalInterfaceLoad(saved,{...raw,action_reference:'target'},forcePoint),/pretransported/);
assert.throws(()=>globalInterfaceLoad(saved,face,forcePoint),/already offset/);
assert.throws(()=>globalInterfaceLoad(saved,{...raw,xyz_m:[100,200,300]},forcePoint),/do not match/);
console.log(JSON.stringify({...res,model:saved,face}));
"""


def run(model, test="", **opts):
    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    options=dict(hostId="M",location="station",stationMm=75,heightMm=75,
                 direction="+Y",section="EA 100x100x10",rotationDeg=23) | opts
    r=subprocess.run(["node","--input-type=module","-e",NODE],text=True,check=True,cwd=ROOT,
                     input=json.dumps(dict(model=model.to_dict(),options=options,test=test)),capture_output=True)
    payload=json.loads(r.stdout)
    return ProjectModel.from_dict(payload.pop("model")),payload


def project(*,include_sw=False,extra_ports=(),extra_loads=(),checks=()):
    i,j=(0,1,0),(1,1,0)
    return ProjectModel(joint_ports=(JointPort("I",i),JointPort("J",j),*extra_ports),
       members=(PhysicalMember("M","I","J",*i,*j,"UC 152x152x30","beam", rotation_deg=7,
          physical_span_id="FULL",Le_x_m=2.1,Le_y_m=1.7,L_ltb_m=1.3,
          restraint_directions={"y":False,"z":False,"ltb":False},
          provenance={"source":"source-test","physical_span_m":1.0}),),
       supports=(SupportAssembly(id="ROOT",port_id="I",xyz_m=i,restraint_6dof=(True,)*6),),
       interface_loads=(
          InterfaceLoad("A","A","member","M",(.035,1,0),.035,
             eccentricity_xyz_m=(0,.03,0),actions_by_case={"D":{"FX":4,"FY":-8,"MZ":.25}},action_reference="interface"),
          InterfaceLoad("B","B","member","M",(.62,1,0),.62,
             eccentricity_xyz_m=(0,.04,0),actions_by_case={"D":{"FX":-2,"FZ":3,"MY":1}},action_reference="target"),
          *extra_loads),
       load_combinations=COMBOS, metadata={"include_self_weight":include_sw},
       design_opts={"joint_connection_checks":list(checks)})


def receipt(m):
    r=solve_workbench_v2(m)
    assert r["equilibrium_by_combo"]["check"]["status"]=="PASS"
    v=r["reactions"]["I"]["ULS_combos"]["check"]
    return np.array([v[k] for k in ("Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm")])


@pytest.mark.parametrize("section,h,rotation,direction",[
    ("EA 100x100x10",75,23,"+Y"),("UC 152x152x37",100,90,"-Y")])
def test_attachment_source_section_and_hand_reaction(section,h,rotation,direction):
    baseline=project()
    result, ids=run(baseline,section=section,heightMm=h,stationMm=h,rotationDeg=rotation,direction=direction)
    cut=h/1000
    sign=1 if direction=="+Y" else -1
    assert len(result.members)==3 and len(result.joint_ports)==4
    first, second, stub=result.members
    assert first.id=="M" and second.id==ids["splitMemberId"]
    assert first.nj_port==second.ni_port==stub.ni_port==ids["jointPortId"]
    assert stub.section==section and stub.rotation_deg==rotation
    assert BS_SECTIONS[section].mass_kg_m=={"EA 100x100x10":15.0,"UC 152x152x37":37.0}[section]
    assert stub.length_m==pytest.approx(cut)
    assert stub.yj_m==pytest.approx(1+sign*cut)
    for m in (first,second):
        assert m.physical_span_id=="FULL" and m.provenance==baseline.members[0].provenance
        assert (m.Le_x_m,m.Le_y_m,m.L_ltb_m)==(2.1,1.7,1.3)
    for l,src,ratio in zip(result.interface_loads,baseline.interface_loads,(.035/cut,(.62-cut)/(1-cut))):
        assert l.station_ratio==pytest.approx(ratio)
        assert replace(l,station_ratio=src.station_ratio,target_id="M")==src
    # Host original reaction is unchanged with no loads on the no-weight stub.
    # Independent origin at fixed end: force sum [2,-8,3]; moment
    # [.0,1-.62*3,.25-.03*4-.035*8]=[0,-.86,-.15].
    ref=np.array([-2,8,-3,0,.86,.15])
    np.testing.assert_allclose(receipt(baseline),ref,atol=1e-8)
    np.testing.assert_allclose(receipt(result),ref,atol=1e-8)

    # Add actual branch tip actions, including an interface-reference lever arm;
    # switch on weight and check precise kg/m of each actual selected section.
    load=InterfaceLoad.from_dict(ids["face"])
    weighted=replace(result,interface_loads=(*result.interface_loads,load),
                     metadata={**result.metadata,"include_self_weight":True})
    F=np.array([2,-5,1]); R=np.array([cut,sign*cut,.02])
    g=weighted.analysis.gravity_m_s2/1000
    W=np.array([0,-g*BS_SECTIONS[section].mass_kg_m*cut,0])
    H=np.array([0,-30*g,0])
    exact=ref-np.r_[F+W+H,np.cross(R,F)+np.cross([cut,sign*cut/2,0],W)+np.cross([.5,0,0],H)]
    np.testing.assert_allclose(receipt(weighted),exact,atol=1e-8)


def test_split_station_load_coincidence_and_release_custody():
    station=InterfaceLoad("AT","AT","member","M",(.075,1,0),.075,
        actions_by_case={"D":{"FX":3}},action_reference="target")
    p=project(extra_loads=(station,),extra_ports=(JointPort("DISCONNECTED-CROSSING",(.075,1,0)),
        JointPort("DISCONNECTED-TIP",(.075,1.075,0))), checks=(
        {"member_id":"M","end":"j","port_id":"J"},))
    ri=(False,False,False,False,False,True)
    rj=(False,False,True,False,False,False)
    p=replace(p,members=(replace(p.members[0],releases_i=ri,releases_j=rj),))
    m,ids=run(p,"guards")
    assert ids["jointPortId"]!="DISCONNECTED-CROSSING" and ids["tipPortId"]!="DISCONNECTED-TIP"
    assert len(ids["warnings"])==2
    first,second,_=m.members
    assert first.releases_i==ri and second.releases_j==rj
    assert not any(first.releases_j) and not any(second.releases_i)
    assert m.design_opts["joint_connection_checks"]==[{"member_id":second.id,"end":"j","port_id":"J"}]
    assert m.interface_loads[-1]==replace(station,target_type="port",target_id=ids["jointPortId"],station_ratio=None)


def test_explicit_existing_end_does_not_split_or_retarget():
    p=project()
    m, ids=run(p,location="j")
    assert ids["jointPortId"]=="J" and ids["splitMemberId"] is None
    assert m.members[0]==p.members[0] and m.interface_loads==p.interface_loads
    assert len(m.joint_ports)==3


def test_published_host_section_binding_survives_split_without_reselection():
    name="SUP-R01 | RHS 120x60x5 | Celsius 355"
    p=project()
    p=replace(p,members=(replace(p.members[0],section=name),),
              metadata={**p.metadata,"published_section_bindings":bindings([name])})
    m,_=run(p)
    assert m.metadata["published_section_bindings"]==p.metadata["published_section_bindings"]
    assert [member.section for member in m.members[:2]]==[name,name]
    assert m.members[2].section=="EA 100x100x10"
    np.testing.assert_allclose(receipt(m),receipt(p),atol=1e-8)


@pytest.mark.parametrize("kind",["generic","converted","legacy"])
def test_detach_explicit_then_attachment_keeps_station_and_source_ownership(kind):
    from core.frame_topology import SupportInput
    from core.template_converter import support_input_to_workbench_v2
    from core.workbench_arrays import instantiate_section_array, move_array_station
    from core.workbench_schema import ArrayDef, validate_port_intent

    if not shutil.which("node"):
        pytest.skip("Node unavailable")
    if kind=="generic":
        source=instantiate_section_array(ProjectModel(),ArrayDef("A","floor_goalpost","XY"),[0,3],connect_ties=False)
    else:
        source=support_input_to_workbench_v2(SupportInput("Cantilever",3.,2.4,"UC 152x152x30","UB 203x133x25",0.,0.,0.))
        if kind=="legacy":
            d=source.array_defs[0]
            def drop(p):
                return {k:v for k,v in p.items() if k not in {"array_def_id","template_member"}}
            source=replace(source,array_defs=(replace(d,template_id="Cantilever",parameters={
                k:v for k,v in d.parameters.items() if not k.startswith("_source_")}),),
                members=tuple(replace(m,provenance=drop(m.provenance)) for m in source.members),
                joint_ports=tuple(replace(p,provenance={k:v for k,v in drop(p.provenance).items() if k!="array_instance_id"})
                                  for p in source.joint_ports))
    inst=source.array_instances[0]
    host=next(m for m in source.members if m.role=="beam" and m.provenance.get("array_instance_id")==inst.id)
    code="""
    import assert from 'node:assert/strict';
    import fs from 'node:fs';
    import {attachMember, attachmentHostOwner} from './web/workbench-attachment.mjs';
    import {createWorkbenchStore} from './web/workbench-store.mjs';
    const {m,hostId,kind,instanceId}=JSON.parse(fs.readFileSync(0,'utf8'));
    const s=createWorkbenchStore(m), original=JSON.stringify(m);
    const opt={hostId,location:'station',stationMm:100,heightMm:75,section:'EA 100x100x10',direction:'+Y',rotationDeg:0};
    assert.equal(attachmentHostOwner(m,hostId).detached,false);
    assert.throws(()=>attachMember(m,opt),/detach it explicitly/);
    assert.equal(JSON.stringify(s.getModel()),original);assert.equal(s.canUndo(),false);
    s.detachArrayInstance(instanceId);
    const detached=JSON.stringify(s.getModel());
    const result=attachMember(s.getModel(),opt);
    s.applyCanonicalEdit(result.model,'attach_member');
    const attached=JSON.stringify(s.getModel()), m2=JSON.parse(attached);
    assert.ok(s.undo());assert.equal(JSON.stringify(s.getModel()),detached);
    assert.ok(s.undo());assert.equal(JSON.stringify(s.getModel()),original);
    assert.ok(s.redo());assert.ok(s.redo());assert.equal(JSON.stringify(s.getModel()),attached);
    assert.equal(attachmentHostOwner(s.getModel(),result.memberId).detached,true);
    assert.throws(()=>s.moveArrayStation(instanceId,1),/linked/);
    const wanted=x=>x.provenance?.array_instance_id===instanceId;
    const saved={members:m2.members.filter(wanted),ports:m2.joint_ports.filter(wanted)};
    if(kind==='generic'){
      s.moveArrayStation(m2.array_instances[1].id,4);
      s.buildSectionArray(s.getModel().array_defs[0],[0,4,7],{connect_ties:false});
      const now=s.getModel();
      assert.deepEqual(now.members.filter(wanted),saved.members);
      assert.deepEqual(now.joint_ports.filter(wanted),saved.ports);
      assert.equal(now.array_instances.filter(x=>x.id===instanceId).length,1);
      const withTies=createWorkbenchStore();
      withTies.buildSectionArray(m2.array_defs[0],[0,3]);
      const tie=withTies.getModel().members.find(x=>x.role==='tie');
      assert.throws(()=>attachmentHostOwner(withTies.getModel(),tie.id),/Cross-station/);
    } else {
      assert.throws(()=>s.buildSectionArray(s.getModel().array_defs[0],[0,3]),/cannot be rebuilt/);
      assert.equal(JSON.stringify(s.getModel()),attached);
    }
    s.replaceModel(JSON.parse(JSON.stringify(s.getModel())));
    assert.equal(attachmentHostOwner(s.getModel(),result.memberId).detached,true);
    console.log(JSON.stringify({attached:m2,id:result.memberId}));
    """
    js=subprocess.run(["node","--input-type=module","-e",code],text=True,check=True,cwd=ROOT,
        input=json.dumps(dict(m=source.to_dict(),hostId=host.id,kind=kind,instanceId=inst.id)),capture_output=True)
    result=json.loads(js.stdout)
    target=ProjectModel.from_dict(result["attached"])
    validate_port_intent(target)
    assert target.array_instances[0]==replace(inst,detached=True)
    with pytest.raises(ValueError, match="linked array station"):
        move_array_station(target,inst.id,1)
    branch=next(m for m in target.members if m.id==result["id"])
    assert branch.provenance["array_instance_id"]==inst.id
    if kind=="generic":
        new=instantiate_section_array(target,target.array_defs[0],[0,3,7],connect_ties=False)
        validate_port_intent(new)
        for prop in ("members","joint_ports"):
            owned=lambda x:tuple(e for e in getattr(x,prop) if e.provenance.get("array_instance_id")==inst.id)
            assert owned(new)==owned(target)
    else:
        with pytest.raises(ValueError, match="cannot be rebuilt"):
            instantiate_section_array(target,target.array_defs[0],[0,3])
