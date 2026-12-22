import {test} from 'node:test';
import {deepEqual,equal,throws} from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {patchWorkbenchEntity,locateWorkbenchEntity} from '../web/workbench-entity-inspector.mjs';
import {createWorkbenchStore} from '../web/workbench-store.mjs';
const read=name=>JSON.parse(readFileSync(new URL('../data/examples/'+name+'.json',import.meta.url),'utf8'));
const withoutRevision=raw=>{const {revision,...r}=raw;return r;};
const t1=()=>read('T1_2Tier_Rack_BS5950');
const t2=()=>read('T2_Mixed_Sleeper_Corridor_EC3');
const t3=()=>read('T3_Equipment_Combined_Footing_Plate2D_EC3');

test('foundation and sleeper edits preserve unaffected catalogue geometry, actions, and missing fields',()=>{
 let base=t1(), id=base.foundations[0].id; const edited=patchWorkbenchEntity(base,'foundations',id,{fields:{B_m:'5.1',q_allow_kpa:''}});
 equal(edited.foundations[0].B_m,5.1);equal(edited.foundations[0].q_allow_kpa,null);
 deepEqual(edited.foundations[0],{...base.foundations[0],B_m:5.1,q_allow_kpa:null});
 deepEqual(edited.foundations.slice(1),base.foundations.slice(1));deepEqual(edited.interface_loads,base.interface_loads);deepEqual(edited.members,base.members);
 base=t2();const sleeper=base.sleepers[0];const after=patchWorkbenchEntity(base,'sleepers',sleeper.id,{fields:{soil_k_kn_m3:24500,width_m:.55}});
 deepEqual(after.sleepers[0],{...sleeper,soil_k_kn_m3:24500,width_m:.55});deepEqual(after.sleepers.slice(1),base.sleepers.slice(1));deepEqual(after.supports,base.supports);
 throws(()=>patchWorkbenchEntity(base,'sleepers',sleeper.id,{fields:{width_m:'0'}}),/bounds/);
});
test('explicit load station ratio 0 updates exact target coordinates; signed row edits preserve all other actions',()=>{
 const base=t3(), load=base.interface_loads[0], member=base.members.find(m=>m.id===load.target_id);
 const edit=patchWorkbenchEntity(base,'interface_loads',load.id,{station_ratio:0,actions:{L:{FZ:-3.25}},eccentricity:{2:-.12}});
 const r=edit.interface_loads[0];equal(r.station_ratio,0);deepEqual(r.xyz_m,[member.xi_m,member.yi_m,member.zi_m]);equal(r.actions_by_case.L.FZ,-3.25);equal(r.actions_by_case.L.FY,load.actions_by_case.L.FY);deepEqual(r.actions_by_case.D,load.actions_by_case.D);deepEqual(r.eccentricity_xyz_m,[load.eccentricity_xyz_m[0],load.eccentricity_xyz_m[1],-.12]);deepEqual(edit.interface_loads.slice(1),base.interface_loads.slice(1));
 assertUnchanged(base,load,member);
 function assertUnchanged(b,l,m){equal(b.interface_loads[0].station_ratio,.5);equal(l.actions_by_case.L.FZ,undefined);deepEqual(edit.members,b.members);equal(m.id,l.target_id);}
 throws(()=>patchWorkbenchEntity(base,'interface_loads',load.id,{station_ratio:'1.01'}),/bounds/);
 const bad=structuredClone(base);bad.interface_loads[0].action_reference=null;
 throws(()=>patchWorkbenchEntity(bad,'interface_loads',load.id,{eccentricity:{0:.1}}),/explicit action reference/);
});
test('support plate edits do not invent bolt or resistance values, exact undo and redo',()=>{
 const base=t1(), s=base.supports[0], store=createWorkbenchStore(base);const original=store.getModel();
 const edited=patchWorkbenchEntity(original,'supports',s.id,{fields:{plate_t_mm:22},restraint:{4:false}});
 equal(edited.supports[0].baseplate.plate_t_mm,22);deepEqual(edited.supports[0].baseplate,{...s.baseplate,plate_t_mm:22});equal(edited.supports[0].restraint_6dof[4],false);
 deepEqual(edited.supports.slice(1),base.supports.slice(1));deepEqual(edited.foundations,base.foundations);
 store.applyCanonicalEdit(edited,'explicit_support_edit');equal(store.getModel().supports[0].baseplate.plate_t_mm,22);store.undo();deepEqual(withoutRevision(store.getModel()),withoutRevision(original));store.redo();deepEqual(withoutRevision(store.getModel()),withoutRevision(edited));
 throws(()=>patchWorkbenchEntity(base,'supports',s.id,{fields:{plate_t_mm:''}}),/supplied/);
 throws(()=>patchWorkbenchEntity(base,'supports',s.id,{fields:{invented_resistance:123}}),/not editable/);
 equal(locateWorkbenchEntity(base,s.id,'supports').entity.id,s.id);
});
