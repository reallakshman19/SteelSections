// Member-end analysis releases and physical connection checks are separate.
import {memberLocalAxes} from "./workbench-spatial.mjs";
import {memberPropertyOwner} from "./workbench-attachment.mjs";
const FLEXIBLE_PORTS = new Set(["pinned", "major_pin", "biaxial_pin", "free"]);
const PORT_INTENT = new Map([
  ["welded_moment", "Welded moment joint"], ["bolted_endplate", "Bolted end plate"],
  ["pinned_gusset", "Pinned gusset"], ["rigid", "Rigid shared node"],
  ["pinned", "Pinned joint"], ["major_pin", "Major-axis pin"],
  ["biaxial_pin", "Biaxial pin"], ["free", "Free joint"], ["semi_rigid", "Semi-rigid joint (not compiled)"],
]);
const END_TITLE = {i: "i (start)", j: "j (finish)"};
const PIN_ROTATIONS = [true, true]; // local Ry and Rz; the torsional Rx DOF remains separate
const LEGACY_PIN = {i: [false,false,false,true,true,true], j: [false,false,false,false,true,true]};
const finitePoint = (v) => Array.isArray(v) && v.length === 3 && v.every(Number.isFinite);
const validFlags = (v) => Array.isArray(v) && v.length === 6 && v.every(x => typeof x === "boolean");
const flags = (value) => value == null ? [false,false,false,false,false,false] : value;
const copy = value => structuredClone(value);

export function incidentJointEnds(model, portId) {
  const rows = [];
  for (const member of model.members || []) {
    for (const end of ["i", "j"]) {
      if (member[end === "i" ? "ni_port" : "nj_port"] !== portId) continue;
      const otherEnd = end === "i" ? "j" : "i";
      const at = [member["x"+end+"_m"], member["y"+end+"_m"], member["z"+end+"_m"]];
      const far = [member["x"+otherEnd+"_m"], member["y"+otherEnd+"_m"], member["z"+otherEnd+"_m"]];
      const stored = flags(member["releases_"+end]);
      rows.push({
        member, end, otherEnd, at, far,
        otherPortId: member[end === "i" ? "nj_port" : "ni_port"],
        release: member.pinned ? LEGACY_PIN[end].slice() : validFlags(stored) ? stored.slice() : null,
      });
    }
  }
  return rows.sort((a,b) => a.member.id < b.member.id ? -1 : a.member.id > b.member.id ? 1 : a.end.localeCompare(b.end));
}

/** Pure canonical edit. Existing connection checks remain byte-for-byte intact. */
export function patchJointEndReleases(model, {portId, memberId, end, rotations, setPortRigid = false}) {
  if (!["i","j"].includes(end) || !Array.isArray(rotations) || rotations.length !== 3 ||
      rotations.some(x => typeof x !== "boolean") || typeof setPortRigid !== "boolean") {
    throw Error("Choose three explicit local rotation states for an identified member end.");
  }
  const ports = (model.joint_ports || []).filter(p => p.id === portId);
  const rows = incidentJointEnds(model, portId);
  const matches = rows.filter(row => row.member.id === memberId && row.end === end);
  if (ports.length !== 1 || matches.length !== 1 ||
      (model.members || []).filter(m=>m.id===memberId).length !== 1 ||
      matches[0].otherPortId === portId) throw Error("An unambiguous member end must connect to this exact port.");
  const port = ports[0];
  const row = matches[0];
  if (!finitePoint(port.xyz_m) || !finitePoint(row.at) || !finitePoint(row.far) ||
      Math.hypot(...row.at.map((v,i)=>v-port.xyz_m[i])) > 1e-6 ||
      Math.hypot(...row.far.map((v,i)=>v-row.at[i])) <= 1e-9) {
    throw Error("Member-end geometry does not match this port. Correct the canonical geometry before editing releases.");
  }
  const portFlags=flags(port.releases_6dof);
  const portOffset=port.eccentric_offset_xyz_m??[0,0,0];
  if (!validFlags(portFlags) || portFlags.some(Boolean) ||
      (port.stiffness_6dof != null && (typeof port.stiffness_6dof !== "object" || Array.isArray(port.stiffness_6dof) || Object.keys(port.stiffness_6dof).length)) ||
      !finitePoint(portOffset) || portOffset.some(v=>v!==0) || port.connection_kind==="semi_rigid") {
    throw Error("Existing port-level stiffness, release or offset needs an explicit supported model; no change was made.");
  }
  if (row.member.pinned) throw Error("This member uses a legacy axial-only pin preset. The solver overrides its end flags; no change was made.");
  const old = flags(row.member["releases_"+end]);
  const opposite = flags(row.member["releases_"+row.otherEnd]);
  if (!validFlags(old) || !validFlags(opposite)) throw Error("Existing release states are not valid six-DOF flags.");
  const changed = [...old.slice(0,3), ...rotations];
  if ((changed[0] && opposite[0]) || (changed[3] && opposite[3])) {
    throw Error("Both ends cannot release axial translation or torsion on the same member.");
  }
  if (rows.some(r=>r.release===null)) throw Error("A connected member has unrecognized release flags; review the joint before changing releases.");
  const requiresRigid = FLEXIBLE_PORTS.has(port.connection_kind) && !changed.some(Boolean) &&
    !rows.some(r => (r.member.id!==memberId || r.end!==end) && r.release.some(Boolean));
  if (requiresRigid && !setPortRigid) {
    throw Error("This removes the last supported release from a flexible port. Explicitly confirm changing the shared port intent to rigid.");
  }
  if (setPortRigid && !requiresRigid) throw Error("Shared-port intent may only be changed here when the last flexible release is closed.");
  const next = copy(model);
  next.members.find(m=>m.id===memberId)["releases_"+end] = changed;
  if (requiresRigid) next.joint_ports.find(p=>p.id===portId).connection_kind = "rigid";
  return next;
}

export const JOINT_DOFS=Object.freeze(["Dx","Dy","Dz","Rx","Ry","Rz"]);
const close=(a,b)=>Math.abs(a-b)<=1e-9*Math.max(Math.abs(a),Math.abs(b));
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const point=(m,e)=>["x","y","z"].map(k=>m[k+e+"_m"]);

/** Display the existing PyNiteFEA 3.3.0 local x/y/z axes, i→j at both ends.
 * Hold near-vertical/horizontal relative-tolerance branch ambiguity rather
 * than presenting the orthogonal canvas approximation as the solver basis.
 */
export function jointMemberAxes(member){
  const i=point(member,"i"),j=point(member,"j"),rotation=member.rotation_deg??0;
  if(!finitePoint(i)||!finitePoint(j)||!Number.isFinite(rotation))return null;
  const d=j.map((v,k)=>v-i[k]),L=Math.hypot(...d);
  if(!Number.isFinite(L)||L<=1e-9)return null;
  const vertical=close(i[0],j[0])&&close(i[2],j[2]),horizontal=close(i[1],j[1]);
  if((vertical&&(d[0]!==0||d[2]!==0))||(!vertical&&horizontal&&d[1]!==0)||
     (!vertical&&Math.hypot(d[0],d[2])/L<=1e-12))return null;
  const axes=memberLocalAxes(i,j,rotation);
  if(!axes||![axes.x,axes.y,axes.z].every(finitePoint))return null;
  const vs=[axes.x,axes.y,axes.z];
  if(vs.some((a,k)=>vs.some((b,l)=>Math.abs(dot(a,b)-(k===l?1:0))>1e-10)))return null;
  return axes;
}
/** Preserve existing explicit array ownership; do not silently freeze a linked station. */
export function jointEndOwnership(model,member){
  try{
    const owner=memberPropertyOwner(model,member.id);
    if(!owner||owner.detached)return {editable:true,note:owner?"Detached array station "+owner.instanceId:"Independent physical member"};
    const instance=(model.array_instances||[]).find(i=>i.id===owner.instanceId);
    if(instance?.override_ownership?.[member.id])return {editable:true,note:"Existing explicit instance override · "+owner.instanceId};
    return {editable:false,note:"Linked array station "+owner.instanceId+"; use its explicit Member Edit override or detach the station first."};
  }catch(error){const message=error.message||String(error);return {editable:false,note:message.includes("Cross-station")?"Cross-station array member; use the owning array release operation, not this editor.":message};}
}
function assertEditableEnd(model,row){
  if(!row.release||row.member.pinned)throw Error("Legacy axial-only pins or invalid release flags cannot be changed by the ordinary joint editor.");
  if(!jointMemberAxes(row.member))throw Error("Local axes are ambiguous or unavailable; review member orientation first.");
  const owner=jointEndOwnership(model,row.member);
  if(!owner.editable)throw Error(owner.note);
}
export function planJointBendingBatch(model,{portId,targetEnds,mode,confirmRigid=false}){
  if(!["pin","rigid"].includes(mode)||!Array.isArray(targetEnds)||!targetEnds.length||typeof confirmRigid!=="boolean")throw Error("Select exact connected member ends and an existing pinned or rigid bending action.");
  const ports=(model.joint_ports||[]).filter(p=>p.id===portId);
  if(ports.length!==1)throw Error("Select one exact shared port.");
  const rows=incidentJointEnds(model,portId),seen=new Set(),review=[];
  for(const target of targetEnds){
    const key=JSON.stringify([target.memberId,target.end]);
    if(seen.has(key))throw Error("Select distinct connected ends.");
    seen.add(key);
    const r=rows.filter(x=>x.member.id===target.memberId&&x.end===target.end);
    if(r.length!==1)throw Error("A selected end is not attached to this exact port.");
    assertEditableEnd(model,r[0]);
    const before=r[0].release.slice(),after=[...before.slice(0,4),mode==="pin",mode==="pin"];
    review.push({memberId:target.memberId,end:target.end,portId,before,after,axes:jointMemberAxes(r[0].member),changed:before.some((v,k)=>v!==after[k])});
  }
  const changed=review.filter(r=>r.changed);
  const finalRows=rows.map(r=>review.find(x=>x.memberId===r.member.id&&x.end===r.end)?.after??r.release);
  const requiresRigid=changed.length>0&&FLEXIBLE_PORTS.has(ports[0].connection_kind)&&finalRows.every(x=>validFlags(x)&&!x.some(Boolean));
  if(requiresRigid&&!confirmRigid)throw Error("Closing the final supported release requires explicit confirmation of rigid shared-port intent.");
  if(confirmRigid&&!requiresRigid)throw Error("Rigid port confirmation applies only when closing the final supported release.");
  let draft=model;
  for(const [index,r] of changed.entries())draft=patchJointEndReleases(draft,{portId,memberId:r.memberId,end:r.end,rotations:r.after.slice(3),setPortRigid:requiresRigid&&index===changed.length-1});
  return {model:draft,rows:review,changed:changed.length,portBefore:ports[0].connection_kind,portAfter:requiresRigid?"rigid":ports[0].connection_kind};
}
/** Read only the exact registered source and current solved component result.
 * A matching declaration is not a resistance assessment.
 */
export function jointCapacityContext(model,portId,member,end,result=null){
  const support=(model.supports||[]).find(s=>s.port_id===portId);
  if(support){
    const actual=result?.component_design?.connections?.[support.id];
    return {scope:"support",source:support.id,status:actual?.status??"NOT_EVALUATED",freshness:result?"CURRENT_RESULT":"NO_CURRENT_RESULT",reason:actual?.reason??"Dedicated baseplate/support assessment; member-end release does not establish physical capacity."};
  }
  const specs=(Array.isArray(model.design_opts?.joint_connection_checks)?model.design_opts.joint_connection_checks:[]).filter(s=>s?.member_id===member.id&&s.end===end);
  if(!specs.length)return {scope:"internal",source:null,status:"NOT_EVALUATED",freshness:result?"CURRENT_RESULT":"NO_CURRENT_RESULT",reason:"No physical resistance definition assigned to this member end."};
  if(specs.length!==1)return {scope:"internal",source:null,status:"NOT_EVALUATED",freshness:"RECONFIRM_REQUIRED",reason:"Duplicate member-end physical definitions; review exact binding."};
  const s=specs[0],axes=jointMemberAxes(member);
  const binding=s.port_id===portId&&s.section===member.section&&s.code_basis===model.code_basis&&s.rotation_deg===(member.rotation_deg??0)&&
    s.rotated_90===Boolean(member.rotated_90)&&["x","y","z"].includes(s.plane)&&finitePoint(s.offset_nuv_mm)&&axes&&finitePoint(s.axis_xyz)&&s.axis_xyz.every((x,k)=>Math.abs(x-axes.x[k])<=1e-8);
  const base={scope:"internal",source:s.reference||"Declared "+(s.type||"connection")+" definition (reference not supplied)",definitionType:s.type,definitionPort:s.port_id};
  if(s.reconfirm_required===true)return {...base,status:"NOT_EVALUATED",freshness:"RECONFIRM_REQUIRED",reason:s.reconfirm_reason||"Physical connection inputs need reconfirmation."};
  if(!binding)return {...base,status:"NOT_EVALUATED",freshness:"RECONFIRM_REQUIRED",reason:"Declared connection binding changed or incomplete: check exact port, section, code, orientation and datum."};
  if(!result)return {...base,status:"NOT_EVALUATED",freshness:"NO_CURRENT_RESULT",reason:"Definition present; solve the current model to assess its applicable components."};
  const results=result.component_design?.joint_connections?.checks;
  const records=(Array.isArray(results)?results:[]).filter(r=>r.member_id===member.id&&r.end===end);
  if(records.length!==1||(records[0].port_id!=null&&records[0].port_id!==portId))return {...base,status:"NOT_EVALUATED",freshness:"CURRENT_RESULT",reason:"No unique current solved component record for this exact end."};
  const r=records[0],status=["REVIEW","FAIL","NOT_EVALUATED"].includes(r.status)?r.status:"NOT_EVALUATED";
  const cases=Object.entries(r.cases||{}).map(([name,c])=>({name,status:c.status,reason:c.reason??null,ur:Number.isFinite(c.ur)?c.ur:null}));
  return {...base,status,freshness:r.bearing_basis_status==="RECONFIRM_REQUIRED"?"RECONFIRM_REQUIRED":"CURRENT_RESULT",
    reason:r.reason||r.bearing_basis_reason||(status==="NOT_EVALUATED"?"Applicable physical resistance checks are incomplete.":"Component screen only, not connection qualification."),cases};
}
export function jointDofText(v){return validFlags(v)?v.map(x=>x?"Released":"Retained"):JOINT_DOFS.map(()=>"Unknown");}

const dom = (tag,text) => {
  const element = document.createElement(tag);
  if (text != null) element.textContent = text;
  return element;
};
const svgNode = (tag, attributes, text) => {
  const element = document.createElementNS("http://www.w3.org/2000/svg",tag);
  for (const [key,value] of Object.entries(attributes)) element.setAttribute(key,String(value));
  if (text != null) element.textContent = text;
  return element;
};
function sketch(port, rows, selected, activate) {
  const result = svgNode("svg",{viewBox:"0 0 308 164",width:"100%",height:160,role:"group","aria-label":"Connected parts sketch; select a member end here or below"});
  const directions = rows.map(row=>{
    const d=finitePoint(row.far)&&finitePoint(port.xyz_m)?row.far.map((v,i)=>v-port.xyz_m[i]):[0,0,0];
    const len=Math.hypot(...d);
    return len>0?d.map(v=>v/len):d;
  });
  // Oblique (not to scale) helps distinguish members across several elevations.
  // Axes/parallels can still overlap; exact keys are also listed in the selector.
  const origin=[154,81];
  rows.forEach((row,index)=>{
    const [dx,dy,dz]=directions[index];
    const delta=[dx+.55*dz,-dy-.36*dz];
    const norm=Math.hypot(...delta);
    if (norm<1e-7) return;
    const [x,y]=origin.map((v,i)=>v+delta[i]*66/norm);
    const isSelected=row===selected;
    const path=svgNode("g",{role:"button",tabindex:0,"aria-label":`Select ${row.member.id}, end ${row.end}`,"aria-pressed":isSelected});
    const target=svgNode("line",{x1:origin[0],y1:origin[1],x2:x,y2:y,stroke:"transparent","stroke-width":22});
    const line=svgNode("line",{x1:origin[0],y1:origin[1],x2:x,y2:y,stroke:isSelected?"#e58b18":"currentColor","stroke-width":isSelected?4:2});
    const mark=svgNode("circle",{cx:x,cy:y,r:9,fill:"Canvas",stroke:"currentColor"});
    const label=svgNode("text",{x,y:y+4,"text-anchor":"middle","font-size":10,fill:"currentColor"},String(index+1));
    path.append(target,line,mark,label);
    path.addEventListener("click",()=>activate(index));
    path.addEventListener("keydown",e=>{
      if (e.key==="Enter" || e.key===" ") { e.preventDefault();activate(index); }
    });
    result.append(path);
  });
  result.append(svgNode("circle",{cx:origin[0],cy:origin[1],r:6,fill:"Canvas",stroke:"currentColor","stroke-width":2}));
  result.append(svgNode("text",{x:6,y:155,fill:"currentColor","font-size":10},"Oblique view · not to scale"));
  return result;
}

function actionButton(label,fn){const b=dom("button",label);b.type="button";b.className="secondary";b.addEventListener("click",fn);return b;}
function makeTable(head,cls="wb-joint-dof-grid"){
  const t=dom("table");t.className=cls;const header=t.createTHead().insertRow();
  for(const label of head){const th=dom("th",label);th.scope="col";header.append(th);}
  return {table:t,body:t.createTBody()};
}
function releaseCells(tr,flags,short=true){
  for(const [i,state] of jointDofText(flags).entries()){
    const cell=tr.insertCell();cell.textContent=short?({Retained:"Ret",Released:"Rel",Unknown:"?"}[state]):state;
    cell.title=JOINT_DOFS[i]+" "+state;cell.dataset.dof=JOINT_DOFS[i];cell.dataset.releaseState=state;
    cell.setAttribute("aria-label",cell.title);
  }
}
function axisDisplay(member){
  const axes=jointMemberAxes(member),panel=dom("div");panel.className="wb-joint-local-axis";
  panel.append(dom("strong","Local member axes · +x from i to j at either end"));
  if(!axes){panel.append(dom("p","Axes unavailable: near-vertical/horizontal tolerance ambiguity, invalid geometry or rotation. No orientation inferred."));return panel;}
  const diagram=svgNode("svg",{viewBox:"0 0 160 94",width:"100%",height:94,role:"img","aria-label":"Selected member local x y z directions in global XYZ"});
  const colors={x:"#b33838",y:"#15774b",z:"#205e9e"};
  const project=([x,y,z])=>[x+.55*z,-y-.36*z],origin=[80,48];
  for(const [key,v] of Object.entries(axes)){
    const [u,w]=project(v),x=origin[0]+u*32,y=origin[1]+w*32;
    diagram.append(svgNode("line",{x1:origin[0],y1:origin[1],x2:x,y2:y,stroke:colors[key],"stroke-width":2.5}),
      svgNode("circle",{cx:x,cy:y,r:2.8,fill:colors[key]}),svgNode("text",{x:x+4,y:y-4,fill:colors[key],"font-size":11,"font-weight":"bold"},"+"+key));
  }
  diagram.append(svgNode("circle",{cx:80,cy:48,r:3,fill:"currentColor"}));
  const table=makeTable(["Local","Global X","Global Y","Global Z"]);
  table.table.dataset.jointAxes="true";
  for(const [key,v] of Object.entries(axes)){
    const tr=table.body.insertRow();tr.insertCell().textContent="+"+key;
    for(const value of v){const td=tr.insertCell();td.textContent=String(Number(value.toPrecision(6)));td.dataset.axisValue=String(value);}
  }
  const note=dom("p","Section roll "+(member.rotation_deg??0)+"° · "+(member.rotated_90?"90° property swap active; not an additional geometric roll.":"No 90° property swap.")+" · basis: existing PyNiteFEA 3.3.0 member orientation.");
  note.className="muted";const grid=dom("div");grid.className="wb-joint-axis-layout";grid.append(diagram,table.table);panel.append(grid,note);return panel;
}
function supportDofDisplay(support){
  const div=dom("div");div.className="wb-joint-support-basis";
  if(!support){div.append(dom("p","No external support assigned at this port. Shared connectivity is not a fixed boundary."));return div;}
  const caption=dom("strong","External support "+support.id+" · global XYZ (not member-local releases)");
  const table=makeTable(JOINT_DOFS.map(x=>x.toUpperCase()));
  const tr=table.body.insertRow(),valid=validFlags(support.restraint_6dof);
  for(const [i,k] of JOINT_DOFS.map(x=>x.toUpperCase()).entries()){
    const td=tr.insertCell(),s=support.spring_stiffness_6dof?.[k];
    td.textContent=!valid?"Unknown":support.restraint_6dof[i]&&s!=null?"Conflict":support.restraint_6dof[i]?"Fixed":s!=null?"Spring":"Free";
    if(s!=null)td.title="Declared stiffness "+s+" "+(i<3?"kN/m":"kN·m/rad")+" · "+(support.spring_directions?.[k]??"bilateral");
  }
  div.append(caption,table.table);return div;
}
export function renderJointReleasePreview(host,rows,{portBefore=null,portAfter=null}={}){
  const t=makeTable(["Exact end",...JOINT_DOFS]);
  for(const r of rows){
    const tr=t.body.insertRow();tr.insertCell().textContent=r.memberId+" · "+r.end+" · "+r.portId;
    for(const [k,v] of r.after.entries()){
      const td=tr.insertCell(),before=r.before[k]?"Rel":"Ret",after=v?"Rel":"Ret";
      td.textContent=before===after?after:before+" → "+after;td.classList.toggle("wb-joint-dof-changed",before!==after);
      td.dataset.dof=JOINT_DOFS[k];td.dataset.releaseState=v?"Released":"Retained";
    }
  }
  const note=dom("p","Ret = retained; Rel = released. Preview only — topology, loads and physical connection definitions are unchanged.");
  host.replaceChildren(note,t.table);
  if(portBefore!==portAfter)host.append(dom("p","Shared port intent: "+portBefore+" → "+portAfter+" (explicit confirmation)."));
}
export function renderJointContext(host, {
  model, port, memberId=null, end=null, getModel=()=>model, onCommit=()=>{},
  onStatus=()=>{}, onSelect=()=>{}, onFurtherAssessment=()=>{}, onCopyToSimilar=null, onReviewOwnership=()=>{}, onBaseplate=()=>{}, result=null,
}={}) {
  const portId = typeof port === "string" ? port : port?.id;
  const node = (model?.joint_ports || []).find(p=>p.id===portId);
  if (!node) return false;
  const rows = incidentJointEnds(model, portId);
  const support = (model.supports || []).find(s=>s.port_id===portId);
  const found = rows.findIndex(r=>r.member.id===memberId&&r.end===end);
  let selected = found<0?0:found;
  const title = dom("strong",`Joint ${portId}`);
  title.dataset.jointPort=portId;
  const description = dom("p",`Topology: ${rows.length} connected member end${rows.length===1?"":"s"} · exact shared port · XYZ ${node.xyz_m?.join(", ")} m`);
  const portIntent=dom("p","Declared port intent: "+(PORT_INTENT.get(node.connection_kind)||node.connection_kind||"Welded moment joint (legacy default)")+". Not physical connection capacity.");
  description.className="muted";
  const intentNote=node.spec?dom("p", "Declared port specification: "+node.spec):null;
  const visual = dom("div");
  const controls = dom("div");
  host.replaceChildren(title,description,portIntent,...(intentNote?[intentNote]:[]),visual,supportDofDisplay(support),controls);
  if(flags(node.releases_6dof)?.some?.(Boolean)||node.stiffness_6dof&&Object.keys(node.stiffness_6dof).length||node.eccentric_offset_xyz_m?.some?.(Boolean)||node.connection_kind==="semi_rigid")host.insertBefore(dom("p","Unsupported port-level release, stiffness, offset or semi-rigid behavior; correct the explicit analytical model before editing."),visual);
  if(support)host.insertBefore(actionButton("Open graphical baseplate detail",onBaseplate),controls);
  if (!rows.length) {
    controls.append(dom("p","No member ends connect to this port. Crossing lines without a shared port are not joints."));
    return true;
  }
  const selectLabel=dom("label","Connected member end ");
  const select=dom("select");
  select.setAttribute("aria-label","Connected member end");
  rows.forEach((r,k)=>{const o=dom("option",`${k+1}. ${r.member.id} · ${END_TITLE[r.end]} · ${r.member.section||"section not set"}`);o.value=String(k);select.append(o);});
  selectLabel.append(select);
  const detail=dom("div");
  const topology=dom("div");topology.className="wb-joint-topology";
  const selectedSummary=dom("div");selectedSummary.className="wb-joint-selected-summary";selectedSummary.setAttribute("aria-live","polite");
  const batch=dom("details");batch.className="wb-joint-batch";
  batch.append(dom("summary","Preview bending releases on multiple connected ends"));
  const picker=dom("div");picker.className="wb-joint-batch-list";
  const picked=[];
  for(const r of rows){
    const label=dom("label"),tick=dom("input");tick.type="checkbox";
    tick.setAttribute("aria-label",`Batch select ${r.member.id} ${r.end}-end`);
    let hold="";try{assertEditableEnd(model,r);}catch(e){hold=e.message||String(e);}
    tick.disabled=Boolean(hold);
    label.append(tick,document.createTextNode(r.member.id+" · "+r.end+(hold?" · HELD: "+hold:"")));picker.append(label);picked.push({tick,memberId:r.member.id,end:r.end});
  }
  const modeLabel=dom("label","Batch bending behavior"),mode=dom("select");mode.setAttribute("aria-label","Batch bending behavior");
  for(const [v,label] of [["pin","Pinned bending — release Ry and Rz"],["rigid","Rigid bending — retain Ry and Rz"]]){const o=dom("option",label);o.value=v;mode.append(o);}
  modeLabel.append(mode);
  const rigidOption=dom("label","Confirm rigid shared-port intent only if final release closes"),rigidTick=dom("input");rigidTick.type="checkbox";rigidOption.prepend(rigidTick);
  rigidOption.hidden=!FLEXIBLE_PORTS.has(node.connection_kind);
  const previewHost=dom("div");previewHost.className="wb-joint-batch-preview";
  let plan=null;
  const apply=actionButton("Apply reviewed joint ends",()=>{
    try{if(!plan||getModel()!==model)throw Error("Model or selection changed; preview the joint ends again.");
      if(!plan.changed){onStatus("No end release changes.");return;}
      if(onCommit(plan.model,"joint_batch_release")!==false)onStatus("Applied "+plan.changed+" reviewed member end(s) in one edit. Re-run analysis; physical capacity unchanged.");
    }catch(e){onStatus(e.message||String(e));}
  });apply.disabled=true;
  const invalidate=()=>{plan=null;apply.disabled=true;previewHost.replaceChildren();};
  picker.addEventListener("change",invalidate);mode.addEventListener("change",invalidate);rigidTick.addEventListener("change",invalidate);
  const preview=actionButton("Preview selected joint ends",()=>{
    invalidate();
    try{if(getModel()!==model)throw Error("Model changed; reopen this exact joint.");
      plan=planJointBendingBatch(model,{portId,targetEnds:picked.filter(p=>p.tick.checked).map(({memberId,end})=>({memberId,end})),mode:mode.value,confirmRigid:rigidTick.checked});
      renderJointReleasePreview(previewHost,plan.rows,plan);apply.disabled=!plan.changed;
      onStatus(plan.changed+" end change(s) previewed; model unchanged.");
    }catch(e){onStatus(e.message||String(e));}
  });
  batch.append(dom("p","Only chosen exact ends are edited; preserve translations, torsion, legacy pins and array ownership. No capacity or stiffness inferred."),picker,modeLabel,rigidOption,preview,previewHost,apply);
  controls.append(selectLabel,selectedSummary,topology,batch,detail);
  function activate(k, focusSketch=false) {
    selected=k;
    renderEnd();
    if (focusSketch) visual.querySelectorAll('[role="button"]')[k]?.focus();
    const row=rows[k];
    onSelect(row.member.id,row.end,portId);
  }
  select.addEventListener("change",()=>activate(Number(select.value)));
  function renderEnd() {
    const row=rows[selected];
    const legacy=row.member.pinned===true;
    const to=dom("p",`End ${END_TITLE[row.end]} · other port ${row.otherPortId}`);
    visual.replaceChildren(sketch(node,rows,row,k=>activate(k,true)));
    select.value=String(selected);
    detail.replaceChildren(to);
    const assessment=jointCapacityContext(model,portId,row.member,row.end,result);
    selectedSummary.replaceChildren(dom("strong","Physical capacity: "+assessment.status+" · "+assessment.freshness.replaceAll("_"," ")),dom("small","Source: "+(assessment.source||"Not supplied")));
    selectedSummary.dataset.jointSummaryStatus=assessment.status;
    const grid=makeTable(["Connected end",...JOINT_DOFS]);
    for(const [index,r] of rows.entries()){
      const tr=grid.body.insertRow();tr.dataset.jointEnd=r.member.id+":"+r.end;tr.classList.toggle("wb-joint-selected-row",index===selected);
      const pick=actionButton((index+1)+". "+r.member.id+" · "+r.end,()=>activate(index));pick.setAttribute("aria-label","Inspect "+r.member.id+" "+r.end+"-end");pick.setAttribute("aria-pressed",String(index===selected));
      tr.insertCell().append(pick);releaseCells(tr,r.release);
    }
    topology.replaceChildren(dom("p","All connected member ends · Ret = retained · Rel = released · ? = unknown"),grid.table);
    if(!support&&rows.length>=2){
      const quick=dom("div","");quick.className="wb-joint-quick-assess";
      for(const [index,r] of rows.entries()){
        const assess=actionButton(r.member.id+" · "+r.end+" assessment",()=>{if(getModel()!==model){onStatus("The model changed; reopen this joint before assessment.");return;}activate(index);onFurtherAssessment(r.member.id,r.end);});
        assess.setAttribute("aria-label","Assess weld or bolt "+r.member.id+" "+r.end+"-end");quick.append(assess);
      }
      topology.append(dom("p","Open exact physical member-end assessment"),quick);
    }
    detail.append(axisDisplay(row.member));
    const ownership=jointEndOwnership(model,row.member);const ownerText=dom("p","Edit ownership: "+ownership.note);ownerText.className=ownership.editable?"muted":"wb-health-warning";detail.append(ownerText);
    if(!ownership.editable&&ownership.note.includes("array"))detail.append(actionButton("Open owning array controls",onReviewOwnership));
    const assumptions=dom("fieldset");
    assumptions.append(dom("legend","1. Analysis: how this member end rotates"));
    const scope=dom("p","Local member axes, not global axes. Rx twists about the member; Ry and Rz bend. Retained DOFs share the analytical node, not an external restraint or physical moment capacity.");
    scope.className="muted";
    assumptions.append(scope);
    detail.append(assumptions);
    const rotations = (row.release??[]).slice(3);
    const presetLabel=dom("label","End behaviour ");
    const preset=dom("select");
    preset.setAttribute("aria-label","End behaviour");
    for(const [code,label] of [["rigid","Rigid bending — keep Ry and Rz"],["pin","Pinned bending — release Ry and Rz"],["custom","Custom rotation releases"]]){
      const option=dom("option",label); option.value=code; preset.append(option);
    }
    const initial = rotations[0] || rotations[1]!==rotations[2] ? "custom" : rotations[1] ? "pin" : "rigid";
    preset.value=initial;
    presetLabel.append(preset);
    const fields=dom("div");
    const checks=["Release Rx (torsion)","Release Ry (bending)","Release Rz (bending)"].map((label,k)=>{
      const wrap=dom("label",label);
      const c=dom("input");c.type="checkbox";c.checked=rotations[k];wrap.prepend(c);fields.append(wrap);return c;
    });
    const current=dom("p",!row.release?"Invalid release flags in the imported model. Correct the canonical model first.":JOINT_DOFS.map((axis,i)=>axis+" "+jointDofText(row.release)[i]).join(" · ")+". Translation flags are preserved by this editor.");
    const rigidLabel=dom("label","If closing the final release, explicitly change the shared port intent to rigid");
    const rigid=dom("input");rigid.type="checkbox";rigidLabel.prepend(rigid);
    const showCustom=()=>fields.hidden=preset.value!=="custom";
    preset.addEventListener("change",()=>{
      if (preset.value!=="custom") {
        checks[0].checked=rotations[0];
        const bending=preset.value==="pin"?PIN_ROTATIONS:[false,false];
        checks[1].checked=bending[0];checks[2].checked=bending[1];
      }
      showCustom();
    });
    showCustom();
    assumptions.append(current);
    if (legacy) {
      assumptions.append(dom("p","Legacy axial-only pinned member. The solver sets releases at both ends; this editor leaves that preset unchanged."));
    } else if(row.release && ownership.editable && jointMemberAxes(row.member)) {
      assumptions.append(presetLabel,fields);
      if (FLEXIBLE_PORTS.has(node.connection_kind)) assumptions.append(rigidLabel);
      const apply=dom("button","Apply end releases");apply.type="button";
      apply.addEventListener("click",()=>{
        try {
          if (getModel()!==model) throw Error("The model changed; reopen this joint and review the selected member end.");
          const nextRotations=checks.map(c=>c.checked);
          if (nextRotations.every((v,i)=>v===rotations[i])&&!rigid.checked) {
            onStatus("No end release changes.");return;
          }
          assertEditableEnd(model,row);
          const next=patchJointEndReleases(model,{portId,memberId:row.member.id,end:row.end,rotations:nextRotations,setPortRigid:rigid.checked});
          if(onCommit(next,"joint_end_release")!==false) onStatus("End releases updated. Re-run analysis and check stability; connection capacity is separate.");
        } catch (err) { onStatus(err.message||String(err)); }
      });
      assumptions.append(apply);
      if (onCopyToSimilar) {
        const copyBtn = dom("button", "Choose similar ends · copy releases");
        copyBtn.type = "button";
        copyBtn.className = "secondary";
        copyBtn.addEventListener("click", () => {
          if (getModel() !== model) { onStatus("The model changed; reopen this joint before copying."); return; }
          onCopyToSimilar(row.member.id, row.end, portId, Boolean(assigned));
        });
        assumptions.append(copyBtn);
      }
    }
    const capacity=dom("fieldset");
    capacity.append(dom("legend","2. Design: weld or bolt-group assessment"));
    const assigned=(Array.isArray(model.design_opts?.joint_connection_checks)?model.design_opts.joint_connection_checks:[])
      .find(spec=>spec?.member_id===row.member.id&&spec?.end===row.end&&spec?.port_id===portId);
    const status=dom("strong","Physical capacity: "+assessment.status+" · "+assessment.freshness.replaceAll("_"," "));
    status.dataset.capacityStatus=assessment.status;status.dataset.capacityFreshness=assessment.freshness;
    capacity.append(status,dom("p","Source: "+(assessment.source||"Not supplied")),dom("p",assessment.reason));
    if(assessment.cases?.length){
      const ct=makeTable(["Current named case","Component status","UR (reported)"]);
      for(const c of assessment.cases){const tr=ct.body.insertRow();for(const v of [c.name,c.status+(c.reason?" · "+c.reason:""),c.ur==null?"Not reported":String(Number(c.ur.toPrecision(6)))])tr.insertCell().textContent=v;}
      capacity.append(ct.table);
    }
    capacity.append(dom("p",support?"At a support, use the dedicated baseplate assessment.":rows.length<2?
      "Weld or bolt-group assessment requires an internal joint.":"Capacity is not inferred from releases. Use signed solved actions and declared geometry and resistance."));
    if (!support && rows.length>=2) {
      capacity.append(dom("p",assigned?`${assigned.type==="weld"?"Weld":"Bolt"} definition present; solve and check applicability and validity separately.`:"No capacity definition assigned to this member end."));
      const further=dom("button","Open weld / bolt assessment");further.type="button";
      further.addEventListener("click",()=> {
        if (getModel()!==model) { onStatus("The model changed; reopen this joint before assessment.");return; }
        onFurtherAssessment(row.member.id,row.end);
      });
      capacity.append(further);
    }
    detail.append(capacity);
    if (row.otherPortId && row.otherPortId!==portId) {
      const other=dom("button",`View other end · ${row.otherPortId}`);other.type="button";
      other.addEventListener("click",()=>{
        if(getModel()!==model){onStatus("The model changed; reopen this joint.");return;}
        onSelect(row.member.id,row.otherEnd,row.otherPortId);
      });
      detail.append(other);
    }
  }
  renderEnd();
  return true;
}
