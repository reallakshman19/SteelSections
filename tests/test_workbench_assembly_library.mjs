import assert from "node:assert/strict";
import test from "node:test";
import {captureAssembly,parseAssemblyJSON,placeAssembly} from "../web/workbench-assembly-library.mjs";

const name="UB 254x146x37", zeros=()=>Array(6).fill(false);
const modes={ULS:{U:{D:1}},SLS:{S:{D:1}}};
const points={A:[0,0,0],B:[0,2,0],C:[1,2,0],D:[3,2,0]};
const port=(id,xyz_m)=>({id,xyz_m,connection_kind:"welded_moment",releases_6dof:zeros(),
  stiffness_6dof:null,eccentric_offset_xyz_m:[0,0,0],spec:"",provenance:{}});
const member=(id,i,j,role,physical_span_id)=>({id,ni_port:i,nj_port:j,section:name,role,
  xi_m:points[i][0],yi_m:points[i][1],zi_m:points[i][2],xj_m:points[j][0],yj_m:points[j][1],zj_m:points[j][2],
  releases_i:zeros(),releases_j:zeros(),rotation_deg:0,rotated_90:false,physical_span_id,provenance:{source:"test-model"}});
export function fixture(){
  const base={schema:"steel-sections/workbench-v2",project_id:"AssemblyWitness",revision:4,code_basis:"BS5950_BS8110_LEGACY",grade:"S275",
    joint_ports:Object.entries(points).map(([id,p])=>port(id,p)),members:[
      member("M1","A","B","column","COL"),member("M2","B","C","beam","SPAN"),member("M3","C","D","beam","SPAN")],
    supports:[{id:"S1",port_id:"A",xyz_m:[0,0,0],orientation:"floor_post",restraint_6dof:Array(6).fill(true),spring_stiffness_6dof:null,spring_directions:{},baseplate:{},foundation_id:null,sleeper_id:null}],
    interface_loads:[{id:"L1",label:"eccentric signed",target_type:"member",target_id:"M3",xyz_m:[2.5,2,0],station_ratio:.75,
      interface_kind:"anchor",action_reference:"interface",eccentricity_xyz_m:[.1,.2,.3],friction_mu:null,
      actions_by_case:{D:{FX:4,FY:-20,FZ:2,MX:1,MY:3,MZ:-5}}},
      {id:"L2",label:"target load",target_type:"port",target_id:"D",xyz_m:[3,2,0],station_ratio:null,interface_kind:"anchor",
      action_reference:"target",eccentricity_xyz_m:[0,0,0],friction_mu:null,actions_by_case:{D:{FZ:-2}}}],
    array_defs:[],array_instances:[],foundations:[],sleepers:[],custom_sections:[],load_combinations:modes,
    metadata:{include_self_weight:false},design_opts:{},analysis:{}};
  return structuredClone(base);
}
const sections=[{name,section_type:"UB"}];
const capture=(m,ids=["M1","M2","M3"],more={})=>captureAssembly(m,{name:"Test shape",memberIds:ids,includeSupports:true,includeLoads:true,...more});
const place=(m,s,o={})=>placeAssembly(m,s,{anchor:[10,0,0],sections,...o});

test("translated repeat preserves explicit connectivity, addressed load data and unshared whole-span identities",()=>{
  const m=fixture(),input=JSON.stringify(m);
  m.members[2].releases_j[4]=true;
  const a=capture(m), serialized=JSON.stringify(a); const s=parseAssemblyJSON(serialized);
  const r=place(m,s,{repeat:2,step:[7,0,0]});
  assert.deepEqual(r.added.members.length,6);
  assert.equal(r.added.joint_ports.length,8);assert.equal(r.added.interface_loads.length,4);
  assert.equal(r.added.supports.length,2);
  const [a1,b1,c1,a2,b2,c2]=r.model.members.slice(3);
  assert.equal(a1.nj_port,b1.ni_port); assert.equal(b1.nj_port,c1.ni_port); assert.equal(b2.nj_port,c2.ni_port);
  assert.notEqual(a1.ni_port,a2.ni_port); assert.equal(a1.xi_m,10);assert.equal(a2.xi_m,17);
  assert.equal(b1.physical_span_id,c1.physical_span_id); assert.equal(b2.physical_span_id,c2.physical_span_id);
  assert.notEqual(b1.physical_span_id,b2.physical_span_id); assert.notEqual(b1.physical_span_id,"SPAN");
  assert.equal(c1.releases_j[4],true);
  const load=r.model.interface_loads[2];
  assert.deepEqual(load.actions_by_case,m.interface_loads[0].actions_by_case);
  assert.deepEqual(load.eccentricity_xyz_m,[.1,.2,.3]);assert.deepEqual(load.xyz_m,[12.5,2,0]);
  assert.equal(load.station_ratio,.75);assert.equal(load.target_id,c1.id);assert.equal(load.action_reference,"interface");
  assert.equal(r.model.supports[1].port_id,a1.ni_port);
  assert.equal(JSON.stringify(a),serialized);
  m.members[2].releases_j[4]=false;assert.equal(JSON.stringify(m),input);
});

test("mirror signed polar actions and axial moments independently for X and Z",()=>{
  const m=fixture(),s=capture(m);
  for(const [mirror,ecc,last,expected] of [
    ["X",[-.1,.2,.3],[7.5,2,0],{FX:-4,FY:-20,FZ:2,MX:1,MY:-3,MZ:5}],
    ["Z",[.1,.2,-.3],[12.5,2,0],{FX:4,FY:-20,FZ:-2,MX:-1,MY:-3,MZ:-5}]
  ]){
    const r=place(m,s,{mirror});const l=r.model.interface_loads[2];
    assert.deepEqual(l.eccentricity_xyz_m,ecc);assert.deepEqual(l.xyz_m,last);assert.deepEqual(l.actions_by_case.D,expected);
    assert.equal(r.model.members[4].nj_port,r.model.members[5].ni_port);
    assert.equal(r.model.members[5].rotation_deg,0);
  }
  const r=place(m,s,{mirror:"X"});
  const order=r.model.members.map(q=>q.id).slice(3);const double=capture(r.model,order);
  const back=place(r.model,double,{anchor:[20,0,0],mirror:"X"});
  assert.deepEqual(back.model.interface_loads.at(-2).actions_by_case,m.interface_loads[0].actions_by_case);
});

test("mirror rejects inclined members, rotated members, asymmetric and unknown sections, and directional supports",()=>{
  const m=fixture();
  const x=fixture();x.members[1].rotation_deg=30;
  assert.throws(()=>place(x,capture(x),{mirror:"X"}),/Mirror is limited/);
  x.members[1].rotation_deg=0;x.members[1].section="EA 75x75x8";
  assert.throws(()=>place(x,capture(x),{mirror:"X",sections:[...sections,{name:"EA 75x75x8"}]}),/Mirror is limited/);
  x.members[1].section=name;x.members[2].zj_m=1;x.joint_ports.at(-1).xyz_m[2]=1;
  x.interface_loads[0].xyz_m[2]=.75;x.interface_loads[1].xyz_m[2]=1;
  assert.throws(()=>place(x,capture(x),{mirror:"X"}),/Mirror is limited/);
  const u=fixture();u.supports[0].restraint_6dof[2]=false;u.supports[0].spring_stiffness_6dof={DZ:100};
  u.supports[0].spring_directions={DZ:"+"};
  assert.throws(()=>place(u,capture(u),{mirror:"X"}),/bilateral/);
  assert.throws(()=>place(m,capture(m),{mirror:"Y"}),/vertical Y/);
  assert.throws(()=>place(m,capture(m),{mirror:"X",sections:[]}),/verified/);
});

test("collision, disconnected selection, partial physical spans and ambiguous or stale references stay atomic",()=>{
  const m=fixture();
  assert.throws(()=>capture(m,["M2"]),/every segment/);
  assert.throws(()=>capture(m,["NONEXISTENT"]),/missing/);
  const unlinked=m.members.push({...m.members[2],id:"FLOAT",physical_span_id:"FLOAT",ni_port:"E",nj_port:"F",xi_m:12,xj_m:14});
  assert.ok(unlinked);
  m.joint_ports.push(port("E",[12,2,0]),port("F",[14,2,0]));
  assert.throws(()=>capture(m,["M1","FLOAT"]),/one connected/);
  const a=capture(m),before=JSON.stringify(m);
  assert.throws(()=>place(m,a,{anchor:[0,0,0]}),/overlaps/);
  assert.throws(()=>place(m,a,{repeat:2,step:[-3,0,0]}),/overlaps/);
  assert.throws(()=>place(m,a,{repeat:0}),/1–20/);
  assert.equal(JSON.stringify(m),before);
  m.joint_ports[0].provenance.array_instance_id="ST01";
  assert.throws(()=>capture(m),/ownership/);
});

test("coupled support, crossing boundary loads and connection checks are explicitly omitted",()=>{
  const m=fixture();m.supports[0].baseplate={plate_t_mm:2};
  m.design_opts.joint_connection_checks=[{member_id:"M1",port_id:"B"}];
  const t=capture(m);
  assert.equal(t.supports.length,0);assert.deepEqual(t.omissions.excluded_support_ids,["S1"]);assert.equal(t.omissions.excluded_joint_check_count,1);
  const p=capture(m,["M2","M3"]);
  assert.deepEqual(p.omissions.external_boundary_ports,["B"]);
  assert.deepEqual(p.interface_loads.map(x=>x.id),["L1","L2"]);
  const r=place(m,t);
  assert.equal(r.added.supports.length,0);assert.equal(r.model.design_opts.joint_connection_checks.length,1);
});

test("publication binding, incompatible combination and corrupt JSON fail closed; geometry-only remains recoverable",()=>{
  const m=fixture(), h="f".repeat(64);
  m.metadata.published_section_bindings={[name]:h};const a=capture(m);
  assert.throws(()=>place(m,a),/source mismatch/);
  const r=place(m,a,{sections:[{name,supplement_sha256:h}]});assert.equal(r.model.metadata.published_section_bindings[name],h);
  const n=fixture();n.load_combinations={ULS:{U:{D:2}},SLS:{S:{D:1}}};
  assert.throws(()=>place(n,capture(fixture())),/different load-combination/);
  assert.equal(place(n,capture(fixture()),{includeLoads:false}).added.interface_loads.length,0);
  const bad=structuredClone(a);bad.interface_loads[0].actions_by_case.D.FYY=1;
  assert.throws(()=>parseAssemblyJSON(JSON.stringify(bad)),/signed actions/);assert.throws(()=>parseAssemblyJSON("["),SyntaxError);
  const auto=fixture(); auto.load_combinations={};
  const target=fixture();target.load_combinations={};
  auto.interface_loads[0].actions_by_case.H={FZ:2};
  assert.throws(()=>place(target,capture(auto)),/new project-wide/);
});

test("station slack, apparent duplicate IDs, template size, and inactive explicit action cases are denied",()=>{
  const m=fixture();const a=capture(m);
  a.interface_loads[0].xyz_m[0]+=1;
  assert.throws(()=>place(m,a),/Invalid target/);
  assert.throws(()=>capture(m,["M1","M1"]),/distinct/);
  assert.throws(()=>parseAssemblyJSON("X".repeat(1_000_001)),/1 MB/);
  m.interface_loads[0].actions_by_case.Unmapped={FY:1};
  assert.throws(()=>place(m,capture(m)),/do not use/);
});

test("source-project restraint credit is not transferred; physical span groups and longer bounds remain",()=>{
  const m=fixture();
  m.members[1].restraint_directions={major:true};m.members[1].Le_x_m=.5;
  m.members[1].L_ltb_m=4.5;m.members[1].provenance.restraint_verified=true;
  m.members[1].provenance.le_factor=.7;m.members[1].provenance.moment_gradient_qualified=true;
  const t=capture(m);assert.equal(t.omissions.member_restraint_recheck_count,1);
  const r=place(m,t);const b=r.model.members[4], c=r.model.members[5];
  assert.equal(b.physical_span_id,c.physical_span_id);
  assert.equal(b.provenance.physical_span_m,3);assert.equal(b.Le_x_m,3);
  assert.equal(b.L_ltb_m,4.5);assert.equal(c.L_ltb_m,3);
  assert.equal(b.provenance.restraint_verified,false);assert.equal(b.provenance.moment_gradient_qualified,false);
  assert.equal(b.provenance.le_factor,undefined);assert.deepEqual(b.restraint_directions,{});
  assert.equal(m.members[1].Le_x_m,.5);
});

test("physical-stub equivalent loads need bound source receipts and are not cloneable",()=>{
  const m=fixture();m.metadata.physical_stubs={L1:{member_id:"M3",scope:"equivalent load"}};
  assert.throws(()=>capture(m),/Physical-stub equivalent loads/);
  const geo=capture(m,undefined,{includeLoads:false});
  assert.deepEqual(geo.omissions.excluded_stub_load_ids,["L1"]);assert.equal(geo.interface_loads.length,0);
  assert.equal(place(m,geo).added.interface_loads.length,0);
  const imported=capture(fixture());imported.interface_loads[0].label="Physical stub · UB 254x146x37";
  assert.throws(()=>parseAssemblyJSON(JSON.stringify(imported)),/physical-stub equivalent load/);
});
