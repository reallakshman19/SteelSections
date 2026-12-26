import test from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createHash,webcrypto} from "node:crypto";
import {parseSectionCatalogue} from "../web/db-catalog.mjs";
import {stageNativeBatch} from "../web/workbench-reviewed-native-plan.mjs";
import {jointParams} from "../web/workbench-joint-connection-plan.mjs";
import {PORTABLE_NATIVE_SCHEMA,nativePortableUnit,readNativeBatchPortable,writeNativeBatchPortable,encodeNativePortableArtifact,readNativePortableArtifact} from "../web/workbench-native-batch-portable.mjs";
globalThis.crypto??=webcrypto;
const examples=["T1_2Tier_Rack_BS5950","T2_Mixed_Sleeper_Corridor_EC3","T3_Equipment_Combined_Footing_Plate2D_EC3"];
const fixture=i=>JSON.parse(readFileSync(new URL("../data/examples/"+examples[i]+".json",import.meta.url)));
const catalog=readFileSync(new URL("../data/bs_sections_catalog.csv",import.meta.url),"utf8");
const sha=bytes=>createHash("sha256").update(bytes).digest("hex");
const sections=parseSectionCatalogue(catalog),sections_sha256=sha(catalog.replace(/\r\n/g,"\n"));
const options={sections,loadBearingCatalog:async()=>sections_sha256,bearingContext:(model,port)=>({version:2,sections_sha256,port_id:port,code_basis:model.code_basis,members:model.members.filter(m=>m.ni_port===port||m.nj_port===port).map(m=>m.id)})};
const encoder=new TextEncoder(),decoder=new TextDecoder();
const source="R9 issued test witness, sheet \"A/B\"\nRevision 7 (engineering benchmark only)";
const man=(m,operations)=>JSON.stringify({project:m.project_id,source,operations});
const stubs=m=>{
  const b=m.members.filter(x=>x.section.startsWith("UB ")&&x.yi_m===x.yj_m&&!x.rotation_deg&&!x.rotated_90);
  return [0,1].map(i=>({family:"physical-stub",host_member_id:b[i%b.length].id,load_id:"R9-PORTABLE-"+i,station_mm:500+i*100,face_mode:"top_flange_center",axis:"+Y",major_axis:"+X",height_mm:100,section:"UC 152x152x37",force_mode:"tip",exclude_self_weight:true,actions_by_case:{D:{FX:2,FY:-5-i,FZ:0,MX:.3,MY:-.4,MZ:.6}}}));
};
function joints(m){
  const ends=m.members.flatMap(x=>["i","j"].filter(e=>!m.supports.some(s=>s.port_id===x["n"+e+"_port"])&&m.members.filter(w=>w.ni_port===x["n"+e+"_port"]||w.nj_port===x["n"+e+"_port"]).length>=2).map(e=>[x.id,e]));
  return ends.slice(0,2).map(([member_id,end],i)=>{
    const weld=i===0,parameters=weld?{throat_mm:5,...(m.code_basis==="EUROCODE_EN1993_EN1992"?{fu_mpa:430,beta_w:.85,gamma_m2:1.25}:{allowable_mpa:120})}:{shear_capacity_kn:100,tension_capacity_kn:110};
    return {family:"joint-connection",member_id,end,type:weld?"weld":"bolt",plane:"x",reference:source,offset_nuv_mm:[50,-20,10],geometry_uv_mm:weld?[[-80,-40,80,-40],[-80,40,80,40]]:[[-80,-40],[80,-40],[-80,40],[80,40]],plate_bounds_uv_mm:[-120,120,-80,80],plate_reference:"Actual issued plate detail",parameters,...(!weld?{bearing_rows:[["Ply A",120,null,120,120]]}:{})};
  });
}
function rebars(m){
  const result=m.foundations.slice(0,2).map((f,i)=>({family:"foundation-reinforcement",target_id:f.id,groups:{bottom:{bar_x_mm:16,spacing_x_mm:150+i*10,bar_z_mm:16,spacing_z_mm:150},top:{top_bar_x_mm:12,top_spacing_x_mm:180,top_bar_z_mm:12,top_spacing_z_mm:180},starter:{count:4,diameter_mm:16,cover_mm:40,link_mm:8}}}));
  const sleeper=m.sleepers.find(s=>s.sleeper_type==="pedestal_rc");if(sleeper)result.push({family:"sleeper-reinforcement",target_id:sleeper.id,faces:{bottom:{bar_mm:16,count:4,cover_mm:40},side_positive:{bar_mm:12,count:0,cover_mm:null}}});
  return result;
}
const families=[stubs,joints,rebars],formats=["csv","tsv","json"];
for(const [i,name] of examples.entries())for(const [j,make] of families.entries()){
  const format=formats[(i+j)%3];
  test(name+" "+make.name+" "+format+" portable/native parity and exact raw bytes",async()=>{
    const m=fixture(i),before=structuredClone(m),ops=make(m),raw=man(m,ops);
    const generated=await writeNativeBatchPortable(raw,format,m);
    const original=Uint8Array.from([0xef,0xbb,0xbf,...generated.bytes]); // archived BOM bytes are not normalized
    const receipt=await readNativeBatchPortable(original,format,m);
    assert.equal(receipt.source_sha256,sha(original));assert.deepEqual(receipt.bytes,original);
    assert.deepEqual(receipt.schedule,JSON.parse(raw));
    assert.deepEqual(m,before);
    const expected=await stageNativeBatch(m,raw,options),candidate=await stageNativeBatch(m,receipt.raw,options);
    assert.deepEqual(candidate.model,expected.model);assert.deepEqual(candidate.changes,expected.changes);assert.deepEqual(m,before);
    const alternate=formats[(formats.indexOf(format)+1)%3];
    const cross=await writeNativeBatchPortable(receipt.raw,alternate,m),round=await readNativeBatchPortable(cross.bytes,alternate,m);
    assert.deepEqual(round.schedule,receipt.schedule);
    const restored=await readNativePortableArtifact(encodeNativePortableArtifact(receipt),m);
    assert.deepEqual(restored.bytes,original);assert.equal(restored.raw,receipt.raw);
  });
}
const m=fixture(1),raw=man(m,stubs(m));
const bundle=async()=>JSON.parse(decoder.decode((await writeNativeBatchPortable(raw,"json",m)).bytes));
const read=(b,model=m)=>readNativeBatchPortable(encoder.encode(JSON.stringify(b)),"json",model);
test("portable exact version/project/source scope and no model mutation",async()=>{
  const b=await bundle();
  await assert.rejects(()=>read({...b,schema:"workbench-native-batch-portable/2"}),/version/);
  await assert.rejects(()=>read(b,fixture(2)),/exact project/);
  await assert.rejects(()=>read({...b,source:""}),/source document/);
});
test("reject duplicate/conflicting field paths, unsupported field paths, wrong units",async()=>{
  const b=await bundle(),duplicate=structuredClone(b);duplicate.rows.splice(1,0,duplicate.rows[0]);await assert.rejects(()=>read(duplicate),/Duplicate/);
  const unknown=structuredClone(b);unknown.rows[0].field="/unknown";await assert.rejects(()=>read(unknown),/Unknown portable field/);
  const unit=structuredClone(b);unit.rows.find(x=>x.unit==="mm").unit="inch";await assert.rejects(()=>read(unit),/Unit mismatch/);
});
test("target identities and source operation order must match exactly, no reassignment",async()=>{
  const b=await bundle(),bad=structuredClone(b);bad.rows[0].target[0]="WRONG";await assert.rejects(()=>read(bad),/Conflicting family\/target/);
  const other=structuredClone(b);for(const row of other.rows.filter(x=>x.operation===1))row.target[0]="WRONG";await assert.rejects(()=>read(other),/target does not match/);
  const skipped=structuredClone(b);for(const row of skipped.rows.filter(x=>x.operation===2))row.operation=3;await assert.rejects(()=>read(skipped),/contiguous/);
});
test("malformed quoting, bad table header and mixed source metadata rejected",async()=>{
  const csv=decoder.decode((await writeNativeBatchPortable(raw,"csv",m)).bytes);
  await assert.rejects(()=>readNativeBatchPortable(encoder.encode(csv.replace("schema,","typo,")),"csv",m),/header/);
  await assert.rejects(()=>readNativeBatchPortable(encoder.encode(csv+'"unclosed'),"csv",m),/Unterminated/);
  const p=csv.indexOf(PORTABLE_NATIVE_SCHEMA,csv.indexOf(PORTABLE_NATIVE_SCHEMA)+1);
  const mixed=csv.slice(0,p)+csv.slice(p).replace(PORTABLE_NATIVE_SCHEMA,"different");await assert.rejects(()=>readNativeBatchPortable(encoder.encode(mixed),"csv",m),/Mixed schema/);
});
test("duplicate JSON members and corrupt original portable bytes detect failure",async()=>{
  const b=await bundle();await assert.rejects(()=>readNativeBatchPortable(encoder.encode(JSON.stringify(b).replace('"rows":','"source":"second","rows":')),"json",m),/Duplicate/);
  const receipt=await read(b),artifact=encodeNativePortableArtifact(receipt),bad={...artifact,source_sha256:"0".repeat(64)};
  await assert.rejects(()=>readNativePortableArtifact(bad,m),/SHA-256/);
  await assert.rejects(()=>readNativePortableArtifact({...artifact,bytes_base64:artifact.bytes_base64+"!"},m),/Base64/);
});
test("native precision rejects unsafe integer, overflow and nonzero underflow; retains signed zero",async()=>{
  const b=await bundle(),json=JSON.stringify(b),token='"field":"/station_mm","unit":"mm","value":500';
  assert.ok(json.includes(token));
  for(const number of ["9007199254740993","1e309","1e-999"]){
    const changed=json.replace(token,token.replace("500",number));
    await assert.rejects(()=>readNativeBatchPortable(encoder.encode(changed),"json",m),/precision|out-of-range/);
  }
  for(const format of formats){
    const altered=raw.replace('"FZ":0','"FZ":-0'),generated=await writeNativeBatchPortable(altered,format,m);
    const receipt=await readNativeBatchPortable(generated.bytes,format,m);
    assert.ok(Object.is(receipt.schedule.operations[0].actions_by_case.D.FZ,-0));
  }
});
test("actual native connection parameter keys all have declared portable units",()=>{
  const types=["weld","bolt","us_longitudinal_fillet","us_eccentric_fillet_group","us_single_bearing_bolt","us_eccentric_bearing_group"];
  for(const type of types)for(const code of ["EUROCODE_EN1993_EN1992","BS5950_BS8110_LEGACY","AISC360_ASCE7_ACI318"])
    for(const [k] of jointParams(type,code))assert.ok(["mm","MPa","kN","1"].includes(nativePortableUnit("joint-connection","/parameters/"+k)));
});
test("unsupported invalid UTF-8 or format rejected without fallback",async()=>{
  await assert.rejects(()=>readNativeBatchPortable(Uint8Array.from([0xff,0xfe]),"csv",m),/UTF-8/);
  await assert.rejects(()=>readNativeBatchPortable(encoder.encode(raw),"xml",m),/explicit CSV/);
});
