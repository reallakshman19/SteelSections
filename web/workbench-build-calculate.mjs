// One-card new-support authoring: staged, explicit and atomic; reuses existing trusted planners.
import {generateGenericSupportShape} from './generic-support-shapes.mjs';
import {parseBulkLoadRegister,validateBulkLoadRegister,applyBulkLoadRegister,BULK_LOAD_COLUMNS} from './workbench-bulk-load-register.mjs';
import {actualActionCases} from './workbench-combination-register.mjs';
import {recordParametricRecipe} from './workbench-parametric-study.mjs';

const fail=m=>{throw Error(m);};
export const BUILD_PRESET_SCHEMA='steel-sections/build-preset-v1';
export const BUILD_PRESET_KEY='steel-sections.build-presets.v1';
export const BUILD_ANALYSIS_FIELDS=Object.freeze([
 ['elastic_modulus_mpa','Elastic modulus (MPa)'],['poisson_ratio','Poisson ratio'],['gravity_m_s2','Gravity (m/s²)'],
 ['cantilever_deflection_ratio','Cantilever L / δ limit'],['portal_deflection_ratio','Portal L / δ limit']
]);
const blankKeys=['members','joint_ports','supports','foundations','sleepers','interface_loads','array_defs','array_instances'];
export function isBlankBuildModel(model){
 return model?.schema==='steel-sections/workbench-v2'&&blankKeys.every(k=>Array.isArray(model[k])&&!model[k].length)&&
  !Object.keys(model.design_opts??{}).length&&!Object.keys(model.metadata?.physical_stubs??{}).length&&!(model.metadata?.parametric_recipes??[]).length;
}
function num(x,name,{nonzero=false}={}){
 if(typeof x==='boolean'||x==null||typeof x==='string'&&(!x.trim()||!/^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/u.test(x.trim())))fail('Enter an explicit finite '+name+'.');
 const v=Number(x);if(!Number.isFinite(v)||(nonzero&&v===0))fail('Enter an explicit '+(nonzero?'nonzero ':'')+'finite '+name+'.');return v;
}
export function validateBuildPreset(raw){
 if(!raw||raw.schema!==BUILD_PRESET_SCHEMA||typeof raw.name!=='string'||!raw.name.trim()||raw.name!==raw.name.trim()||raw.name.length>80||/[\u0000-\u001f\u007f]/u.test(raw.name))fail('Supply a concise exact preset name.');
 if(!['BS5950_BS8110_LEGACY','EUROCODE_EN1993_EN1992'].includes(raw.code_basis)||!['S275','S355'].includes(raw.grade)||!['linear','p_delta'].includes(raw.method)||typeof raw.include_self_weight!=='boolean')
  fail('Choose explicit design basis, steel grade, method and self-weight intent.');
 // Only the advertised analysis choices are applied; unrelated saved analysis fields are retained.
 const analysis=Object.fromEntries(BUILD_ANALYSIS_FIELDS.map(([key,label])=>[key,num(raw.analysis?.[key],label)]));
 if(analysis.elastic_modulus_mpa<=0||analysis.gravity_m_s2<=0||analysis.poisson_ratio<=-1||analysis.poisson_ratio>=.5||analysis.cantilever_deflection_ratio<=0||analysis.portal_deflection_ratio<=0)
  fail('E, gravity and deflection ratios must be positive; −1 < ν < 0.5.');
 return {schema:BUILD_PRESET_SCHEMA,name:raw.name,code_basis:raw.code_basis,grade:raw.grade,method:raw.method,include_self_weight:raw.include_self_weight,
  analysis,combination_policy:'separate-cases',uls_factor:num(raw.uls_factor,'ULS factor',{nonzero:true}),sls_factor:num(raw.sls_factor,'SLS factor',{nonzero:true})};
}
export function loadBuildPresets(storage){
 const text=storage.getItem(BUILD_PRESET_KEY);if(text==null)return [];
 const data=JSON.parse(text);if(!Array.isArray(data)||data.length>100)fail('Saved preset data is not a supported list.');
 const rows=data.map(validateBuildPreset);
 if(new Set(rows.map(r=>r.name)).size!==rows.length)fail('Saved preset names conflict.');
 return rows;
}
export function saveBuildPreset(storage,raw,{replace=false}={}){
 const preset=validateBuildPreset(raw),rows=loadBuildPresets(storage),index=rows.findIndex(r=>r.name===preset.name);
 if(index>=0&&!replace)fail('That preset name exists. Use a different name or explicitly replace it.');
 if(index<0&&rows.length>=100)fail('At most 100 local presets are supported.');
 if(index>=0)rows[index]=preset;else rows.push(preset);
 storage.setItem(BUILD_PRESET_KEY,JSON.stringify(rows));return rows;
}
const fmt=x=>String(x??'');
const tsvCell=x=>{const s=fmt(x);return /[\t\n\r"]/u.test(s)?'"'+s.replaceAll('"','""')+'"':s;};
export function serializeBuildRows(rows){
 return [BULK_LOAD_COLUMNS.join('\t'),...rows.map(row=>{
  let cells=[...BULK_LOAD_COLUMNS.map(key=>tsvCell(row.values?.[key])),...(row.unmapped??[]).map(tsvCell)];
  // Editing one row must not silently pad an unrelated short row that was
  // originally held for explicit confirmation.
  const received=row.shapeError?.match(/received (\d+)\./u);
  if(received&&Number(received[1])<BULK_LOAD_COLUMNS.length)cells=cells.slice(0,Number(received[1]));
  return cells.join('\t');
 })].join('\n')+'\n';
}
/** Map only exact stable shape member keys, never guesses or nearest geometry. */
export function mapBuildRegisterRows(shape,generated,rows){
 const aliases=new Map(shape.members.map((m,i)=>[m.id,generated.memberIds[i]]));
 const ids=new Set(generated.memberIds);
 if(aliases.size!==shape.members.length||aliases.size!==ids.size||[...aliases.values()].some(x=>!x))fail('Generated member mapping is incomplete.');
 return rows.map(r=>{
  const key=r.values?.member_id,member=aliases.get(key)??(ids.has(key)?key:null);
  return {...r,values:{...r.values,member_id:member??key},...(member?{}:{shapeError:r.shapeError??'Use an exact displayed shape member key; no automatic nearest-member matching.'})};
 });
}
function setPreset(model,preset){
 model.code_basis=preset.code_basis;model.grade=preset.grade;model.analysis={...model.analysis,...preset.analysis};
 model.metadata={...model.metadata,include_self_weight:preset.include_self_weight,analysis_method:preset.method,
   build_calculation_preset:structuredClone(preset)};
 return model;
}
export function planBuildCalculation({model,catalogue,shapeOptions,registerText,preset,allowSelfWeightOnly=false,criteriaSnapshot}){
 if(!isBlankBuildModel(model))fail('Build & Calculate starts from a blank support model. Use the regular Quick shape editor to append to an existing project.');
 const validated=validateBuildPreset(preset),shape=catalogue.shapes.find(s=>s.id===shapeOptions.shapeId);
 if(!shape)fail('Select a repository quick shape.');
 const generated=generateGenericSupportShape(catalogue,{...shapeOptions,baseModel:model});
 const rawRows=registerText?.trim()?parseBulkLoadRegister(registerText).rows:[];
 if(!rawRows.length&&!(validated.include_self_weight&&allowSelfWeightOnly))fail('Paste actual load rows, or explicitly choose self-weight only with a self-weight preset.');
 const mapped=mapBuildRegisterRows(shape,generated,rawRows);
 const checked=validateBulkLoadRegister(generated.model,mapped);
 if(checked.errors.length)return {ready:false,rawRows,mapped,checked,memberIds:generated.memberIds,shape,errors:checked.errors.map(e=>'Line '+e.line+': '+e.messages.join(' '))};
 let next=mapped.length?applyBulkLoadRegister(generated.model,mapped,checked.validIndices):structuredClone(generated.model);
 next=setPreset(next,validated);
 const cases=actualActionCases(next);
 if(validated.include_self_weight&&!cases.includes('D'))cases.push('D');
 if(!cases.length)fail('No actual action cases to calculate.');
 cases.sort();
 // This preset is explicitly one independent ULS and SLS check per supplied
 // action case, including a separately displayed D case when self-weight is on.
 // Never sum unrelated cases, invent code factors or drop explicit zero actions.
 next.load_combinations=Object.fromEntries([['ULS',validated.uls_factor],['SLS',validated.sls_factor]].map(([group,f])=>[group,
  Object.fromEntries(cases.map(c=>[group+'_'+c,Object.fromEntries([[c,f]])]))]));
 const finalCheck=validateBulkLoadRegister({...next,interface_loads:generated.model.interface_loads},mapped);
 if(finalCheck.errors.length||finalCheck.rows.some(r=>r.warnings.length))fail('Mapped load coverage is incomplete; review the staged cases.');
 const record=recordParametricRecipe({...generated,model:next},shapeOptions);next=record.model;
 const recipe=next.metadata.parametric_recipes.find(x=>x.id===record.recipeId);
 if(criteriaSnapshot!==undefined)recipe.applicability=structuredClone(criteriaSnapshot);
 const perId=new Map();
 for(const r of rawRows){const id=r.values.load_id;if(!perId.has(id))perId.set(id,new Set());perId.get(id).add(r.values.from_end);}
 recipe.loadDatumById=Object.fromEntries([...perId].filter(([,set])=>set.size===1).map(([id,set])=>[id,[...set][0]==='j'?'member-j':'member-i']));
 return {ready:true,model:next,recipeId:record.recipeId,memberIds:generated.memberIds,rawRows,mapped,checked:finalCheck,shape,cases,
  combinations:next.load_combinations,preset:validated,warnings:generated.warnings};
}
