import {test} from "node:test";
import assert from "node:assert/strict";
import {stationSamples,stationSampleEnvelope,displacementSample,reactionPortSamples,signedSampleIdentity,signedDisplayScale,signedColorBin} from "../web/workbench-signed-heatmap.mjs";
const m={id:"M",xi_m:0,yi_m:0,zi_m:0,xj_m:3,yj_m:4,zj_m:0};
const port={id:"P",xyz_m:[3,4,0]};
const model={members:[m],joint_ports:[port],supports:[{id:"S1",port_id:"P"},{id:"S2",port_id:"P"}]};
const row=(x,v)=>({x_m:x,local:{Fy_kn:v}});
const result={combination_factors:{ULS:{U1:{},U2:{}},SLS:{S1:{}}},members:{M:{combo_forces:{U1:{signed_station_actions:[row(0,-2),row(2,3),row(2,-4),row(5,0),row(6,9),{x_m:1,local:{}}]},U2:{signed_station_actions:[row(0,5),row(5,-7)]}}}},node_coords:{P:[3,4,0]},node_displacements_all:{S1:{P:[.001,-.002,.002,.003,-.004,.005]},U1:{P:[9,9,9,9,9,9]}},reactions:{P:{ULS_combos:{U1:{Fx_kn:2,Fy_kn:-3,Fz_kn:0,Mx_knm:-4,My_knm:5}},SLS_combos:{S1:{Fx_kn:1}}}}};
test("exact station sample identity, local signs, duplicate station, null distinct from zero",()=>{
 const a=stationSamples(result,m,"U1","Fy_kn");assert.deepEqual(a.map(x=>x.value),[-2,3,-4,0,null]);assert.deepEqual(a.map(x=>x.sourceIndex),[0,1,2,3,5]);
 assert.deepEqual(a[1].anchor,[1.2000000000000002,1.6,0]);assert.notEqual(signedSampleIdentity(a[1]),signedSampleIdentity(a[2]));
 assert.equal(a[1].group,"ULS");assert.equal(a[1].unit,"kN");assert.deepEqual(stationSamples(result,m,"S1","Fy_kn"),[]);
 assert.deepEqual(stationSamples(result,m,"U1","bogus"),[]);
});
test("envelope is named scalar sampled extrema, not a concurrent vector or fake continuous shape",()=>{
 const r=stationSampleEnvelope(result,m,["U1","U2"],"Fy_kn");assert.deepEqual(r.map(s=>[s.value,s.caseId,s.station,s.sourceIndex]),[[-7,"U2",5,1],[5,"U2",0,0]]);
 assert.match(r[0].basis,/PARTIAL.*not a concurrent vector/);assert.equal(r[0].coverage.complete,false);assert.equal(r[0].coverage.missingComponents,1);assert.equal(r[0].coverage.rejectedStations,1);assert.equal(stationSampleEnvelope(result,m,["U1","U2"],"Fy_kn","absolute")[0].value,-7);
 assert.deepEqual(stationSampleEnvelope(result,m,["U1","S1"],"Fy_kn"),[]);
 assert.equal(stationSampleEnvelope(result,m,["U2"],"Fy_kn")[0].coverage.complete,true);
});
test("SLS displacement actual six DOFs, unit conversions and no inferred missing resultant",()=>{
 assert.equal(displacementSample(result,port,"S1","DY").value,-2);assert.equal(displacementSample(result,port,"S1","D").value,3);
 assert.equal(displacementSample(result,port,"S1","RX").value,3);assert.equal(displacementSample(result,port,"S1","RY").value,-4);
 assert.equal(displacementSample(result,port,"U1","DX"),null);
 const bad=structuredClone(result);bad.node_displacements_all.S1.P[1]=null;
 assert.equal(displacementSample(bad,port,"S1","D").value,null);
});
test("reaction port origin and all six signs, shared support port not duplicated",()=>{
 const a=reactionPortSamples(result,model,"ULS","U1","FY","structure");assert.equal(a.length,1);assert.equal(a[0].value,-3);assert.deepEqual(a[0].supportIds,["S1","S2"]);
 const b=reactionPortSamples(result,model,"ULS","U1","FY","support");assert.equal(b[0].value,3);assert.deepEqual(b[0].anchor,port.xyz_m);
 assert.equal(reactionPortSamples(result,model,"ULS","U1","MX","support")[0].value,4);
 assert.equal(reactionPortSamples(result,model,"ULS","U1","MZ","support")[0].value,null);
 assert.equal(reactionPortSamples(result,model,"ULS","U1","FZ")[0].value,0);
 assert.deepEqual(reactionPortSamples(result,model,"SLS","U1","FY"),[]);
});
test("symmetric signed and absolute scales clip visual magnitude only and keep missing grey",()=>{
 const a=signedDisplayScale([{value:-12},{value:0},{value:6},{value:null}]);
 assert.equal(a.maxAbs,12);assert.equal(signedColorBin(-12,a),"negative3");assert.equal(signedColorBin(6,a),"positive2");assert.equal(signedColorBin(null,a),"missing");assert.equal(signedColorBin(0,a),"zero");
 const b=signedDisplayScale([{value:-12}],{mode:"fixed",max:2,absolute:true});assert.equal(signedColorBin(-12,b),"absolute3");assert.equal(b.observedMaxAbs,12);
 assert.throws(()=>signedDisplayScale([],{mode:"fixed",max:0}));assert.equal(signedDisplayScale([{value:0}]).maxAbs,0);
});
