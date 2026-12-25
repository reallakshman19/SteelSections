import {externalTransferIssues} from "./environmental-external-actions.mjs";
import {environmentalSeismicIssues} from "./environmental-seismic.mjs";
import {environmentalWindIssues} from "./environmental-wind.mjs";
// Raw input health and explicit repair preview. No automatic guessing or
// migration. The native parser repeats the critical checks before coercion.
const SCHEMA='steel-sections/workbench-v2';
const CODES=new Set(['BS5950_BS8110_LEGACY','EUROCODE_EN1993_EN1992','AISC360_ACI318_GULF','AISC360_ASCE7_ACI318']);
const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const has=(x,k)=>obj(x)&&Object.hasOwn(x,k);
const same=(a,b)=>a===b||Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((x,i)=>same(x,b[i]))||obj(a)&&obj(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>has(b,k)&&same(a[k],b[k]));
export function inspectRawWorkbench(model){
  const issues=[],err=(path,detail)=>issues.push({path,detail});
  const object=(x,p)=>{if(!obj(x)){err(p,'must be a JSON object');return {};}return x;};
  const num=(x,p,nullable=false)=>{if(nullable&&x===null)return;if(!Number.isFinite(x))err(p,'must be a finite JSON number; no Boolean, blank or numeric string');};
  const text=(x,p)=>{if(typeof x!=='string'||!x.trim()||x.trim()!==x)err(p,'must be explicitly supplied as nonempty text');};
  const vector=(v,p,n=null,flags=false)=>{if(!Array.isArray(v)||(n!==null&&v.length!==n)){err(p,'must be an explicit '+(n??'')+'-element vector');return;}if(flags){if(!v.every(x=>typeof x==='boolean'))err(p,'must contain exactly six JSON Boolean DOFs');}else v.forEach((x,i)=>num(x,p+'/'+i));};
  const fields=(r,p,required=[],optional=[],nullable=[])=>{required.forEach(k=>num(r[k],p+'/'+k));optional.filter(k=>has(r,k)).forEach(k=>num(r[k],p+'/'+k));nullable.filter(k=>has(r,k)).forEach(k=>num(r[k],p+'/'+k,true));};
  const booleans=(r,p,keys)=>{for(const k of keys)if(has(r,k)&&typeof r[k]!=='boolean')err(p+'/'+k,'must be a JSON Boolean');};
  const flagFields=(r,p,keys)=>keys.filter(k=>has(r,k)).forEach(k=>vector(r[k],p+'/'+k,6,true));
  const numericMap=(v,p)=>{if(v!=null)for(const [k,x] of Object.entries(object(v,p)))num(x,p+'/'+k);};
  const combos=(v,p)=>{if(v===null)return;for(const [group,rows] of Object.entries(object(v,p)))for(const [name,f] of Object.entries(object(rows,p+'/'+group)))for(const [c,x] of Object.entries(object(f,p+'/'+group+'/'+name)))num(x,p+'/'+group+'/'+name+'/'+c);};
  const m=object(model,'$');
  if(m.schema!==SCHEMA)err('$/schema','explicit supported workbench-v2 schema required');
  if(m.units!=='kN-m-deg')err('$/units','explicit kN-m-deg required; no inferred conversion');
  if(!same(m.axes,{X:'transverse',Y:'vertical',Z:'longitudinal'}))err('$/axes','explicit global axis convention required');
  if(!CODES.has(m.code_basis))err('$/code_basis','explicit supported code basis required');
  text(m.grade,'$/grade');
  if(!has(m,'load_combinations'))err('$/load_combinations','explicit combination basis required (null selects visible legacy named cases)');
  else combos(m.load_combinations,'$/load_combinations');
  fields(m,'$',[],['weld_leg_mm','revision']);
  const a=has(m,'analysis')?object(m.analysis,'$/analysis'):{};
  fields(a,'$/analysis',[],['elastic_modulus_mpa','poisson_ratio','gravity_m_s2','seismic_z_ratio','cantilever_deflection_ratio','portal_deflection_ratio']);
  if(a.combinations_json){if(typeof a.combinations_json!=='string')err('$/analysis/combinations_json','must be JSON text');else try{combos(JSON.parse(a.combinations_json),'$/analysis/combinations_json');}catch{err('$/analysis/combinations_json','invalid explicit legacy factor JSON');}}
  const g=has(m,'grid')?object(m.grid,'$/grid'):{};
  for(const k of ['x_stations_m','y_elevations_m','z_stations_m'])if(has(g,k))vector(g[k],'$/grid/'+k);
  function rows(collection,fn){const seq=has(m,collection)?m[collection]:[];if(!Array.isArray(seq)){err('$/'+collection,'must be a list of explicit records');return;}seq.forEach((x,i)=>{const p='$/'+collection+'/'+i,r=object(x,p);text(r.id,p+'/id');fn(r,p);});}
  rows('array_instances',(r,p)=>{text(r.array_def_id,p+'/array_def_id');if(has(r,'station_xyz_m'))vector(r.station_xyz_m,p+'/station_xyz_m',3);booleans(r,p,['detached']);});
  rows('joint_ports',(r,p)=>{vector(r.xyz_m,p+'/xyz_m',3);if(has(r,'eccentric_offset_xyz_m'))vector(r.eccentric_offset_xyz_m,p+'/eccentric_offset_xyz_m',3);flagFields(r,p,['releases_6dof']);numericMap(r.stiffness_6dof,p+'/stiffness_6dof');});
  rows('members',(r,p)=>{for(const k of ['ni_port','nj_port','section','role'])text(r[k],p+'/'+k);fields(r,p,['xi_m','yi_m','zi_m','xj_m','yj_m','zj_m'],['rotation_deg'],['Le_x_m','Le_y_m','L_ltb_m']);booleans(r,p,['rotated_90','is_cantilever','pinned']);flagFields(r,p,['releases_i','releases_j']);for(const [k,v] of Object.entries(object(r.restraint_directions??{},p+'/restraint_directions')))if(typeof v!=='boolean')err(p+'/restraint_directions/'+k,'must be a JSON Boolean');});
  rows('supports',(r,p)=>{text(r.port_id,p+'/port_id');vector(r.xyz_m,p+'/xyz_m',3);vector(r.restraint_6dof,p+'/restraint_6dof',6,true);numericMap(r.spring_stiffness_6dof,p+'/spring_stiffness_6dof');});
  rows('interface_loads',(r,p)=>{
    ['target_type','target_id'].forEach(k=>text(r[k],p+'/'+k));vector(r.xyz_m,p+'/xyz_m',3);vector(r.eccentricity_xyz_m,p+'/eccentricity_xyz_m',3);
    fields(r,p,[],[],['station_ratio','friction_mu']);if(['sleeper','member'].includes(r.target_type))num(r.station_ratio,p+'/station_ratio');
    if(!has(r,'action_reference')||![null,'target','interface'].includes(r.action_reference)||r.action_reference===null&&(!Array.isArray(r.eccentricity_xyz_m)||r.eccentricity_xyz_m.length!==3||r.eccentricity_xyz_m.some(x=>x!==0)))err(p+'/action_reference','explicit target/interface datum required; a declared null is only unambiguous at zero offset');
    for(const [c,cs] of Object.entries(object(r.actions_by_case,p+'/actions_by_case'))){text(c,p+'/actions_by_case');for(const [k,v] of Object.entries(object(cs,p+'/actions_by_case/'+c)))num(v,p+'/actions_by_case/'+c+'/'+k);}
  });
  rows('foundations',(r,p)=>{if(has(r,'center_xz_m'))vector(r.center_xz_m,p+'/center_xz_m',2);if(has(r,'column_offsets_xz_m')){if(!Array.isArray(r.column_offsets_xz_m))err(p+'/column_offsets_xz_m','must be an array');else r.column_offsets_xz_m.forEach((x,i)=>vector(x,p+'/column_offsets_xz_m/'+i,2));}fields(r,p,[],['B_m','L_m','h_m','pedestal_m','pedestal_h_m','overburden_m','soil_gamma_kn_m3','fcu_mpa','fy_mpa','cover_mm'],['q_allow_kpa','soil_k_kn_m3','soil_gamma_sat_kn_m3','mu_soil','gwt_depth_m','uls_dead_factor','uls_water_factor']);});
  rows('sleepers',(r,p)=>{vector(r.p1_xyz_m,p+'/p1_xyz_m',3);vector(r.p2_xyz_m,p+'/p2_xyz_m',3);if(has(r,'pedestal_stations_m'))vector(r.pedestal_stations_m,p+'/pedestal_stations_m');fields(r,p,[],['width_m','depth_m','fcu_mpa','fy_mpa','cover_mm'],['soil_k_kn_m3','q_allow_kpa','mu_soil','concrete_E_mpa','unit_weight_kn_m3']);});
  const meta=object(has(m,'metadata')?m.metadata:{},'$/metadata');
  booleans(meta,'$/metadata',['include_self_weight','skip_steel_design','bypass_stiffness_cache']);fields(meta,'$/metadata',[],['large_translation_warning_ratio','defl_ref_m','p_delta_max_iter']);
  if(has(meta,'uniform_member_loads')){
    const rows=meta.uniform_member_loads;
    if(!Array.isArray(rows))err('$/metadata/uniform_member_loads','must be an array');
    else rows.forEach((raw,i)=>{
      const p='$/metadata/uniform_member_loads/'+i,r=object(raw,p);
      for(const k of ['id','member_id','case_id','source'])text(r[k],p+'/'+k);
      num(r.w_y_kn_m,p+'/w_y_kn_m');
      if(r.w_y_kn_m===0)err(p+'/w_y_kn_m','signed nonzero force per metre required');
      if(!Array.isArray(r.endpoints_xyz_m)||r.endpoints_xyz_m.length!==2)err(p+'/endpoints_xyz_m','two explicit endpoints required');
      else r.endpoints_xyz_m.forEach((v,j)=>vector(v,p+'/endpoints_xyz_m/'+j,3));
    });
  }
  if(!issues.length)issues.push(...environmentalWindIssues(m),...environmentalSeismicIssues(m),...externalTransferIssues(m));
  return issues;
}
export function assertRawWorkbench(model){
  const errors=inspectRawWorkbench(model);
  if(errors.length)throw Error('Raw workbench input HOLD: '+errors.map(x=>x.path+': '+x.detail).join('; '));
}
// Explicit original/proposed diff. No generated assumptions or casts.
export function previewRawRepair(original,proposed){
  if(!inspectRawWorkbench(original).length)throw Error('Original model has no raw contract findings requiring migration.');
  assertRawWorkbench(proposed);
  const changes=[];
  function diff(a,b,path){
    if(same(a,b))return;
    if(obj(a)&&obj(b)){for(const k of new Set([...Object.keys(a),...Object.keys(b)]))diff(a[k],b[k],path+'/'+k);return;}
    if(Array.isArray(a)&&Array.isArray(b)&&a.length===b.length){a.forEach((v,i)=>diff(v,b[i],path+'/'+i));return;}
    if(changes.length>=250)throw Error('Review at most 250 explicit changes per corrective migration.');
    changes.push({path,before:a===undefined?{missing:true}:structuredClone(a),after:b===undefined?{missing:true}:structuredClone(b)});
  }
  diff(original,proposed,'$');
  return changes;
}
export function applyRawRepair(original,proposed,{confirmed,reason}={}){
  if(confirmed!==true||typeof reason!=='string'||!reason.trim())throw Error('Review the explicit changes and enter the engineering reason before applying.');
  const changes=previewRawRepair(original,proposed),next=structuredClone(proposed);
  next.metadata={...next.metadata,raw_input_repairs:[...(original.metadata?.raw_input_repairs??[]),{schema:'workbench-raw-migration-v1',reason:reason.trim(),changes}]};
  return next;
}
