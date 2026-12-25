import {generatedLoad,loadActionControl,loadSourceFields} from "./workbench-overlay-links.mjs";
// Inspect/edit only explicit canonical fields. No inference of resistance,
// stiffness, dimensions, connection type or project design qualification.
const collections = ['supports','foundations','sleepers','interface_loads','joint_ports'];
const field=(key,label,{optional=false,min=null,positive=false,integer=false,max=null}={})=>({key,label,optional,min,positive,integer,max});
const props={
  foundations:[field('B_m','Pad / strip width B (m)',{positive:true}),field('L_m','Pad length L (m)',{positive:true}),field('h_m','Depth (m)',{positive:true}),field('pedestal_m','Pedestal width (m)',{positive:true}),field('pedestal_h_m','Pedestal height (m)',{min:0}),field('overburden_m','Overburden (m)',{min:0}),field('q_allow_kpa','Site allowable bearing (kPa)',{optional:true,positive:true}),field('soil_k_kn_m3','Site soil stiffness (kN/m³)',{optional:true,positive:true}),field('soil_gamma_kn_m3','Soil unit weight (kN/m³)',{positive:true}),field('soil_gamma_sat_kn_m3','Saturated soil unit weight (kN/m³)',{optional:true,positive:true}),field('mu_soil','Soil friction coefficient',{optional:true,min:0}),field('gwt_depth_m','Groundwater depth (m)',{optional:true}),field('fcu_mpa','Concrete cube strength (MPa)',{positive:true}),field('fy_mpa','Rebar yield (MPa)',{positive:true}),field('cover_mm','Cover (mm)',{min:0})],
  sleepers:[field('width_m','Sleeper width (m)',{positive:true}),field('depth_m','Sleeper depth (m)',{positive:true}),field('soil_k_kn_m3','Site soil stiffness (kN/m³)',{optional:true,positive:true}),field('q_allow_kpa','Allowable bearing (kPa)',{optional:true,positive:true}),field('mu_soil','Soil friction coefficient',{optional:true,min:0}),field('fcu_mpa','Concrete cube strength (MPa)',{positive:true}),field('fy_mpa','Rebar yield (MPa)',{positive:true}),field('cover_mm','Cover (mm)',{min:0}),field('concrete_E_mpa','Concrete E (MPa)',{optional:true,positive:true}),field('unit_weight_kn_m3','Concrete unit weight (kN/m³)',{optional:true,positive:true})],
  supports:[field('plate_B_mm','Plate width B (mm)',{positive:true}),field('plate_L_mm','Plate length L (mm)',{positive:true}),field('plate_t_mm','Plate thickness (mm)',{positive:true}),field('embed_depth_mm','Embedment (mm)',{positive:true}),field('pedestal_edge_mm','Concrete anchor edge (mm)',{positive:true}),field('edge_dist_mm','Plate anchor edge (mm)',{positive:true}),field('concrete_contact_k_kn_m3','Concrete contact stiffness (kN/m³)',{optional:true,positive:true}),field('anchor_axial_k_kn_m','Anchor axial stiffness (kN/m)',{optional:true,positive:true})],
  interface_loads:[field('friction_mu','Friction coefficient',{optional:true,min:0})]
};
const labels={supports:'Support / baseplate',foundations:'Foundation',sleepers:'Sleeper',interface_loads:'Interface load',joint_ports:'Joint port'};
const axes=['FX','FY','FZ','MX','MY','MZ'];
export function locateWorkbenchEntity(model, id, collection=null) {
  const candidates=collection&&collections.includes(collection)?[collection]:collections;
  for(const key of candidates){const row=(model[key]||[]).find(v=>v.id===id);if(row)return {collection:key,entity:row};}
  return null;
}
function numeric(raw,spec){
  if(raw===''||raw===null||raw===undefined||(typeof raw==='string'&&!raw.trim())){if(spec.optional)return null;throw Error(`${spec.label} must be supplied.`);}
  if(!['number','string'].includes(typeof raw))throw Error(`${spec.label} must be numeric.`);
  const n=typeof raw==='number'?raw:Number(raw);
  if(!Number.isFinite(n)||(spec.positive&&n<=0)||(spec.min!==null&&n<spec.min)||(spec.max!==null&&n>spec.max)||(spec.integer&&!Number.isInteger(n)))throw Error(`${spec.label} is not within its explicit input bounds.`);
  return n;
}
function pointForRatio(model,load,ratio){
  const member=load.target_type==='member'?(model.members||[]).find(m=>m.id===load.target_id):null;
  const sleeper=load.target_type==='sleeper'?(model.sleepers||[]).find(s=>s.id===load.target_id):null;
  const a=member?[member.xi_m,member.yi_m,member.zi_m]:sleeper?.p1_xyz_m;
  const b=member?[member.xj_m,member.yj_m,member.zj_m]:sleeper?.p2_xyz_m;
  if(!a||!b||!a.every(Number.isFinite)||!b.every(Number.isFinite))throw Error('Load target is missing or has invalid endpoints; no movement applied.');
  return a.map((v,i)=>v+(b[i]-v)*ratio);
}
export function patchWorkbenchEntity(model,collection,id,edits){
  if(!collections.includes(collection))throw Error('Unknown entity collection.');
  const found=locateWorkbenchEntity(model,id,collection);if(!found)throw Error('Selected entity no longer exists.');
  const old=found.entity;const next=structuredClone(model);const row=next[collection].find(x=>x.id===id);
  const specMap=new Map((props[collection]||[]).map(s=>[s.key,s]));
  for(const [key,raw] of Object.entries(edits.fields||{})){
    const spec=specMap.get(key);if(!spec)throw Error('Field not editable in this entity inspector: '+key);
    if(collection==='supports'){row.baseplate={...(row.baseplate||{})};const val=numeric(raw,spec);if(val===null)delete row.baseplate[key];else row.baseplate[key]=val;}
    else row[key]=numeric(raw,spec);
  }
  if(collection==='interface_loads'){
    if(generatedLoad(old))throw Error('Generated action is read only; review its source batch.');
    if(edits.action_reference!==undefined){ if(!['target','interface'].includes(edits.action_reference))throw Error('Select the actual action reference (target or interface).');row.action_reference=edits.action_reference;}
    if(edits.label!==undefined){const label=String(edits.label).trim();if(!label)throw Error('Load label must be nonempty.');row.label=label;}
    if(edits.station_ratio!==undefined){const v=numeric(edits.station_ratio,field('station_ratio','Station ratio',{min:0,max:1}));row.xyz_m=pointForRatio(model,old,v);row.station_ratio=v;}
    if(edits.eccentricity){const ecc=[...(row.eccentricity_xyz_m||[0,0,0])];for(const [i,raw] of Object.entries(edits.eccentricity)){if(!['0','1','2'].includes(i))throw Error('Invalid eccentricity axis.');ecc[Number(i)]=numeric(raw,field('ecc','Eccentricity (m)'));}row.eccentricity_xyz_m=ecc;}
    if(row.eccentricity_xyz_m?.some(v=>v!==0)&&!['target','interface'].includes(row.action_reference))throw Error('Eccentric loads require an explicit action reference; no transport assumption is supplied.');
    if(edits.actions){for(const [caseName,components] of Object.entries(edits.actions)){if(!Object.hasOwn(row.actions_by_case||{},caseName))throw Error('Case does not exist: '+caseName);for(const [axis,raw] of Object.entries(components)){if(!axes.includes(axis))throw Error('Unknown signed action component.');const v=numeric(raw,field(axis,axis,{optional:true}));if(v===null)delete row.actions_by_case[caseName][axis];else row.actions_by_case[caseName][axis]=v;}}}
  }
  if(collection==='supports'&&edits.restraint){const r=[...(row.restraint_6dof||[])];if(r.length!==6)throw Error('Existing six-DOF restraint is not explicit.');for(const [i,v] of Object.entries(edits.restraint)){if(!['0','1','2','3','4','5'].includes(i)||typeof v!=='boolean')throw Error('Invalid support restraint edit.');r[Number(i)]=v;}row.restraint_6dof=r;}
  if(collection==='supports'&&edits.springs){
    for(const [dof,raw] of Object.entries(edits.springs)){
      if(!['UX','UY','UZ','RX','RY','RZ'].includes(dof)||!Object.hasOwn(row.spring_stiffness_6dof||{},dof))throw Error('Only explicitly declared springs can be edited here.');
      row.spring_stiffness_6dof[dof]=numeric(raw,field(dof,dof+' spring',{positive:true}));
    }
  }
  if(collection==='supports'&&Object.entries(row.spring_stiffness_6dof||{}).some(([dof])=>row.restraint_6dof?.[['UX','UY','UZ','RX','RY','RZ'].indexOf(dof)]))throw Error('A support spring cannot also have a fixed restraint at the same global DOF.');
  return next;
}
const html=(name,text)=>{const el=document.createElement(name);if(text!=null)el.textContent=String(text);return el;};
export function renderWorkbenchEntityInspector(box,model,id,{collection=null,getModel=()=>model,onCommit=()=>{},onStatus=()=>{},onRelated=()=>{},onDraft=()=>{},showRelated=true}={}){
  const found=locateWorkbenchEntity(model,id,collection);if(!found)return false;
  const {collection:key,entity:e}=found;const dirty={fields:{}};const numericInputs=[];
  const title=html('strong',`${labels[key]}: ${e.id}`),summary=html('p'); summary.className='muted';
  const context=key==='foundations'?`${e.foundation_type}; centre XZ ${e.center_xz_m?.join(', ')} m; attached ${e.support_ids?.join(', ')||'none'}`:key==='sleepers'?`${e.sleeper_type}; P1 ${e.p1_xyz_m?.join(', ')} m; P2 ${e.p2_xyz_m?.join(', ')} m`:key==='supports'?`${e.orientation}; port ${e.port_id}; ${e.baseplate?.bolt_dia||'bolt size unspecified'} / ${e.baseplate?.bolt_grade||'grade unspecified'}; foundation ${e.foundation_id||'none'}`:key==='interface_loads'?`${e.target_type} ${e.target_id}; ${e.action_reference||'action reference unspecified'}; position ${e.xyz_m?.join(', ')} m`:`${e.connection_kind}; XYZ ${e.xyz_m?.join(', ')} m; spec ${e.spec||'not supplied'}`;summary.textContent=context;
  box.replaceChildren(title,summary);
  const grid=html('div');grid.className='wb-entity-fields';
  const addNumber=(label,value,cb,control=null)=>{const wrap=html('label',label);const input=html('input');input.type='number';input.step='any';input.value=value==null?'':String(value);input.placeholder='Not supplied';if(control)input.dataset.wb=control;numericInputs.push(input);input.addEventListener('input',()=>{cb(input.value);onDraft(dirty);});wrap.append(input);grid.append(wrap);};
  if(['joint_ports','supports','interface_loads'].includes(key)){
    const reference=html('div');reference.className='wb-overlay-model-reference';
    const addReference=(label,val,control)=>{const wrap=html('label',label);const input=html('input');input.readOnly=true;input.value=String(val??'Not supplied');input.dataset.wb=control;wrap.append(input);reference.append(wrap);};
    if(key==='joint_ports')addReference('Joint ID (read only)',e.id,'overlay-joint-id');
    else if(key==='interface_loads'){addReference('Load ID (read only)',e.id,'overlay-load-id');addReference('Target (read only)',e.target_type+' '+e.target_id,'overlay-load-target');for(const f of loadSourceFields(model,e))addReference(f.caption+' (read only)'+(f.unit||''),f.value,f.control);}
    else {addReference('Support ID (read only)',e.id,'overlay-support-id');addReference('Orientation (read only)',e.orientation,'overlay-support-orientation');}
    box.append(reference);
  }
  const source=key==='supports'?(e.baseplate||{}):e;
  for(const spec of props[key]||[])addNumber(spec.label,source[spec.key],v=>dirty.fields[spec.key]=v);
  if(key==='interface_loads'){
    const label=html('label','Load label');const inp=html('input');inp.value=e.label??'';inp.dataset.wb='overlay-load-label';inp.addEventListener('input',()=>dirty.label=inp.value);label.append(inp);grid.prepend(label);
    const datumLabel=html('label','Action reference');const datum=html('select');for(const [v,l] of [['','Not supplied'],['target','Target (already transported)'],['interface','Interface (transport eccentricity × force)']])datum.append(new Option(l,v));datum.value=e.action_reference??'';datum.dataset.wb='overlay-load-reference';datum.addEventListener('change',()=>dirty.action_reference=datum.value);if(generatedLoad(e)){const ref=html('input');ref.readOnly=true;ref.value=e.action_reference??'';ref.dataset.wb='overlay-load-reference';datumLabel.append(ref);}else datumLabel.append(datum);grid.append(datumLabel);
    if(['member','sleeper'].includes(e.target_type))addNumber('Station ratio (0–1)',e.station_ratio,v=>dirty.station_ratio=v,'overlay-load-station');
    ['X','Y','Z'].forEach((axis,i)=>addNumber(`Eccentricity ${axis} (m)`,e.eccentricity_xyz_m?.[i],v=>(dirty.eccentricity??={})[i]=v,'overlay-load-ecc-'+axis));
    for(const [caseName,components] of Object.entries(e.actions_by_case||{})){const caption=html('div',`Case ${caseName} · signed actions`);caption.className='wb-entity-case';grid.append(caption);for(const axis of axes)addNumber(`${axis} (${axis[0]==='F'?'kN':'kN·m'})`,components[axis],v=>{((dirty.actions??=Object.create(null))[caseName]??=Object.create(null))[axis]=v;},loadActionControl(caseName,axis));}
  }
  if(key==='supports'&&e.restraint_6dof?.length===6){['UX','UY','UZ','RX','RY','RZ'].forEach((axis,i)=>{const label=html('label',`${axis} fixed`);const c=html('input');c.type='checkbox';c.dataset.wb='overlay-restraint-'+axis;c.checked=e.restraint_6dof[i];c.addEventListener('change',()=>{(dirty.restraint??={})[i]=c.checked;});label.prepend(c);grid.append(label);});}
  if(key==='supports')for(const [i,dof]of ['UX','UY','UZ','RX','RY','RZ'].entries()){
    const value=e.spring_stiffness_6dof?.[dof];
    if(Number.isFinite(value)&&value>0)addNumber(dof+' declared spring · '+(i<3?'kN/m':'kN·m/rad')+' ('+(e.spring_directions?.[dof]??'bilateral')+')',value,v=>(dirty.springs??={})[dof]=v,'overlay-spring-'+dof);
  }
  box.append(grid);
  const hint=html('p','Explicit values only. Blank optional values stay unspecified; no resistance or stiffness is inferred. Apply invalidates results.');hint.className='muted';box.append(hint);
  if(showRelated&&['joint_ports','supports','foundations','sleepers'].includes(key)){const b=html('button',key==='joint_ports'?'Open connection checks':key==='supports'?'Open graphical baseplate detail':key==='foundations'?'Open foundation reinforcement':'Open sleeper restraints');b.type='button';b.className='secondary';b.onclick=()=>onRelated(key,e);box.append(b);}
  if(key==='interface_loads'&&generatedLoad(e)){for(const control of grid.querySelectorAll('input,select')){if(control.tagName==='INPUT')control.readOnly=true;else control.disabled=true;}box.append(html('p','Reviewed generated environmental action: inspect only. Review/remove the entire batch in Environmental loads.'));return true;}
  if(key!=='joint_ports'){const apply=html('button','Apply entity edits');apply.type='button';apply.onclick=()=>{try{if(numericInputs.some(input=>input.validity.badInput))throw Error('Correct the invalid numeric entry; it is not an explicit blank.');if(getModel()!==model)throw Error('Model changed; review the selected entity again.');if(!Object.keys(dirty.fields).length&&Object.keys(dirty).length===1){onStatus('No entity changes.');return;}onCommit(patchWorkbenchEntity(model,key,e.id,dirty),`edit_${key}`);onStatus('Entity updated; re-run analysis.');}catch(error){onStatus(error.message||String(error));}};box.append(apply);}
  return true;
}
