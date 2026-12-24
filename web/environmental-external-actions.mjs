// WS04 standalone reviewed source-neutral external support actions.
// Original JSON bytes are retained and hashed by the browser/native validator;
// input authority is engineer-reviewed, never proof of any upstream solve.
import {windMemberSnapshot} from "./environmental-wind.mjs";
export const EXT_SCHEMA="steel-sections/project-environmental-reactions/v1",EXT_KEY="environmental_external_receipts",EXT_PAIR_KEY="environmental_external_pairings";
const RECEIPT="steel-sections/project-environmental-external-action/v1",PAIR="steel-sections/project-environmental-external-pair/v1";
const finite=n=>typeof n==="number"&&Number.isFinite(n),text=s=>typeof s==="string"&&Boolean(s.trim()),vec=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(finite);
const fail=m=>{throw Error(m);},req=(ok,m)=>{if(!ok)fail(m);};
const canon=x=>Array.isArray(x)?x.map(canon):x&&typeof x==="object"?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canon(x[k])])):Object.is(x,-0)?0:x;
const eq=(a,b)=>JSON.stringify(canon(a))===JSON.stringify(canon(b));
const exact=(o,keys)=>o&&typeof o==="object"&&!Array.isArray(o)&&Object.keys(o).length===keys.length&&keys.every(k=>Object.hasOwn(o,k));
const add=(a,b)=>a.map((v,i)=>v+b[i]),sub=(a,b)=>a.map((v,i)=>v-b[i]),mul=(a,k)=>a.map(v=>v*k),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const near=(a,b)=>finite(a)&&finite(b)&&Math.abs(a-b)<=1e-10*Math.max(1,Math.abs(a),Math.abs(b));
const nearv=(a,b)=>vec(a,b.length)&&a.every((v,i)=>near(v,b[i]));
const ROT={"yup-identity":[[0,1],[1,1],[2,1]],"zup-x":[[0,1],[2,1],[1,-1]],"zup-z":[[1,1],[2,1],[0,1]],"zup-negx":[[0,-1],[2,1],[1,1]],"zup-negz":[[1,-1],[2,1],[0,-1]]};
export const EXTERNAL_AXES=Object.freeze({"yup-identity":"Source XYZ matches steel XYZ (Y up)","zup-x":"Source +X → steel +X, +Z → +Y, +Y → −Z","zup-z":"Source +X → steel +Z, +Z → +Y, +Y → +X","zup-negx":"Source +X → steel −X, +Z → +Y, +Y → +Z","zup-negz":"Source +X → steel −Z, +Z → +Y, +Y → −X"});
const LEVEL=new Set(["SERVICE","CHARACTERISTIC","STRENGTH","PROJECT_DEFINED"]),DIR={"+X":[1,0,0],"-X":[-1,0,0],"+Y":[0,1,0],"-Y":[0,-1,0],"+Z":[0,0,1],"-Z":[0,0,-1]};
const CASE=/^[A-Za-z0-9_]{1,32}$/;
const ACTIONS=["FX","FY","FZ","MX","MY","MZ"];
function parseStrict(sourceText){
 req(typeof sourceText==="string"&&new TextEncoder().encode(sourceText).length<=1_000_000,"Original UTF-8 JSON up to 1 MB required.");
 const raw=sourceText.replace(/^\uFEFF/,""),out=JSON.parse(raw),stack=[];
 // JSON.parse first validates syntax. Independently detect repeated object
 // keys (including escaped spellings) without silently accepting last wins.
 const tokens=raw.match(/"(?:[^"\\]|\\.)*"|[{}\[\]:,]/gs)??[];
 for(const token of tokens){const f=stack.at(-1);if(token==="{")stack.push({obj:true,key:true,seen:new Set()});else if(token==="[")stack.push({obj:false});else if(token==="}"||token==="]")stack.pop();else if(f?.obj&&token===",")f.key=true;else if(f?.obj&&token===":")f.key=false;else if(f?.obj&&f.key&&token.startsWith('"')){const k=JSON.parse(token);req(!f.seen.has(k),"Duplicate source JSON key: "+k);f.seen.add(k);f.key=false;}}
 return out;
}
export function inspectExternalSource(sourceText,sha256,fileName){
 const s=parseStrict(sourceText);req(/^[a-f0-9]{64}$/.test(sha256??"")&&text(fileName),"Original file SHA-256 and name required.");
 req(exact(s,["schema","source_id","source_revision","authority_ref","support_scope","action_sense","source_axes","units","supports","cases","source_reviewed"])&&s.schema===EXT_SCHEMA&&text(s.source_id)&&text(s.source_revision)&&text(s.authority_ref)&&s.support_scope==="SUPPORTED_SYSTEM_ONLY_NO_DIRECT_STEEL"&&s.source_reviewed===true,"Reviewed versioned external physical source, revision and supported-system-only scope required.");
 req(["ACTION_ON_STEEL","REACTION_ON_SUPPORTED_SYSTEM"].includes(s.action_sense)&&Object.hasOwn(ROT,s.source_axes)&&exact(s.units,["force","moment","coordinates"])&&["N","kN"].includes(s.units.force)&&["N·mm","kN·m"].includes(s.units.moment)&&["mm","m"].includes(s.units.coordinates),"Declare source action sense, right-handed axes and original units.");
 req(Array.isArray(s.supports)&&s.supports.length>0&&s.supports.length<=1000&&Array.isArray(s.cases)&&s.cases.length>0&&s.cases.length<=16&&s.supports.length*s.cases.length<=10000,"Bounded complete support/case census required.");
 const ids=new Set(),cases=new Set();for(const r of s.supports){req(exact(r,["id","xyz","source_ref"])&&text(r.id)&&!ids.has(r.id)&&vec(r.xyz,3)&&text(r.source_ref),"Distinct exact support identity, original coordinate and source reference required.");ids.add(r.id);}
 for(const c of s.cases){
  req(exact(c,["id","hazard","load_level","semantics","operating_state","event_ref","physical_input","actions"])&&CASE.test(c.id??"")&&!cases.has(c.id)&&["WIND","SEISMIC"].includes(c.hazard)&&LEVEL.has(c.load_level)&&c.semantics==="ABSOLUTE_CONCURRENT"&&text(c.operating_state)&&text(c.event_ref),"Named complete concurrent case, hazard, input level and event/operating reference required (no extrema or range).");cases.add(c.id);
  const p=c.physical_input;req(exact(p,["value","unit","direction_source_xyz","gravity_m_s2"])&&finite(p.value)&&p.value>=0&&vec(p.direction_source_xyz,3)&&near(Math.hypot(...p.direction_source_xyz),1),"Approved original physical event magnitude and signed unit direction required.");
  if(c.hazard==="WIND")req(["Pa","kPa"].includes(p.unit)&&p.gravity_m_s2===null,"Wind pressure Pa or kPa only.");
  else req(["m/s²","g"].includes(p.unit)&&(p.unit==="g"?finite(p.gravity_m_s2)&&p.gravity_m_s2>0:p.gravity_m_s2===null),"Explicit original static acceleration and gravity conversion for g required.");
  const got=new Set();req(Array.isArray(c.actions)&&c.actions.length===ids.size,"Complete six concurrent actions at every listed support required.");
  for(const r of c.actions){req(exact(r,["support_id","six_actions"])&&ids.has(r.support_id)&&!got.has(r.support_id)&&vec(r.six_actions,6),"No missing/duplicate support, extrema or incomplete six components.");got.add(r.support_id);}
 }
 return {source:s,source_text:sourceText,sha256,file_name:fileName,qualification:"PROJECT_REVIEWED_EXTERNAL_INPUT_NOT_UPSTREAM_SOLVER_VERIFIED"};
}
const rotate=(v,axis)=>ROT[axis].map(([i,k])=>v[i]*k);
function target(model,m){
 if(m.target_type==="member"){
  const a=model.members.filter(x=>x.id===m.target_id);req(a.length===1&&a[0].role!=="sleeper"&&finite(m.station_ratio)&&m.station_ratio>=0&&m.station_ratio<=1,"Exact member and station required.");
  const snapshot=windMemberSnapshot(a[0]);req(Math.hypot(...sub(snapshot.b,snapshot.a))>0,"Zero-length target member.");
  return {snapshot,xyz:add(snapshot.a,mul(sub(snapshot.b,snapshot.a),m.station_ratio))};
 }
 const rows=model.joint_ports.filter(x=>x.id===m.target_id);req(m.target_type==="port"&&rows.length===1&&vec(rows[0].xyz_m,3)&&m.station_ratio===null,"Exact target port with null station required.");
 return {snapshot:{id:rows[0].id,xyz_m:rows[0].xyz_m},xyz:[...rows[0].xyz_m]};
}
export function planExternalTransfer(model,{source,batchId,mappings,reviewNote,completeReviewed,datumReviewed}){
 req(CASE.test(batchId??"")&&text(reviewNote)&&completeReviewed===true&&datumReviewed===true,"Unique case batch, complete physical support mapping and datum review required.");
 req((model.metadata?.analysis_method??"linear")==="linear","External static transfer witness is linear only.");
 req(!(model.interface_loads??[]).some(l=>/^(PCD-|HYP-PCD-)/.test(l.id??"")||Object.keys(l.actions_by_case??{}).some(c=>/^(PCD_|HYP_PCD_)/.test(c))),"Use separate source-neutral study; existing absolute pipe actions cannot overlap a new external source.");
 const checked=inspectExternalSource(source.source_text,source.sha256,source.file_name);req(eq(checked,source),"Original external source text or parsed record changed.");
 const s=source.source,old=model.metadata?.[EXT_KEY]??[],retired=model.metadata?.environmental_external_removals??[];
 req(Array.isArray(old)&&!old.length&&Array.isArray(retired)&&!retired.some(r=>r.batch_id===batchId),"One complete active external source per study; remove previous batch/combination references before new input. No batch reuse.");
 req(Array.isArray(mappings)&&mappings.length===s.supports.length,"Map every source support exactly once.");
 const by=new Map(mappings.map(m=>[m.support_id,m]));req(by.size===mappings.length&&s.supports.every(r=>by.has(r.id)),"Each listed physical support must be mapped exactly once.");
 const existing=new Set((model.interface_loads??[]).map(l=>l.id)),activeCases=new Set((model.interface_loads??[]).flatMap(l=>Object.keys(l.actions_by_case??{})));
 const cases=s.cases.map(c=>{
  const name="ENVR_"+batchId+"_"+c.id;req(!activeCases.has(name),"Generated external case collision.");
  const d=rotate(c.physical_input.direction_source_xyz,s.source_axes);
  if(c.hazard==="WIND")req(Math.abs(d[1])<1e-10,"External wind direction must be horizontal in steel coordinates.");
  const p=c.physical_input,a=c.hazard==="WIND"?p.value*(p.unit==="Pa"?.001:1):p.value*(p.unit==="g"?p.gravity_m_s2:1);req(finite(a)&&(a!==0||p.value===0),"Event magnitude conversion not representable.");
  return {name,source_case:c.id,hazard:c.hazard,load_level:c.load_level,direction_steel_xyz:d,event_magnitude:a,event_unit:c.hazard==="WIND"?"kPa":"m/s²",operating_state:c.operating_state,event_ref:c.event_ref};
 });
 const mapped=[],rows=[],forceMoment=Object.fromEntries(cases.map(c=>[c.name,{force_kN:[0,0,0],moment_origin_kNm:[0,0,0]}]));
 const caseActionIndices=s.cases.map(c=>new Map(c.actions.map(a=>[a.support_id,a.six_actions])));
 const sign=s.action_sense==="ACTION_ON_STEEL"?1:-1,fs=s.units.force==="N"?.001:1,ms=s.units.moment==="N·mm"?1e-6:1;
 for(const [i,r] of s.supports.entries()){
  const m=by.get(r.id);req(exact(m,["support_id","target_type","target_id","station_ratio","offset_xyz_m","datum_ref"])&&vec(m.offset_xyz_m,3)&&text(m.datum_ref),"Reviewed datum offset in steel global metres and reference required.");
  const t=target(model,m),id="ENVR_"+batchId+"_"+(i+1),actions={};req(!existing.has(id),"Generated load ID collision.");
  for(const [j,c] of s.cases.entries()){
   const raw=caseActionIndices[j].get(r.id),d=cases[j],f=mul(rotate(raw.slice(0,3),s.source_axes),sign*fs),moment=mul(rotate(raw.slice(3),s.source_axes),sign*ms),at=add(moment,cross(m.offset_xyz_m,f));
   req(vec(f,3)&&vec(at,3)&&!rotate(raw.slice(0,3),s.source_axes).some((v,k)=>v!==0&&f[k]===0)&&!rotate(raw.slice(3),s.source_axes).some((v,k)=>v!==0&&moment[k]===0),"Unrepresentable signed source action.");
   actions[d.name]=Object.fromEntries(ACTIONS.map((k,kidx)=>[k,[...f,...at][kidx]]));const totals=forceMoment[d.name];totals.force_kN=add(totals.force_kN,f);totals.moment_origin_kNm=add(totals.moment_origin_kNm,add(at,cross(t.xyz,f)));
  }
  mapped.push({...structuredClone(m),source_xyz:r.xyz,source_ref:r.source_ref,target_snapshot:t.snapshot,target_xyz_m:t.xyz,load_id:id});
  rows.push({id,label:"External reviewed reaction "+r.id,target_type:m.target_type,target_id:m.target_id,xyz_m:t.xyz,station_ratio:m.station_ratio,interface_kind:"environmental_external",friction_mu:null,eccentricity_xyz_m:[0,0,0],action_reference:"target",actions_by_case:actions});
 }
 req(Object.values(forceMoment).every(r=>vec(r.force_kN,3)&&vec(r.moment_origin_kNm,3)),"Nonfinite source resultant.");
 return {schema:RECEIPT,batch_id:batchId,original_source:structuredClone(source),mappings:mapped,cases,generated_rows:rows,resultants:forceMoment,review_note:reviewNote.trim(),complete_reviewed:true,datum_reviewed:true,qualification:"PROJECT_REVIEWED_EXTERNAL_INPUT_ONLY"};
}
const mappingInput=m=>({support_id:m.support_id,target_type:m.target_type,target_id:m.target_id,station_ratio:m.station_ratio,offset_xyz_m:m.offset_xyz_m,datum_ref:m.datum_ref});
const replay=(model,r)=>planExternalTransfer(model,{source:r.original_source,batchId:r.batch_id,mappings:r.mappings.map(mappingInput),reviewNote:r.review_note,completeReviewed:r.complete_reviewed,datumReviewed:r.datum_reviewed});
export function applyExternalTransfer(model,r,{confirmed=false}={}){
 req(confirmed===true&&eq(r,replay(model,r)),"Current reviewed external preview and explicit Apply required.");
 const next=structuredClone(model);next.interface_loads=[...(next.interface_loads??[]),...structuredClone(r.generated_rows)];next.metadata={...next.metadata,[EXT_KEY]:[structuredClone(r)]};return next;
}
export function planExternalPair(model,{externalCase,directCase,reviewNote,ownershipReviewed,concurrencyReviewed}){
 req(text(reviewNote)&&ownershipReviewed===true&&concurrencyReviewed===true,"Explicit physical-owner separation, same event and source review required.");
 const receipts=model.metadata?.[EXT_KEY]??[],r=receipts.find(r=>r.cases.some(c=>c.name===externalCase)),c=r?.cases.find(c=>c.name===externalCase);
 req(c,"Select an intact reviewed external absolute case.");
 const direct=(model.metadata?.[c.hazard==="WIND"?"environmental_wind_receipts":"environmental_seismic_receipts"]??[]).filter(q=>q.case_name===directCase);
 req(direct.length===1,"Matching direct steel environmental case required.");
 const d=direct[0],basis=d.basis_snapshot?.[c.hazard==="WIND"?"wind":"seismic"];req(basis?.load_level===c.load_level,"External and direct input load levels differ.");
 if(c.hazard==="WIND"){
  const angle=d.inputs.azimuth_deg*Math.PI/180,dir=[Math.cos(angle),0,Math.sin(angle)];
  req(nearv(c.direction_steel_xyz,dir)&&near(c.event_magnitude,d.inputs.pressure_kPa),"Reviewed source/direct wind direction or pressure differs.");
  req(d.members.every(m=>["CIRCULAR_OUTER_SIDE","RECTANGULAR_OUTER_SIDE","REVIEWED_BOUNDING_ENVELOPE_SIDE"].includes(m.method)),"Direct wind must be steel-only.");
 }else{
  req(nearv(c.direction_steel_xyz,DIR[d.inputs.direction])&&near(c.event_magnitude,d.inputs.acceleration_m_s2),"Reviewed source/direct static acceleration or direction differs.");
  req(d.mass_register.sources.every(s=>s.category==="STEEL_CATALOGUE"),"Attached mass may duplicate transferred supported-system inertia; direct mass must be steel-only.");
  req(c.operating_state===d.mass_register.operating_state,"Operating state references differ.");
 }
 return {schema:PAIR,external_case:externalCase,direct_case:directCase,source_sha256:r.original_source.sha256,source_case_snapshot:structuredClone(c),direct_case_snapshot:structuredClone(d),source_support_ids:r.original_source.source.supports.map(x=>x.id),ownership_reviewed:true,concurrency_reviewed:true,review_note:reviewNote.trim()};
}
export function recordExternalPair(model,options,{confirmed=false}={}){
 req(confirmed===true,"Explicit pairing confirmation required.");const r=planExternalPair(model,options),old=model.metadata?.[EXT_PAIR_KEY]??[];
 req(Array.isArray(old)&&!old.some(p=>p.external_case===r.external_case&&p.direct_case===r.direct_case),"Duplicate pairing.");
 const next=structuredClone(model);next.metadata={...next.metadata,[EXT_PAIR_KEY]:[...old,r]};return next;
}
export function externalPairIssues(model){
 const arr=model.metadata?.[EXT_PAIR_KEY]??[];if(Array.isArray(arr)&&!arr.length)return [];
 try{req(Array.isArray(arr),"Malformed external pair ledger.");const seen=new Set();for(const p of arr){
  const key=p.external_case+"|"+p.direct_case;req(!seen.has(key)&&eq(p,planExternalPair(model,{externalCase:p.external_case,directCase:p.direct_case,reviewNote:p.review_note,ownershipReviewed:p.ownership_reviewed,concurrencyReviewed:p.concurrency_reviewed})),"Duplicate or stale reviewed external source pairing.");seen.add(key);
 }}catch(e){return [{path:"environmental_external_pairings",detail:"External environmental pairing HOLD: "+e.message}];}return [];
}
export function externalPairPermits(model,external,direct,factors){
 if(externalPairIssues(model).length)return false;
 const p=(model.metadata?.[EXT_PAIR_KEY]??[]).find(x=>x.external_case===external&&x.direct_case===direct);return Boolean(p)&&finite(factors[external])&&factors[external]>0&&finite(factors[direct])&&factors[direct]>0&&(!["SERVICE","STRENGTH"].includes(p.source_case_snapshot.load_level)||factors[external]===1&&factors[direct]===1);
}
export function externalTransferIssues(model,{requireCombinations=false}={}){
 const receipts=model.metadata?.[EXT_KEY]??[],loads=model.interface_loads??[],active=loads.filter(l=>l.interface_kind==="environmental_external"||String(l.id).startsWith("ENVR_")||Object.keys(l.actions_by_case??{}).some(c=>c.startsWith("ENVR_")));
 if(Array.isArray(receipts)&&!receipts.length&&!active.length)return externalPairIssues(model);
 try{
  req(Array.isArray(receipts)&&receipts.length===1,"Missing or multiple external source receipts.");const r=receipts[0],by=new Map(loads.map(l=>[l.id,l])),covered=new Set();req(by.size===loads.length&&Array.isArray(r.generated_rows),"Ambiguous actions or invalid external receipt.");
  for(const row of r.generated_rows){req(!covered.has(row.id)&&eq(row,by.get(row.id)),"Edited, duplicate or missing external action.");covered.add(row.id);}
  req(active.length===covered.size&&active.every(l=>covered.has(l.id)),"Unreviewed external action.");
  const clean={...model,interface_loads:loads.filter(l=>!covered.has(l.id)),metadata:{...model.metadata,[EXT_KEY]:[]}};
  req(eq(r,replay(clean,r)),"Original source, mapping, event, geometry or resultant changed.");
  const pair=externalPairIssues(model);if(pair.length)fail(pair[0].detail);
  if(requireCombinations){
   const groups=model.load_combinations;req(groups?.ULS&&groups?.SLS&&Object.keys(groups.ULS).length&&Object.keys(groups.SLS).length,"Explicit ULS/SLS register required.");
   const cases=new Map(r.cases.map(c=>[c.name,c])),coverage=new Map(r.cases.map(c=>[c.name,new Set()]));
   for(const group of ["ULS","SLS"])for(const factors of Object.values(groups[group])){
    const selected=[...cases.keys()].filter(c=>finite(factors[c])&&factors[c]!==0);req(selected.length<=1,"Never sum two absolute concurrent external states.");
    if(selected.length){const c=selected[0],level=cases.get(c).load_level,f=factors[c];req(f>0,"Absolute signed source case requires positive factor.");
     req(level!=="STRENGTH"||group==="ULS"&&f===1,"Strength source requires unity ULS only.");
     req(level!=="SERVICE"||group==="SLS"&&f===1,"Service source requires unity SLS only.");
     for(const [k,v] of Object.entries(factors))if(finite(v)&&v!==0&&/^(ENVW_|ENVS_)/.test(k))req(externalPairPermits(model,c,k,factors),"External source plus direct steel requires exact reviewed pairing; no implicit summation.");
     req(!Object.entries(factors).some(([k,v])=>finite(v)&&v!==0&&/^(PCD_|HYP_PCD_)/.test(k)),"Separate original source studies; no absolute-source double counting.");
     coverage.get(c).add(group);
    }
   }
   for(const [c,v] of cases){const need=v.load_level==="SERVICE"?["SLS"]:v.load_level==="STRENGTH"?["ULS"]:["ULS","SLS"];req(need.every(g=>coverage.get(c).has(g)),"External absolute case omitted from required explicit combinations: "+c);}
  }
 }catch(e){return [{path:"environmental_external_receipts",detail:"External environmental HOLD: "+e.message}];}
 return [];
}
export function assertExternalTransferEdit(before,after,reason){
 if(["new_blank_model","support_template_load"].includes(reason))return;
 for(const [key,allowed] of [[EXT_KEY,["external_action_apply","external_action_remove"]],[EXT_PAIR_KEY,["external_pair_apply","external_pair_remove"]],["environmental_external_removals",["external_action_remove"]],["environmental_external_pair_removals",["external_pair_remove"]]])req(allowed.includes(reason)||eq(before.metadata?.[key]??[],after.metadata?.[key]??[]),"Reviewed external action/pair history immutable.");
 const prior=new Set(externalTransferIssues(before).map(x=>x.detail)),bad=externalTransferIssues(after).find(x=>!prior.has(x.detail));if(bad)fail(bad.detail);
}
export function removeExternalPair(model,externalCase,directCase,{confirmed=false,reason}={}){
 req(confirmed===true&&text(reason),"Explicit pair removal review required.");const r=(model.metadata?.[EXT_PAIR_KEY]??[]).find(x=>x.external_case===externalCase&&x.direct_case===directCase);req(r,"Pair not found.");
 req(!Object.values(model.load_combinations??{}).some(g=>Object.values(g??{}).some(f=>f[externalCase]&&f[directCase])),"Remove joint factor references before removing pairing.");
 const next=structuredClone(model);next.metadata[EXT_PAIR_KEY]=next.metadata[EXT_PAIR_KEY].filter(x=>x.external_case!==externalCase||x.direct_case!==directCase);next.metadata.environmental_external_pair_removals=[...(next.metadata.environmental_external_pair_removals??[]),{reason:reason.trim(),retired_pair:structuredClone(r)}];return next;
}
export function removeExternalTransfer(model,{confirmed=false,reason}={}){
 req(confirmed===true&&text(reason),"Explicit source removal reason required.");const r=model.metadata?.[EXT_KEY]?.[0];req(r,"No reviewed transfer.");
 const names=new Set(r.cases.map(c=>c.name)),ids=new Set(r.generated_rows.map(l=>l.id));
 req(!(model.metadata?.[EXT_PAIR_KEY]??[]).length,"Remove reviewed pairings first.");
 req(!Object.values(model.load_combinations??{}).some(g=>Object.values(g??{}).some(f=>Object.keys(f).some(k=>names.has(k)))),"Remove all case factor references first.");
 const next=structuredClone(model);next.interface_loads=next.interface_loads.filter(l=>!ids.has(l.id));next.metadata[EXT_KEY]=[];next.metadata.environmental_external_removals=[...(next.metadata.environmental_external_removals??[]),{batch_id:r.batch_id,reason:reason.trim(),retired_receipt:structuredClone(r)}];return next;
}
