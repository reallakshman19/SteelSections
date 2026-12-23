import {BUILD_PRESET_SCHEMA,BUILD_ANALYSIS_FIELDS,validateBuildPreset,loadBuildPresets,saveBuildPreset,planBuildCalculation,serializeBuildRows,isBlankBuildModel} from './workbench-build-calculate.mjs';
import {BULK_LOAD_COLUMNS,parseBulkLoadRegister} from './workbench-bulk-load-register.mjs';

const labels={member_id:'Shape member key',load_id:'Load ID',load_name:'Load name',from_end:'From end (i/j)',station_mm:'Station (mm)',interface_kind:'Interface type',action_reference:'Action reference',ecc_x_mm:'Offset X (mm)',ecc_y_mm:'Offset Y (mm)',ecc_z_mm:'Offset Z (mm)',case:'Case',FX:'FX (kN)',FY:'FY (kN)',FZ:'FZ (kN)',MX:'MX (kN·m)',MY:'MY (kN·m)',MZ:'MZ (kN·m)'};
const printable=v=>String(v??'');
export function mountBuildCalculationCard(host,{shape,catalogue,getModel,getShapeOptions,getCriteria,onCommit,onStatus=()=>{},isBusy=()=>false}){
 const doc=host.ownerDocument,win=doc.defaultView;
 const el=(tag,text,cls)=>{const n=doc.createElement(tag);if(text!==undefined)n.textContent=text;if(cls)n.className=cls;return n;};
 const control=(parent,label,tag='input')=>{const w=el('label',label),x=el(tag);x.setAttribute('aria-label',label);w.append(x);parent.append(w);return x;};
 const option=(v,l)=>{const o=el('option',l);o.value=v;return o;};
 const button=(label,fn)=>{const b=el('button',label);b.type='button';b.onclick=fn;return b;};
 const choose=(parent,label,choices,value='')=>{const x=control(parent,label,'select');x.append(...choices.map(([v,l])=>option(v,l)));x.value=value;return x;};
 const field=(parent,label,value='',type='text')=>{const x=control(parent,label);x.type=type;if(type==='number')x.step='any';x.value=printable(value);return x;};
 const message=el('p','Choose a calculation preset and enter actual loads.','wb-build-status');message.setAttribute('role','status');
 const summary=el('p','','wb-build-preset-summary');summary.setAttribute('data-wb-build','preset-summary');
 const selected=control(host,'Project calculation preset','select');
 let storage,presets=[],storageError='';
 try{storage=win.localStorage;presets=loadBuildPresets(storage);}
 catch(e){storageError='Local preset storage unavailable or invalid: '+(e.message||String(e));}
 const replaceOptions=(id='')=>{selected.replaceChildren(option('','Choose saved calculation preset'),...presets.map(r=>option(r.name,r.name)));selected.value=id;};
 replaceOptions();
 const editor=el('details',undefined,'wb-build-preset-editor');editor.append(el('summary','Create or edit calculation preset'));
 const editorGrid=el('div',undefined,'wb-build-grid');editor.append(editorGrid);
 const current=getModel(),name=field(editorGrid,'Preset name'),code=choose(editorGrid,'Preset design basis',[['BS5950_BS8110_LEGACY','BS 5950 / BS 8110'],['EUROCODE_EN1993_EN1992','EN 1993 / EN 1992']],current.code_basis),grade=choose(editorGrid,'Preset steel grade',[['S275','S275'],['S355','S355']],current.grade),
 method=choose(editorGrid,'Preset analysis method',[['linear','Linear elastic'],['p_delta','Second-order P-Delta']],current.metadata?.analysis_method==='p_delta'?'p_delta':'linear'),
 weight=choose(editorGrid,'Preset self-weight',[['','Choose explicit self-weight'],['yes','Include member self-weight (D and exact H if supplied)'],['no','Exclude self-weight']],''),props=Object.fromEntries(BUILD_ANALYSIS_FIELDS.map(([key,label])=>[key,field(editorGrid,'Preset '+label,current.analysis?.[key],'number')])),
 u=field(editorGrid,'Preset separate ULS factor','','number'),s=field(editorGrid,'Preset separate SLS factor','','number');
 editor.append(el('p','Each supplied case gets its own ULS and SLS check, using your explicit factors. With self-weight included, member weight is added to D (including any pasted D actions), and exact H when present. Custom case names do not imply H. These are not automatic code-prescribed combinations.','muted'));
 const fillPreset=v=>{name.value=v.name;code.value=v.code_basis;grade.value=v.grade;method.value=v.method;weight.value=v.include_self_weight?'yes':'no';for(const [k,x] of Object.entries(props))x.value=v.analysis[k];u.value=v.uls_factor;s.value=v.sls_factor;editor.open=true;};
 const presetStatus=el('p',storageError);presetStatus.setAttribute('role','status');
 const rawPreset=()=>({schema:BUILD_PRESET_SCHEMA,name:name.value.trim(),code_basis:code.value,grade:grade.value,method:method.value,include_self_weight:weight.value==='yes'?true:weight.value==='no'?false:null,
  analysis:Object.fromEntries(Object.entries(props).map(([k,x])=>[k,x.value])),uls_factor:u.value,sls_factor:s.value});
 function persist(replace=false){
  try{
   const v=validateBuildPreset(rawPreset());
   if(storageError||!storage)throw Error('Preset storage is unavailable. The model has not changed.');
   presets=saveBuildPreset(storage,v,{replace});replaceOptions(v.name);editor.open=false;presetStatus.textContent='Saved '+v.name+' locally. This preset is selected and visible; no model changes.';refresh();
  }catch(e){presetStatus.textContent=e.message||String(e);}
 }
 editor.append(button('Edit selected preset values',()=>{const v=presets.find(p=>p.name===selected.value);if(v)fillPreset(v);else presetStatus.textContent='Select a saved preset first.';}),
  button('Save new preset',()=>persist(false)),button('Replace named preset',()=>persist(true)),presetStatus);
 const memberKeys=el('p','Target member_key (use member_id column): '+shape.members.map(m=>m.id).join(' · '),'muted');
 const paste=control(host,'Paste actual load register (TSV or CSV)','textarea');paste.rows=4;paste.spellcheck=false;
 paste.placeholder=BULK_LOAD_COLUMNS.join('\t');
 const template=button('Copy load register headings',async()=>{try{await win.navigator.clipboard.writeText(BULK_LOAD_COLUMNS.join('\t')+'\n');message.textContent='Headings copied. Paste actual rows using the displayed shape keys.';}catch{message.textContent='Clipboard unavailable. The exact headers are shown in the paste placeholder.';}});
 const onlyLabel=el('label','No external loads (self-weight only) '),only=el('input');only.type='checkbox';only.setAttribute('aria-label','No external loads (self-weight only)');onlyLabel.append(only);
 const preview=el('div',undefined,'wb-build-preview'),edit=el('div',undefined,'wb-build-row-editor');
 let pending=null,baseRef=null,signature=null,timer=null,live=true;
 const build=button('Build & Calculate',()=>{
  if(!live||isBusy())return;
  try{
   const now=getInput();
   if(!pending?.ready||baseRef!==now.model||signature!==now.signature){refresh();message.textContent+=' Review the updated preview, then click Build & Calculate.';return;}
   // Rebuild from exact reviewed inputs, and only commit once. No model edits
   // while generating, mapping, editing or checking candidates.
   const next=planBuildCalculation(now);
   if(!next.ready)throw Error('Invalid named load group; review the complete register.');
   if(isBusy())throw Error('Finish or cancel the current analysis first.');
   onCommit(next);pending=null;signature=null;build.disabled=true;message.textContent='Model committed atomically; calculating exact visible inputs.';
  }catch(e){message.textContent=e.message||String(e);}
 });
 build.className='wb-build-primary';build.disabled=true;
 // Preserve requested layout: card is inside the selected quick shape panel.
 host.replaceChildren(el('h4','Build & Calculate'),selected.parentElement,summary,editor,memberKeys,template,paste.parentElement,onlyLabel,message,preview,edit,build);
 function getInput(){
  const model=getModel(),opts=getShapeOptions(),p=presets.find(r=>r.name===selected.value);
  const criteriaSnapshot=getCriteria?.();
  const v={model,catalogue,shapeOptions:opts,registerText:paste.value,preset:p,allowSelfWeightOnly:only.checked,criteriaSnapshot};
  // The generated shape options include base model; use object identity
  // separately so JSON signature contains decisions and exact paste, not
  // redundant mutable project metadata.
  const {baseModel,...inputs}=opts;
  v.signature=JSON.stringify([inputs,paste.value,p,only.checked,criteriaSnapshot]);
  return v;
 }
 function showPreset(){
  const p=presets.find(x=>x.name===selected.value);
  summary.textContent=p? p.name+' · '+p.code_basis+' · '+p.grade+' · '+p.method+' · '+(p.include_self_weight?'member self-weight D + exact H if supplied':'no self-weight')+' · E '+p.analysis.elastic_modulus_mpa+' MPa · ν '+p.analysis.poisson_ratio+' · g '+p.analysis.gravity_m_s2+' · L/δ '+p.analysis.cantilever_deflection_ratio+'/'+p.analysis.portal_deflection_ratio+' · each case ULS ×'+p.uls_factor+', SLS ×'+p.sls_factor : 'No preset selected. Select or save an explicit, editable project basis.';
 }
 function editRow(info,row){
  const grid=el('div',undefined,'wb-build-grid');const inputs=new Map();
  for(const k of BULK_LOAD_COLUMNS){
   if(k==='member_id'){
    const available=shape.members.map(m=>[m.id,m.id]);
    if(row.values[k]&&!available.some(([x])=>x===row.values[k]))available.unshift([row.values[k],'Unmapped: '+row.values[k]]);
    inputs.set(k,choose(grid,'Edit '+labels[k],[['','Choose member'],...available],row.values[k]));
   }else inputs.set(k,field(grid,'Edit '+labels[k],row.values[k]??''));
  }
  const action=button('Confirm edited row',()=>{
   try{
    const rows=parseBulkLoadRegister(paste.value).rows;
    if(!rows[info.index]||rows[info.index].line!==row.line||JSON.stringify(rows[info.index].values)!==JSON.stringify(row.values))throw Error('Paste changed; reopen the row before editing.');
    rows[info.index]={line:row.line,values:Object.fromEntries([...inputs].map(([k,x])=>[k,x.value]))};
    paste.value=serializeBuildRows(rows);edit.replaceChildren();refresh();
   }catch(e){message.textContent=e.message||String(e);}
  });
  edit.replaceChildren(el('h5','Edit source line '+row.line),el('p',row.shapeError?'Confirming explicitly supplies every named field and removes any unsupported extra cells.':'Original named load groups are revalidated in full.'),grid,action,button('Cancel row editing',()=>edit.replaceChildren()));
 }
 function draw(p){
  const table=el('table',undefined,'wb-build-table'),top=table.createTHead().insertRow();
  for(const k of ['Line','Member key → ID','Load / case','Station / global XYZ (m)','Actual signed actions','Review','Edit'])top.append(el('th',k));
  const body=table.createTBody();
  p.checked.rows.forEach((info,i)=>{const r=body.insertRow(),source=p.rawRows[i],v=source.values;
   for(const x of [source.line,v.member_id+' → '+p.mapped[i].values.member_id,v.load_id+' / '+v.case,v.from_end+' + '+v.station_mm+' mm'+(info.preview?' → '+info.preview.map(x=>Number(x.toPrecision(8))).join(', '):''),BULK_LOAD_COLUMNS.slice(11).filter(k=>v[k]!=='').map(k=>k+' '+v[k]).join(' '),info.errors.join(' ')||'Valid'])r.insertCell().textContent=printable(x);
   r.insertCell().append(button('Edit line '+source.line,()=>editRow(info,source)));
  });
  const div=el('div',undefined,'wb-build-scroll');div.append(table);preview.replaceChildren(el('p',p.checked.validIndices.length+' valid · '+p.checked.errors.length+' held · '+p.rawRows.length+' actual rows.'),div);
  if(p.ready){
   // Draw from the same canonical staged geometry, without assigning it to
   // the live canvas/store or enabling interaction with nonexistent entities.
   const ns='http://www.w3.org/2000/svg',svg=doc.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 300 100');svg.setAttribute('role','img');svg.setAttribute('aria-label','Uncommitted support geometry preview');svg.classList.add('wb-build-geometry');
   const project=([x,y,z])=>[x-.65*z,-y+.35*x+.25*z];
   const pts=p.model.joint_ports.map(x=>project(x.xyz_m));
   const min=[Math.min(...pts.map(v=>v[0])),Math.min(...pts.map(v=>v[1]))],max=[Math.max(...pts.map(v=>v[0])),Math.max(...pts.map(v=>v[1]))];
   const scale=Math.min(268/Math.max(max[0]-min[0],1e-6),72/Math.max(max[1]-min[1],1e-6));
   const screen=point=>project(point).map((v,i)=>(v-(max[i]+min[i])/2)*scale+[150,48][i]);
   const add=(tag,attrs)=>{const n=doc.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));svg.append(n);return n;};
   for(const m of p.model.members){const [a,b]=['i','j'].map(e=>screen(['x','y','z'].map(k=>m[k+e+'_m'])));const line=add('line',{x1:a[0],y1:a[1],x2:b[0],y2:b[1],stroke:'#235b86','stroke-width':2.5});const title=doc.createElementNS(ns,'title');title.textContent=m.id+' · '+m.section;line.append(title);}
   for(const s of p.model.supports){const [x,y]=screen(s.xyz_m);add('rect',{x:x-3,y:y-3,width:6,height:6,fill:'#174662'});}
   for(const l of p.model.interface_loads){const [x,y]=screen(l.xyz_m);const point=add('circle',{cx:x,cy:y,r:3.2,fill:'#a24d12'});const title=doc.createElementNS(ns,'title');title.textContent=l.label+' · '+Object.keys(l.actions_by_case).join(', ');point.append(title);}
   preview.append(el('p','Uncommitted analytical geometry · ■ host · ● load station.'),svg,el('p',p.memberIds.length+' generated members; '+p.model.supports.length+' explicit supports; '+p.model.interface_loads.length+' physical loads; '+p.cases.length+' independent cases, '+(p.cases.length*2)+' combinations. '+p.preset.combination_policy+'.'),el('p',p.cases.map(k=>'ULS_'+k+' ×'+p.preset.uls_factor+' / SLS_'+k+' ×'+p.preset.sls_factor).join(' · ')),el('p',p.preset.include_self_weight?'Calculated member self-weight: '+(p.cases.includes('H')?'D and exact H (hydrotest)':'D only')+(p.rawRows.some(r=>r.values.case==='D')?'; pasted D actions retained and added separately.':'.'):'Calculated member self-weight excluded.'),el('p','Site connections and capacity not evaluated by the quick-shape authoring.','muted'));
  }
 }
 function refresh(){
  if(!live)return;win.clearTimeout(timer);pending=null;signature=null;build.disabled=true;preview.replaceChildren();edit.replaceChildren();showPreset();
  try{
   if(!isBlankBuildModel(getModel()))throw Error('Build & Calculate is for a blank support. Use the regular Quick Shape editor to append geometry.');
   const next=getInput(),plan=planBuildCalculation(next);pending=plan;baseRef=next.model;signature=next.signature;draw(plan);
   if(plan.ready){build.disabled=false;message.textContent='Ready — '+plan.rawRows.length+' actual rows mapped. Review geometry, signed actions and preset; one transaction creates and calculates.';}
   else message.textContent='Held — correct the load rows; no model data changed.';
  }catch(e){message.textContent=e.message||String(e);}
 }
 function schedule(){if(!live)return;pending=null;signature=null;build.disabled=true;win.clearTimeout(timer);timer=win.setTimeout(refresh,120);}
 paste.addEventListener('input',schedule);selected.addEventListener('change',refresh);only.addEventListener('change',refresh);
 refresh();
 return {refresh:schedule,dispose:()=>{live=false;win.clearTimeout(timer);}};
}
