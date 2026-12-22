import test from "node:test";
import assert from "node:assert/strict";
import {inspectWorkbenchHealth} from "../web/workbench-health.mjs";
import {createEmptyWorkbench,createWorkbenchStore} from "../web/workbench-store.mjs";
const codes=r=>new Set(r.issues.map(i=>i.code));
function fixture(){
 const s=createWorkbenchStore(createEmptyWorkbench());
 const a=s.addMemberFromCoordsOrPorts([4,0,0],[6,0,0],{explicitPortsOnly:true});
 const b=s.addMemberFromCoordsOrPorts([4,0,0],[4,1,0],{explicitPortsOnly:true});
 s.addSupportAt(a.ni_port);
 return {model:structuredClone(s.getModel()),a,b};
}
test("coincident ports stay independent; supports follow exact graph",()=>{
 const {model,a,b}=fixture(),before=JSON.stringify(model),r=inspectWorkbenchHealth(model);
 assert.equal(JSON.stringify(model),before);assert.equal(r.components.length,2);
 assert.ok(codes(r).has("COINCIDENT_INDEPENDENT_PORTS"));
 assert.ok(codes(r).has("UNRESTRAINED_COMPONENT"));
 const issue=r.issues.find(x=>x.code==="UNRESTRAINED_COMPONENT");
 assert.equal(issue.id,b.ni_port);assert.equal(r.counts.error,0);
});
test("missing targets, malformed releases, mismatch and uncombined case are reported without mutations",()=>{
 const {model,a}=fixture();
 model.members[0].releases_i=[true,false,false,true,false,false];model.members[0].releases_j=[true,false,false,false,false,false];
 model.members[1].xj_m+=.01;
 model.interface_loads=[
 {id:"bad",target_type:"member",target_id:"missing",xyz_m:[0,0,0]},
 {id:"ecc",target_type:"member",target_id:a.id,station_ratio:.5,xyz_m:[4.6,0,0],eccentricity_xyz_m:[0,.1,0],actions_by_case:{CUSTOM:{FY:-2}}}];
 model.load_combinations={ULS:{U1:{D:1}},SLS:{S1:{D:1}}};
 const before=JSON.stringify(model),r=inspectWorkbenchHealth(model);
 for(const c of ["LOAD_TARGET_MISSING","DOUBLE_AXIAL_OR_TORSION_RELEASE","ENDPOINT_MISMATCH","LOAD_DATUM_MISMATCH","UNKNOWN_ACTION_DATUM","UNCOMBINED_CASE"])assert.ok(codes(r).has(c),c);
 assert.equal(JSON.stringify(model),before);
});
test("intentional exact connection is not confused with geometric crossing",()=>{
 const s=createWorkbenchStore(createEmptyWorkbench());
 const a=s.addMemberFromCoordsOrPorts([0,0,0],[2,0,0],{explicitPortsOnly:true});
 s.addMemberFromCoordsOrPorts(a.ni_port,[0,1,0],{explicitPortsOnly:true});
 s.addSupportAt(a.ni_port);
 const r=inspectWorkbenchHealth(s.getModel());
 assert.equal(r.components.length,1);assert.ok(!codes(r).has("COINCIDENT_INDEPENDENT_PORTS"));assert.ok(!codes(r).has("UNRESTRAINED_COMPONENT"));
 assert.ok(codes(r).has("NO_CURRENT_SOLVE"));
});
test("bucket-boundary coincident tolerance and distinct IDs",()=>{
 const {model}=fixture();
 model.joint_ports.push({id:"Q",xyz_m:[4.00000099,0,0]});
 const r=inspectWorkbenchHealth(model);assert.ok(r.issues.some(x=>x.code==="COINCIDENT_INDEPENDENT_PORTS"&&x.related.includes("Q")));
});
