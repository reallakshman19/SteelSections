import {generateGenericSupportShape,GENERIC_SUPPORT_SHA256,GENERIC_SUPPORT_R01_SHA256,GENERIC_SUPPORT_DIMENSIONS,LEGACY_GENERIC_SHAPES,genericCatalogueDigest} from './generic-support-shapes.mjs';
import {deriveWorkbenchGrid} from './workbench-store.mjs';
import {validateSavedBindings} from './published-supplement.mjs';
import {memberStation} from './workbench-load-editor.mjs';

export const PARAMETRIC_RECIPE_SCHEMA='steel-sections/parametric-recipe-v1';
export const MAX_PARAMETRIC_CANDIDATES=24;
const groups={members:'memberIds',joint_ports:'portIds',supports:'supportIds'};
const dims=GENERIC_SUPPORT_DIMENSIONS;
const knownDigest=(hash,id)=>hash===GENERIC_SUPPORT_SHA256||(hash===GENERIC_SUPPORT_R01_SHA256&&LEGACY_GENERIC_SHAPES.includes(id));
const own=(o,k)=>Object.hasOwn(o,k);
const fail=m=>{throw Error(m);};
const plain=o=>o&&typeof o==='object'&&!Array.isArray(o)&&[Object.prototype,null].includes(Object.getPrototypeOf(o));
const clone=structuredClone;
const stable=x=>JSON.stringify(x,(_,o)=>plain(o)?Object.fromEntries(Object.keys(o).sort().map(k=>[k,o[k]])):o);
const same=(a,b)=>stable(a)===stable(b);
const exact=(model,key,id)=>{
  const rows=(model[key]??[]).filter(r=>r.id===id);
  if(rows.length!==1)fail('Missing or ambiguous '+key+' identity: '+id);
  return rows[0];
};
const isVec=x=>Array.isArray(x)&&x.length===3&&[0,1,2].every(i=>Number.isFinite(x[i]));
const point=(a,b,t)=>t===0?[...a]:t===1?[...b]:a.map((x,i)=>x+(b[i]-x)*t);
const xyz=(r,e)=>['x','y','z'].map(a=>r[a+e+'_m']);
const distance=(a,b)=>Math.hypot(...a.map((x,i)=>x-b[i]));
const generationRecords=new WeakMap();
const planned=new WeakMap();

export function listParametricRecipes(model){
  const rows=model?.metadata?.parametric_recipes??[];
  if(!Array.isArray(rows))fail('Invalid saved parametric recipe list.');
  return clone(rows);
}

/** Generate and record one isolated recipe in the caller's copy, no implicit writes. */
export function generateParametricShape(catalogue,opts){
  const generated=generateGenericSupportShape(catalogue,opts);
  generationRecords.set(generated,clone({shapeId:opts.shapeId,params:opts.params,sections:opts.sections,
    originMm:opts.originMm,direction:opts.direction,restraint:opts.restraint,braceEndIntent:opts.braceEndIntent,prefix:opts.prefix,hostPortIds:opts.hostPortIds}));
  return recordParametricRecipe(generated,opts);
}

/** Record the exact result/options from the existing trusted generator call. */
export function recordParametricRecipe(generated,opts){
  if(!generated?.model||!opts)fail('Expected a generated support and its explicit recipe options.');
  const model=generated.model;
  const recipeOpts=generationRecords.get(generated)??opts;
  const shapeId=recipeOpts.shapeId, params=recipeOpts.params, sections=recipeOpts.sections;
  if(!plain(params)||!plain(sections)||!shapeId)fail('Expected explicit shape dimensions and section roles.');
  const {originMm=[0,0,0],direction='X+',restraint,braceEndIntent,prefix='GEN-'+shapeId,hostPortIds={}}=recipeOpts;
  if(!isVec(originMm)||!['X+','X-','Z+','Z-'].includes(direction)||!['fixed','geometry-only'].includes(restraint))
    fail('Supply explicit origin, signed direction and restraint recipe.');
  const ids=Object.fromEntries(Object.entries(groups).map(([key,field])=>[key,[...(generated[field]??[])]]));
  if(!ids.members.length||!ids.joint_ports.length)fail('No generated physical member/port mapping.');
  for(const list of Object.values(ids))if(list.some(x=>typeof x!=='string')||new Set(list).size!==list.length)fail('Unresolved generated identity mapping.');
  const entities=Object.fromEntries(Object.keys(groups).map(key=>[key,ids[key].map(id=>clone(exact(model,key,id)))]));
  const digest=entities.members[0]?.provenance?.catalogue_sha256;
  if(!knownDigest(digest,shapeId)||entities.members.some(r=>r.provenance?.shape_id!==shapeId||r.provenance?.catalogue_sha256!==digest))
    fail('Generated members do not match the declared repository shape.');
  const id='recipe:'+ids.members[0];
  const recipes=listParametricRecipes(model);
  if(recipes.some(r=>r.id===id))fail('Recipe identity already exists.');
  const recipe={schema:PARAMETRIC_RECIPE_SCHEMA,id,catalogueSha256:digest,shapeId,params:clone(params),
    sections:clone(sections),originMm:[...originMm],direction,restraint,...(braceEndIntent===undefined?{}:{braceEndIntent}),prefix,ids,entities,
    sourceRef:generated.reference?.id,linkedHostPortIds:[...(generated.linkedHostPortIds??[])],
    hasExplicitHostLinks:Object.keys(hostPortIds).length>0};
  const next=clone(model);
  next.metadata={...next.metadata,parametric_recipes:[...recipes,recipe]};
  return {...generated,model:next,recipeId:id};
}

function selection(model,id){
  const recipe=exact({recipes:listParametricRecipes(model)},'recipes',id);
  if(recipe.schema!==PARAMETRIC_RECIPE_SCHEMA||!knownDigest(recipe.catalogueSha256,recipe.shapeId)||
     !plain(recipe.ids)||!plain(recipe.entities)||!plain(recipe.params)||!plain(recipe.sections))
    fail('Unsupported or incomplete saved recipe; regenerate a new draft.');
  if(recipe.hasExplicitHostLinks||recipe.linkedHostPortIds?.length)fail('Recipe reuses external hosts; isolated parametric edits are not supported.');
  for(const key of Object.keys(groups)){
    if(!Array.isArray(recipe.ids[key])||!Array.isArray(recipe.entities[key])||
       recipe.ids[key].length!==recipe.entities[key].length||new Set(recipe.ids[key]).size!==recipe.ids[key].length)
      fail('Unresolved recipe entity mapping.');
    for(const [i,id] of recipe.ids[key].entries()){
      const actual=exact(model,key,id);
      if(actual.provenance?.array_instance_id||actual.provenance?.array_def_id)
        fail('Recipe entity belongs to an array, including a detached station; use the station controls.');
      if(!same(actual,recipe.entities[key][i]))fail('Recipe drift or detached geometry at '+id+'; regenerate a new study baseline.');
    }
  }
  const ports=new Set(recipe.ids.joint_ports), members=new Set(recipe.ids.members), supports=new Set(recipe.ids.supports);
  if(model.members.some(m=>!members.has(m.id)&&(ports.has(m.ni_port)||ports.has(m.nj_port)))||
     model.supports.some(s=>!supports.has(s.id)&&ports.has(s.port_id))||
     (model.foundations??[]).some(x=>(x.support_ids??[]).some(id=>supports.has(id)))||
     recipe.entities.supports.some(s=>s.foundation_id!=null||s.sleeper_id!=null))
    fail('A port, support, foundation or attachment outside the recipe is linked to it.');
  if(Object.values(model.metadata?.physical_stubs??{}).some(r=>members.has(r.host_id))||
     (model.interface_loads??[]).some(l=>((l.target_type==='member'&&members.has(l.target_id))||
       (l.target_type==='port'&&ports.has(l.target_id)))&&own(model.metadata?.physical_stubs??{},l.id)))
    fail('A physical stub or its equivalent action is attached to the recipe. Rebuild it explicitly for changed geometry.');
  if((model.design_opts?.joint_connection_checks??[]).some(k=>members.has(k.member_id)||ports.has(k.port_id)))
    fail('A joint assessment with owned geometry is assigned to this recipe; revise it explicitly before studying a changed shape.');
  return recipe;
}
function modelMass(model,memberIDs,sectionRows){
  const known=new Map((sectionRows??[]).map(r=>[r.name,r.mass_kg_m]));
  for(const r of model.custom_sections??[])known.set(r.name,r.mass_kg_m);
  const values=memberIDs.map(id=>{
    const member=exact(model,'members',id),kgPerM=known.get(member.section);
    return Number.isFinite(kgPerM)&&kgPerM>0?kgPerM*distance(xyz(member,'i'),xyz(member,'j')):NaN;
  });
  return values.every(Number.isFinite)?values.reduce((a,b)=>a+b,0):null;
}
function convertOne(catalogue,model,recipe,params,sectionSelections,sectionRows,datas){
  // Remove only the captured recipe topology before asking the trusted
  // generator for the changed geometry. Original IDs are restored below.
  const base=clone(model);
  for(const k of Object.keys(groups))base[k]=base[k].filter(r=>!recipe.ids[k].includes(r.id));
  // Keep references, case data and metadata in the final model, but do not
  // send obsolete per-section bindings for sections removed from this seed.
  if(base.metadata?.published_section_bindings){
    validateSavedBindings([...model.members,...(model.sleepers??[])].map(r=>r.section),model.metadata.published_section_bindings);
    const names=new Set([...base.members,...(base.sleepers??[])].map(r=>r.section));
    base.metadata.published_section_bindings=Object.fromEntries(Object.entries(base.metadata.published_section_bindings).filter(([name])=>names.has(name)));
  }
  const fresh=generateGenericSupportShape(catalogue,{shapeId:recipe.shapeId,params,sections:sectionSelections,
    sectionRows,baseModel:base,originMm:recipe.originMm,direction:recipe.direction,restraint:recipe.restraint,braceEndIntent:recipe.braceEndIntent,prefix:recipe.prefix});
  if(fresh.reference?.id!==recipe.sourceRef)fail('Recipe source reference changed.');
  const repositoryShape=catalogue.shapes.find(x=>x.id===recipe.shapeId);
  const records={},mapPorts=new Map(),mapSpans=new Map(),reverseSpans=new Map();
  for(const [key,f] of Object.entries(groups)){
    if(fresh[f].length!==recipe.ids[key].length)fail('Generated recipe topology changed.');
    records[key]=fresh[f].map(id=>clone(exact(fresh.model,key,id)));
  }
  records.joint_ports.forEach((p,i)=>{
    if(p.provenance?.role!==recipe.entities.joint_ports[i]?.provenance?.role)fail('Generated canonical port mapping changed.');
    mapPorts.set(p.id,recipe.ids.joint_ports[i]);p.id=recipe.ids.joint_ports[i];
  });
  records.members.forEach((r,i)=>{
    const old=recipe.entities.members[i];
    r.ni_port=mapPorts.get(r.ni_port);r.nj_port=mapPorts.get(r.nj_port);
    const sectionRole=repositoryShape.members[i].sectionRole,expected=sectionSelections[sectionRole];
    const unchanged=expected===recipe.sections[sectionRole];
    if(r.ni_port!==old.ni_port||r.nj_port!==old.nj_port||r.role!==old.role||r.section!==expected||
       (unchanged&&!same(r.provenance?.section_identity,old.provenance?.section_identity)))
      fail('Generated endpoint/section source mapping changed.');
    if((mapSpans.has(r.physical_span_id)&&mapSpans.get(r.physical_span_id)!==old.physical_span_id)||
       (reverseSpans.has(old.physical_span_id)&&reverseSpans.get(old.physical_span_id)!==r.physical_span_id))fail('Physical span group changed.');
    reverseSpans.set(old.physical_span_id,r.physical_span_id);
    mapSpans.set(r.physical_span_id,old.physical_span_id);r.physical_span_id=old.physical_span_id;r.id=old.id;
  });
  records.supports.forEach((r,i)=>{
    const old=recipe.entities.supports[i];
    r.port_id=mapPorts.get(r.port_id);
    if(r.port_id!==old.port_id||r.orientation!==old.orientation)fail('Generated support mapping changed.');
    r.id=old.id;
  });
  const next=clone(model);
  const maps=Object.fromEntries(Object.entries(records).map(([key,rows])=>[key,new Map(rows.map(r=>[r.id,r]))]));
  for(const k of Object.keys(groups))next[k]=next[k].map(r=>maps[k].get(r.id)??r);
  const impacted=[];
  next.interface_loads=(next.interface_loads??[]).map(l=>{
    const key=l.target_type==='member'?'members':l.target_type==='port'?'joint_ports':null;
    if(!key||!maps[key].has(l.target_id))return l;
    exact(model,'interface_loads',l.id);
    const old=exact(model,key,l.target_id),changed=maps[key].get(l.target_id);
    const datum=own(datas,l.id)?datas[l.id]:null;
    if(key==='joint_ports'){
      if(!isVec(l.xyz_m)||distance(l.xyz_m,old.xyz_m)>1e-6)fail('Load '+l.id+' target coordinate is inconsistent.');
      if(same(old.xyz_m,changed.xyz_m))return l;
      if(datum!=='follow-port')fail('Load '+l.id+' requires explicit follow-port datum.');
      impacted.push(l.id);return {...l,xyz_m:[...changed.xyz_m]};
    }
    const a=xyz(old,'i'),b=xyz(old,'j'),na=xyz(changed,'i'),nb=xyz(changed,'j');
    if(same(a,na)&&same(b,nb))return l;
    if(!['member-i','member-j','fraction'].includes(datum))fail('Load '+l.id+' requires explicit i-end, j-end or proportional datum.');
    const L=distance(a,b),NL=distance(na,nb),t=l.station_ratio;
    if(!Number.isFinite(t)||t<0||t>1||!isVec(l.xyz_m)||distance(l.xyz_m,point(a,b,t))>1e-6)fail('Load '+l.id+' has inconsistent station.');
    const d=(datum==='member-j'?1-t:t)*L;
    let ratio=datum==='fraction'?t:datum==='member-i'?d/NL:(NL-d)/NL;
    if(datum!=='fraction'&&d>NL){
      // Reuse the same bounded numerical endpoint policy as direct input.
      try{ratio=memberStation(changed,datum==='member-i'?'i':'j',d*1000).station_ratio;}
      catch{fail('Load '+l.id+' is outside the candidate span; no station was clamped.');}
    }
    impacted.push(l.id);return {...l,station_ratio:ratio,xyz_m:point(na,nb,ratio)};
  });
  const changedRecipe={...recipe,catalogueSha256:genericCatalogueDigest(catalogue),params,sections:sectionSelections,entities:records};
  next.metadata={...next.metadata,parametric_recipes:listParametricRecipes(next).map(r=>r.id===recipe.id?changedRecipe:r)};
  if(fresh.model.metadata?.published_section_bindings&&Object.keys(fresh.model.metadata.published_section_bindings).length)
    next.metadata.published_section_bindings=clone(fresh.model.metadata.published_section_bindings);
  else delete next.metadata.published_section_bindings;
  next.grid=deriveWorkbenchGrid(next);
  return {model:next,loadIds:impacted};
}

export function planParametricStudy(catalogue,model,{recipeId,variants,sectionRows=[],loadDatumById={},revision}={}){
  if(revision===undefined||revision===null)fail('A current model revision is required.');
  if(!Array.isArray(variants)||!variants.length||variants.length>MAX_PARAMETRIC_CANDIDATES)fail('Provide 1 to '+MAX_PARAMETRIC_CANDIDATES+' candidate rows.');
  if(!plain(loadDatumById))fail('Load station policies must be keyed by exact load ID.');
  const recipe=selection(model,recipeId), seen=new Set();
  const applicable=new Set((model.interface_loads??[]).filter(l=>
    (l.target_type==='member'&&recipe.ids.members.includes(l.target_id))||
    (l.target_type==='port'&&recipe.ids.joint_ports.includes(l.target_id))).map(l=>l.id));
  if(Object.keys(loadDatumById).some(id=>!applicable.has(id)))fail('Load datum references an unrelated or unknown load.');
  const exactCandidates=new Map();
  const rows=variants.map(v=>{
    if(!plain(v)||typeof v.id!=='string'||!v.id.trim()||v.id!==v.id.trim()||seen.has(v.id))fail('Use distinct, exact candidate IDs.');
    seen.add(v.id);
    const params={...recipe.params},sections={...recipe.sections};
    try{
      if(Object.keys(v).some(k=>k!=='id'&&k!=='sections'&&(!dims.includes(k)||!own(params,k))))fail('Dimension not supported by this recipe.');
      for(const k of dims)if(own(v,k))params[k]=v[k];
      if(own(v,'sections')){
        if(!plain(v.sections)||Object.keys(v.sections).some(k=>!own(sections,k)))
          fail('Section override must name an exact active recipe role.');
        Object.assign(sections,v.sections);
      }
      if(same(params,recipe.params)&&same(sections,recipe.sections))
        return {id:v.id,params,sections,model:clone(model),loadIds:[],baseline:true,steelMassKg:modelMass(model,recipe.ids.members,sectionRows),error:null};
      const candidate=convertOne(catalogue,model,recipe,params,sections,sectionRows,loadDatumById);
      exactCandidates.set(v.id,clone(candidate.model));
      return {id:v.id,params,sections,...candidate,baseline:false,steelMassKg:modelMass(candidate.model,recipe.ids.members,sectionRows),error:null};
    }catch(error){return {id:v.id,params,sections,model:null,error:error.message||String(error)};}
  });
  const study={recipeId,revision,rows};
  planned.set(study,{model,revision,baseline:stable(model),candidates:exactCandidates,applied:false});
  return study;
}
export function applyParametricCandidate(study,{candidateId,model,revision}={}){
  const plan=planned.get(study);
  if(!plan||plan.applied||plan.model!==model||plan.revision!==revision||plan.baseline!==stable(model))
    fail('Study is stale, already applied, or not built against this exact revision.');
  if(!plan.candidates.has(candidateId))fail('Select one valid planned candidate, not a held row.');
  plan.applied=true;
  return clone(plan.candidates.get(candidateId));
}
