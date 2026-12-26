import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {reviewContextDependencies as review} from "../web/workbench-context-dependencies.mjs";
const get=s=>JSON.parse(readFileSync(new URL("../data/examples/"+s+".json",import.meta.url)));
const t1=()=>get("T1_2Tier_Rack_BS5950"),t2=()=>get("T2_Mixed_Sleeper_Corridor_EC3"),t3=()=>get("T3_Equipment_Combined_Footing_Plate2D_EC3");
test("exact member links to actual end ports and its own point actions, without mutation",()=>{
 const m=t1(),original=JSON.stringify(m),load=m.interface_loads[0],mem=m.members.find(x=>x.id===load.target_id);
 const r=review(m,"members",mem.id);
 assert.deepEqual(r.rows.filter(x=>x.kind==="joint_ports").map(x=>x.id).sort(),[mem.ni_port,mem.nj_port].sort());
 assert.deepEqual(r.rows.filter(x=>x.kind==="interface_loads").map(x=>x.id),m.interface_loads.filter(x=>x.target_id===mem.id).map(x=>x.id));
 assert.equal(JSON.stringify(m),original);
});
test("actual T2 sleeper action links, not adjacent sleeper or gantry actions",()=>{
 const m=t2(),s=m.sleepers[0],r=review(m,"sleepers",s.id);
 assert.deepEqual(r.rows.filter(x=>x.kind==="interface_loads").map(x=>x.id),m.interface_loads.filter(x=>x.target_type==="sleeper"&&x.target_id===s.id).map(x=>x.id));
});
test("T3 combined foundation backlinks, support port and exact incident members",()=>{
 const m=t3(),f=m.foundations[0],a=review(m,"foundations",f.id);
 assert.deepEqual(a.rows.filter(x=>x.kind==="supports").map(x=>x.id).sort(),f.support_ids.slice().sort());
 const s=m.supports.find(x=>x.id===f.support_ids[0]),b=review(m,"supports",s.id);
 assert(b.rows.some(x=>x.kind==="joint_ports"&&x.id===s.port_id));
 const c=review(m,"joint_ports",s.port_id);
 assert.deepEqual(c.rows.filter(x=>x.kind==="members").map(x=>x.id).sort(),m.members.filter(x=>[x.ni_port,x.nj_port].includes(s.port_id)).map(x=>x.id).sort());
});
test("native line relation carries local/global axes, force per length, ratio and named cases",()=>{
 const m=t3(),id=m.members[0].id;
 m.member_line_loads=[{id:"SCHEDULE-01",member_id:id,axes:"local",start_ratio:0.15,end_ratio:0.65,actions_by_case:{D:{start_kn_m:[0,-4,0],end_kn_m:[0,-6,0]}}}];
 const row=review(m,"members",id).rows.find(x=>x.kind==="member_line_loads");
 assert.match(row.detail,/0.15–0.65.*local kN\/m.*D/);assert.deepEqual(row.target,{kind:"members",id,route:"member-loads-box",lineId:"SCHEDULE-01"});
});
test("source receipts link only exact load ID and exact host; never inferred from label",()=>{
 const m=t1(),l=m.interface_loads[0],id=l.target_id;
 m.metadata.physical_stubs={[l.id]:{host_id:id,host_station_mm:100}};
 m.metadata.environmental_wind_receipts=[{batch_id:"wind-A",generated_rows:[l]}];
 const r=review(m,"members",id);
 assert(r.rows.some(x=>x.kind==="physical_stub"&&x.id===l.id));
 assert(r.rows.some(x=>x.kind==="environmental_wind_receipts"&&x.id==="wind-A"));
 assert(!review(m,"members",m.members.find(x=>x.id!==id).id).rows.some(x=>x.id==="wind-A"));
});
test("missing and duplicate exact IDs do not yield navigation links",()=>{
 const m=t3(),mem=m.members[0];
 assert.equal(review(m,"members","NOT FOUND").exists,false);
 m.joint_ports=m.joint_ports.filter(p=>p.id!==mem.ni_port);
 const r=review(m,"members",mem.id);assert(r.warnings.some(w=>w.includes(mem.ni_port)));assert(!r.rows.some(x=>x.id===mem.ni_port));
 m.members.push(structuredClone(mem));assert.equal(review(m,"members",mem.id).exists,false);
});
test("revision-aware result status never misrepresents stale or raw drafts as current",()=>{
 const m=t3(),id=m.members[0].id;
 for(const state of ["STALE","RAW DRAFT","UNSOLVED","SOLVED"]){
  const r=review(m,"members",id,{resultState:state,revision:8});assert.equal(r.resultState,state);assert.equal(r.revision,8);
  assert.equal(r.warnings.length,state==="SOLVED"?0:1);
 }
});
