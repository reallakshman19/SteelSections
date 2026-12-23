import test from "node:test";import assert from "node:assert/strict";
import {canvasSectionRows,resolveCanvasSection,exactCanvasTarget,axisEndpoint,snapCanvasPlane,chooseProjectedPort} from "../web/workbench-canvas-authoring.mjs";
import {createEmptyWorkbench,createWorkbenchStore} from "../web/workbench-store.mjs";
test("repository section brush never substitutes a hardcoded profile; conflicts are explicit",()=>{
 const model=createEmptyWorkbench();const rows=[{name:"EA 100x100x10"},{name:"UC 152x152x30"}];
 assert.equal(resolveCanvasSection(rows,model,"EA 100x100x10").section,rows[0].name);
 assert.throws(()=>resolveCanvasSection(rows,model,""));assert.throws(()=>resolveCanvasSection(rows,model,"not loaded"));
 model.custom_sections=[{name:rows[0].name}];assert.throws(()=>resolveCanvasSection(rows,model,rows[0].name));assert.equal(canvasSectionRows(rows,model).length,2);
});
test("typed endpoint, same exact port chain and independent coincident end",()=>{
 const store=createWorkbenchStore(createEmptyWorkbench());const a=store.addMemberFromCoordsOrPorts([0,0,0],[1,0,0],{section:"EA 100x100x10",role:"beam",explicitPortsOnly:true});
 const b=store.addMemberFromCoordsOrPorts(a.nj_port,axisEndpoint([1,0,0],"Y+",750).xyz,{section:"UC 152x152x30",role:"post",explicitPortsOnly:true});
 assert.equal(b.ni_port,a.nj_port);assert.deepEqual([b.xj_m,b.yj_m,b.zj_m],[1,.75,0]);
 const c=store.addMemberFromCoordsOrPorts([1,0,0],[1,0,1],{section:"PFC 150x75x18",explicitPortsOnly:true});
 assert.notEqual(c.ni_port,a.nj_port);assert.equal(store.getModel().joint_ports.length,5);
 assert.throws(()=>axisEndpoint([0,0,0],"Y+",19));assert.throws(()=>axisEndpoint([0,0,0],"Y+",NaN));
 const p=store.getModel().joint_ports.find(x=>x.id===b.nj_port);
 assert.equal(exactCanvasTarget({kind:"port",portId:p.id,xyz:p.xyz_m},store.getModel()),p.id);
 assert.throws(()=>exactCanvasTarget({kind:"port",portId:p.id,xyz:[0,0,0]},store.getModel()));
});
test("snap preserves plane height, independent near point and ambiguous port choice",()=>{
 assert.deepEqual(snapCanvasPlane([.121,.277,.373],"XY",.373,.1),[.1,.3,.373]);
 assert.deepEqual(snapCanvasPlane([.101,.277,.373],"XZ",.277,.1),[.1,.277,.4]);
 const p={kind:"port",portId:"p",xyz:[0,0,0],screen:[10,10],distance:1},q={...p,portId:"q",xyz:[0,0,3],distance:1.2};
 assert.equal(chooseProjectedPort([p,q]).kind,"ambiguous");
 assert.equal(chooseProjectedPort([p,{...q,distance:10}]).portId,"p");
 assert.equal(chooseProjectedPort([{...p,distance:15}]),null);
 assert.throws(()=>exactCanvasTarget(chooseProjectedPort([p,q]),{joint_ports:[]}));
});
test("explicit custom record embeds atomically only for selected identity",()=>{
 const s=createWorkbenchStore(createEmptyWorkbench());const r={name:"Local 01",custom:true,A:0.01};
 const opt=resolveCanvasSection([r],s.getModel(),r.name);
 s.addMemberFromCoordsOrPorts([0,0,0],[.2,0,0],{...opt,explicitPortsOnly:true});
 assert.equal(s.getModel().custom_sections.length,1);
 s.undo();assert.equal(s.getModel().custom_sections.length,0);assert.equal(s.getModel().members.length,0);
 assert.throws(()=>s.addMemberFromCoordsOrPorts([0,0,0],[.2,0,0],{section:"invalid",customSection:r,explicitPortsOnly:true}));
});
