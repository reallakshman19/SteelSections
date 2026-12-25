import {createMemberLoad, MEMBER_LOAD_COMPONENTS as AXES} from './workbench-load-editor.mjs';

export const BULK_LOAD_COLUMNS = Object.freeze(['member_id','load_id','load_name','from_end','station_mm','interface_kind',
  'action_reference','ecc_x_mm','ecc_y_mm','ecc_z_mm','case',...AXES]);
const COMPONENT_COLUMNS = new Set(AXES);
const LIMIT = 5000;
const own = (o,k) => Object.hasOwn(o,k);
const keyset = new Set(BULK_LOAD_COLUMNS);
const err = (message) => { throw new Error(message); };

export function readDelimitedRecords(text, delimiter) {
  let quote=false, closed=false, cells=[], value='', rows=[], line=1, start=1;
  const cell=()=>{cells.push(value);value='';closed=false;};
  const record=()=>{cell();if(cells.some(x=>x.trim()!=='')) rows.push({line:start,cells});cells=[];};
  for (let i=0;i<text.length;i++) {
    const c=text[i], next=text[i+1];
    if (quote) {
      if (c==='"') {
        if(next==='"'){value+='"';i++;}else{quote=false;closed=true;}
      } else { value+=c;if(c==='\n')line++; }
      continue;
    }
    if (c===delimiter){cell();continue;}
    if (c==='\n'||c==='\r'){record();if(c==='\r'&&next==='\n')i++;start=++line;continue;}
    if (closed) err('Unexpected character after closing quote at line '+line+'.');
    if (c==='"') { if(value!=='')err('Quote must begin a cell at line '+line+'.'); quote=true; }
    else value+=c;
  }
  if(quote)err('Unclosed quoted field at line '+start+'.');
  if(value||cells.length||closed)record();
  return rows;
}

/** Require units/case/axis headers; never infer missing columns or actions. */
export function parseBulkLoadRegister(text) {
  if(typeof text!=='string'||!text.trim())err('Paste a header and at least one register row.');
  if(text.length>4000000)err('Paste is too large. Use smaller registers.');
  text=text.replace(/^\uFEFF/u,'');
  const attempts=[',','\t'].map(delimiter=>{
    try {
      const data=readDelimitedRecords(text,delimiter);
      const headers=data[0]?.cells.map(x=>x.trim())||[];
      return {delimiter,data,headers,valid:headers.length===BULK_LOAD_COLUMNS.length
        &&new Set(headers).size===headers.length&&headers.every(x=>keyset.has(x))};
    }catch(error){return {error,delimiter};}
  });
  const match=attempts.filter(x=>x.valid);
  if(match.length!==1){
    const first=text.split(/\r\n|\n|\r/u).find(x=>x.trim())||'';
    const expected=attempts[first.includes('\t')?1:0];
    if(expected.error)throw expected.error;
    err('Use the exact template headings once each (including station_mm, from_end, action_reference, offsets and signed FX…MZ). Unsupported or missing headers are not inferred.');
  }
  const {delimiter,data,headers}=match[0];
  if(data.length<2)err('No data rows found.');
  if(data.length>LIMIT+1)err('Use at most '+LIMIT+' data rows per register.');
  return {delimiter,rows:data.slice(1).map(({line,cells})=>({
    line,
    values:Object.fromEntries(headers.map((key,i)=>[key,cells[i]??''])),
    // Never silently discard extra fields. A short or overlong record is
    // held until the row editor explicitly re-confirms all named cells.
    shapeError:cells.length===headers.length?null:'Expected '+headers.length+' cells; received '+cells.length+'. Review and confirm the row.',
    unmapped:cells.slice(headers.length)
  }))};
}

function textField(x,what){
  if(typeof x!=='string'||!x.trim()||x!==x.trim()||/[\u0000-\u001f\u007f]/u.test(x))err(what+' must be exact nonempty text, without surrounding whitespace.');
  return x;
}
function rowDraft(row){
  const v=row.values;
  if(!v||Object.keys(v).some(key=>!keyset.has(key)))err('Unexpected register column.');
  for(const key of BULK_LOAD_COLUMNS)if(!own(v,key))err('Missing field '+key+'.');
  const c=textField(v.case,'Case name');
  const values=Object.fromEntries(AXES.filter(axis=>v[axis]!==''&&!(typeof v[axis]==='string'&&!v[axis].trim())).map(axis=>[axis,v[axis]]));
  return {id:textField(v.load_id,'Load ID'),label:v.load_name,end:v.from_end,station_mm:v.station_mm,
    interface_kind:v.interface_kind,action_reference:v.action_reference,eccentricity_xyz_mm:[v.ecc_x_mm,v.ecc_y_mm,v.ecc_z_mm],
    actions_by_case:Object.fromEntries([[c,values]])};
}
// Comparing canonical records allows 500 from i and 1500 from j on a 2m
// member to describe exactly the same point. Do not weld nearby stations.
const identity=(row)=>JSON.stringify([row.target_id,row.label,row.station_ratio,row.xyz_m,
  row.interface_kind,row.action_reference,row.eccentricity_xyz_m]);

/** Per-row and per-load transaction diagnostics; no input or model changes. */
export function validateBulkLoadRegister(model, rows) {
  if(!Array.isArray(rows)||rows.length>LIMIT)err('Invalid load register size.');
  const available=new Map(); const ambiguous=new Set();
  for(const member of model.members||[]){
    if(available.has(member.id))ambiguous.add(member.id);else available.set(member.id,member);
  }
  const existing=new Set([...(model.interface_loads||[]),...(model.member_line_loads||[])].map(r=>r.id));
  const groups=new Map();
  const out=rows.map((row,index)=>{
    const info={index,line:row.line??index+2,values:row.values,unmapped:row.unmapped||[],errors:[],warnings:[],preview:null,canonical:null};
    const id=row.values?.load_id;
    if(typeof id==='string'&&id.trim()!==''){
      if(!groups.has(id.trim()))groups.set(id.trim(),[]);
      groups.get(id.trim()).push(info);
    }
    try{
      if(row.shapeError)err(row.shapeError);
      const memberID=textField(row.values?.member_id,'Member ID');
      if(ambiguous.has(memberID))err('Ambiguous model member ID '+memberID+'.');
      const m=available.get(memberID);
      if(!m)err('No exact member ID '+memberID+'.');
      const draft=rowDraft(row);
      if(existing.has(draft.id))err('Load ID already exists in the model; choose a new ID or use the member editor.');
      // Use the same strict canonical authoring contract with only the
      // target member, rather than cloning the entire project per line.
      info.canonical=createMemberLoad({members:[m],interface_loads:[]},memberID,draft).interface_loads[0];
      info.preview=info.canonical.xyz_m;
    }catch(error){info.errors.push(error.message||String(error));}
    return info;
  });
  const comboFactors=Object.values(model.load_combinations||{}).flatMap(g=>Object.values(g||{}));
  const covered=comboFactors.length?new Set(comboFactors.flatMap(f=>Object.keys(f||{}).filter(k=>Number.isFinite(f[k])&&f[k]!==0))):new Set(['D','T','W','H','E']);
  for (const same of groups.values()) {
    // A named load is one physical target. An invalid linked line may not be
    // silently dropped before the user resolves or removes the conflict.
    const failGroup = message => same.forEach(info=>{if(!info.errors.includes(message))info.errors.push(message);});
    if(same.some(info=>info.errors.length)){if(same.length>1)failGroup('Another row with this load ID is invalid; review the whole load group.');continue;}
    const actual=same.map(info=>info.canonical);
    if(actual.some(r=>identity(r)!==identity(actual[0]))){failGroup('Ambiguous load ID: member, name, station, interface type, datum or offset differs within the group.');continue;}
    const byCase=new Map();
    for(let i=0;i<actual.length;i++){
      const [[name,components]]=Object.entries(actual[i].actions_by_case);
      const prior=byCase.get(name)||new Map();
      for(const [axis,n] of Object.entries(components)){
        if(prior.has(axis)){
          const {value}=prior.get(axis);
          failGroup(value===n?'Duplicate '+name+' '+axis+' component under this load ID.':'Conflicting '+name+' '+axis+' component under this load ID.');
        }else prior.set(axis,{value:n});
      }
      byCase.set(name,prior);
      if(!covered.has(name))same[i].warnings.push('Case '+name+' is not included in a nonzero combination.');
    }
  }
  return {rows:out,validIndices:out.filter(row=>!row.errors.length).map(row=>row.index),
    errors:out.filter(row=>row.errors.length).map(row=>({index:row.index,line:row.line,messages:row.errors}))};
}

/** Append only standalone valid selected records, atomically, in register order. */
export function applyBulkLoadRegister(model,rows,selectedIndices){
  if(!Array.isArray(selectedIndices)||!selectedIndices.length)err('Select at least one valid preview row to apply.');
  const selected=new Set(selectedIndices);
  if(selected.size!==selectedIndices.length||selectedIndices.some(x=>!Number.isInteger(x)||x<0||x>=rows.length))err('Invalid or duplicate row selection.');
  const checked=validateBulkLoadRegister(model,rows);
  const valid=new Set(checked.validIndices);
  if(selectedIndices.some(i=>!valid.has(i)))err('Selection includes a held row. Correct it, then validate again.');
  // Named physical load IDs are indivisible transactions: importing only
  // some explicitly supplied cases/components would create a misleading
  // incomplete load that can still produce a balanced frame solve.
  const selectedIds=new Set(checked.rows.filter(r=>selected.has(r.index)).map(r=>r.canonical.id));
  for(const row of checked.rows)if(row.canonical&&selectedIds.has(row.canonical.id)&&!selected.has(row.index))
    err("Select every valid row belonging to named load "+row.canonical.id+". Other independent load IDs may be applied separately.");
  const loads=new Map();
  for(const {index,canonical} of checked.rows){
    if(!selected.has(index))continue;
    const [[name,actions]]=Object.entries(canonical.actions_by_case);
    let state=loads.get(canonical.id);
    if(!state){state={...canonical,actions_by_case:Object.create(null)};loads.set(canonical.id,state);}
    if(!own(state.actions_by_case,name))state.actions_by_case[name]=Object.create(null);
    Object.assign(state.actions_by_case[name],actions);
  }
  const next=structuredClone(model);
  next.interface_loads=[...(next.interface_loads||[]),...structuredClone([...loads.values()])];
  return next;
}

export const BULK_LOAD_TEMPLATE = [BULK_LOAD_COLUMNS.join('\t'),
  'EXAMPLE_MEMBER\tPIPE-A\tPipe A operating\ti\t500\tshoe\tinterface\t0\t0\t0\tT\t\t-10\t\t\t\t',
  'EXAMPLE_MEMBER\tPIPE-B\tPipe B operating\ti\t1560\tshoe\ttarget\t0\t40\t0\tT\t\t-12\t\t\t\t'].join('\n')+'\n';
const caption = Object.freeze({member_id:'Member ID',load_id:'Load ID',load_name:'Load name',from_end:'From i or j',
  station_mm:'Station (mm)',interface_kind:'Interface type',action_reference:'Action reference',
  ecc_x_mm:'Offset X (mm)',ecc_y_mm:'Offset Y (mm)',ecc_z_mm:'Offset Z (mm)',case:'Case name',
  FX:'FX (kN)',FY:'FY (kN)',FZ:'FZ (kN)',MX:'MX (kN·m)',MY:'MY (kN·m)',MZ:'MZ (kN·m)'});

export function renderBulkLoadRegister(host,{model,getModel=()=>model,onCommit=()=>{},onStatus=()=>{},onSelect=()=>{}}){
  const doc=host.ownerDocument, win=doc.defaultView;
  const n=(tag,text,cls)=>{const x=doc.createElement(tag);if(text!==undefined)x.textContent=text;if(cls)x.className=cls;return x;};
  const box=n('section',undefined,'wb-bulk-load-register');
  const notice=n('p',undefined,'wb-bulk-load-status'); notice.setAttribute('role','status');
  const preview=n('div',undefined,'wb-bulk-load-preview');
  const editor=n('div',undefined,'wb-bulk-load-edit');
  const commitSummary=n('div',undefined,'wb-bulk-load-summary');
  const pasteLabel=n('label','Paste Excel TSV or CSV');
  const paste=n('textarea');paste.rows=5;paste.spellcheck=false;pasteLabel.append(paste);
  let rows=[], checked=null, sourceText='', baseModel=model, selected=new Set();
  function say(text){notice.textContent=text;onStatus(text);}
  const button=(text,fn)=>{const b=n('button',text,'secondary');b.type='button';b.onclick=fn;return b;};
  const confirmModel=()=>{if(getModel()!==baseModel)err('Model changed since preview; preview again before applying.');};
  function guarded(fn){return ()=>{try{fn();}catch(e){say(e.message||String(e));}};}
  const tabForSave=()=>{const a=n('a');const url=win.URL.createObjectURL(new win.Blob([BULK_LOAD_TEMPLATE],{type:'text/tab-separated-values;charset=utf-8'}));a.href=url;a.download='SteelSections-pipe-load-register-template.tsv';a.click();win.setTimeout(()=>win.URL.revokeObjectURL(url),1000);};
  function begin(){
    rows=[];checked=null;preview.replaceChildren();editor.replaceChildren();selected.clear();commitSummary.replaceChildren();
    rows=parseBulkLoadRegister(paste.value).rows;sourceText=paste.value;baseModel=getModel();refresh();
  }
  const invalidate=()=>{
    if(checked){checked=null;selected.clear();editor.replaceChildren();preview.replaceChildren();notice.textContent='Paste changed. Preview again to validate.';}
  };
  paste.addEventListener('input',invalidate);
  const copy=button('Copy TSV template',async()=>{try{await win.navigator.clipboard.writeText(BULK_LOAD_TEMPLATE);say('Copied template with two example rows. Replace EXAMPLE_MEMBER with an exact model member ID.');}catch{say('Clipboard unavailable; use Download TSV template.');}});
  box.append(n('h4','Pipe load register'),n('p','Paste the template with exact headers. Distances and global offsets are mm; signed actions are global kN / kN·m. Supply all three offsets (explicit zero is allowed). Existing load IDs are not overwritten. Selecting a row selects its complete named load, including all supplied cases and components. Independent valid loads may be applied separately.','muted'),
    copy,button('Download TSV template',tabForSave),pasteLabel,button('Preview register',guarded(begin)),notice,preview,editor,commitSummary);
  host.replaceChildren(box);
  function refresh() {
    checked=validateBulkLoadRegister(baseModel,rows);selected.clear();
    const table=n('table',undefined,'wb-bulk-load-table');
    const header=table.createTHead().insertRow();
    for(const text of ['Apply','Line','Member / Load','Station / Global XYZ (m)','Case actions','Review','Edit']){
      const h=n('th',text);h.scope='col';header.append(h);
    }
    const body=table.createTBody(), valid=new Set(checked.validIndices), boxes=[],groupById=new Map();
    for(const info of checked.rows)if(valid.has(info.index)){
      if(!groupById.has(info.canonical.id))groupById.set(info.canonical.id,[]);
      groupById.get(info.canonical.id).push(info.index);
    }
    const tally=n('output','0 rows / 0 named loads selected','wb-bulk-load-count');
    const apply=button('Apply selected valid rows',guarded(()=>{
      confirmModel(); if(paste.value!==sourceText)err('Paste changed. Preview again.');
      const ids=[...selected];const next=applyBulkLoadRegister(baseModel,rows,ids);
      const names=[...new Set(ids.map(i=>checked.rows[i].canonical.id))];
      const caseSummary=names.map(id=>id+': '+[...new Set(ids.filter(i=>checked.rows[i].canonical.id===id).flatMap(i=>Object.keys(checked.rows[i].canonical.actions_by_case)))].join('/')).join('; ');
      const warnings=[...new Set(ids.flatMap(i=>checked.rows[i].warnings))];
      if(onCommit(next,'bulk_create_member_loads')===false)err('The model did not accept these rows.');
      baseModel=getModel();preview.replaceChildren();editor.replaceChildren();checked=null;selected.clear();
      // Preserve unselected/held edited rows after a partial apply. Revalidate
      // them against the newly committed snapshot so a partial identity
      // never silently overwrites a load just created by this action.
      const applied=new Set(ids); rows=rows.filter((_,i)=>!applied.has(i));
      const change=n('p','Added '+names.length+' named load(s) from '+ids.length+' selected row(s) ('+caseSummary+'). Re-run analysis.');
      commitSummary.replaceChildren(change);
      for(const id of names)commitSummary.append(button('Locate load '+id,()=>onSelect(id)));
      if(rows.length)refresh();
      say(change.textContent+(rows.length?' '+rows.length+' unselected/held row(s) retained for review.':'')+(warnings.length?' '+warnings.join(' '):''));
    }));
    const count=()=>{const names=new Set([...selected].map(i=>checked.rows[i].canonical.id));tally.textContent=selected.size+' rows / '+names.size+' named loads selected';apply.disabled=!selected.size;};
    for(const info of checked.rows){
      const r=body.insertRow(),v=info.values;
      const pick=n('input');pick.type='checkbox';pick.disabled=!valid.has(info.index);
      pick.setAttribute('aria-label','Apply register line '+info.line);
      pick.onchange=()=>{const checkedValue=pick.checked;for(const i of groupById.get(info.canonical?.id)||[]){if(checkedValue)selected.add(i);else selected.delete(i);const box=boxes.find(([j])=>j===i)?.[1];if(box)box.checked=checkedValue;}count();};
      r.insertCell().append(pick);boxes.push([info.index,pick]);
      for (const text of [String(info.line),v.member_id+' / '+v.load_id,
        v.from_end+' + '+v.station_mm+' mm'+(info.preview?' → '+info.preview.map(x=>Number(x.toPrecision(10))).join(', '):''),
        v.case+' · '+AXES.filter(k=>v[k]!=='').map(k=>k+' '+v[k]).join(', '),
        info.errors.length?info.errors.join(' '):(info.warnings.join(' ')||'Valid')])r.insertCell().textContent=text;
      r.insertCell().append(button('Edit line '+info.line,()=>edit(info)));
    }
    const all=button('Select all valid rows',()=>{
      for(const [i,pick] of boxes)if(!pick.disabled){pick.checked=true;selected.add(i);}count();
    });
    const none=button('Clear row selection',()=>{for(const [,pick] of boxes)pick.checked=false;selected.clear();count();});
    preview.replaceChildren(n('p',valid.size+' valid · '+(rows.length-valid.size)+' held'),all,none,tally,table,apply);
    count();say('Preview ready. Review held rows, then select valid rows to add.');
  }
  function edit(info){
    const group=n('div',undefined,'wb-load-fields'), inputs=new Map();
    for(const key of BULK_LOAD_COLUMNS){
      const l=n('label',caption[key]), input=n('input');input.value=info.values[key]??'';
      if(COMPONENT_COLUMNS.has(key)||key.endsWith('_mm'))input.inputMode='decimal';
      inputs.set(key,input);l.append(input);group.append(l);
    }
    const apply=button('Validate edited row',guarded(()=>{
      confirmModel();rows=rows.map((row,i)=>i===info.index?{line:info.line,values:Object.fromEntries([...inputs].map(([k,x])=>[k,x.value]))}:row);
      editor.replaceChildren();refresh();
    }));
    editor.replaceChildren(n('h5','Edit register line '+info.line),
      n('p',[...info.errors,...(info.unmapped.length?['Unmapped extras (won’t be imported on confirm): '+JSON.stringify(info.unmapped)]:[])].join(' '),'muted'),
      group,apply,button('Remove row from preview',guarded(()=>{confirmModel();rows=rows.filter((_,i)=>i!==info.index);editor.replaceChildren();refresh();})),
      button('Cancel row edit',()=>editor.replaceChildren()));
    editor.scrollIntoView({block:'nearest'});
  }
  return true;
}
