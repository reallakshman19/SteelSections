// Source-independent 54-frame geometry and signed-load study controls.
import {readFileSync} from "node:fs";
import assert from "node:assert/strict";
import {readGenericSupportShapes} from "../web/generic-support-shapes.mjs";
import {parseSectionCatalogue} from "../web/db-catalog.mjs";
import {generateParametricShape,planParametricStudy} from "../web/workbench-parametric-study.mjs";
import {createMemberLoad} from "../web/workbench-load-editor.mjs";
const catalogue=await readGenericSupportShapes(async()=>new Response(readFileSync(new URL("../data/generic_support_shapes_r01.json",import.meta.url))),"R01");
const sectionRows=parseSectionCatalogue(readFileSync(new URL("../data/bs_sections_catalog.csv",import.meta.url),"utf8"));
const names={post:"UC 152x152x37",beam:"UB 203x133x25",brace:"EA 75x75x8"};
const records=[];
for(const shapeId of ["FLOOR_L","T_POST","GOALPOST","OVERHEAD_U","BRACED_L","OVERHUNG_GOALPOST"]){
  const shape=catalogue.shapes.find(s=>s.id===shapeId);
  const params=Object.fromEntries(shape.parameters.map(p=>[p.id,p.id==="O_mm"?125:1000]));
  const opts={shapeId,params,sections:Object.fromEntries(shape.sectionRoles.map(r=>[r.id,names[r.id]])),sectionRows,originMm:[2000,2000,-1000],direction:"Z-",restraint:"fixed"};
  const picked=generateParametricShape(catalogue,opts);
  const target=picked.memberIds[shape.members.findIndex(x=>x.role==="beam")];
  let m=createMemberLoad(picked.model,target,{id:"ACTUAL",label:"Signed control load",end:"i",station_mm:100,interface_kind:"shoe",action_reference:"target",eccentricity_xyz_mm:[0,0,0],actions_by_case:{D:{FX:1,FY:-2,FZ:.3,MX:.1,MY:.2,MZ:-.1}}});
  m.metadata.include_self_weight=false;
  m.load_combinations={ULS:{U1:{D:1}},SLS:{S1:{D:1}}};
  const variants=[750,1000,1250].flatMap(H_mm=>[750,1000,1250].map(L_mm=>({id:shapeId+"-"+H_mm+"-"+L_mm,H_mm,L_mm})));
  const plan=planParametricStudy(catalogue,m,{recipeId:picked.recipeId,variants,sectionRows,loadDatumById:{ACTUAL:"member-i"},revision:1});
  for(const row of plan.rows){
    assert.equal(row.error,null,row.id+": "+row.error);
    const l=row.model.interface_loads[0],member=row.model.members.find(x=>x.id===target);
    const a=["x","y","z"].map(x=>member[x+"i_m"]),b=["x","y","z"].map(x=>member[x+"j_m"]),len=Math.hypot(...a.map((x,i)=>x-b[i]));
    const expected=a.map((x,i)=>x+(b[i]-x)*.1/len);
    assert(Math.hypot(...l.xyz_m.map((x,i)=>x-expected[i]))<1e-9);
    assert.deepEqual(l.actions_by_case,m.interface_loads[0].actions_by_case);
    records.push({id:row.id,shapeId,params:row.params,model:row.model,mass_kg:row.steelMassKg});
  }
}
console.log(JSON.stringify(records));
