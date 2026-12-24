// WS03 bounded equivalent-static inertia. A physical mass register is not a
// modal mass matrix, response spectrum, seismic hazard map or code calculation.
import {externalPairPermits} from "./environmental-external-actions.mjs";
import {environmentalBasisState,ENVIRONMENTAL_META_KEY} from "./environmental-code-profile.mjs";
import {uniformLineActionStations,windMemberSnapshot} from "./environmental-wind.mjs";
export const SEISMIC_RECEIPT_KEY="environmental_seismic_receipts";
export const SEISMIC_RECEIPT_SCHEMA="steel-sections/project-static-inertia/v1";
const fail=m=>{throw Error(m);};
const finite=n=>typeof n==="number"&&Number.isFinite(n);
const text=s=>typeof s==="string"&&Boolean(s.trim());
const vec=a=>Array.isArray(a)&&a.length===3&&a.every(finite);
const add=(a,b)=>a.map((x,i)=>x+b[i]),sub=(a,b)=>a.map((x,i)=>x-b[i]),mul=(a,k)=>a.map(x=>x*k),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const zero=a=>a.map(x=>Object.is(x,-0)?0:x);
const canonical=x=>Array.isArray(x)?x.map(canonical):x&&typeof x==="object"?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):Object.is(x,-0)?0:x;
const eq=(a,b)=>JSON.stringify(canonical(a))===JSON.stringify(canonical(b));
const axisVectors={"+X":[1,0,0],"-X":[-1,0,0],"+Y":[0,1,0],"-Y":[0,-1,0],"+Z":[0,0,1],"-Z":[0,0,-1]};
const POINT_CATEGORIES=["PIPE_DRY","PIPE_CONTENTS","INSULATION","EQUIPMENT","OTHER_ATTACHED"];
function positive(n,label){if(!finite(n)||n<=0)fail(label+" requires a positive finite magnitude.");return n;}
function targetSnapshot(model,id,type,station){
 if(type==="member"){
  const rows=model.members.filter(m=>m.id===id);if(rows.length!==1||rows[0].role==="sleeper")fail("Missing or unsupported target member "+id);
  const snapshot=windMemberSnapshot(rows[0]);
  if(!finite(station)||station<0||station>1||!(Math.hypot(...sub(snapshot.b,snapshot.a))>0))fail("Exact valid member station ratio required.");
  return {snapshot,xyz:add(snapshot.a,mul(sub(snapshot.b,snapshot.a),station))};
 }
 if(type==="port"){
  const rows=model.joint_ports.filter(p=>p.id===id);
  if(rows.length!==1||!vec(rows[0].xyz_m)||station!==null)fail("Exact port and null station required.");
  return {snapshot:{id,xyz_m:rows[0].xyz_m},xyz:[...rows[0].xyz_m]};
 }
 fail("Explicit member or port target required.");
}
export function planMassRegister(model,{steelIds,sectionRows,pointMasses,operatingState,reviewNote,exclusionsReviewed}){
 if(!text(operatingState)||!text(reviewNote)||exclusionsReviewed!==true)fail("Review operating state and included/excluded mass sources explicitly.");
 if(!Array.isArray(steelIds)||new Set(steelIds).size!==steelIds.length||!Array.isArray(pointMasses))fail("Distinct steel members and point mass register required.");
 const members=model.members??[],sources=[],seen=new Set(),allIds=new Set(members.map(m=>m.id));
 if(allIds.size!==members.length||steelIds.some(id=>!allIds.has(id)))fail("Missing or ambiguous model members.");
 for(const id of [...steelIds].sort()){
  const {snapshot}=targetSnapshot(model,id,"member",.5);
  const secs=sectionRows.filter(s=>s.name===snapshot.section);
  if(secs.length!==1||!text(secs[0].source)||secs[0].custom||secs[0].case_custom||secs[0].published_supplement||secs[0].conflict)fail("Reviewed exact repository catalogue mass required for "+id);
  if((model.custom_sections??[]).some(s=>s.name===snapshot.section)||Object.hasOwn(model.metadata?.published_section_bindings??{},snapshot.section))fail("Mass source overridden: "+id);
  const s=secs[0],L=Math.hypot(...sub(snapshot.b,snapshot.a)),mass=positive(s.mass_kg_m,"Catalogue linear mass")*L;
  positive(mass,"Steel member mass");
  const sid="STEEL:"+id;seen.add(sid);
  sources.push({source_id:sid,category:"STEEL_CATALOGUE",target_type:"member",target_id:id,snapshot,section:{name:s.name,source:s.source,mass_kg_m:s.mass_kg_m},length_m:L,mass_kg:mass});
 }
 for(const row of [...pointMasses].sort((a,b)=>String(a?.source_id).localeCompare(String(b?.source_id)))){
  if(!row||!text(row.source_id)||!/^ATT:[A-Za-z0-9_.:-]{1,80}$/.test(row.source_id)||seen.has(row.source_id)||!POINT_CATEGORIES.includes(row.category)||!text(row.source_ref)||!vec(row.offset_xyz_m))fail("Distinct reviewed attached mass source ID (ATT:...), category, reference and global eccentricity required.");
  seen.add(row.source_id);
  const {snapshot,xyz}=targetSnapshot(model,row.target_id,row.target_type,row.station_ratio),original=positive(row.mass,"Attached mass");
  if(!["kg","t"].includes(row.unit))fail("Declare original mass unit kg or t.");
  const mass=positive(row.unit==="t"?1000*original:original,"Converted mass");
  sources.push({source_id:row.source_id,category:row.category,source_ref:row.source_ref.trim(),target_type:row.target_type,target_id:row.target_id,station_ratio:row.station_ratio,target_snapshot:snapshot,target_xyz_m:xyz,offset_xyz_m:[...row.offset_xyz_m],original_mass:original,original_unit:row.unit,mass_kg:mass});
 }
 if(!sources.length)fail("No seismic mass sources selected; absence is not zero.");
 const total=sources.reduce((sum,s)=>sum+s.mass_kg,0);positive(total,"Total mass");
 return {schema:"steel-sections/seismic-mass-register/v1",operating_state:operatingState.trim(),review_note:reviewNote.trim(),exclusions_reviewed:true,excluded_member_ids:[...allIds].filter(id=>!steelIds.includes(id)).sort(),sources,total_mass_kg:total};
}
export function planProjectSeismic(model,{batchId,register,direction,axisSource,panelCount,reviewNote,confirmedStatic}){
 const basis=model.metadata?.[ENVIRONMENTAL_META_KEY],state=environmentalBasisState(model);
 if(state.status!=="RECORDED_PROJECT_INPUT_ONLY"||basis.seismic.mode!=="APPROVED_INPUT")fail("HOLD: project-approved equivalent-static acceleration required.");
 if((model.metadata?.analysis_method??"linear")!=="linear")fail("Equivalent-static inertia witness is linear only.");
 if(!Object.hasOwn(axisVectors,direction)||!text(axisSource)||!text(reviewNote)||confirmedStatic!==true)fail("Declare reviewed signed action direction, its authority and linear equivalent-static scope; vertical acceleration is never inferred.");
 if(!/^[A-Za-z0-9_]{1,32}$/.test(batchId??""))fail("Unique batch identifier required.");
 if(!register||register.schema!=="steel-sections/seismic-mass-register/v1")fail("Reviewed mass register required.");
 // Recompute from exact current model snapshots, never trust cached totals.
 const steel=register.sources.filter(s=>s.category==="STEEL_CATALOGUE"),points=register.sources.filter(s=>s.category!=="STEEL_CATALOGUE");
 const regenerated=planMassRegister(model,{steelIds:steel.map(s=>s.target_id),sectionRows:[...new Map(steel.map(s=>[s.section.name,s.section])).values()],pointMasses:points.map(s=>({source_id:s.source_id,category:s.category,source_ref:s.source_ref,target_type:s.target_type,target_id:s.target_id,station_ratio:s.station_ratio,offset_xyz_m:s.offset_xyz_m,mass:s.original_mass,unit:s.original_unit})),operatingState:register.operating_state,reviewNote:register.review_note,exclusionsReviewed:register.exclusions_reviewed});
 if(!eq(register,regenerated))fail("Mass register geometry, catalogue source or totals changed.");
 const receipts=model.metadata?.[SEISMIC_RECEIPT_KEY]??[],retired=model.metadata?.environmental_seismic_removals??[],caseName="ENVS_"+batchId;
 if(!Array.isArray(receipts)||!Array.isArray(retired)||receipts.some(r=>r.batch_id===batchId)||retired.some(r=>r.batch_id===batchId)||(model.interface_loads??[]).some(l=>Object.hasOwn(l.actions_by_case??{},caseName)))fail("Duplicate/reused seismic case.");
 if(receipts.some(r=>!eq(r.mass_register,register)))fail("Active directional cases must share the same exact mass register and operating state; remove old batches before changing it.");
 if(receipts.some(r=>r.inputs.direction===direction))fail("Duplicate signed seismic direction for this mass register.");
 const gravity=basis.seismic.unit==="g"?positive(model.analysis?.gravity_m_s2,"Reviewed model gravity"):null;
 const a=basis.seismic.unit==="g"?basis.seismic.value*gravity:basis.seismic.value;
 if(!finite(a)||a<0||a===0&&basis.seismic.value!==0)fail("Unrepresentable approved acceleration.");
 const d=axisVectors[direction],quad=uniformLineActionStations(panelCount),rows=[],allocations=[];let F=[0,0,0],M=[0,0,0];
 const existing=new Set((model.interface_loads??[]).map(l=>l.id));
 for(const [i,s] of register.sources.entries()){
  const f=zero(mul(d,s.mass_kg*a/1000));
  if(!vec(f)||a>0&&f.every(x=>x===0))fail("Unrepresentable inertia force.");
  const distributed=s.category==="STEEL_CATALOGUE",stations=distributed?quad:[{station_ratio:s.station_ratio,weight:1}],ids=[];
  const offset=distributed?[0,0,0]:s.offset_xyz_m;
  const fm=zero(cross(offset,f));
  const xyz0=distributed?mul(add(s.snapshot.a,s.snapshot.b),.5):s.target_xyz_m;
  const mo=zero(cross(add(xyz0,offset),f));if(!vec(fm)||!vec(mo))fail("Unrepresentable moment.");
  F=add(F,f);M=add(M,mo);
  for(const [j,st] of stations.entries()){
   const xyz=distributed?add(s.snapshot.a,mul(sub(s.snapshot.b,s.snapshot.a),st.station_ratio)):s.target_xyz_m;
   const v=zero(mul(f,st.weight)),m=zero(mul(fm,st.weight)),id=caseName+"_"+(i+1)+"_"+(j+1);if(existing.has(id))fail("Generated action ID collision.");ids.push(id);
   rows.push({id,label:"Static seismic "+batchId+" · "+s.source_id,target_type:s.target_type,target_id:s.target_id,xyz_m:xyz,station_ratio:st.station_ratio,interface_kind:"environmental_seismic",friction_mu:null,eccentricity_xyz_m:[0,0,0],action_reference:"target",actions_by_case:{[caseName]:{FX:v[0],FY:v[1],FZ:v[2],MX:m[0],MY:m[1],MZ:m[2]}}});
  }
  allocations.push({source_id:s.source_id,force_kN:f,moment_at_target_kNm:fm,moment_origin_kNm:mo,load_ids:ids});
 }
 if(rows.length>10000||!vec(F)||!vec(M))fail("Bounded batch/action/resultant limit exceeded.");
 return {schema:SEISMIC_RECEIPT_SCHEMA,batch_id:batchId,case_name:caseName,basis_snapshot:structuredClone(basis),mass_register:structuredClone(register),inputs:{direction,axis_source:axisSource.trim(),acceleration_m_s2:a,gravity_conversion_m_s2:gravity,panel_count:panelCount,review_note:reviewNote.trim(),confirmed_static:true},allocations,generated_rows:rows,total_force_kN:zero(F),total_moment_origin_kNm:zero(M),analysis_scope:"PROJECT_INPUT_EQUIVALENT_STATIC_INERTIA_ONLY",qualification:"NOT_CODE_QUALIFIED"};
}

const replay=(m,r)=>planProjectSeismic(m,{batchId:r.batch_id,register:r.mass_register,direction:r.inputs.direction,axisSource:r.inputs.axis_source,panelCount:r.inputs.panel_count,reviewNote:r.inputs.review_note,confirmedStatic:r.inputs.confirmed_static});
export function applyProjectSeismic(model,plan,{confirmed=false}={}){
 if(confirmed!==true||!eq(plan,replay(model,plan)))fail("Explicit and current seismic preview review required.");
 const next=structuredClone(model);next.interface_loads=[...(next.interface_loads??[]),...structuredClone(plan.generated_rows)];
 next.metadata={...next.metadata,[SEISMIC_RECEIPT_KEY]:[...(next.metadata?.[SEISMIC_RECEIPT_KEY]??[]),structuredClone(plan)]};return next;
}
export function environmentalSeismicIssues(model,{requireCombinations=false}={}){
 const receipts=model?.metadata?.[SEISMIC_RECEIPT_KEY]??[],loads=model?.interface_loads??[];
 const active=loads.filter(l=>l?.interface_kind==="environmental_seismic"||String(l?.id??"").startsWith("ENVS_")||Object.keys(l?.actions_by_case??{}).some(k=>k.startsWith("ENVS_")));
 if(Array.isArray(receipts)&&!receipts.length&&!active.length)return [];
 try{
  if(!Array.isArray(receipts)||!receipts.length)fail("Missing reviewed mass/action receipt ledger.");
  const byId=new Map(loads.map(l=>[l.id,l])),covered=new Set(),cases=new Map();
  if(byId.size!==loads.length)fail("Ambiguous action IDs.");
  for(const r of receipts){
   if(r?.schema!==SEISMIC_RECEIPT_SCHEMA||cases.has(r?.case_name)||!Array.isArray(r?.generated_rows))fail("Invalid/duplicate static inertia receipt.");
   for(const row of r.generated_rows){if(covered.has(row.id)||!eq(byId.get(row.id),row))fail("Missing, edited or duplicated generated action "+row.id);covered.add(row.id);}
   const ids=new Set(r.generated_rows.map(l=>l.id));
   const clean={...model,interface_loads:loads.filter(l=>!ids.has(l.id)),metadata:{...model.metadata,[SEISMIC_RECEIPT_KEY]:receipts.filter(x=>x!==r)}};
   if(!eq(r,replay(clean,r)))fail("Reviewed mass register, basis, geometry or inertia actions changed.");
   cases.set(r.case_name,r.basis_snapshot.seismic.load_level);
  }
  if(active.length!==covered.size||active.some(l=>!covered.has(l.id)))fail("Unreviewed or copied seismic action.");
  if(requireCombinations){
   const combos=model.load_combinations;if(!combos?.ULS||!combos?.SLS||!Object.keys(combos.ULS).length||!Object.keys(combos.SLS).length)fail("Review explicit ULS/SLS combinations; no generated case may be omitted.");
   const coverage=new Map([...cases].map(([k])=>[k,new Set()]));
   for(const group of ["ULS","SLS"])for(const factors of Object.values(combos[group])){
    const selected=[...cases.keys()].filter(k=>finite(factors[k])&&factors[k]!==0);
    if(selected.length>1)fail("Directional/static seismic combination method not qualified; do not sum separate signed cases.");
    if(selected.length){
     const c=selected[0],level=cases.get(c);
     if(factors[c]<=0)fail("Inertia direction already signed; use positive reviewed factor.");
     if(Object.entries(factors).some(([k,v])=>/^(PCD_|ENVW_)/.test(k)&&finite(v)&&v!==0))fail("Pipe transfer or wind-plus-seismic requires a separate reviewed combination gate.");
     if(Object.entries(factors).some(([k,v])=>k.startsWith("ENVR_")&&finite(v)&&v!==0&&!externalPairPermits(model,k,c,factors)))fail("External support actions plus direct steel inertia require reviewed exact pairing.");
     if(level==="SERVICE"&&group!=="SLS")fail("Service input cannot be applied as ULS without approved conversion.");
     if(level==="STRENGTH"&&(group!=="ULS"||factors[c]!==1))fail("Strength input requires unity ULS factor; no SLS.");
     coverage.get(c).add(group);
    }
   }
   for(const [c,level] of cases){const need=level==="SERVICE"?["SLS"]:level==="STRENGTH"?["ULS"]:["ULS","SLS"];if(need.some(g=>!coverage.get(c).has(g)))fail("Generated seismic case omitted from reviewed combinations: "+c);}
  }
 }catch(e){return [{path:"environmental_seismic",detail:"Environmental seismic HOLD: "+(e.message||String(e))}];}
 return [];
}
export function assertEnvironmentalSeismicEdit(before,after,reason){
 if(["new_blank_model","support_template_load"].includes(reason))return;
 const old=before?.metadata?.[SEISMIC_RECEIPT_KEY]??[],next=after?.metadata?.[SEISMIC_RECEIPT_KEY]??[];
 const oldRetired=before?.metadata?.environmental_seismic_removals??[],nextRetired=after?.metadata?.environmental_seismic_removals??[];
 if(reason!=="environmental_seismic_remove"&&!eq(oldRetired,nextRetired))fail("Retired seismic receipt history is immutable.");
 if(!["environmental_seismic_apply","environmental_seismic_remove"].includes(reason)&&!eq(old,next))fail("Change seismic receipts only through reviewed generation/removal.");
 const prior=new Set(environmentalSeismicIssues(before).map(x=>x.detail)),issue=environmentalSeismicIssues(after).find(x=>!prior.has(x.detail));if(issue)fail(issue.detail);
}
export function removeProjectSeismic(model,batchId,{confirmed=false,reason}={}){
 if(confirmed!==true||!text(reason))fail("Explicit reviewed batch removal and reason required.");
 const r=(model.metadata?.[SEISMIC_RECEIPT_KEY]??[]).find(r=>r.batch_id===batchId);if(!r)fail("No such generated seismic batch.");
 if(Object.values(model.load_combinations??{}).some(group=>Object.values(group??{}).some(f=>Object.hasOwn(f,r.case_name))))fail("Remove referenced combination factors before generated batch.");
 const ids=new Set(r.generated_rows.map(l=>l.id)),next=structuredClone(model);
 next.interface_loads=next.interface_loads.filter(l=>!ids.has(l.id));next.metadata={...next.metadata,[SEISMIC_RECEIPT_KEY]:next.metadata[SEISMIC_RECEIPT_KEY].filter(r=>r.batch_id!==batchId),environmental_seismic_removals:[...(next.metadata?.environmental_seismic_removals??[]),{batch_id:batchId,reason:reason.trim(),removed_load_ids:[...ids],retired_receipt:structuredClone(r)}]};return next;
}
