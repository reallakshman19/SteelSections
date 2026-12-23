import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import {contactDisplay,foundationContext,starterCentres,patchFoundationRebar,sleeperContext,sleeperFaceLayout,patchSleeperFaces} from "../web/workbench-site-detail.mjs";
import {createWorkbenchStore} from "../web/workbench-store.mjs";
const ref=JSON.parse(fs.readFileSync("tests/fixtures/site-detail-reference.json"));
const load=n=>JSON.parse(fs.readFileSync("data/examples/"+n+".json"));
const close=(a,b)=>Math.abs(a-b)<=1e-8*Math.max(1,Math.abs(a),Math.abs(b));
test("40 actual source named contact cases reproduce reported extrema, area and normalized coordinate transform",()=>{
 let count=0;
 for(const m of ref.source.models){const model=load(m.model);
  for(const f of m.foundations){
   const ctx=foundationContext(model,f.id);assert.deepEqual(ctx.issues,[]);assert.equal(ctx.foundation.foundation_type,f.type);
   assert.deepEqual(ctx.supports.map(s=>s.id),f.support_points.map(s=>s.id));
   assert.ok(close(ctx.underside,ctx.commonY-f.h_m-f.pedestal_h_m));
   for(const c of Object.values(f.cases)){
    count++;
    const p=contactDisplay(ctx.foundation,{soil_contact:{status:c.contact_status,pressure_coefficients:c.coefficients_kpa,vertices:c.vertices,q_max:c.q_max,q_min:c.q_min,area_pct:c.area_pct}});
    assert.ok(p.available);assert.ok(close(p.qMax,c.q_max));assert.ok(close(p.qMin,c.q_min));assert.ok(close(p.areaPct,c.area_pct));
    assert.deepEqual(p.vertices,c.vertices.map(([x,z])=>[f.center_xz_m[0]+x*f.B_m/2,f.center_xz_m[1]+z*f.L_m/2]));
    for(let i=0;i<4;i++)assert.ok(close(p.corner[i],c.corner_pressures[i]));
    if(c.state==="ULS")assert.equal(c.bearing_ur_sls,null);
   }
  }
 }
 assert.equal(count,40);
});
test("actual native partial contact and no-equilibrium sentinel cannot be displayed as real pressure",()=>{
 const f={B_m:2,L_m:2,center_xz_m:[3,4]};
 for(const c of ref.boundaries){
  const p=contactDisplay(f,{soil_contact:c.source});assert.equal(p.available,c.display_pressure_allowed);
  if(c.case==="partial"){assert.ok(close(p.areaPct,90));assert.ok(close(p.qMax,55.5555555555));assert.equal(p.qMin,0);assert.ok(p.vertices.some(v=>close(v[0],2.2)));}
  if(c.case==="no_equilibrium"){assert.equal(c.source.q_max,9999);assert.equal(p.qMax,undefined);assert.equal(p.status,"NO_EQUILIBRIUM");}
 }
 const invalid={...ref.boundaries[0].source,q_max:999};assert.equal(contactDisplay(f,{soil_contact:invalid}).available,false);
 assert.equal(contactDisplay(f,{}).available,false);
});
test("explicit starter layouts 4/8/12 reproduce native geometry exactly; incomplete/overlapping held",()=>{
 for(const r of ref.starter_geometry)assert.deepEqual(starterCentres(r.pedestal_m,r.spec),r.bar_centres_mm);
 assert.equal(starterCentres(.45,{count:4}),null);assert.equal(starterCentres(.1,{count:12,diameter_mm:25,cover_mm:40,link_mm:8}),null);
});
test("foundation rebar explicit atomic edit preserving unknown fields and omitted top/starter, blank clears only supplied group",()=>{
 const m=load("T1_2Tier_Rack_BS5950"),id=m.foundations[0].id;const f=m.foundations[0];f.rebar_layout={other:"preserve",top_bar_x_mm:12,top_bar_z_mm:12,top_spacing_x_mm:150,top_spacing_z_mm:150};
 const before=JSON.stringify(m),draft={bottom:{bar_x_mm:"16",spacing_x_mm:"150",bar_z_mm:"16",spacing_z_mm:"150"},starter:{count:"8",diameter_mm:"16",cover_mm:"40",link_mm:"8"}};
 const n=patchFoundationRebar(m,id,draft);const r=n.foundations[0].rebar_layout;
 assert.equal(r.bar_x_mm,16);assert.equal(r.starter_layout.count,8);assert.equal(r.top_bar_x_mm,12);assert.equal(r.other,"preserve");assert.equal(JSON.stringify(m),before);
 let s=createWorkbenchStore(m);s.applyCanonicalEdit(n,"foundation_rebar");s.undo();assert.equal(JSON.stringify(s.getModel()),before);s.redo();assert.deepEqual(s.getModel().foundations,n.foundations);
 assert.throws(()=>patchFoundationRebar(m,id,{bottom:{bar_x_mm:16}}),/Fill all four/);assert.throws(()=>patchFoundationRebar(m,id,{starter:{count:5,diameter_mm:16,cover_mm:40,link_mm:8}}),/4, 8 or 12/);
 const cleared=patchFoundationRebar(n,id,{bottom:{}}).foundations[0].rebar_layout;
 assert.equal(cleared.bar_x_mm,undefined);assert.equal(cleared.starter_layout.count,8);assert.equal(cleared.top_bar_x_mm,12);
});
test("floor only; unknown/overhead/wall support orientation and conflicting foundation link are not floor datum",()=>{
 const m=load("T1_2Tier_Rack_BS5950"),id=m.foundations[0].id,s=m.supports.find(x=>x.id===m.foundations[0].support_ids[0]);
 for(const mode of ["overhead_hanger","wall_bracket","ceiling_hanger"]){s.orientation=mode;assert.ok(foundationContext(m,id).issues.some(x=>x.includes("Non-floor")));}
 s.orientation="floor_post";s.foundation_id="DIFFERENT";assert.ok(foundationContext(m,id).issues.some(x=>x.includes("Conflicting")));
});
test("actual 3 sleeper source geometry and 12 named case coverage preserve unspecified restraint status",()=>{
 const m=load("T2_Mixed_Sleeper_Corridor_EC3"),r=ref.source.models.find(x=>x.model.startsWith("T2"));
 let cases=0;for(const f of r.sleepers){const ctx=sleeperContext(m,f.id);
  assert.equal(ctx.L,4);assert.equal(ctx.explicit,false);assert.equal(ctx.restraints,null);
  if(f.type==="ground_winkler_rc")assert.equal(ctx.discrete,false);else assert.equal(ctx.endpoints,true);
  for(const c of Object.values(f.cases)){cases++;if(f.type==="ground_winkler_rc"){assert.equal(c.left_reaction_kn,null);assert.equal(c.right_reaction_kn,null);}else assert.equal(c.max_pressure_kpa,null);if(c.state==="ULS")assert.equal(c.bearing_ur_sls,null);}
 }
 assert.equal(cases,12);
 const s=m.sleepers.find(x=>x.id==="SL_PED_RC");s.pedestal_restraints={axial:"left",transverse:"both",torsion:"none"};
 assert.deepEqual(sleeperContext(m,s.id).restraints,s.pedestal_restraints);s.pedestal_restraints={axial:"both"};assert.equal(sleeperContext(m,s.id).explicit,false);
});
test("RC face edits retain untouched legacy/opposite face, distinguish zero count and blank, no capacity claim",()=>{
 const m=load("T2_Mixed_Sleeper_Corridor_EC3"),id="SL_PED_RC",s=m.sleepers.find(x=>x.id===id);
 s.rebar_layout={bar_mm:16,n_bars_tension:3,faces:{top:{bar_mm:12,count:2}},note:"preserve"};
 const before=JSON.stringify(m);assert.deepEqual(sleeperFaceLayout(s,"bottom"),{bar_mm:16,count:3});
 const n=patchSleeperFaces(m,id,{side_positive:{bar_mm:12,count:0,cover_mm:""}}),a=n.sleepers.find(x=>x.id===id).rebar_layout;
 assert.equal(JSON.stringify(m),before);assert.equal(a.bar_mm,16);assert.equal(a.faces.side_positive.count,0);assert.equal(a.faces.top.count,2);
 const b=patchSleeperFaces(n,id,{bottom:{bar_mm:20,count:4,cover_mm:35}}).sleepers.find(x=>x.id===id).rebar_layout;
 assert.equal(b.bar_mm,undefined);assert.equal(b.faces.bottom.count,4);assert.equal(b.note,"preserve");
 const c=patchSleeperFaces(n,id,{bottom:{}}).sleepers.find(x=>x.id===id).rebar_layout;assert.equal(c.bar_mm,undefined);assert.equal(c.faces.bottom,undefined);assert.equal(c.faces.top.count,2);
 assert.throws(()=>patchSleeperFaces(m,id,{top:{bar_mm:12,count:1.5}}),/integer count/);assert.throws(()=>patchSleeperFaces(m,id,{top:{bar_mm:12,count:2,cover_mm:500}}),/effective depth/);assert.throws(()=>patchSleeperFaces(m,"SL_PED_STL",{top:{bar_mm:12,count:2}}),/concrete sleeper/);
});
test("support reaction-port and sleeper load spatial datum mismatches explicitly identified",()=>{
 const m=load("T1_2Tier_Rack_BS5950"),f=m.foundations[0],s=m.supports.find(s=>s.id===f.support_ids[0]);s.xyz_m[0]+=.01;
 assert.ok(foundationContext(m,f.id).issues.some(x=>x.includes("reaction port coordinate mismatch")));
 const t=load("T2_Mixed_Sleeper_Corridor_EC3"),l=t.interface_loads.find(x=>x.target_id==="SL_WINK");
 l.xyz_m[0]+=.02;assert.ok(sleeperContext(t,"SL_WINK").loadIssues.includes(l.id));
});
