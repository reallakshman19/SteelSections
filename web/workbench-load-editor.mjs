// Explicit member actions over the canonical workbench-v2 model.
// UI input uses local mm from an identified member end, global mm for offsets,
// and signed global kN/kN·m actions. Persist only canonical ratio/metres.
export const MEMBER_LOAD_COMPONENTS = Object.freeze(['FX', 'FY', 'FZ', 'MX', 'MY', 'MZ']);
const KINDS = ['shoe', 'guide', 'stop', 'anchor'];
const REFERENCES = ['target', 'interface'];
const LEGACY_CASES = ['D', 'T', 'W', 'H', 'E'];
const MATRIX_CASES = ['D', 'T', 'W', 'H'];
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
export function parseSignedLoadTuple(text,count,label){
    if(typeof text!=="string"||!text.trim())fail("Paste explicit "+label+" values.");
    const values=(/[,\t]/.test(text)?text.split(/[,\t]/):text.trim().split(/\s+/)).map(x=>x.trim());
    if(values.length!==count||values.some(x=>!x))fail("Expected exactly "+count+" signed values (blank is not zero).");
    return values.map((x,i)=>String(number(x,label+" component "+(i+1))));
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

function boundedStation(stationMM, {a=[],b=[],length_mm}) {
  let station_mm = number(stationMM, 'Station (mm)');
  // A decimal endpoint can exceed the floating point length by a few ULPs
  // after subtracting nonzero global coordinates. Only normalize numerical
  // endpoint roundoff, with a sub-nanometre absolute cap; no physical overrun.
  const endpointRoundoff = Math.min(1e-7, 8*Number.EPSILON*Math.max(length_mm, ...a.map(x=>Math.abs(x)*1000), ...b.map(x=>Math.abs(x)*1000)));
  if (station_mm > 0 && Math.abs(station_mm-length_mm) <= endpointRoundoff) station_mm=length_mm;
  if (station_mm < 0 || station_mm > length_mm) fail('Station outside the selected member (0 to ' + Number(length_mm.toPrecision(12)) + ' mm).');
  return station_mm;
}

/** Compute global target XYZ, not eccentric action point, from signed local station basis. */
export function memberStation(member, end, stationMM) {
  if (end !== 'i' && end !== 'j') fail('Select i-end or j-end as the measurement origin.');
  const geo = geometry(member);
  const { a, b, delta, length_mm } = geo;
  const station_mm = boundedStation(stationMM, geo);
  const ratio = end === 'i' ? station_mm / length_mm : (length_mm - station_mm) / length_mm;
  const xyz_m = ratio === 0 ? [...a] : ratio === 1 ? [...b] : a.map((x, i) => x + delta[i] * ratio);
  return { station_ratio: ratio, xyz_m, length_mm, station_mm };
}

export function stationPresetsForLength(lengthMm) {
  const L = number(lengthMm, 'Member length (mm)');
  if (L <= 0) fail('Member length must be positive.');
  return { L2: L / 2, L3: L / 3, L4: L / 4 };
}

export function roundStationMm(stationMm, stepMm, lengthMm, member=null) {
  const step = number(stepMm, 'Rounding step (mm)');
  const L = number(lengthMm, 'Member length (mm)');
  if (step <= 0 || L <= 0) fail('Step and member length must be positive.');
  const geo=member?geometry(member):{length_mm:L};
  if(geo.length_mm!==L)fail('Member length changed; reopen the load editor.');
  const s=boundedStation(stationMm,geo);
  const rounded=Math.round(s/step)*step;
  try {return boundedStation(rounded,geo);}
  catch {fail('Rounded station is outside the selected member; choose another step or enter an exact station.');}
}

/** This shortcut is deliberately narrower than measured global XYZ. */
export function flangeEccentricityMm(sectionDims, face, member) {
  if (face !== 'top' && face !== 'bottom') fail('Choose top or bottom flange face.');
  const {h_mm:h,b_mm:b,family,sectionName,source,faceBasis} = sectionDims || {};
  if (![h,b].every(v=>typeof v==='number' && Number.isFinite(v) && v>0)
      || !['UB','UC'].includes(family) || !['repository-catalogue','published-catalogue'].includes(source)
      || faceBasis!=='rolled-symmetric-centreline' || !sectionName || sectionName!==member?.section)
    fail('Verified rolled UB/UC depth and width with matching section and face basis are required; enter a measured global point.');
  const {delta}=geometry(member);
  if(delta[1]!==0 || member.rotation_deg!==0 || member.rotated_90===true)
    fail('Only horizontal, unrotated rolled UB/UC have shortcut flange datums; enter a measured global point.');
  return [0, face === 'top' ? h/2 : -h/2, 0];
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
export function createEquallySpacedMemberLoads(model, memberID, {
  count,
  mode = 'interior',
  startMm = null,
  spacingMm = null,
  end = 'i',
  idPrefix = 'PL-',
  labelPrefix = 'Pipe load',
  interface_kind = 'shoe',
  action_reference = 'target',
  eccentricity_xyz_mm = [0, 0, 0],
  actions_by_case,
} = {}) {
  const member = memberOf(model, memberID);
  const geo = geometry(member);
  const { length_mm } = geo;
  const n = number(count, 'Load count');
  if (!Number.isInteger(n) || n < 2 || n > 50) fail('Choose an integer load count between 2 and 50.');
  let stationsMm;
  if (mode === 'fixed-spacing') {
    const start = number(startMm, 'Start station (mm)');
    const step = number(spacingMm, 'Spacing (mm)');
    if (step <= 0) fail('Spacing (mm) must be positive.');
    try {
      stationsMm = Array.from({ length: n }, (_, k) => boundedStation(start + k * step, geo));
    } catch {
      fail('Repeated loads exceed member length or start before the member. No station was clamped.');
    }
  } else if (mode === 'interior') {
    stationsMm = Array.from({ length: n }, (_, k) => (length_mm / (n + 1)) * (k + 1));
  } else {
    fail('Unknown repeat spacing mode: ' + mode);
  }
  if (stationsMm.some((s,k)=> k>0 && s<=stationsMm[k-1]))
    fail('Repeated stations are not distinct at available precision.');
  const points=stationsMm.map(s=>memberStation(member,end,s));
  if(new Set(points.map(p=>p.station_ratio)).size!==n||new Set(points.map(p=>JSON.stringify(p.xyz_m))).size!==n)
    fail('Repeated analytical targets are not distinct at available precision.');
  const used = new Set((model.interface_loads || []).map(l => l.id));
  const prefix = label(idPrefix, 'Load ID prefix');
  const lblPrefix = label(labelPrefix, 'Load label prefix');
  let seq = 1;
  const rows = [...(model.interface_loads || [])];
  const loadIds = [];
  for (let k = 0; k < n; k++) {
    while (used.has(prefix + seq)) seq++;
    const id = prefix + seq;
    used.add(id);
    const row = canonical(member, {
      id,
      label: lblPrefix + ' ' + (k + 1),
      end,
      station_mm: stationsMm[k],
      interface_kind,
      action_reference,
      eccentricity_xyz_mm,
      actions_by_case,
    });
    rows.push(row);
    loadIds.push(id);
  }
  return { model: withRows(model, rows), loadIds, stationsMm };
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
/** Read-only preview of exactly one named action case. This mirrors the existing
 * solver's offset transfer (unprovided components add no action); nulls remain
 * distinct from explicit zero in the displayed source vector. */
export function memberLoadActionPreview(load, caseId) {
  const all = load?.actions_by_case;
  if (!all || !own(all,caseId)) return null;
  const action = all[caseId];
  if (!obj(action) || !Object.keys(action).length) return null;
  if (!REFERENCES.includes(load.action_reference)) fail('Select the action reference datum explicitly.');
  const xyz_m=load.xyz_m,offset=load.eccentricity_xyz_m;
  if(!Array.isArray(xyz_m)||xyz_m.length!==3||!xyz_m.every(Number.isFinite)||
     !Array.isArray(offset)||offset.length!==3||!offset.every(Number.isFinite))fail('Invalid action point or offset.');
  const supplied=MEMBER_LOAD_COMPONENTS.map(key=>own(action,key)?number(action[key],key):null);
  const f=supplied.slice(0,3).map(x=>x??0), m=supplied.slice(3).map(x=>x??0);
  const [x,y,z]=load.action_reference==='interface'?offset:[0,0,0], [fx,fy,fz]=f;
  const added=[y*fz-z*fy,z*fx-x*fz,x*fy-y*fx].map(v=>v===0?0:v);
  const resultant=m.map((v,i)=>v+added[i]).map(v=>v===0?0:v);
  const action_xyz_m=xyz_m.map((v,i)=>v+(load.action_reference==='interface'?offset[i]:0));
  if(![...added,...resultant,...action_xyz_m].every(Number.isFinite))fail('Preview exceeds finite numeric range.');
  return {caseId,supplied,force_kn:f,moment_knm:m,offset_moment_knm:added,target_moment_knm:resultant,action_xyz_m};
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
  onCommit=()=>{}, onStatus=()=>{}, onSelect=()=>{}, initialStationMm=undefined,
  sectionDims=null, onPreview=()=>{}, onWiden=()=>{}, initialFilterCase="", onFilterCase=()=>{}}) {
  const doc = host.ownerDocument;
  const memberID = typeof member === 'string' ? member : member?.id;
  const found = (model?.members || []).find(m => m.id === memberID);
  if (!found) { host.replaceChildren(); onPreview(null); return false; }
  const box = el(doc, 'section', undefined, 'wb-load-editor');
  const title = el(doc, 'h4', 'Member loads · ' + memberID);
  const help = el(doc, 'p', 'Station is measured along this member, not a global coordinate. Blank action components are not supplied. Saved changes invalidate current analysis.', 'muted');
  const editor = el(doc, 'div', undefined, 'wb-load-form');
  // A selection/editor rebuild discards the old uncommitted ghost, never the model.
  onPreview(null);
  const status = el(doc, 'p', undefined, 'wb-load-status');
  status.setAttribute('role', 'status');
  const say = (text) => { status.textContent = text; onStatus(text); };
  const btn = (text, action, cls='secondary') => {
    const b = el(doc, 'button', text, cls); b.type='button'; b.addEventListener('click', action); return b;
  };
  const fresh = () => { if (getModel() !== model) fail('Model changed; reopen this member load editor before applying.'); };
  const commit = (next, reason, message) => {
    if (onCommit(next, reason) === false) fail('The model did not accept this load change.');
    onPreview(null);
    editor.replaceChildren(); say(message + ' Re-run analysis.');
  };
  const safe = (f) => () => { try { f(); } catch (e) { say(e.message || String(e)); } };
  let g;
  try { g = geometry(found); }
  catch (error) { box.append(title,el(doc,'p',error.message));host.replaceChildren(box);onPreview(null);return true; }
  let flangeTop=null, flangeBottom=null;
  try {
    flangeTop=flangeEccentricityMm(sectionDims,'top',found);
    flangeBottom=flangeEccentricityMm(sectionDims,'bottom',found);
  } catch {}
  const bounds = el(doc, 'p', 'Length ' + fm(g.length_mm) + ' mm · i XYZ (' + xyz(g.a)
    + ') m · j XYZ (' + xyz(g.b) + ') m', 'muted');
  const table = el(doc, 'table', undefined, 'wb-load-table');
  const header = table.createTHead().insertRow();
  for (const text of ['Load / ID','From i (mm)','Cases','Actions']) {
    const cell=el(doc,'th',text);cell.scope='col';header.append(cell);
  }
  const body = table.createTBody();
  const loads = (model.interface_loads || []).filter(l => l.target_type==='member' && l.target_id === memberID);
  const filters=el(doc,'div',undefined,'wb-load-register-tools');
  const filterLabel=el(doc,'label','Register case ');
  const caseFilter=el(doc,'select');caseFilter.setAttribute('aria-label','Load register case');
  const allOption=el(doc,'option','All named cases');allOption.value='';caseFilter.append(allOption);
  for(const c of [...new Set(loads.flatMap(l=>Object.keys(l.actions_by_case||{})))].sort()){
    const option=el(doc,'option',c);option.value=c;caseFilter.append(option);
  }
  filterLabel.append(caseFilter);
  const countLabel=el(doc,'small','', 'muted');countLabel.setAttribute('role','status');
  filters.append(filterLabel,btn('Widen load register',onWiden),countLabel);
  function drawRows(){
    body.replaceChildren();
    const selectedCase=caseFilter.value;
    const filtered=selectedCase?loads.filter(l=>own(l.actions_by_case||{},selectedCase)):loads;
    countLabel.textContent=filtered.length+' of '+loads.length+' loads · target markers remain visible';
    if (!filtered.length) { const empty = body.insertRow().insertCell(); empty.colSpan=4; empty.textContent=selectedCase?'No loads for this named case.':'No loads on this member.'; }
    for (const load of filtered) {
      const row = body.insertRow();row.dataset.loadId=load.id;
      const nameCell=row.insertCell();
      nameCell.append(el(doc,'span',load.label,'wb-load-row-name'),el(doc,'small',load.id,'wb-load-row-id'));
      const stationCell=row.insertCell();stationCell.textContent=fm(load.station_ratio==null?NaN:load.station_ratio*g.length_mm);
      stationCell.title='Target XYZ ('+xyz(load.xyz_m)+') m';
      const caseCell=row.insertCell();
      caseCell.textContent=Object.keys(load.actions_by_case||{}).join(', ')||'None';
      if(selectedCase){
        const raw=load.actions_by_case[selectedCase]||{};
        const detail=el(doc,'small',MEMBER_LOAD_COMPONENTS.map(k=>k+' '+(own(raw,k)?fm(raw[k]):'—')).join(' · '),'wb-load-row-actions-detail');
        detail.title='Signed global components: FX/FY/FZ kN; MX/MY/MZ kN·m. Dash = not supplied.';caseCell.append(detail);
      }
      const cell=row.insertCell(),buttons=el(doc,'div',undefined,'wb-load-actions');cell.append(buttons);
      if(['environmental','environmental_seismic','environmental_external'].includes(load.interface_kind)||/^(ENVW_|ENVS_|ENVR_)/.test(String(load.id))){
        buttons.append(el(doc,'small','Generated environmental action · review/remove batch in Environmental loads.','muted'));
        const locate=btn('Locate',()=>onSelect(load.id));locate.setAttribute('aria-label','Locate load '+load.id);buttons.append(locate);continue;
      }
      for (const [name, action] of [
        ['Edit', safe(() => { fresh(); buildForm('edit',load.id); })],
        ['Duplicate', safe(() => { fresh(); buildForm('duplicate',load.id); })],
        ['Delete', safe(() => { fresh(); askDelete(load); })],
        ['Locate', () => onSelect(load.id)]
      ]) {
        const b=btn(name,action); b.setAttribute('aria-label', name+' load '+load.id); buttons.append(b);
      }
    }
  }
  if(Array.from(caseFilter.options).some(o=>o.value===initialFilterCase))caseFilter.value=initialFilterCase;
  caseFilter.addEventListener('change',()=>{drawRows();onFilterCase(caseFilter.value);});drawRows();
  const tableWrap=el(doc,'div',undefined,'wb-load-table-scroll');tableWrap.append(table);
  const topActions=el(doc,'div',undefined,'wb-load-actions');
  topActions.append(
    btn('Add member load',safe(() => { fresh(); buildForm('add'); })),
    btn('Repeat N equally spaced',safe(() => { fresh(); buildRepeatForm(); }))
  );
  // Explicit UDL distinct from discrete point loads; full-span global Y only.
  const uniform=el(doc,'section',undefined,'wb-load-form');
  uniform.append(el(doc,'h5','Uniform member loads · full span'),el(doc,'p','Signed global Y force per metre (kN/m); native linear horizontal beam only. No equivalent point loads. Review geometry if endpoints change.','muted'));
  const existing=(model.metadata?.uniform_member_loads??[]).filter(r=>r.member_id===memberID);
  const uid=el(doc,'input'),ucase=el(doc,'input'),uw=el(doc,'input'),us=el(doc,'input');
  const field=(name,input)=>{const label=el(doc,'label',name);input.setAttribute('aria-label',name);label.append(input);uniform.append(label);};
  let n=1;const used=new Set([...(model.interface_loads??[]).map(r=>r.id),...(model.metadata?.uniform_member_loads??[]).map(r=>r.id)]);while(used.has('UDL-'+n))n++;
  uid.value='UDL-'+n;ucase.value='D';uw.type='number';uw.step='any';
  field('Uniform load ID',uid);field('Uniform load case',ucase);field('Uniform global Y (kN/m)',uw);field('Uniform load source',us);
  for(const row of existing){
    const item=el(doc,'p',row.id+' · '+row.case_id+' · '+row.w_y_kn_m+' kN/m · '+row.source+' ');
    item.append(btn('Edit '+row.id,()=>{uid.value=row.id;ucase.value=row.case_id;uw.value=row.w_y_kn_m;us.value=row.source;}),btn('Remove '+row.id,safe(()=>{fresh();const next=structuredClone(model);next.metadata.uniform_member_loads=next.metadata.uniform_member_loads.filter(r=>r.id!==row.id);if(!next.metadata.uniform_member_loads.length)delete next.metadata.uniform_member_loads;commit(next,'uniform_load_remove','Removed '+row.id); })));uniform.append(item);
  }
  uniform.append(btn('Save uniform load',safe(()=>{
    fresh();const id=uid.value.trim(),case_id=ucase.value.trim(),w_y_kn_m=Number(uw.value),source=us.value.trim();
    if(!id||!case_id||!uw.value.trim()||!Number.isFinite(w_y_kn_m)||w_y_kn_m===0||!source)fail('Enter ID, case, nonzero signed kN/m and source.');
    if(Math.abs(found.yi_m-found.yj_m)>1e-9||found.pinned||String(model.metadata?.analysis_method??'linear')!=='linear')fail('Uniform load requires native linear horizontal flexural member.');
    if((model.interface_loads??[]).some(r=>r.id===id)||(model.metadata?.uniform_member_loads??[]).some(r=>r.id===id&&r.member_id!==memberID))fail('Load ID already used.');
    if(case_id.startsWith('PCD_')||case_id.startsWith('ENVW_')||case_id.startsWith('ENVS_')||case_id.startsWith('ENVR_'))fail('Choose ordinary named load case.');
    const next=structuredClone(model);next.metadata??={};next.metadata.uniform_member_loads=(next.metadata.uniform_member_loads??[]).filter(r=>r.id!==id);
    next.metadata.uniform_member_loads.push({id,member_id:memberID,case_id,w_y_kn_m,source,endpoints_xyz_m:[g.a,g.b]});
    commit(next,'uniform_load_save','Saved exact full-span uniform load '+id+'. Review explicit ULS/SLS combinations.');
  })));
  box.append(title,help,bounds,filters,tableWrap,topActions,editor,uniform,status);
  editor.addEventListener('keydown',e=>{if(e.key==='Escape'&&editor.childElementCount){e.preventDefault();e.stopPropagation();onPreview(null);editor.replaceChildren();say('Draft cancelled; model unchanged.');topActions.querySelector('button')?.focus({preventScroll:true});}});
  host.replaceChildren(box);
  const suggestedId=()=>{const used=new Set((model.interface_loads||[]).map(l=>l.id));let i=1;while(used.has('PL-'+i))i++;return 'PL-'+i;};
  // Visible, editable drafting conveniences only. These do not alter solver
  // defaults or apply any action until the user saves a signed value.
  const defaultDraft = () => ({id:suggestedId(),label:'Point load',end:'i',station_mm:'',interface_kind:'shoe',
    action_reference:'target', eccentricity_xyz_mm:['0','0','0'],actions_by_case:{D:{}}});

  // Dimensioned i/j rail: pointer and keyboard change *draft* millimetres;
  // the exact typed field always remains authoritative, no solver-side snap.
  function stationRail(stationInput,endInput,onChange) {
    const ns='http://www.w3.org/2000/svg';
    const make=(tag,attrs={},text)=>{const n=doc.createElementNS(ns,tag);for(const [k,v] of Object.entries(attrs))n.setAttribute(k,String(v));if(text!==undefined)n.textContent=text;return n;};
    const wrap=el(doc,'div',undefined,'wb-load-rail');
    const svg=make('svg',{viewBox:'0 0 320 80',tabindex:0,role:'slider','aria-label':'Draft load station along member i to j','aria-valuemin':0,'aria-valuemax':g.length_mm,'aria-orientation':'horizontal'});
    const left=28,right=292,y=33,span=right-left;
    svg.append(make('line',{x1:left,y1:y,x2:right,y2:y,stroke:'#1d4e79','stroke-width':5,'stroke-linecap':'round'}),
      make('text',{x:left,y:17,'text-anchor':'middle',fill:'#183d5f','font-size':12,'font-weight':700},'i'),
      make('text',{x:right,y:17,'text-anchor':'middle',fill:'#183d5f','font-size':12,'font-weight':700},'j'),
      make('text',{x:left,y:69,fill:'#183d5f','font-size':10},'0'),
      make('text',{x:right,y:69,'text-anchor':'end',fill:'#183d5f','font-size':10},fm(g.length_mm)+' mm'));
    for(const ld of loads){
      if(!Number.isFinite(ld.station_ratio)||ld.station_ratio<0||ld.station_ratio>1)continue;
      const x=left+span*ld.station_ratio;
      const tick=make('line',{x1:x,x2:x,y1:y+7,y2:y+13,stroke:'#64748b','stroke-width':1.5});
      tick.append(make('title',{},ld.id+' · '+fm(ld.station_ratio*g.length_mm)+' mm from i'));svg.append(tick);
    }
    const marker=make('path',{fill:'#f59e0b',stroke:'#92400e','stroke-width':1.5,'data-load-rail-marker':''});
    const caption=el(doc,'output','','wb-load-rail-caption');caption.setAttribute('aria-live','polite');
    svg.append(marker);wrap.append(svg,caption,el(doc,'small','Drag this draft marker, or use the exact station field. Arrow keys: 10 mm; Shift: 1 mm; Home/End: member endpoints. Apply commits once.','muted'));
    const update=()=>{
      try {const p=memberStation(found,endInput.value,stationInput.value),x=left+span*p.station_ratio;
        marker.setAttribute('d','M'+x+','+(y-12)+' L'+(x+7)+','+(y-3)+' L'+x+','+(y+6)+' L'+(x-7)+','+(y-3)+' Z');marker.setAttribute('visibility','visible');
        svg.setAttribute('aria-valuenow',String(p.station_ratio*g.length_mm));svg.setAttribute('aria-valuetext',fm(p.station_mm)+' mm from '+endInput.value);
        caption.textContent='i '+fm(p.station_ratio*g.length_mm)+' mm · j '+fm((1-p.station_ratio)*g.length_mm)+' mm';
      }catch{marker.setAttribute('visibility','hidden');svg.removeAttribute('aria-valuenow');svg.setAttribute('aria-valuetext','No valid draft station');caption.textContent='Choose an in-span station.';}
    };
    function stageRatio(ratio){
      const r=Math.max(0,Math.min(1,ratio));
      stationInput.value=String((endInput.value==='j'?1-r:r)*g.length_mm);onChange();update();
    }
    let dragging=null,prior='';
    const fromPointer=e=>{const ctm=svg.getScreenCTM();if(!ctm)return;const pt=svg.createSVGPoint();pt.x=e.clientX;pt.y=e.clientY;const local=pt.matrixTransform(ctm.inverse()).x;stageRatio((local-left)/span);};
    svg.addEventListener('pointerdown',e=>{if(e.button!==0)return;e.preventDefault();prior=stationInput.value;dragging=e.pointerId;svg.focus({preventScroll:true});svg.setPointerCapture?.(e.pointerId);fromPointer(e);});
    svg.addEventListener('pointermove',e=>{if(dragging===e.pointerId)fromPointer(e);});
    svg.addEventListener('pointerup',e=>{if(dragging===e.pointerId){fromPointer(e);dragging=null;}});
    svg.addEventListener('pointercancel',e=>{if(dragging===e.pointerId){dragging=null;stationInput.value=prior;onChange();update();}});
    svg.addEventListener('keydown',e=>{
      if(!['ArrowLeft','ArrowRight','Home','End'].includes(e.key))return;e.preventDefault();e.stopPropagation();
      let ratio=0;try{ratio=memberStation(found,endInput.value,stationInput.value).station_ratio;}catch{}
      if(e.key==='Home')ratio=0;else if(e.key==='End')ratio=1;else ratio+=(e.key==='ArrowLeft'?-1:1)*(e.shiftKey?1:10)/g.length_mm;
      stageRatio(ratio);
    });
    for(const i of [stationInput,endInput]){i.addEventListener('input',update);i.addEventListener('change',update);}
    update();return {wrap,update};
  }

  function previewReadout(host,preview){
    host.replaceChildren();
    if(!preview){host.append(el(doc,'p','Select a named case and enter signed actions. A valid station still previews its target.','muted'));return;}
    const table=el(doc,'table',undefined,'wb-action-preview-table'),head=table.createTHead().insertRow();
    for(const cap of ['Global','FX (kN)','FY (kN)','FZ (kN)','MX (kN·m)','MY (kN·m)','MZ (kN·m)'])head.append(el(doc,'th',cap));
    const body=table.createTBody(),row=(title,values)=>{const tr=body.insertRow();tr.append(el(doc,'th',title));for(const v of values)tr.insertCell().textContent=fm(v);};
    row('Supplied',preview.supplied);row('r × F',[null,null,null,...preview.offset_moment_knm]);row('At target',[...preview.force_kn,...preview.target_moment_knm]);
    host.append(el(doc,'strong','Preview: '+preview.caseId),table,el(doc,'small','— = not supplied; unsupplied components add no action. r × F is added once for interface datum only. Preview, not analysis result.','muted'));
  }

  function locationPreview(end,station,reference,offsets){
    const p=memberStation(found,end,station);
    const ecc=offsets.map((v,i)=>number(v,'Offset '+'XYZ'[i])/1000);
    if(!REFERENCES.includes(reference))fail('Select the action reference datum explicitly.');
    return {memberId:memberID,xyz_m:p.xyz_m,eccentricity_xyz_m:ecc,action_reference:reference,force_kn:[0,0,0],moment_knm:[0,0,0],label:'Draft target · no actions previewed'};
  }
  function sendActionPreview(row,key,readout){
    const p=memberLoadActionPreview(row,key);
    previewReadout(readout,p);
    if(!p)return;
    onPreview({memberId:memberID,xyz_m:row.xyz_m,eccentricity_xyz_m:row.eccentricity_xyz_m,
      action_reference:row.action_reference,force_kn:p.force_kn,moment_knm:p.moment_knm,moment_supplied_knm:p.supplied.slice(3),
      label:row.label+' · '+key});
  }

  function stationPresetBar(stationInput, onChange) {
    const bar = el(doc, 'div', undefined, 'wb-load-presets');
    const presets = stationPresetsForLength(g.length_mm);
    for (const [lbl, val] of [['L/2', presets.L2], ['L/3', presets.L3], ['L/4', presets.L4]]) {
      bar.append(btn(lbl, () => { stationInput.value = String(val); onChange(); }));
    }
    for (const step of [50, 100]) {
      bar.append(btn('Round ' + step, safe(() => {
        const cur = stationInput.value;
        const rounded = roundStationMm(cur, step, g.length_mm, found);
        stationInput.value = String(rounded);
        onChange();
        say('Draft station ' + cur + ' → ' + rounded + ' mm; apply to save.');
      })));
    }
    return bar;
  }

  function askDelete(load) {
    onPreview(null);
    const confirm = el(doc,'div',undefined,'wb-load-actions');
    confirm.append(el(doc,'p','Delete load '+load.id+'? Other loads, even at the same station, are unchanged.'),
      btn('Delete '+load.id, safe(() => {
        fresh(); commit(deleteMemberLoad(model,memberID,load.id),'delete_member_load','Deleted load '+load.id+'.');
      })),btn('Cancel',() => { onPreview(null); editor.replaceChildren(); }));
    editor.replaceChildren(confirm);
  }

  const filledActions=inputs=>Object.fromEntries(Object.entries(inputs).filter(([,i])=>i.value.trim()!=='').map(([k,i])=>[k,i.value]));
  function buildRepeatForm() {
    onPreview(null);
    const wrap = el(doc, 'div', undefined, 'wb-load-fields');
    const mk = (lbl, val, spec = {}) => {
      const l = el(doc, 'label', lbl);
      const inp = el(doc, spec.options ? 'select' : 'input');
      if (spec.options) for (const [v, cap] of spec.options) { const o = el(doc, 'option', cap); o.value = v; inp.append(o); }
      if (spec.numeric) inp.inputMode = 'decimal';
      inp.value = val == null ? '' : String(val);
      l.append(inp); wrap.append(l); return inp;
    };
    const count = mk('Count N (2–50)', '3', { numeric: true });
    const mode = mk('Spacing mode', 'interior', { options: [['interior', 'Equal interior (L/(N+1))'], ['fixed-spacing', 'Fixed spacing from start']] });
    const startMm = mk('Start from i (mm)', '', { numeric: true });
    const spacingMm = mk('Spacing (mm)', '', { numeric: true });
    const lblPrefix = mk('Label prefix', 'Pipe load');
    const caseName = mk('Case', 'D');
    const components=Object.fromEntries(MEMBER_LOAD_COMPONENTS.map(axis=>[axis,mk(axis+' ('+(axis.startsWith('F')?'kN':'kN·m')+')','',{numeric:true})]));
    const ref = mk('Action reference','target',{options:[['target','Target (already transported)'],['interface','Interface (transport each offset × force)']]});
    const repeatOffsets=['X','Y','Z'].map(axis=>mk('Eccentricity '+axis+' (mm)','0',{numeric:true}));
    if (flangeTop) {
      for(const [cap,value] of [['Top flange (+',flangeTop],['Bottom flange (−',flangeBottom]]){
        wrap.append(btn(cap+Math.abs(value[1])+' mm, interface)',()=>{
          ref.value='interface';repeatOffsets.forEach((input,i)=>input.value=String(value[i]));
        }));
      }
    }
    const syncMode = () => {
      const fixed = mode.value === 'fixed-spacing';
      startMm.closest('label').hidden = !fixed;
      spacingMm.closest('label').hidden = !fixed;
    };
    mode.addEventListener('change', syncMode); syncMode();
    const save = btn('Create N pipe loads', safe(() => {
      fresh();
      const actions=filledActions(components);
      const r = createEquallySpacedMemberLoads(model, memberID, {
        count: count.value,
        mode: mode.value,
        startMm: startMm.value,
        spacingMm: spacingMm.value,
        labelPrefix: lblPrefix.value,
        action_reference: ref.value,
        eccentricity_xyz_mm: repeatOffsets.map(input=>input.value),
        actions_by_case: { [caseName.value]: actions },
      });
      commit(r.model, 'add_equally_spaced_member_loads', 'Created ' + r.loadIds.length + ' pipe loads (' + r.loadIds.join(', ') + ').');
    }), '');
    editor.replaceChildren(
      el(doc, 'h5', 'Repeat N equally spaced pipe loads'),
      el(doc, 'p', 'Commits N explicit individual interface_loads atomically (single Undo). Station and spacing are used without quantization; blank action components stay unsupplied. Interface offsets are global XYZ from each station.', 'muted'),
      wrap, save, btn('Cancel', () => { onPreview(null); editor.replaceChildren(); })
    );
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
      input.setAttribute('aria-label',name);
      if (spec.readOnly) input.readOnly = true;
      wrap.append(input); target.append(wrap); return input;
    };
    const id = field(fields,'Load ID',d.id,{readOnly:mode==='edit'});
    const name = field(fields,'Load name',d.label);
    const end = field(fields,'Measure from',d.end,{options:[['i','i-end'],['j','j-end']]});
    const station = field(fields,'Station (mm)',d.station_mm,{numeric:true});
    const preview = el(doc,'output','', 'wb-load-position'); preview.setAttribute('aria-live','polite');

    const kind = field(fields,'Interface type',d.interface_kind,{options:[['','Select type'],...KINDS.map(k=>[k,k])]});
    const reference = field(fields,'Action reference',d.action_reference,{options:[
      ['','Select datum'],['target','Target (already transported)'],['interface','Interface (transport eccentricity × force)']]});
    const ecc = d.eccentricity_xyz_mm.map((v,i)=>field(fields,'Eccentricity '+'XYZ'[i]+' (mm)',v,{numeric:true}));
    const offsetBar = el(doc, 'div', undefined, 'wb-load-actions');
    const noOffset = btn('Set all offsets to zero',() => { ecc.forEach(input => input.value='0'); showActual(); });
    offsetBar.append(noOffset);
    if (flangeTop) {
      const half = flangeTop[1];
      offsetBar.append(
        btn('Top flange (+' + half + ' mm)', () => {
          const v = flangeTop;
          ecc.forEach((inp, i) => inp.value = String(v[i]));
          reference.value = 'interface';
          showActual();
        }),
        btn('Bottom flange (−' + half + ' mm)', () => {
          const v = flangeBottom;
          ecc.forEach((inp, i) => inp.value = String(v[i]));
          reference.value = 'interface';
          showActual();
        })
      );
    }
    const datumNote=el(doc,'p','Offsets are global XYZ from the analytical target; for an actual flange load choose Interface and supply the physical eccentricity. The target option assumes moments are already transported.','muted');
    if(!flangeTop)datumNote.append(' For unsupported or unverified flange geometry use the measured global XYZ inputs below.');
    const actual=el(doc,'output','','wb-load-position');
    const readout=el(doc,'div',undefined,'wb-live-action-preview');
    const caseLabel=el(doc,'label','Preview case '),previewCase=el(doc,'select');previewCase.setAttribute('aria-label','Draft preview case');caseLabel.append(previewCase);
    let activePreviewCase=Object.keys(d.actions_by_case||{})[0]||'';

    // Compact D / T / W / H matrix (blank = unsupplied)
    const matrixWrap = el(doc, 'div', undefined, 'wb-load-matrix-wrap');
    const matrixTable = el(doc, 'table', undefined, 'wb-load-matrix');
    const mHead = matrixTable.createTHead().insertRow();
    for (const h of ['Case', ...MEMBER_LOAD_COMPONENTS.map(comp=>comp+' ('+(comp.startsWith('F')?'kN':'kN·m')+')')]){
      const cell=el(doc,'th',h);cell.scope='col';mHead.append(cell);
    }
    const mBody = matrixTable.createTBody();
    const matrixInputs = Object.create(null);
    for (const c of MATRIX_CASES) {
      const row = mBody.insertRow();
      const cell=el(doc,'th',c);cell.scope='row';row.append(cell);
      matrixInputs[c] = Object.create(null);
      const vals = d.actions_by_case?.[c] || {};
      for (const comp of MEMBER_LOAD_COMPONENTS) {
        const inp = el(doc, 'input');
        inp.inputMode = 'decimal';
        inp.setAttribute('aria-label', c + ' ' + comp + ' ('+(comp.startsWith('F')?'kN':'kN·m')+')');
        inp.value = vals[comp] != null ? String(vals[comp]) : '';
        inp.addEventListener('input', () => emitPreview());
        matrixInputs[c][comp] = inp;
        row.insertCell().append(inp);
      }
    }
    matrixWrap.append(el(doc, 'p', 'Quick multi-case matrix (D/T/W/H · kN / kN·m · blank = unsupplied):', 'muted'), matrixTable);

    const actionList = el(doc,'div',undefined,'wb-load-case-list');
    const entries = new Map();
    const addCase = (caseName='', components={}) => {
      const group = el(doc,'fieldset',undefined,'wb-load-case');
      group.append(el(doc,'legend','Custom signed global case actions'));
      const caseInput = field(group,'Case name',caseName);
      caseInput.addEventListener('input',()=>emitPreview());
      const comps = Object.create(null);
      for (const axis of [...new Set([...MEMBER_LOAD_COMPONENTS, ...Object.keys(components)])]) {
        comps[axis] = field(group,axis+' ('+(axis.startsWith('F')?'kN':'kN·m')+')',components[axis],{numeric:true});
        comps[axis].addEventListener('input', () => emitPreview());
      }
      group.append(btn('Remove case',() => { entries.delete(group); group.remove(); emitPreview(); }));
      entries.set(group,{caseInput,comps}); actionList.append(group);
    };
    for (const [caseName,components] of Object.entries(d.actions_by_case || {})) {
      if (!MATRIX_CASES.includes(caseName)) addCase(caseName, components);
    }

    function collectActions() {
      const map=Object.create(null);
      for(const c of MATRIX_CASES){
        const row=filledActions(matrixInputs[c]);if(Object.keys(row).length)map[c]=row;
      }
      for(const {caseInput,comps} of entries.values()){
        const cname=label(caseInput.value,'Case name');
        if(own(map,cname))fail('Case '+cname+' is repeated; enter one row per case.');
        map[cname]=filledActions(comps);
      }
      return map;
    }
    function emitPreview() {
      // Update the case menu from the *draft*; never silently use the first
      // nonzero force when a different case is selected.
      const names=[...new Set([...MATRIX_CASES,...Array.from(entries.values(),v=>v.caseInput.value.trim()).filter(Boolean)])];
      const keep=activePreviewCase&&names.includes(activePreviewCase)?activePreviewCase:'';
      previewCase.replaceChildren();const placeholder=el(doc,'option','Choose named case');placeholder.value='';previewCase.append(placeholder);
      for(const n of names){const o=el(doc,'option',n);o.value=n;previewCase.append(o);} previewCase.value=keep;activePreviewCase=keep;
      try{
        onPreview(locationPreview(end.value,station.value,reference.value,ecc.map(input=>input.value)));
        try{
          const row=canonical(found,{id:id.value,label:name.value,end:end.value,station_mm:station.value,
            interface_kind:kind.value,action_reference:reference.value,
            eccentricity_xyz_mm:ecc.map(input=>input.value),actions_by_case:collectActions()});
          sendActionPreview(row,activePreviewCase,readout);
        }catch{previewReadout(readout,null);}
      }catch{previewReadout(readout,null);onPreview(null);}
    }
    previewCase.addEventListener('change',()=>{activePreviewCase=previewCase.value;emitPreview();});

    const show = () => {
      try { preview.textContent = 'Target XYZ ('+xyz(memberStation(found,end.value,station.value).xyz_m)+') m'; }
      catch (error) { preview.textContent = station.value ? error.message : 'Target XYZ · enter a local station.'; }
      emitPreview();
    };
    let previousEnd = end.value;
    end.addEventListener('change',() => {
      try {
        const old = memberStation(found,previousEnd,station.value);
        const saved=mode==='edit' ? memberLoadDraft(model,memberID,originalID,previousEnd) : null;
        // If only the measurement origin changes on an existing load, use
        // its canonical ratio for the new endpoint distance exactly.
        station.value=String(saved&&number(station.value,'Station (mm)')===saved.station_mm
          ?memberLoadDraft(model,memberID,originalID,end.value).station_mm:old.length_mm-old.station_mm);
      }
      catch {}
      previousEnd=end.value;show();
    });
    const showActual=()=>{
      try{
        if(!REFERENCES.includes(reference.value))fail('Choose an action datum.');
        const x=memberStation(found,end.value,station.value).xyz_m.map((v,i)=>v+number(ecc[i].value,'Offset')/1000);
        if(!x.every(Number.isFinite))fail('Action point outside numeric range.');
        actual.textContent=reference.value==='interface'?'Actual action XYZ ('+xyz(x)+') m':'Actions shown at analytical target; no added offset moment.';
      }catch{
        actual.textContent='Enter the station and all three offset components to preview the action point.';
      }
      emitPreview();
    };
    const rail=stationRail(station,end,()=>{show();showActual();});
    const presetsBar = stationPresetBar(station, () => { show(); showActual();rail.update(); });
    station.addEventListener('input',show);
    for(const input of [id,name,kind])input.addEventListener('input',emitPreview);
    for(const input of [station,end,reference,...ecc])input.addEventListener(input===end||input===reference?'change':'input',showActual);
    show();showActual();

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

    const add = btn('Add custom load case',() => {addCase();emitPreview();});
    const save = btn(mode==='duplicate'?'Save duplicate load':'Apply member load',safe(() => {
      fresh();
      const map=collectActions();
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
    editor.replaceChildren(el(doc,'h5',heading),fields,rail.wrap,presetsBar,preview,datumNote,actual,offsetBar,physicalPoint,
      el(doc,'p','Actions use global axes. Supply at least one signed component per case; use an explicit 0 when intentionally zero. Check that named cases appear in the intended combinations.','muted'),
      caseLabel,readout,matrixWrap,actionList,add,save,btn('Cancel',() => { onPreview(null); editor.replaceChildren(); }));
  }
  function buildQuickForm(){
    const d=defaultDraft(),wrap=el(doc,"div",undefined,"wb-load-fields");
    const field=(name,value,options=null)=>{const l=el(doc,"label",name),i=el(doc,options?'select':'input');if(options)for(const [v,t] of options){const o=el(doc,'option',t);o.value=v;i.append(o);}i.value=value??"";i.setAttribute("aria-label",name);l.append(i);wrap.append(l);return i;};
    const name=field("Load name",d.label),end=field("Measure from","i",[['i','i-end'],['j','j-end']]),station=field("Station (mm)",String(initialStationMm)),caseName=field("Case name","D");
    const reference=field("Action reference","target",[['target','Analytical target (transported)'],['interface','Physical interface (raw)']]);
    const kind=field('Interface type',d.interface_kind,KINDS.map(v=>[v,v]));
    const offsets=['X','Y','Z'].map((k,i)=>field('Eccentricity '+k+' (mm)',d.eccentricity_xyz_mm[i]));
    const components={};for(const axis of MEMBER_LOAD_COMPONENTS)components[axis]=field(axis+" ("+(axis.startsWith('F')?'kN':'kN·m')+")","");
    const readout=el(doc,'div',undefined,'wb-live-action-preview');
    const statusPoint=el(doc,'output','','wb-load-position');
    const snapshot=()=>({...d,label:name.value,end:end.value,station_mm:station.value,interface_kind:kind.value,action_reference:reference.value,eccentricity_xyz_mm:offsets.map(i=>i.value),actions_by_case:{[caseName.value]:filledActions(components)}});
    const emitQuick=()=>{
      try{
        const loc=locationPreview(end.value,station.value,reference.value,offsets.map(i=>i.value));onPreview(loc);
        const pt=loc.xyz_m.map((v,i)=>v+(loc.action_reference==='interface'?loc.eccentricity_xyz_m[i]:0));
        statusPoint.textContent='Target XYZ ('+xyz(loc.xyz_m)+') m · action XYZ ('+xyz(pt)+') m';
        try{const row=canonical(found,snapshot());sendActionPreview(row,caseName.value,readout);}
        catch{previewReadout(readout,null);}
      }catch(e){statusPoint.textContent=e.message||'Enter a valid draft station and coordinates.';previewReadout(readout,null);onPreview(null);}
    };
    let previousEnd=end.value;
    end.addEventListener('change',()=>{try{const old=memberStation(found,previousEnd,station.value);station.value=String(old.length_mm-old.station_mm);}catch{}previousEnd=end.value;emitQuick();});
    const rail=stationRail(station,end,emitQuick);
    const presetsBar=stationPresetBar(station,()=>{emitQuick();rail.update();});
    for(const inp of [name,station,caseName,kind,reference,...offsets,...Object.values(components)]){inp.addEventListener("input",emitQuick);inp.addEventListener("change",emitQuick);}
    const tupleBox=el(doc,"div",undefined,"wb-action-tuple"),tupleLabel=el(doc,"label","Paste XYZ offset mm; FX FY FZ kN; MX MY MZ kN·m");
    const tuple=el(doc,"input");tuple.type="text";tuple.setAttribute("aria-label","Paste nine signed point load values");tuple.placeholder="X Y Z FX FY FZ MX MY MZ";tupleLabel.append(tuple);
    tupleBox.append(tupleLabel,btn("Populate reviewed load draft",safe(()=>{
      const v=parseSignedLoadTuple(tuple.value,9,"offset and action");
      offsets.forEach((input,i)=>input.value=v[i]);MEMBER_LOAD_COMPONENTS.forEach((axis,i)=>components[axis].value=v[i+3]);emitQuick();say("Nine explicit values populated in draft. Review signed preview and Apply member load.");
    })));
    emitQuick();
    const save=btn("Apply member load",safe(()=>{fresh();const draft=snapshot();commit(createMemberLoad(model,memberID,draft),"add_member_load","Saved load "+draft.id+".");}),"");
    const adv=btn("Advanced actions / offsets",()=>buildForm("add",null,snapshot()));
    editor.replaceChildren(el(doc,"h5","Point load at selected station"),el(doc,"p","Choose i/j origin, signed global actions and explicit datum. Blank components are not supplied; zero is explicit. Interface offset transports r × F once. Apply commits one load.","muted"),tupleBox,wrap,rail.wrap,presetsBar,statusPoint,readout,save,adv,btn("Cancel",()=>{onPreview(null);editor.replaceChildren();}));
    components.FY.focus({preventScroll:true});
  }
  if(Number.isFinite(initialStationMm))buildQuickForm();
  return true;
}
