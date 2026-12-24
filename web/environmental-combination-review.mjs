// WS05 project-input explicit environmental combination staging and signed review.
// No standard factors, automatic code activation, default or solver changes.
import {environmentalBasisState,ENVIRONMENTAL_META_KEY} from "./environmental-code-profile.mjs";
import {environmentalWindIssues,WIND_RECEIPT_KEY} from "./environmental-wind.mjs";
import {environmentalSeismicIssues,SEISMIC_RECEIPT_KEY} from "./environmental-seismic.mjs";
import {externalTransferIssues,EXT_KEY,EXT_PAIR_KEY} from "./environmental-external-actions.mjs";
export const COMBO_REVIEW_KEY="environmental_combination_reviews";
const SCHEMA="steel-sections/project-environmental-factor-review/v1";
const finite=n=>typeof n==="number"&&Number.isFinite(n),text=s=>typeof s==="string"&&Boolean(s.trim()),vec=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(finite);
const fail=m=>{throw Error(m);};const req=(ok,m)=>{if(!ok)fail(m);};
const canon=x=>Array.isArray(x)?x.map(canon):x&&typeof x==="object"?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canon(x[k])])):Object.is(x,-0)?0:x;
const eq=(a,b)=>JSON.stringify(canon(a))===JSON.stringify(canon(b));
const add=(a,b)=>a.map((v,i)=>v+b[i]),sub=(a,b)=>a.map((v,i)=>v-b[i]),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]],mul=(a,k)=>a.map(x=>x*k);
const levelGroups=level=>level==="SERVICE"?["SLS"]:level==="STRENGTH"?["ULS"]:["ULS","SLS"];
const ACTION_KEYS=["Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm"];
export function environmentalScenarios(model){
 const meta=model.metadata??{},basis=environmentalBasisState(model);
 if(meta[ENVIRONMENTAL_META_KEY]&&basis.status!=="RECORDED_PROJECT_INPUT_ONLY")fail("Environmental code/basis is on HOLD; no unqualified combination rule.");
 for(const issue of [...environmentalWindIssues(model),...environmentalSeismicIssues(model),...externalTransferIssues(model)])fail(issue.detail);
 const cases=[];
 for(const r of meta[WIND_RECEIPT_KEY]??[])cases.push({id:"direct:"+r.case_name,hazard:"WIND",direct_case:r.case_name,external_case:null,load_level:r.basis_snapshot.wind.load_level,direction:"Azimuth "+r.inputs.azimuth_deg+"°",event:r.inputs.pressure_kPa+" kPa",source_ref:r.basis_snapshot.wind.source_ref,scope:"DIRECT_STEEL_ONLY",receipt_id:r.batch_id});
 for(const r of meta[SEISMIC_RECEIPT_KEY]??[])cases.push({id:"direct:"+r.case_name,hazard:"SEISMIC",direct_case:r.case_name,external_case:null,load_level:r.basis_snapshot.seismic.load_level,direction:r.inputs.direction,event:r.inputs.acceleration_m_s2+" m/s²",source_ref:r.basis_snapshot.seismic.source_ref,scope:"DIRECT_REVIEWED_MASS_ONLY",receipt_id:r.batch_id});
 for(const r of meta[EXT_KEY]??[])for(const c of r.cases)cases.push({id:"external:"+c.name,hazard:c.hazard,direct_case:null,external_case:c.name,load_level:c.load_level,direction:c.direction_steel_xyz.join(", "),event:c.event_magnitude+" "+c.event_unit,source_ref:c.event_ref,scope:"EXTERNAL_SUPPORTED_SYSTEM_ONLY",receipt_id:r.original_source.sha256});
 for(const p of meta[EXT_PAIR_KEY]??[]){
  const a=cases.find(c=>c.external_case===p.external_case&&!c.direct_case),d=cases.find(c=>c.direct_case===p.direct_case&&!c.external_case);
  req(a&&d&&a.load_level===d.load_level,"Pair references missing or inconsistent source cases.");
  cases.push({id:"pair:"+p.external_case+"+"+p.direct_case,hazard:a.hazard,direct_case:p.direct_case,external_case:p.external_case,load_level:a.load_level,direction:d.direction,event:d.event,source_ref:p.review_note,scope:"REVIEWED_DISJOINT_CONCURRENT_PAIR",receipt_id:p.source_sha256});
 }
 const ids=new Set(cases.map(c=>c.id));req(ids.size===cases.length,"Duplicate environmental scenario identity.");return cases;
}
function positive(v,label){
 req(v!==null&&v!==""&&typeof v!=="boolean"&&(typeof v==="number"||typeof v==="string"&&/^\+?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(v.trim()))&&Number.isFinite(Number(v))&&Number(v)>0,label+" must be explicit positive finite.");return Number(v);
}
export function stageReviewedEnvironmentalFactors(model,{scenarioIds,groupFactors,includeSteelWeight,reviewNote,confirmed=false,existingRows=[]}){
 req(confirmed===true&&text(reviewNote),"Explicit project factor authority review required.");
 const candidates=environmentalScenarios(model),found=new Map(candidates.map(c=>[c.id,c]));
 req(Array.isArray(scenarioIds)&&scenarioIds.length&&new Set(scenarioIds).size===scenarioIds.length&&scenarioIds.every(id=>found.has(id)),"Choose distinct actual reviewed scenario(s).");
 req(typeof includeSteelWeight==="boolean"&&includeSteelWeight===(model.metadata?.include_self_weight!==false),"Confirm current steel self-weight basis; none silently added/removed.");
 const rows=[],scenarios=scenarioIds.map(id=>found.get(id)),existingNames=new Set(existingRows.map(r=>r.name));
 const names=new Set();
 for(const s of scenarios)for(const group of levelGroups(s.load_level)){
  const f=groupFactors?.[group];req(f,"Enter explicit "+group+" factors for selected eligible scenario "+s.id);
  const desired=[],name=group+"_ENV_REVIEW_"+(s.external_case&&s.direct_case?s.external_case+"_PLUS_"+s.direct_case:s.direct_case??s.external_case);
  req(!names.has(name),"Scenario combination identity collision.");names.add(name);
  if(s.external_case){const x=positive(f.external,group+" external source factor");req(!["SERVICE","STRENGTH"].includes(s.load_level)||x===1,"Service/strength absolute external source requires unity in its eligible group.");desired.push({group,name,caseName:s.external_case,factor:x});}
  if(s.direct_case){const x=positive(f.direct,group+" direct steel factor");req(!["SERVICE","STRENGTH"].includes(s.load_level)||x===1,"Service/strength direct project input requires reviewed unity in this staged register; do not double factor.");desired.push({group,name,caseName:s.direct_case,factor:x});}
  if(includeSteelWeight)desired.push({group,name,caseName:"D",factor:positive(f.steel_D,group+" explicit steel D factor")});
  if(existingNames.has(name)){
    const prior=existingRows.filter(p=>p.name===name).map(p=>({...p,factor:Number(p.factor)}));
    req(prior.length===desired.length&&desired.every(x=>prior.some(y=>eq(x,y))),"Existing review-named combination differs; resolve explicitly, no overwrite.");
  }else rows.push(...desired);
  // Capture exact wanted factors even when rows already exist.
 }
 const expected=[];
 for(const s of scenarios)for(const group of levelGroups(s.load_level)){
  const f=groupFactors[group],name=group+"_ENV_REVIEW_"+(s.external_case&&s.direct_case?s.external_case+"_PLUS_"+s.direct_case:s.direct_case??s.external_case);
  for(const [caseName,key] of [[s.external_case,"external"],[s.direct_case,"direct"],[includeSteelWeight?"D":null,"steel_D"]])if(caseName)expected.push({group,name,caseName,factor:Number(f[key])});
 }
 return {rows,receipt:{schema:SCHEMA,project_id:model.project_id,resistance_basis:model.code_basis,environmental_basis_snapshot:structuredClone(model.metadata?.[ENVIRONMENTAL_META_KEY]??null),scope:"PROJECT_REVIEWED_FACTORS_NOT_CODE_GENERATED",review_note:reviewNote.trim(),steel_self_weight:includeSteelWeight,scenarios:structuredClone(scenarios),expected_rows:expected}};
}
export function verifyCombinationReview(model,receipt,combos=model.load_combinations){
 try{
  req(receipt?.schema===SCHEMA&&receipt.project_id===model.project_id&&receipt.resistance_basis===model.code_basis&&receipt.scope==="PROJECT_REVIEWED_FACTORS_NOT_CODE_GENERATED"&&text(receipt.review_note)&&eq(receipt.environmental_basis_snapshot,model.metadata?.[ENVIRONMENTAL_META_KEY]??null)&&receipt.steel_self_weight===(model.metadata?.include_self_weight!==false),"Project/basis/self-weight changed.");
  const map=new Map(environmentalScenarios(model).map(c=>[c.id,c]));
  req(Array.isArray(receipt.scenarios)&&receipt.scenarios.length&&new Set(receipt.scenarios.map(s=>s.id)).size===receipt.scenarios.length&&receipt.scenarios.every(s=>eq(s,map.get(s.id))),"Scenario source or physical ownership changed.");
  const expected=new Map();
  for(const s of receipt.scenarios)for(const group of levelGroups(s.load_level)){
   const name=group+"_ENV_REVIEW_"+(s.external_case&&s.direct_case?s.external_case+"_PLUS_"+s.direct_case:s.direct_case??s.external_case);
   expected.set(group+"|"+name,{cases:[...(s.external_case?[s.external_case]:[]),...(s.direct_case?[s.direct_case]:[]),...(receipt.steel_self_weight?["D"]:[])],level:s.load_level});
  }
  const rows=new Map();for(const row of receipt.expected_rows??[]){const key=row.group+"|"+row.name,known=expected.get(key);req(known?.cases.includes(row.caseName)&&finite(row.factor)&&row.factor>0&&(row.caseName==="D"||!["SERVICE","STRENGTH"].includes(known.level)||row.factor===1),"Unexpected reviewed combination row/factor");const by=rows.get(key)??{};req(!Object.hasOwn(by,row.caseName),"Duplicate reviewed factor");by[row.caseName]=row.factor;rows.set(key,by);}
  for(const [key,wanted] of expected){const [g,n]=key.split("|"),f=rows.get(key);req(f&&Object.keys(f).length===wanted.cases.length&&eq(f,combos?.[g]?.[n]),"Reviewed combination "+n+" changed or omitted.");}
  return {status:"REVIEWED_PROJECT_FACTORS",reason:null};
 }catch(e){return {status:"HOLD_STALE_OR_UNREVIEWED",reason:e.message};}
}
export function appendCombinationReview(model,receipt,{confirmed=false}={}){
 req(confirmed===true,"Explicit review confirmation required.");const result=verifyCombinationReview(model,receipt);req(result.status==="REVIEWED_PROJECT_FACTORS",result.reason);
 const old=model.metadata?.[COMBO_REVIEW_KEY]??[];req(Array.isArray(old),"Invalid combination review history.");
 if(old.some(r=>eq(r,receipt)))return model;
 return {...model,metadata:{...model.metadata,[COMBO_REVIEW_KEY]:[...old,structuredClone(receipt)]}};
}
export function combinationReviewForCase(model,group,name){
 const rr=(model.metadata?.[COMBO_REVIEW_KEY]??[]).filter(r=>r.expected_rows?.some(row=>row.group===group&&row.name===name));
 const last=rr.at(-1);return last?verifyCombinationReview(model,last):{status:"MANUAL_UNQUALIFIED_FACTORS",reason:"No source-bound project factor review recorded."};
}
export function assertEnvironmentalFactorReviewEdit(before,after,reason){
 if(["new_blank_model","support_template_load"].includes(reason))return;
 const old=before.metadata?.[COMBO_REVIEW_KEY]??[],next=after.metadata?.[COMBO_REVIEW_KEY]??[];
 req(Array.isArray(old)&&Array.isArray(next)&&eq(old,next.slice(0,old.length)),"Original project factor review history is immutable.");
 if(next.length>old.length){req(reason==="project_settings","Record factor reviews only through explicit project settings.");for(const r of next.slice(old.length)){const v=verifyCombinationReview(after,r);req(v.status==="REVIEWED_PROJECT_FACTORS",v.reason);}}
}
