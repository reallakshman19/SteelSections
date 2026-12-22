/** Nominal coordinate starters. No geometry is applied by this module. */
const planeLabels = { x: "end face x", y: "side y", z: "side z" };
const finite = x => typeof x === "number" && Number.isFinite(x);
const positive = x => finite(x) && x > 0;
const required = x => typeof x === "string" && x.trim() !== "";
const n = (x, label) => {
  if (!finite(x) && !(required(x) && Number.isFinite(Number(x)))) throw Error(label + " is required and must be finite.");
  return Number(x);
};
const zeroClean = v => Object.is(v, -0) ? 0 : v;
const axes = ["x", "y", "z"];
const mm = m => m * 1000;

function binding({ model, member, end, plane, sections, offset }) {
  if (!Array.isArray(model?.members)) throw Error("Open a model and select its exact member end.");
  const id = typeof member === "string" ? member : member?.id;
  const match = model.members.filter(m => m.id === id);
  if (!required(id) || match.length !== 1 || !["i", "j"].includes(end)) throw Error("Select an exact member ID and end i or j.");
  if (!Object.hasOwn(planeLabels, plane)) throw Error("Select an explicit plane normal.");
  const m = match[0], port = end === "i" ? m.ni_port : m.nj_port;
  if (!required(port) || model.joint_ports?.filter(p => p.id === port).length !== 1 ||
      model.supports?.some(p => p.port_id === port) || model.members.filter(v => v.ni_port === port || v.nj_port === port).length < 2) {
    throw Error("Select a non-baseplate internal joint.");
  }
  const ij = ["i", "j"].map(k => axes.map(a => m[a+k+"_m"]));
  if (!ij.flat().every(finite) || !(Math.hypot(...ij[0].map((v, i) => v - ij[1][i])) > 0)) throw Error("Member endpoints do not define a nonzero finite axis.");
  const rot = m.rotation_deg ?? 0, swap = m.rotated_90 ?? false;
  if (!finite(rot) || typeof swap !== "boolean") throw Error("Member section orientation is invalid.");
  if (model.custom_sections?.some(s => s.name === m.section)) throw Error("A custom section is not accepted as sourced template geometry.");
  const matched = (sections ?? []).filter(s => s.name === m.section);
  if (matched.length !== 1) throw Error("Load the exact sourced section for this member.");
  const s = matched[0];
  if (!required(s.source) || !required(s.source_line) ||
      ![s.D,s.B,s.t,s.T].every(positive)) throw Error("This section has no traceable nominal geometry.");
  const datum = typeof offset === "string" ? offset.split(",") : offset;
  if (!Array.isArray(datum) || datum.length !== 3) throw Error("Enter explicit face offset n,u,v in millimetres, including actual zeroes.");
  const nuv = datum.map((v,i) => n(v, ["Normal offset","u offset","v offset"][i]));
  // Fixed key order; captures every field consumed by the sizing algorithm, plus identity/source
  // and geometry/orientation changes that require the user to inspect their draft again.
  const basis = {
    id, end, plane, port, nuv, ij, rot, swap,
    code:model.code_basis??null, grade:model.grade??null,
    port_geometry:[...(model.joint_ports.find(p=>p.id===port)?.xyz_m??[])],
    connected:model.members.filter(v=>v.ni_port===port||v.nj_port===port).map(v=>[v.id,v.section,v.rotation_deg??0,v.rotated_90??false]).sort((a,b)=>String(a[0]).localeCompare(String(b[0]))),
    section: {
      name:s.name,type:s.section_type,D:s.D,B:s.B,t:s.t,T:s.T,
      root:s.root_radius_m??null,root_source:s.root_radius_source??null,
      source:s.source,locator:s.source_line,publication:s.supplement_sha256??null
    }
  };
  return basis;
}

export function jointTemplateBasis(opts) { return binding(opts); }
export function sameJointTemplateBasis(a, b) { return !!a && !!b && JSON.stringify(a) === JSON.stringify(b); }

function weldRows(basis) {
  if (basis.plane !== "x") throw Error("Section weld guides are supported only on the x end face. Enter actual side-face geometry manually.");
  const {section:s,swap,end} = basis;
  const D=mm(s.D), B=mm(s.B), t=mm(s.t), T=mm(s.T), R=mm(s.root);
  if (!["UB","UC"].includes(s.type) || !positive(s.root) || !required(s.root_source) ||
      !(D > 2*(T+R) && B > t+2*R)) throw Error("Weld guides require a sourced UB or UC with explicit valid flange, web and rolled root dimensions.");
  const [normal,du,dv]=basis.nuv;
  if (normal !== 0) throw Error("Section weld guides require zero normal offset on the actual x end face.");
  const yFlange=(D-T)/2, yWeb=D/2-T-R, zFlange=B/2;
  const toUV=([y,z])=>{
    // m.rotation_deg already rotates the solver axes. rotated_90 additionally rotates
    // the physical section within those axes; j reverses z per core.face_actions.
    if (swap) [y,z]=[-z,y];
    return [zeroClean(y-du),zeroClean((end==="j"?-z:z)-dv)];
  };
  return [
    [[-yFlange,-zFlange],[-yFlange,zFlange]],
    [[-yWeb,0],[yWeb,0]],
    [[yFlange,-zFlange],[yFlange,zFlange]]
  ].map(([a,b])=>[...toUV(a),...toUV(b)]);
}

function axisStations(g, label) {
  const cells = n(g?.count, label+" count"), min = n(g?.min, label+" minimum edge"),
    max = n(g?.max, label+" maximum edge"), first = n(g?.first, label+" first-centre inset");
  if (!Number.isSafeInteger(cells) || cells < 1 || cells > 200 || !(min < max) || first < 0) throw Error(label+" needs 1–200 stations, ordered edges and a nonnegative inset.");
  const pitch = cells > 1 ? n(g?.pitch, label+" pitch") : 0;
  if (cells > 1 && !(pitch > 0)) throw Error(label+" pitch must be positive for multiple centres.");
  const v = Array.from({length:cells},(_,i)=>zeroClean(min+first+i*pitch));
  if (v.some((x,i)=>!finite(x)||x < min||x > max||i>0&&x <= v[i-1])) throw Error(label+" bolt centre lies outside entered edges or repeats.");
  return v;
}

export function generateJointTemplate(opts, type, grid) {
  const basis=binding(opts);
  if (type === "weld") return {basis,rows:weldRows(basis)};
  if (type !== "bolt") throw Error("Select weld or bolt geometry.");
  const u=axisStations(grid?.u,"u"),v=axisStations(grid?.v,"v");
  if (u.length*v.length>200) throw Error("A candidate bolt array is limited to 200 centres.");
  // Both directions are supplied in actual face-local u/v relative to the specified datum,
  // not inferred from section or converted again on the j face.
  return {basis,rows:v.flatMap(y=>u.map(x=>[x,y]))};
}

export function renderJointTemplates(host, options) {
  const {onStage=()=>{},onStatus=()=>{},getCurrent=()=>options}=options;
  const doc=host.ownerDocument;
  const mk=(tag,label)=>{const el=doc.createElement(tag);if(label!==undefined)el.textContent=label;return el;};
  const scope=mk("fieldset"), status=mk("p");
  status.className="muted";status.setAttribute("role","status");
  const tell=(message)=>{status.textContent=message;onStatus(message);};
  scope.append(mk("legend","Nominal coordinate starters"));
  host.replaceChildren(scope);
  let basis;
  try { basis=binding(options); }
  catch (err) {scope.append(mk("p",err.message));return;}
  scope.append(mk("p",`${basis.id} / ${basis.end} / ${planeLabels[basis.plane]} · ${basis.section.name} · section roll ${basis.rot}°${basis.swap?" and section +90°":""}`),
    mk("p",`${basis.section.source} · ${basis.section.locator}`),
    mk("p","These are editable candidate coordinates only. They do not establish actual effective weld lengths, throat, bolt clearance, resistance or connection suitability. Review the actual detail before applying."));
  const stage=(type,grid)=>{
    try {
      const live=getCurrent(),check=binding(live);
      if (!sameJointTemplateBasis(basis,check)) throw Error("Member, face, orientation, datum or section source changed. Refresh the starter before staging.");
      const result=generateJointTemplate(live,type,grid);
      onStage(type,result.rows,result.basis);
      tell("Staged "+result.rows.length+" editable candidate rows in the geometry editor. Nothing was applied.");
    } catch (err) {tell(err.message);}
  };
  const button=(caption,fn)=>{
    const btn=mk("button",caption);btn.type="button";btn.className="secondary";btn.addEventListener("click",fn);return btn;
  };
  try {
    weldRows(basis);
    scope.append(button("Stage nominal flange / web guides",()=>stage("weld")));
  } catch (err) {scope.append(mk("p",err.message));}

  const details=mk("details");details.append(mk("summary","Build bolt centre array"));
  details.append(mk("p","Enter plate edge coordinates and the first-centre inset in local u/v, relative to the declared face datum. Centres are bounded only by the entered edges; check required edge distances and spacing separately."));
  const fields={u:{},v:{}};
  for(const axis of ["u","v"]) {
    const group=mk("fieldset");group.append(mk("legend",axis+" direction"));
    for(const [key,label] of [["count","count"],["min","minimum edge (mm)"],["max","maximum edge (mm)"],["first","first-centre inset from minimum edge (mm)"],["pitch","pitch (mm; omit for one centre)"]]){
      const l=mk("label",axis+" "+label+" "),inp=mk("input");
      inp.type="number";inp.step=key==="count"?"1":"any";if(key==="count")inp.min="1";if(key==="first")inp.min="0";
      fields[axis][key]=inp;l.append(inp);group.append(l);
    }
    details.append(group);
  }
  details.append(button("Stage bolt centre array",()=>stage("bolt",Object.fromEntries(
    Object.entries(fields).map(([axis,fs])=>[axis,Object.fromEntries(Object.entries(fs).map(([k,i])=>[k,i.value]))])))));
  scope.append(details,status);
}
