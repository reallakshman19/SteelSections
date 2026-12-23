// Member-end analysis releases and physical connection checks are separate.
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

export function renderJointContext(host, {
  model, port, memberId=null, end=null, getModel=()=>model, onCommit=()=>{},
  onStatus=()=>{}, onSelect=()=>{}, onFurtherAssessment=()=>{}, onCopyToSimilar=null,
}={}) {
  const portId = typeof port === "string" ? port : port?.id;
  const node = (model?.joint_ports || []).find(p=>p.id===portId);
  if (!node) return false;
  const rows = incidentJointEnds(model, portId);
  const support = (model.supports || []).find(s=>s.port_id===portId);
  const found = rows.findIndex(r=>r.member.id===memberId&&r.end===end);
  let selected = found<0?0:found;
  const title = dom("strong",`Joint ${portId}`);
  const description = dom("p",`${PORT_INTENT.get(node.connection_kind) || node.connection_kind || "Welded moment joint (legacy default)"} · ${rows.length} connected member end${rows.length===1?"":"s"}${support?` · support ${support.id}`:""}`);
  description.className="muted";
  const intentNote=node.spec?dom("p", "Declared port specification: "+node.spec):null;
  const visual = dom("div");
  const controls = dom("div");
  host.replaceChildren(title,description,...(intentNote?[intentNote]:[]),visual,controls);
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
  controls.append(selectLabel,detail);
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
    const assumptions=dom("fieldset");
    assumptions.append(dom("legend","1. Analysis: how this member end rotates"));
    const scope=dom("p","Local member axes, not global axes. Rx twists about the member; Ry and Rz are bending rotations. This does not choose a weld, bolt, or design resistance.");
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
    const current=dom("p",!row.release?"Invalid release flags in the imported model. Correct the canonical model first.":`At this end: ${["Rx","Ry","Rz"].map((axis,i)=>`${axis} ${rotations[i]?"released":"retained"}`).join(" · ")}. Translations: ${row.release.slice(0,3).some(Boolean)?"existing release(s) preserved":"retained"}.`);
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
    } else if(row.release) {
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
