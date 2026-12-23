// Explicit member actions over the canonical workbench-v2 model.
// UI input uses local mm from an identified member end, global mm for offsets,
// and signed global kN/kN·m actions. Persist only canonical ratio/metres.
export const MEMBER_LOAD_COMPONENTS = Object.freeze(['FX', 'FY', 'FZ', 'MX', 'MY', 'MZ']);
const KINDS = ['shoe', 'guide', 'stop', 'anchor'];
const REFERENCES = ['target', 'interface'];
const LEGACY_CASES = ['D', 'T', 'W', 'H', 'E'];
const DRAFT_KEYS = ['id', 'label', 'end', 'station_mm', 'interface_kind', 'action_reference',
  'eccentricity_xyz_mm', 'actions_by_case'];
const own = (object, key) => Object.hasOwn(object, key);
const obj = (v) => !!v && typeof v === 'object' && [Object.prototype, null].includes(Object.getPrototypeOf(v));
const fail = (message) => { throw new Error(message); };

function label(v, what) {
  if (typeof v !== 'string' || !v.trim() || v.trim() !== v || /[\u0000-\u001f\u007f]/u.test(v)) {
    fail(what + ' must be nonempty text without surrounding whitespace or control characters.');
  }
  return v;
}
function number(v, what) {
  if (typeof v === 'string' && /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/u.test(v.trim())) {
    const raw = v.trim(); v = Number(raw);
    if (v === 0 && /[1-9]/u.test(raw.split(/[eE]/u)[0])) fail(what + ' is too small to represent without becoming zero.');
  }
  if (typeof v !== 'number' || !Number.isFinite(v)) fail(what + ' must be an explicit finite number.');
  return v === 0 ? 0 : v;
}
const memberOf = (model, id) => (model.members || []).find(row => row.id === id) || fail('Member no longer exists: ' + id);
const memberLoad = (model, memberID, id) => (model.interface_loads || []).find(
  row => row.target_type === 'member' && row.target_id === memberID && row.id === id
) || fail('Load ' + id + ' is no longer attached to selected member ' + memberID + '.');

function geometry(member) {
  const a = [member.xi_m, member.yi_m, member.zi_m], b = [member.xj_m, member.yj_m, member.zj_m];
  if (!a.concat(b).every(Number.isFinite)) fail('Member endpoints must be finite XYZ coordinates.');
  const delta = b.map((value, i) => value - a[i]);
  const length_mm = Math.hypot(...delta) * 1000;
  if (!Number.isFinite(length_mm) || length_mm <= 0) fail('The selected member has no usable length.');
  return { a, b, delta, length_mm };
}

/** Compute global target XYZ, not eccentric action point, from signed local station basis. */
export function memberStation(member, end, stationMM) {
  if (end !== 'i' && end !== 'j') fail('Select i-end or j-end as the measurement origin.');
  const { a, b, delta, length_mm } = geometry(member);
  let station_mm = number(stationMM, 'Station (mm)');
  // A decimal endpoint can exceed the floating point length by a few ULPs
  // after subtracting nonzero global coordinates. Only normalize numerical
  // endpoint roundoff, with a sub-nanometre absolute cap; no physical overrun.
  const endpointRoundoff = Math.min(1e-7, 8*Number.EPSILON*Math.max(length_mm, ...a.map(x=>Math.abs(x)*1000), ...b.map(x=>Math.abs(x)*1000)));
  if (station_mm > 0 && Math.abs(station_mm-length_mm) <= endpointRoundoff) station_mm=length_mm;
  if (station_mm < 0 || station_mm > length_mm) fail('Station outside the selected member (0 to ' + Number(length_mm.toPrecision(12)) + ' mm).');
  const ratio = end === 'i' ? station_mm / length_mm : (length_mm - station_mm) / length_mm;
  const xyz_m = ratio === 0 ? [...a] : ratio === 1 ? [...b] : a.map((x, i) => x + delta[i] * ratio);
  return { station_ratio: ratio, xyz_m, length_mm };
}

function cases(v) {
  if (!obj(v) || !Object.keys(v).length) fail('Supply at least one named load case and action.');
  return Object.fromEntries(Object.entries(v).map(([name, values]) => {
    label(name, 'Case name');
    if (!obj(values) || !Object.keys(values).length) fail('Supply an explicit signed action for case ' + name + '.');
    return [name, Object.fromEntries(Object.entries(values).map(([key, value]) => {
      if (!MEMBER_LOAD_COMPONENTS.includes(key)) fail('Unsupported action component: ' + key);
      return [key, number(value, name + ' ' + key)];
    }))];
  }));
}

function canonical(member, draft, old = null) {
  if (!obj(draft)) fail('Load draft must be a structured record.');
  for (const key of Object.keys(draft)) if (!DRAFT_KEYS.includes(key)) fail('Unsupported member-load field: ' + key);
  const id = label(old ? old.id : draft.id, 'Load ID');
  if (old && own(draft, 'id') && draft.id !== id) fail('Load ID is immutable; duplicate to use a new ID.');
  const shownName = label(draft.label, 'Load name');
  let { station_ratio, xyz_m, length_mm } = memberStation(member, draft.end, draft.station_mm);
  // The canonical ratio is authoritative. A name/action-only edit must not
  // perturb it through a multiply/divide round trip in editable millimetres.
  if (old && Number.isFinite(old.station_ratio)
      && number(draft.station_mm, 'Station (mm)') === (draft.end==='i' ? old.station_ratio : (1-old.station_ratio))*length_mm) {
    station_ratio = old.station_ratio;
    const {a,b,delta} = geometry(member);
    xyz_m = station_ratio === 0 ? [...a] : station_ratio === 1 ? [...b] : a.map((x,i)=>x+delta[i]*station_ratio);
  }
  if (!KINDS.includes(draft.interface_kind)) fail('Select an interface type.');
  if (!REFERENCES.includes(draft.action_reference)) fail('Select the action reference datum explicitly.');
  if (!Array.isArray(draft.eccentricity_xyz_mm) || draft.eccentricity_xyz_mm.length !== 3
      || ![0, 1, 2].every(i => own(draft.eccentricity_xyz_mm, i))) fail('Supply all three XYZ eccentricities explicitly (use 0 where applicable).');
  const eccentricity_xyz_m = draft.eccentricity_xyz_mm.map((x, i) => number(x, 'Eccentricity ' + 'XYZ'[i]) / 1000);
  if (eccentricity_xyz_m.some((x, i) => x === 0 && number(draft.eccentricity_xyz_mm[i], 'Eccentricity') !== 0)) fail('An eccentricity is too small to represent in metres.');
  return {...(old ? structuredClone(old) : {}), id, label: shownName, target_type: 'member', target_id: member.id,
    xyz_m, station_ratio, interface_kind: draft.interface_kind, action_reference: draft.action_reference,
    eccentricity_xyz_m, actions_by_case: cases(draft.actions_by_case)};
}

function assertUnique(model, id) {
  if ((model.interface_loads || []).some(l => l.id === id)) fail('Load ID already exists: ' + id);
}
function preservedCases(model, nextRows, old) {
  // A canonical custom case exists only while any interface declares it.
  // Never silently remove the last declaration for a case a combination names.
  for (const name of Object.keys(old.actions_by_case || {})) {
    if (LEGACY_CASES.includes(name) || nextRows.some(row => own(row.actions_by_case || {}, name))) continue;
    const uses = Object.values(model.load_combinations || {}).flatMap(group =>
      Object.entries(group || {}).filter(([, factors]) => own(factors || {}, name)).map(([combo]) => combo));
    if (uses.length) fail('Case ' + name + ' is still referenced by ' + uses.join(', ') + '; change those combinations first.');
  }
}
function withRows(model, rows) {
  const next = structuredClone(model);
  next.interface_loads = structuredClone(rows);
  return next;
}

/** All mutations return a clone and throw before commit. Only the named load changes. */
export function createMemberLoad(model, memberID, draft) {
  const row = canonical(memberOf(model, memberID), draft);
  assertUnique(model, row.id);
  return withRows(model, [...(model.interface_loads || []), row]);
}
export function editMemberLoad(model, memberID, id, draft) {
  const old = memberLoad(model, memberID, id);
  const row = canonical(memberOf(model, memberID), draft, old);
  const next = model.interface_loads.map(item => item === old ? row : item);
  preservedCases(model, next, old);
  return withRows(model, next);
}
export function memberLoadDraft(model, memberID, id, end = 'i') {
  const row = memberLoad(model, memberID, id);
  const {length_mm} = geometry(memberOf(model, memberID));
  if (!['i', 'j'].includes(end)) fail('Invalid measurement origin.');
  const ratio = row.station_ratio;
  const offset = row.eccentricity_xyz_m;
  return {id: row.id, label: row.label, end,
    station_mm: Number.isFinite(ratio) ? (end === 'i' ? ratio : (1 - ratio)) * length_mm : '',
    interface_kind: row.interface_kind ?? '', action_reference: row.action_reference ?? '',
    eccentricity_xyz_mm: [0,1,2].map(i => Number.isFinite(offset?.[i]) ? offset[i] * 1000 : ''),
    actions_by_case: structuredClone(row.actions_by_case || {})};
}
export function duplicateMemberLoad(model, memberID, id, draft) {
  const old = memberLoad(model, memberID, id);
  const newRow = canonical(memberOf(model, memberID), draft);
  assertUnique(model, newRow.id);
  // Preserve a previously supplied friction value; never invent a new one.
  if (own(old, 'friction_mu')) newRow.friction_mu = old.friction_mu;
  return withRows(model, [...model.interface_loads, newRow]);
}
export function deleteMemberLoad(model, memberID, id) {
  memberOf(model, memberID);
  const old = memberLoad(model, memberID, id);
  const next = model.interface_loads.filter(row => row !== old);
  preservedCases(model, next, old);
  return withRows(model, next);
}

const el = (doc, tag, text, cls) => {
  const node = doc.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
};
const fm = (n) => Number.isFinite(n) ? String(Number(n.toPrecision(11))) : '—';
const xyz = (v) => Array.isArray(v) ? v.map(fm).join(', ') : '—';

/**
 * Render into a dedicated inspector host. model/getModel must share the same
 * snapshot identity until the next store edit. onCommit(nextModel, reason)
 * owns the store transaction/invalidation; onSelect(loadID) locates a load.
 */
export function renderMemberLoadEditor(host, {model, member, getModel=()=>model,
  onCommit=()=>{}, onStatus=()=>{}, onSelect=()=>{}, initialStationMm=undefined}) {
  const doc = host.ownerDocument;
  const memberID = typeof member === 'string' ? member : member?.id;
  const found = (model?.members || []).find(m => m.id === memberID);
  if (!found) { host.replaceChildren(); return false; }
  const box = el(doc, 'section', undefined, 'wb-load-editor');
  const title = el(doc, 'h4', 'Member loads · ' + memberID);
  const help = el(doc, 'p', 'Station is measured along this member, not a global coordinate. Blank action components are not supplied. Saved changes invalidate current analysis.', 'muted');
  const editor = el(doc, 'div', undefined, 'wb-load-form');
  const status = el(doc, 'p', undefined, 'wb-load-status');
  status.setAttribute('role', 'status');
  const say = (text) => { status.textContent = text; onStatus(text); };
  const btn = (text, action, cls='secondary') => {
    const b = el(doc, 'button', text, cls); b.type='button'; b.addEventListener('click', action); return b;
  };
  const fresh = () => { if (getModel() !== model) fail('Model changed; reopen this member load editor before applying.'); };
  const commit = (next, reason, message) => {
    if (onCommit(next, reason) === false) fail('The model did not accept this load change.');
    editor.replaceChildren(); say(message + ' Re-run analysis.');
  };
  const safe = (f) => () => { try { f(); } catch (e) { say(e.message || String(e)); } };
  let g;
  try { g = geometry(found); }
  catch (error) { box.append(title,el(doc,'p',error.message));host.replaceChildren(box);return true; }
  const bounds = el(doc, 'p', 'Length ' + fm(g.length_mm) + ' mm · i XYZ (' + xyz(g.a)
    + ') m · j XYZ (' + xyz(g.b) + ') m', 'muted');
  const table = el(doc, 'table', undefined, 'wb-load-table');
  const header = table.createTHead().insertRow();
  for (const text of ['Load / ID','From i (mm)','Cases','Actions']) {
    const cell=el(doc,'th',text);cell.scope='col';header.append(cell);
  }
  const body = table.createTBody();
  const loads = (model.interface_loads || []).filter(l => l.target_type==='member' && l.target_id === memberID);
  if (!loads.length) { const empty = body.insertRow().insertCell(); empty.colSpan=4; empty.textContent='No loads on this member.'; }
  for (const load of loads) {
    const row = body.insertRow();
    row.insertCell().textContent=load.label+' · '+load.id;
    const stationCell=row.insertCell();stationCell.textContent=fm(load.station_ratio==null?NaN:load.station_ratio*g.length_mm);
    stationCell.title='Target XYZ ('+xyz(load.xyz_m)+') m';
    row.insertCell().textContent=Object.keys(load.actions_by_case||{}).join(', ')||'None';
    const cell=row.insertCell(),buttons=el(doc,'div',undefined,'wb-load-actions');cell.append(buttons);
    for (const [name, action] of [
      ['Edit', safe(() => { fresh(); buildForm('edit',load.id); })],
      ['Duplicate', safe(() => { fresh(); buildForm('duplicate',load.id); })],
      ['Delete', safe(() => { fresh(); askDelete(load); })],
      ['Locate', () => onSelect(load.id)]
    ]) {
      const b=btn(name,action); b.setAttribute('aria-label', name+' load '+load.id); buttons.append(b);
    }
  }
  const tableWrap=el(doc,'div',undefined,'wb-load-table-scroll');tableWrap.append(table);
  box.append(title,help,bounds,tableWrap,btn('Add member load',safe(() => { fresh(); buildForm('add'); })),editor,status);
  host.replaceChildren(box);
  const suggestedId=()=>{const used=new Set((model.interface_loads||[]).map(l=>l.id));let i=1;while(used.has('PL-'+i))i++;return 'PL-'+i;};
  // Visible, editable drafting conveniences only. These do not alter solver
  // defaults or apply any action until the user saves a signed value.
  const defaultDraft = () => ({id:suggestedId(),label:'Point load',end:'i',station_mm:'',interface_kind:'shoe',
    action_reference:'target', eccentricity_xyz_mm:['0','0','0'],actions_by_case:{D:{}}});
  function askDelete(load) {
    const confirm = el(doc,'div',undefined,'wb-load-actions');
    confirm.append(el(doc,'p','Delete load '+load.id+'? Other loads, even at the same station, are unchanged.'),
      btn('Delete '+load.id, safe(() => {
        fresh(); commit(deleteMemberLoad(model,memberID,load.id),'delete_member_load','Deleted load '+load.id+'.');
      })),btn('Cancel',() => editor.replaceChildren()));
    editor.replaceChildren(confirm);
  }
  function buildForm(mode, originalID, initialDraft) {
    const d = mode==='add' ? (initialDraft??defaultDraft()) : memberLoadDraft(model,memberID,originalID);
    if(mode==='add'&&!initialDraft&&Number.isFinite(initialStationMm))d.station_mm=String(initialStationMm);
    if (mode==='duplicate') { d.id=suggestedId(); d.label+=' (copy)'; }
    const heading = {add:'Add member load', edit:'Edit member load '+originalID, duplicate:'Duplicate '+originalID+' as a new applied load'}[mode];
    const fields = el(doc,'div',undefined,'wb-load-fields');
    const field = (target, name, value, spec = {}) => {
      const wrap = el(doc,'label',name);
      const input = el(doc,spec.options?'select':'input');
      if (spec.options) for (const [v, caption] of spec.options) {
        const option = el(doc,'option',caption); option.value=v; input.append(option);
      }
      if (spec.numeric) input.inputMode='decimal';
      input.value = value == null ? '' : String(value);
      if (spec.readOnly) input.readOnly = true;
      wrap.append(input); target.append(wrap); return input;
    };
    const id = field(fields,'Load ID',d.id,{readOnly:mode==='edit'});
    const name = field(fields,'Load name',d.label);
    const end = field(fields,'Measure from',d.end,{options:[['i','i-end'],['j','j-end']]});
    const station = field(fields,'Station (mm)',d.station_mm,{numeric:true});
    const preview = el(doc,'output','', 'wb-load-position'); preview.setAttribute('aria-live','polite');
    const show = () => {
      try { preview.textContent = 'Target XYZ ('+xyz(memberStation(found,end.value,station.value).xyz_m)+') m'; }
      catch (error) { preview.textContent = station.value ? error.message : 'Target XYZ · enter a local station.'; }
    };
    let previousEnd = end.value;
    end.addEventListener('change',() => {
      // Changing only the dimension origin retains the physical point when valid.
      try { const old = memberStation(found,previousEnd,station.value); station.value = String(old.length_mm-number(station.value,'Station')); }
      catch { /* invalid/blank input stays invalid so the user can correct it */ }
      previousEnd=end.value;show();
    });
    station.addEventListener('input',show);show();
    const kind = field(fields,'Interface type',d.interface_kind,{options:[['','Select type'],...KINDS.map(k=>[k,k])]});
    const reference = field(fields,'Action reference',d.action_reference,{options:[
      ['','Select datum'],['target','Target (already transported)'],['interface','Interface (transport eccentricity × force)']]});
    const ecc = d.eccentricity_xyz_mm.map((v,i)=>field(fields,'Eccentricity '+'XYZ'[i]+' (mm)',v,{numeric:true}));
    const noOffset = btn('Set all offsets to zero',() => ecc.forEach(input => input.value='0'));
    const datumNote=el(doc,'p','Offsets are global XYZ from the analytical target; for an actual flange load choose Interface and supply the physical eccentricity. The target option assumes moments are already transported.','muted');
    const actual=el(doc,'output','','wb-load-position');
    const showActual=()=>{try{const x=memberStation(found,end.value,station.value).xyz_m.map((v,i)=>v+number(ecc[i].value,'Offset')/1000);actual.textContent=reference.value==='interface'?'Actual action XYZ ('+xyz(x)+') m':'Actions shown at analytical target; no added offset moment.';}catch{actual.textContent='Enter the station and all three offset components to preview the action point.';}};
    for(const input of [station,end,reference,...ecc])input.addEventListener(input===end||input===reference?'change':'input',showActual);
    noOffset.addEventListener('click',showActual);showActual();
    const physicalPoint=el(doc,'details');physicalPoint.append(el(doc,'summary','Physical flange / load point (optional)'));
    physicalPoint.append(el(doc,'p','Enter measured global XYZ in mm at the actual point of application. This calculates the offset from the analytical station and selects raw interface actions. The section and load height remain distinct.','muted'));
    const pointFields=el(doc,'div',undefined,'wb-load-fields');
    const physical=['X','Y','Z'].map(axis=>field(pointFields,'Physical '+axis+' (mm)','',{numeric:true}));
    const adoptPoint=btn('Use physical action point',safe(()=>{
      const target=memberStation(found,end.value,station.value).xyz_m;
      const offset=physical.map((input,i)=>number(input.value,'Physical '+'XYZ'[i])-target[i]*1000);
      if(!offset.every(Number.isFinite))fail('Physical action offset out of range.');
      ecc.forEach((input,i)=>input.value=String(offset[i]));reference.value='interface';showActual();say('Physical load point set in this draft. Apply member load to commit.');
    }));
    physicalPoint.append(pointFields,adoptPoint);

    const actionList = el(doc,'div',undefined,'wb-load-case-list');
    const entries = new Map();
    const addCase = (caseName='', components={}) => {
      const group = el(doc,'fieldset',undefined,'wb-load-case');
      group.append(el(doc,'legend','Signed global case actions'));
      const caseInput = field(group,'Case name',caseName);
      const comps = Object.create(null);
      for (const axis of [...new Set([...MEMBER_LOAD_COMPONENTS, ...Object.keys(components)])]) {
        comps[axis] = field(group,axis+' ('+(axis.startsWith('F')?'kN':'kN·m')+')',components[axis],{numeric:true});
      }
      group.append(btn('Remove case',() => { entries.delete(group); group.remove(); }));
      entries.set(group,{caseInput,comps}); actionList.append(group);
    };
    const draftCases = Object.entries(d.actions_by_case);
    if (draftCases.length) for (const [caseName,components] of draftCases) addCase(caseName,components);
    else addCase();
    const add = btn('Add load case',() => addCase());
    const save = btn(mode==='duplicate'?'Save duplicate load':'Apply member load',safe(() => {
      fresh();
      const map = Object.create(null);
      for (const {caseInput,comps} of entries.values()) {
        const cname = label(caseInput.value,'Case name');
        if (own(map,cname)) fail('Case '+cname+' is repeated; enter one row per case.');
        map[cname]=Object.fromEntries(Object.entries(comps).filter(([,input])=>input.value.trim()!=='')
          .map(([key,input])=>[key,input.value]));
      }
      const draft = {id:id.value,label:name.value,end:end.value,station_mm:station.value,
        interface_kind:kind.value,action_reference:reference.value,
        eccentricity_xyz_mm:ecc.map(input=>input.value),actions_by_case:map};
      const ops = {add:()=>createMemberLoad(model,memberID,draft),edit:()=>editMemberLoad(model,memberID,originalID,draft),
        duplicate:()=>duplicateMemberLoad(model,memberID,originalID,draft)};
      const uncombined = Object.keys(map).filter(c=>{
        const regs=Object.values(model.load_combinations||{}).flatMap(group=>Object.values(group||{}));
        return regs.length?!regs.some(f=>Number.isFinite(f?.[c])&&f[c]!==0):!LEGACY_CASES.includes(c);
      });
      commit(ops[mode](),mode+'_member_load','Saved load '+draft.id+'.'+(uncombined.length
        ? ' Not included in a nonzero combination: '+uncombined.join(', ')+'. Review load combinations.' : ''));
    }),'');
    editor.replaceChildren(el(doc,'h5',heading),fields,preview,datumNote,actual,noOffset,physicalPoint,
      el(doc,'p','Actions use global axes. Supply at least one signed component per case; use an explicit 0 when intentionally zero. Check that named cases appear in the intended combinations.','muted'),
      actionList,add,save,btn('Cancel',() => editor.replaceChildren()));
  }
  function buildQuickForm(){
    const d=defaultDraft(),wrap=el(doc,"div",undefined,"wb-load-fields");
    const field=(name,value)=>{const l=el(doc,"label",name),i=el(doc,"input");i.value=value??"";l.append(i);wrap.append(l);return i;};
    const name=field("Load name",d.label),station=field("Station (mm)",String(initialStationMm)),caseName=field("Case name","D");
    const forces={};for(const axis of ["FX","FY","FZ"])forces[axis]=field(axis+" (kN)","");
    const snapshot=()=>({...d,label:name.value,station_mm:station.value,actions_by_case:{[caseName.value]:Object.fromEntries(Object.entries(forces).filter(([,i])=>i.value.trim()!=="").map(([k,i])=>[k,i.value]))}});
    const save=btn("Apply member load",safe(()=>{fresh();const draft=snapshot();commit(createMemberLoad(model,memberID,draft),"add_member_load","Saved load "+draft.id+".");}),"");
    const adv=btn("Advanced actions / offsets",()=>buildForm("add",null,snapshot()));
    editor.replaceChildren(el(doc,"h5","Point load at selected station"),el(doc,"p","Measure from i-end · analytical target · offsets 0,0,0 mm. Enter at least one actual signed force; blank means not supplied. Use Advanced to change datum, specify moments or additional cases.","muted"),wrap,save,adv,btn("Cancel",()=>editor.replaceChildren()));
    forces.FY.focus({preventScroll:true});
  }
  if(Number.isFinite(initialStationMm))buildQuickForm();
  return true;
}
