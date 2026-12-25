import {areaLoadReceiptStatus} from "./workbench-area-loads.mjs";
import {loadCoverageNotice} from "./workbench-result-metrics.mjs";
import {deflectionReceipt,equilibriumReceipt,equilibriumStatusText} from "./engineering-status.mjs";
import {isAiscReference} from "./aisc-benchmark-sections.mjs";
import {resultReviewRows,resolveFullResultEnvelope} from "./workbench-results-explorer.mjs";
import {inspectRawWorkbench} from "./workbench-raw-contract.mjs";
import {pipeCustodyIssues} from "./workbench-pipe-custody.mjs";
// Reporting only: no edits, catalogue lookup fallback, factored-load invention,
// or solver calls. Mass excludes sleepers, connections and allowances.
import {reservedPublishedName,publishedDigestForName,publishedRevision} from "./published-supplement.mjs";
const known = n => typeof n==="number" && Number.isFinite(n);
const pos = n => known(n) && n>0;
const has = (o,k) => o!=null && Object.hasOwn(o,k);
const arr = v => Array.isArray(v)?v:[];
const blank = "Not supplied";
const na = "Not evaluated";
const norm = (a,b) => Math.hypot(...a.map((x,i)=>x-b[i]));
const point = a => Array.isArray(a)&&a.length===3&&a.every(known);
const actionKeys = ["FX","FY","FZ","MX","MY","MZ"];
const units = ["kN","kN","kN","kN·m","kN·m","kN·m"];
const rels = a=>["Dx","Dy","Dz","Rx","Ry","Rz"].filter((_,i)=>a?.[i]).join(", ");
const fmt = x => known(x)?String(x):x??"";
const safe = s=>String(s).replace(/[<>&"']/g,c=>({"<":"&lt;",">":"&gt;","&":"&amp;",'"':"&quot;","'":"&#39;"}[c]));
export const canonicalWorkbenchJSON = value=>JSON.stringify(value,(_,v)=>v&&typeof v==="object"&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);

function resolveSection(model, locked, custom, key) {
  const embedded=custom.get(key), row=locked.get(key);
  const bindings=model.metadata?.published_section_bindings;
  if(reservedPublishedName(key)){
    const digest=bindings?.[key];
    if(embedded||!row?.published_supplement||digest!==publishedDigestForName(key)||row.supplement_sha256!==digest)
      return {record:null,identity:"Unresolved published binding",source:"Published versioned identity must match the model binding",binding:digest};
    return {record:row,identity:"Published supplement "+publishedRevision(key),source:[row.source,row.source_line,row.elastic_reference_only?row.grade_scope:null].filter(Boolean).join(" · "),binding:digest};
  }
  if(embedded&&isAiscReference(key))return {record:embedded,identity:"AISC v16 elastic reference — source-bound project row",source:embedded.source_line,binding:embedded.source_row_sha256};
  if(embedded) return {record:embedded,identity:"Embedded custom — unverified",source:"Model custom_sections; "+(embedded.source_line||"no source locator declared")};
  if(row&&!row.published_supplement) return {record:row,identity:"Locked catalogue",source:row.source};
  return {record:null,identity:"Unresolved section",source:"Not present in the model or loaded locked catalogue"};
}

export function buildWorkbenchSchedules(model,sectionRows=[]) {
  const locked=new Map(arr(sectionRows).filter(r=>r?.name&&!r.custom&&!r.case_custom).map(r=>[r.name,r]));
  const custom=new Map(arr(model.custom_sections).filter(r=>r?.name).map(r=>[r.name,r]));
  const ports=new Map(),duplicatePorts=new Set(),duplicateMembers=new Set(),seenMembers=new Set();
  for(const p of arr(model.joint_ports)){if(ports.has(p.id))duplicatePorts.add(p.id);else ports.set(p.id,p);}
  for(const m of arr(model.members)){if(seenMembers.has(m.id))duplicateMembers.add(m.id);seenMembers.add(m.id);}
  const members=[],groups=new Map(),sectionGroups=new Map(),connected=new Map();
  const linked=(id,end)=>{if(!connected.has(id))connected.set(id,[]);connected.get(id).push(end);};
  for(const m of arr(model.members)){
    const span=m.physical_span_id||m.id;
    const a=ports.get(m.ni_port)?.xyz_m,b=ports.get(m.nj_port)?.xyz_m;
    const ma=[m.xi_m,m.yi_m,m.zi_m],mb=[m.xj_m,m.yj_m,m.zj_m];
    const ambiguous=duplicatePorts.has(m.ni_port)||duplicatePorts.has(m.nj_port),duplicate=duplicateMembers.has(m.id);
    const coordsValid=!ambiguous&&!duplicate&&point(a)&&point(b)&&point(ma)&&point(mb)&&norm(a,ma)<=1e-6&&norm(b,mb)<=1e-6&&norm(a,b)>0;
    const length=coordsValid?norm(a,b):null;
    const src=resolveSection(model,locked,custom,m.section),s=src.record;
    const massPerM=pos(s?.mass_kg_m)?s.mass_kg_m:null;
    const row={id:m.id,span,section:m.section,grade:model.grade,role:m.role,ni:m.ni_port,nj:m.nj_port,
      a,b,length,massPerM,mass:length!==null&&massPerM!==null?length*massPerM:null,
      source:src.source,sourceLine:s?.source_line,binding:src.binding,identity:src.identity,
      depth:s?.D,width:s?.B,area:s?.A,majorInertia:s?.Ixx,minorInertia:s?.Iyy,product:s?.product_standard,
      rotation:m.rotation_deg??0,rotated90:m.rotated_90===true,endI:rels(m.releases_i),endJ:rels(m.releases_j),pin:m.pinned===true,
      geometry:ambiguous?"Duplicate port ID; ambiguous endpoint geometry":duplicate?"Duplicate member ID; quantities withheld":!coordsValid?"Unresolved endpoint geometry":""};
    members.push(row);
    if(!groups.has(span))groups.set(span,[]);
    groups.get(span).push(row);
    linked(m.ni_port,m.id+" i");linked(m.nj_port,m.id+" j");
  }
  const physicalSpans=[];
  for(const [id,segments] of groups){
    let warning=segments.find(m=>m.geometry)?.geometry||"";
    if(!warning&&segments.length>1&&new Set(segments.map(r=>JSON.stringify([r.section,r.grade,r.identity,r.binding]))).size>1)warning="Mixed section identities within one declared physical span; quantities withheld";
    if(!warning&&segments.length>1){
      const first=segments[0];
      const axis=first.b.map((x,i)=>(x-first.a[i])/first.length);
      const project=p=>p.reduce((sum,x,i)=>sum+(x-first.a[i])*axis[i],0);
      const offset=(p,t)=>norm(p,first.a.map((x,i)=>x+t*axis[i]));
      const sections=segments.map(m=>{
        const x=project(m.a),y=project(m.b);
        return {m,start:x<y?m.ni:m.nj,end:x<y?m.nj:m.ni,a:Math.min(x,y),b:Math.max(x,y),off:Math.max(offset(m.a,x),offset(m.b,y))};
      });
      if(sections.some(s=>s.off>1e-6)) warning="Split span is not collinear; quantities withheld";
      else {
        sections.sort((a,b)=>a.a-b.a);
        for(let i=1;i<sections.length;i++){
          const gap=sections[i].a-sections[i-1].b;
          if(gap<-1e-6){warning="Overlapping segments; quantities withheld";break;}
          if(gap>1e-6){warning="Disconnected split segments; quantities withheld";break;}
          if(sections[i-1].end!==sections[i].start){warning="Coincident but independent ports; physical grouping withheld";break;}
        }
      }
    }
    if(warning) for(const r of segments){r.geometry=warning;r.length=null;r.mass=null;}
    const length=warning?null:segments.reduce((n,r)=>n+r.length,0);
    const knownMass=warning?0:segments.reduce((n,r)=>n+(r.mass??0),0);
    const mass=warning||segments.some(r=>r.mass===null)?null:knownMass;
    physicalSpans.push({id,segments:segments.map(s=>s.id),sections:[...new Set(segments.map(s=>s.section))],length,mass,knownMass,warning:warning||(mass===null?"Missing verified section mass":"")});
    for(const r of segments){
      const key=JSON.stringify([r.section,r.grade,r.identity,r.binding,r.source,r.massPerM]);
      let entry=sectionGroups.get(key);
      if(!entry){
        entry={section:r.section,grade:r.grade,identity:r.identity,binding:r.binding,source:r.source,sourceLine:r.sourceLine,
          massPerM:r.massPerM,spans:new Set(),verifiedSpans:new Set(),segments:0,knownLength:0,knownMass:0,unresolved:0};
        sectionGroups.set(key,entry);
      }
      entry.spans.add(id);if(!warning)entry.verifiedSpans.add(id);entry.segments++;
      if(!warning&&r.length!==null)entry.knownLength+=r.length;
      if(warning||r.mass===null)entry.unresolved++;
      else entry.knownMass+=r.mass;
    }
  }
  const takeoff=[...sectionGroups.values()].map(e=>({...e,spans:e.spans.size,verifiedSpans:e.verifiedSpans.size,
    mass:e.unresolved?null:e.knownMass}));
  const loads=arr(model.interface_loads).flatMap(l=>{
    const rows=Object.entries(l.actions_by_case||{});
    return (rows.length?rows:[["No load case",{}]]).map(([loadCase,v])=>({id:l.id,label:l.label,kind:l.interface_kind,
      target:l.target_id,targetType:l.target_type,station:l.station_ratio,position:l.xyz_m,eccentricity:l.eccentricity_xyz_m,
      reference:l.action_reference,friction:l.friction_mu,loadCase,...Object.fromEntries(actionKeys.map(k=>[k,has(v,k)&&known(v[k])?v[k]:null]))}));
  });
  const supportIds=new Map();
  for(const s of arr(model.supports)){
    if(!supportIds.has(s.port_id))supportIds.set(s.port_id,[]);
    supportIds.get(s.port_id).push(s);
  }
  const joints=arr(model.joint_ports).map(p=>({id:p.id,position:p.xyz_m,kind:p.connection_kind,spec:p.spec,
    eccentricity:p.eccentric_offset_xyz_m,releases:rels(p.releases_6dof),members:connected.get(p.id)||[],
    supports:(supportIds.get(p.id)||[]).map(s=>s.id),stiffness:p.stiffness_6dof??null}));
  const excluded=physicalSpans.filter(s=>s.length===null).length;
  return {members,physicalSpans,takeoff,loads,joints,totals:{
    spans:physicalSpans.length,verifiedSpans:physicalSpans.length-excluded,segments:members.length,excluded,
    knownLength:physicalSpans.reduce((n,s)=>n+(s.length??0),0),
    knownMass:physicalSpans.reduce((n,s)=>n+s.knownMass,0),
    completeMass:duplicatePorts.size===0&&duplicateMembers.size===0&&physicalSpans.every(s=>s.mass!==null),
    ...(duplicatePorts.size||duplicateMembers.size?{topologyHold:"Duplicate port or member identities; only uniquely resolved quantities may be shown."}:{}),
  }};
}

const memberFields=[
 ["Member","id"],["Physical span","span"],["From port","ni"],["To port","nj"],["From XYZ (m)","a"],["To XYZ (m)","b"],["Role","role"],["Section","section"],["Model grade","grade"],
 ["Segment length (m)","length"],["Mass per metre (kg/m)","massPerM"],["Segment mass (kg)","mass"],["Depth (m)","depth"],["Width (m)","width"],
 ["Area (m²)","area"],["Ixx (m⁴)","majorInertia"],["Iyy (m⁴)","minorInertia"],["Product standard","product"],
 ["Rotation (°)","rotation"],["Rotated 90°","rotated90"],["Pinned","pin"],["End i releases (local)","endI"],["End j releases (local)","endJ"],
 ["Section identity","identity"],["Source","source"],["Source locator","sourceLine"],["Published binding SHA-256","binding"],["Geometry status","geometry"],
];
const spanFields=[["Physical span","id"],["Canonical member segments","segments"],["Sections","sections"],["Span length (m)","length"],["Span mass (kg)","mass"],["Known mass subtotal (kg)","knownMass"],["Coverage","warning"]];
const mtoFields=[["Section","section"],["Model grade","grade"],["Section identity","identity"],["Declared span groups represented","spans"],["Verified physical spans","verifiedSpans"],["Canonical member segments","segments"],
 ["Known centreline length (m)","knownLength"],["Mass per metre (kg/m)","massPerM"],["Known mass subtotal (kg)","knownMass"],["Total mass (kg)","mass"],
 ["Unresolved segments","unresolved"],["Source","source"],["Source locator","sourceLine"],["Published binding SHA-256","binding"]];
const loadFields=[["Load","id"],["Label","label"],["Interface kind","kind"],["Target kind","targetType"],["Target","target"],["Station ratio","station"],
 ["Global XYZ (m)","position"],["Eccentricity XYZ (m)","eccentricity"],["Action reference","reference"],["Friction μ","friction"],["Case","loadCase"],
 ...actionKeys.map((k,i)=>[k+" ("+units[i]+")",k])];
const jointFields=[["Port","id"],["Global XYZ (m)","position"],["Connection kind","kind"],["Specification","spec"],["Eccentricity XYZ (m)","eccentricity"],
 ["Released DOFs","releases"],["Connected member ends","members"],["Supports","supports"],["Declared stiffness (model units)","stiffness"]];
export const SCHEDULES=[
 ["Member segments","members",memberFields],["Physical spans","physicalSpans",spanFields],["Material takeoff","takeoff",mtoFields],
 ["Entered interface actions (unfactored, signed)","loads",loadFields],["Joint-port register","joints",jointFields],
];

function field(row,key){
  const val=row[key];
  if(Array.isArray(val))return val.map(fmt).join(" | ");
  if(val&&typeof val==="object")return JSON.stringify(val);
  if(val===null||val===undefined)return blank;
  return fmt(val);
}
const csvCell=(value,numeric=false)=>{
  let s=String(value);
  if(!numeric&&/^[\u0000-\u0020]*[=+@-]/.test(s))s="'"+s; // Untrusted text; preserve signed numeric cells.
  return '"'+s.replaceAll('"','""')+'"';
};
export function workbenchScheduleCSV(kind,schedule){
  const fields=SCHEDULES.find(([,k])=>k===kind)?.[2];
  if(!fields)throw Error("Unknown schedule: "+kind);
  return [fields.map(([h])=>csvCell(h)).join(","),...schedule[kind].map(row=>fields.map(([,k])=>csvCell(field(row,k),known(row[k]))).join(","))].join("\r\n")+"\r\n";
}

export function matchingWorkbenchResult(model,bound){
  if(pipeCustodyIssues(model).length||inspectRawWorkbench(model).length)return null;
  const {model:solved,payload}=bound||{};
  if(!solved||!payload?.result||canonicalWorkbenchJSON(model)!==canonicalWorkbenchJSON(solved))return null;
  if(typeof payload.input_sha256!=="string"||!payload.input_sha256||payload.hashes?.canonical_sha256&&payload.hashes.canonical_sha256!==payload.input_sha256)return null;
  return payload;
}

// Keep desktop and print tables legible; CSV and raw JSON retain all fields.
const SHOWN = {
  members:new Set(["id","span","ni","nj","section","grade","length","massPerM","mass","identity","geometry"]),
  takeoff:new Set(["section","grade","identity","knownLength","massPerM","knownMass","mass","source","sourceLine","unresolved"]),
  loads:new Set(["id","target","station","reference","loadCase",...actionKeys]),
  joints:new Set(["id","position","kind","spec","releases","members","supports"]),
};
const displayColumns=(key,columns)=>columns.filter(([,k])=>!SHOWN[key]||SHOWN[key].has(k));
const displayNumber=n=>known(n)?String(Number(n.toPrecision(10))):n;
function table(rows,cols,limit=Infinity){
  if(!rows.length)return "<p>No rows.</p>";
  return "<table><thead><tr>"+cols.map(([h])=>"<th>"+safe(h)+"</th>").join("")+"</tr></thead><tbody>"+
    rows.slice(0,limit).map(r=>"<tr>"+cols.map(([,k])=>"<td>"+safe(known(r[k])?displayNumber(r[k]):field(r,k))+"</td>").join("")+"</tr>").join("")+"</tbody></table>"+
    (rows.length>limit?"<p>First "+limit+" of "+rows.length+" rows shown. Use source CSV / full analysis JSON for complete records.</p>":"");
}
function visual(svg){
  if(!svg||svg.localName!=="svg"||typeof XMLSerializer==="undefined")return "";
  const clone=svg.cloneNode(true);
  clone.querySelectorAll("script,style,foreignObject,image,use,a,animate,set,animateTransform,iframe").forEach(n=>n.remove());
  for(const el of [clone,...clone.querySelectorAll("*")]){
    for(const attr of Array.from(el.attributes)){
      if(/^on|(?:^|:)href$|^style$/i.test(attr.name)||/url\(\s*['"]?(?!#)/i.test(attr.value))el.removeAttribute(attr.name);
    }
  }
  clone.setAttribute("xmlns","http://www.w3.org/2000/svg");
  if(!clone.hasAttribute("viewBox")&&pos(Number(svg.clientWidth))&&pos(Number(svg.clientHeight)))clone.setAttribute("viewBox","0 0 "+svg.clientWidth+" "+svg.clientHeight);
  return '<figure><img alt="Current Workbench SVG view; view and slice may crop the model" src="data:image/svg+xml,'+
    safe(encodeURIComponent(new XMLSerializer().serializeToString(clone)))+'"><figcaption>Current Workbench view; not a fabrication drawing.</figcaption></figure>';
}
const facts = values=>"<dl>"+values.map(([k,v])=>"<dt>"+safe(k)+"</dt><dd>"+safe(v??blank)+"</dd>").join("")+"</dl>";
export function compiledEdgeCount(model,bound){
  const edges=matchingWorkbenchResult(model,bound)?.result.fe_compiled_edges;
  const ids=arr(model.members).map(m=>m.id);
  if(!edges||Object.keys(edges).length!==ids.length||!ids.every(id=>Array.isArray(edges[id])&&edges[id].length&&edges[id].every(e=>Array.isArray(e)&&e.length===2)))return null;
  return ids.reduce((n,id)=>n+edges[id].length,0);
}
export async function workbenchSnapshotDigest(model){
  if(!globalThis.crypto?.subtle)return null;
  const hash=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(canonicalWorkbenchJSON(model)));
  return Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,"0")).join("");
}
function quantities(t){
  return `${t.topologyHold?"Topology HOLD: "+t.topologyHold+" · ":""}${t.verifiedSpans} physical spans verified · ${t.spans} declared span groups · ${t.segments} canonical member segments · ${displayNumber(t.knownLength)} m known centreline length · ${displayNumber(t.knownMass)} kg ${t.completeMass?"modelled member mass":"known mass subtotal only"}${t.excluded?` · ${t.excluded} span geometries withheld`:""}`;
}

export function createWorkbenchReportHTML(model,schedule,bound,svg,{snapshotDigest}={}){
  const payload=matchingWorkbenchResult(model,bound);
  const result=payload?.resultExport?null:payload?.result;
  const sections=SCHEDULES.map(([name,key,columns])=>"<section id=\"schedule-"+key+"\"><h2>"+safe(name)+"</h2>"+table(schedule[key],displayColumns(key,columns),300)+"</section>").join("");
  const parts=[facts([["Project",model.project_id],["Model schema",model.schema],["Model revision",model.revision],["Compiled FE subedges (matching result only)",compiledEdgeCount(model,bound)],["Declared code basis",model.code_basis],["Declared material grade",model.grade],["Units",JSON.stringify(model.units??null)],["Axes",JSON.stringify(model.axes??null)],["Analysis method",model.metadata?.analysis_method??result?.analysis_method],["Report input SHA-256 (sorted JSON)",snapshotDigest??"Not available"],["Verified solver input hash",payload?.input_sha256??"Not available for this snapshot"],...Object.entries(payload?.hashes??{}).filter(([k])=>k!=="canonical_sha256")])];
  const scenario=model.metadata?.pipe_hypothetical_scenario;
  if(scenario)parts.push("<p><strong>HYPOTHETICAL STUDY — NOT ORIGINAL VERIFIED SOURCE ACTIONS:</strong> "+safe(scenario.reason)+"</p>");
  const rawFindings=inspectRawWorkbench(model);if(rawFindings.length)parts.push("<p><strong>Raw input HOLD:</strong> "+safe(rawFindings.map(x=>x.path+": "+x.detail).join("; "))+"</p>");
  const custody=pipeCustodyIssues(model);
  if(custody.length)parts.push("<p><strong>Source action reconciliation HOLD:</strong> "+safe(custody.map(x=>x.detail).join("; "))+"</p>");
  else if(model.metadata?.pipe_reaction_imports?.length){
    const active=new Set(arr(model.interface_loads).map(l=>l.id)),records=model.metadata.pipe_reaction_imports.filter(r=>r.loadSnapshots.some(x=>active.has(x.id)));
    parts.push("<h3>Pipe source action custody</h3><p>"+safe(records.length?"Active source actions reconciled; export freshness does not establish that the upstream project is current.":"Historical source actions removed from current model.")+"</p>"+
      table(records.map(r=>({file:r.source.fileName,digest:r.source.sha256,axes:r.axes,rows:r.rows.filter(x=>active.has(x.loadId)).length})),[["Original file","file"],["SHA-256","digest"],["Axes mapping","axes"],["Active node-case rows","rows"]]));
  }
  const stubRecords=Object.entries(model.metadata?.physical_stubs??{});
  if(stubRecords.length){
    const rows=stubRecords.map(([id,r])=>({id,section:r.stub_section,host:r.host_id,station:r.host_station_mm,height:r.height_mm,
      base:JSON.stringify(r.base_xyz_m??null),tip:JSON.stringify(r.tip_xyz_m??null),force:JSON.stringify(r.force_xyz_m??null),state:result?.physical_stubs?.[id]?.status??"NOT_EVALUATED"}));
    parts.push("<h3>Declared physical stub equivalents (not FE members or member MTO)</h3><p>Independent first-order physical stub loads exclude stub self-weight and artificial stiffness. Local weld, host-face resistance and coupled stability are not assessed. Declared geometry is not a current result.</p>"+table(rows,[["ID","id"],["Section","section"],["Host","host"],["Station mm","station"],["H mm","height"],["Base XYZ m","base"],["Tip XYZ m","tip"],["Force XYZ m","force"],["Local status","state"]]));
    if(result?.physical_stubs){
      const cases=[];for(const [id,r] of Object.entries(result.physical_stubs))for(const [caseName,d] of Object.entries(r.by_case??{}))cases.push({id,caseName,hostM:JSON.stringify(d.host_moment_global_knm),relative:JSON.stringify(d.relative_tip_axial_bending_mm),stress:JSON.stringify(d.nominal_stress_components_mpa)});
      parts.push("<h4>Current independently recomputed raw-case elastic stub response</h4>"+table(cases,[["ID","id"],["Raw case","caseName"],["Host moment kN·m","hostM"],["Relative tip displacement mm","relative"],["Nominal elastic stress components MPa","stress"]]));
    }
  }
  if(model.member_line_loads?.length){
    const rows=model.member_line_loads.flatMap(l=>Object.entries(l.actions_by_case).map(([caseName,v])=>({id:l.id,member:l.member_id,caseName,axes:l.axes,start:l.start_ratio,end:l.end_ratio,w0:v.start_kn_m,w1:v.end_kn_m})));
    parts.push("<h3>Native member line loads — unfactored force per actual member length (kN/m)</h3><p>Start/end are member i-to-j station fractions; no point-load equivalence.</p>"+table(rows,[["Load ID","id"],["Member","member"],["Case","caseName"],["Axes","axes"],["Start ratio","start"],["End ratio","end"],["Start XYZ kN/m","w0"],["End XYZ kN/m","w1"]]));
  }
  if(!result)parts.push("<p><strong>Results withheld:</strong> "+(payload?.resultExport?"Large result preview is not the complete verified analysis; export the full report or retain the verified JSON attachment.":"No verified solver result matches this exact model snapshot. Input schedules only.")+"</p>");
  else {
    const df=deflectionReceipt(result),eq=equilibriumReceipt(result);
    parts.push(facts([["Overall screening",result.overall_status??result.analysis_status??na],["Frame analysis",result.frame_analysis_status??na],
      ["Component coverage",result.component_design?.status??na],["Steel screening",result.steel_design?.status??na],
      ["Declared method",result.analysis_method],["Max deflection (mm)",result.max_defl_mm],["Legacy absolute movement limit (mm)",result.defl_limit_mm],["Deflection status (combined absolute and physical-span)",df.status],["Deflection coverage",df.coverage],["Deflection reason",df.reason],["Equilibrium status",equilibriumStatusText(result)],
      ["Solver",payload.solver?.name?payload.solver.name+" "+(payload.solver.version??""):undefined]]));
    parts.push("<h3>Named load combinations</h3><pre>"+safe(JSON.stringify(result.combination_factors??model.load_combinations??{},null,2))+"</pre>");
    if(model.metadata?.tributary_area_receipts?.length)parts.push("<h3>Explicit tributary area load source receipts</h3><pre>"+safe(JSON.stringify(areaLoadReceiptStatus(model),null,2))+"</pre>");
    if(result.material_stiffness_basis){const b=result.material_stiffness_basis;parts.push("<h3>Steel elastic-modulus provenance</h3><pre>"+safe(JSON.stringify(b,null,2))+"</pre>");}
    if(result.load_case_coverage){
      const lc=result.load_case_coverage;
      if(lc.gravity_pair)parts.push("<h3>Reviewed gravity pair source and scope</h3><pre>"+safe(JSON.stringify(lc.gravity_pair,null,2))+"</pre>");
      parts.push("<h3>Actual load case coverage</h3>"+(loadCoverageNotice(lc)?"<p><strong>"+safe(loadCoverageNotice(lc))+"</strong></p>":"")+"<p>"+safe(lc.status+" · "+lc.policy+" · "+lc.basis)+"</p>"+table(lc.actual_nonzero_cases.map(c=>({c,uls:lc.combination_membership.ULS[c].join(", ")||"Not covered",sls:lc.combination_membership.SLS[c].join(", ")||"Not covered"})),[["Actual case","c"],["ULS","uls"],["SLS","sls"]]));
    }
    if(result.physical_span_serviceability){
      const scope=result.physical_span_serviceability;
      const spanRows=scope.spans.flatMap(r=>Object.entries(r.cases??{}).length?Object.entries(r.cases).map(([c,v])=>({span:r.span_id,c,criterion:r.criterion,mm:v.max_mm,limit:r.limit_mm,ur:v.ur,coverage:v.coverage,status:v.status})): [{span:r.span_id,criterion:r.reason,status:r.status}]);
      parts.push("<h3>Physical-span serviceability</h3><p>"+safe(scope.basis)+"</p>"+table(spanRows,[["Span","span"],["SLS case","c"],["Criterion","criterion"],["Relative mm","mm"],["Limit mm","limit"],["UR","ur"],["Coverage","coverage"],["Status","status"]]));
    }
    const balances=Object.entries(eq.by_combo).map(([combo,v])=>{const raw=result.equilibrium_by_combo?.[combo]??{};return {combo,status:v.status,force_status:v.force_status,moment_status:v.moment_status,F:raw.force_norm_kn,M:v.moment_status==="NOT_EVALUATED"&&known(raw.moment_norm_knm)?String(raw.moment_norm_knm)+" (diagnostic only)":raw.moment_norm_knm,reason:raw.reason??""};});
    parts.push("<h3>Equilibrium</h3>"+table(balances,[["Combination","combo"],["Status","status"],["Force check","force_status"],["Force residual (kN)","F"],["Moment check","moment_status"],["Moment residual (kN·m)","M"],["Reason","reason"]]));
    const completeRegister=resultReviewRows(model,result);
    const checks=completeRegister.filter(x=>x.scope==="Steel member").map(x=>({member:x.id,combo:x.combo,ur:x.ur,status:x.status,reason:x.hardFailure??x.warning??""}));
    parts.push("<h3>Member screening: governing checks reported by solver</h3><p>All modeled members are included; hard resistance failures have no manufactured utilization ratio.</p>"+table(checks,[["Member","member"],["Governing combination","combo"],["UR","ur"],["Status","status"],["Reason / review","reason"]]));
    const exhausted=Object.entries(result.steel_design?.members??{}).filter(([,r])=>r.resistance_limit).map(([id,r])=>({id,combo:r["Gov. Combo"],axes:(r.resistance_limit.axes??[]).join(", "),mx:r.resistance_limit.demand_knm?.major,my:r.resistance_limit.demand_knm?.minor,vy:r.resistance_limit.shear_demand_kn?.y,vz:r.resistance_limit.shear_demand_kn?.z,py:r.resistance_limit.shear_resistance_kn?.y,pz:r.resistance_limit.shear_resistance_kn?.z,reason:r.resistance_limit.reason}));
    if(exhausted.length)parts.push("<h3>Exhausted bending resistance — hard failure, no meaningful combined UR</h3>"+table(exhausted,[["Member","id"],["Governing combination","combo"],["Exhausted axes","axes"],["Major M demand kN·m","mx"],["Minor M demand kN·m","my"],["Vy demand kN","vy"],["Vz demand kN","vz"],["Vy reported resistance kN (rounded)","py"],["Vz reported resistance kN (rounded)","pz"],["Reason","reason"]]));
    const exceptions=completeRegister.filter(x=>x.category!=="pass").map(x=>({...x,reason:x.hardFailure??x.warning??"Review reported scope"}));
    parts.push("<h3>Complete actionable exception and coverage register</h3><p>Missing coverage is not a pass. Each modeled support, foundation and sleeper is accounted for without inferring a physical connection or footing.</p>"+table(exceptions,[["Entity","id"],["Scope","scope"],["Status","status"],["UR","ur"],["Governing case","combo"],["Reason","reason"]]));
    const reactions=[];
    for(const [port,record] of Object.entries(result.reactions??{}))for(const name of ["ULS","SLS"])for(const [combo,v] of Object.entries(record[name+"_combos"]??{})){
      reactions.push({port,limitState:name,combo,...v});
    }
    parts.push("<h3>Signed global support reactions, concurrent by named combination</h3><p>Support on structure. No mixed envelope used.</p>"+
      table(reactions,[["Port","port"],["State","limitState"],["Combination","combo"],...["Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm"].map((k,i)=>[actionKeys[i]+" ("+units[i]+")",k])]));
    const endRows=[];
    for(const c of checks){
      const a=result.member_local_end_actions?.[c.combo]?.[c.member];
      if(arr(a).length!==12)continue;
      for(const [j,end] of ["i","j"].entries())endRows.push({member:c.member,combo:c.combo,end,...Object.fromEntries(actionKeys.map((k,i)=>[k,a[j*6+i]]))});
    }
    parts.push("<h3>Signed local member nodal-end actions, at the governing screening combination</h3><p>"+
      safe(result.member_end_action_basis??"Nodal end actions, not section cut forces.")+"</p>"+
      table(endRows,[["Member","member"],["Combination","combo"],["End","end"],...actionKeys.map((k,i)=>[k+" ("+units[i]+")",k])]));
    parts.push("<h3>Component coverage and model gaps</h3><pre>"+safe(JSON.stringify({model_gaps:result.model_gaps??[],elastic_stability:result.elastic_stability??null,
       component_status:result.component_design?.status??na,component_coverage:result.component_design?.coverage_by_family??null},null,2))+"</pre>");
  }
  return '<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'+
    '<meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; img-src data:"><title>SteelSections engineering screening report</title>'+
    "<style>body{font:14px system-ui;margin:24px;color:#14293f}main{max-width:1400px;margin:auto}h1{margin-bottom:.4rem}h2{break-after:avoid}table{border-collapse:collapse;width:100%;font-size:11px;overflow-wrap:anywhere}td,th{border:1px solid #a7b4c5;padding:4px;text-align:left}thead{background:#e5edf4;display:table-header-group}dt{font-weight:bold}dd{margin:0 0 5px;overflow-wrap:anywhere}dl{display:grid;grid-template-columns:minmax(140px,25%) 1fr;gap:4px}figure{margin:12px 0}img{max-width:100%;max-height:440px}pre{white-space:pre-wrap;overflow-wrap:anywhere;font-size:11px}tr{break-inside:avoid}.warning{border:2px solid #8b4100;padding:8px} @page{size:A4 landscape;margin:12mm}@media print{body{margin:0}table{font-size:8px}}</style>"+
    "<main><h1>SteelSections engineering screening report</h1><p class=warning>Preliminary screening only. Not construction documentation, design certification, or approval. Missing, out-of-scope, and not-evaluated items are not passes.</p>"+
    "<p>"+safe(quantities(schedule.totals))+". Centreline frame-member quantities only: excludes physical-stub equivalents, sleepers, foundations, connections, coatings, cutting waste, and fabrication allowances. Physical-span subtotals are grouped without adding segment totals again. Complete-precision values, properties, provenance, and coordinates are in the schedule CSV files.</p>"+
    "<nav aria-label=\"Report schedules\">"+SCHEDULES.map(([name,key])=>'<a href="#schedule-'+key+'">'+safe(name)+'</a> · ').join("")+"</nav>"+visual(svg)+parts.join("")+sections+"<details><summary>Actual model input snapshot (JSON)</summary><pre>"+safe(JSON.stringify(model,null,2))+"</pre></details></main></html>";
}

function element(tag,text){
  const el=document.createElement(tag);
  if(text!=null)el.textContent=text;
  return el;
}
function download(content,name,type){
  const url=URL.createObjectURL(new Blob([content],{type}));
  const a=element("a");
  a.href=url;a.download=name;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),2000);
}

export function renderScheduleReport(host,{model,result,sections,getModel,onStatus,getSvg}){
  const read=()=>getModel?.()??model;
  const build=m=>buildWorkbenchSchedules(m,typeof sections==="function"?sections():sections);
  const currentlyBound=()=>typeof result==="function"?result():result;
  const refresh=()=>{
    const m=read(),schedule=build(m),bound=currentlyBound();
    host.replaceChildren();
    host.append(element("p",quantities(schedule.totals)),element("p","Quantities are centreline FE member estimates, not fabrication quantities. Physical-stub equivalents are listed separately in the report. Blank and unresolved data are not zero."));
    const actions=element("div");actions.className="actions";
    const guarded=fn=>async()=>{try{await fn();}catch(e){onStatus?.(String(e.message||e));}};
    for(const [label,key] of SCHEDULES){
      const b=element("button",label+" CSV");b.type="button";b.className="secondary";
      b.onclick=guarded(()=>download(workbenchScheduleCSV(key,build(read())),"steel-workbench-"+key+".csv","text/csv;charset=utf-8"));
      actions.append(b);
    }
    const report=element("button","Export printable engineering report (HTML)");report.type="button";
    report.onclick=guarded(async()=>{
      const current=structuredClone(read()), originalBound=currentlyBound(), svg=getSvg?.()?.cloneNode?.(true);
      let currentResult=originalBound;
      const matched=matchingWorkbenchResult(current,originalBound);
      if(matched?.resultExport){
        const payload=await resolveFullResultEnvelope(matched);
        if(canonicalWorkbenchJSON(current)!==canonicalWorkbenchJSON(read())||currentlyBound()?.payload!==originalBound.payload)throw Error("Model or result changed while preparing report; export again.");
        currentResult={model:originalBound.model,payload};
      }
      const bytes=new TextEncoder().encode(canonicalWorkbenchJSON(current));
      const hash=globalThis.crypto?.subtle?await crypto.subtle.digest("SHA-256",bytes):null;
      const snapshotDigest=hash?Array.from(new Uint8Array(hash),v=>v.toString(16).padStart(2,"0")).join(""):null;
      const html=createWorkbenchReportHTML(current,build(current),currentResult,svg,{snapshotDigest});
      download(html,"steel-workbench-screening-report.html","text/html;charset=utf-8");
      onStatus?.("Printable report saved. Open it offline and use browser Print / Save as PDF.");
    });actions.append(report);
    host.append(actions,element("p",matchingWorkbenchResult(m,bound)?"Current solver results available in report.":"Input schedules only until this exact snapshot is solved."));
    host.append(element("p","Compiled FE subedges: "+(compiledEdgeCount(m,bound)??"Not available for this exact model")+"; not added to physical member quantities."));
    for(const [label,key,fields] of SCHEDULES){
      const details=element("details"), overview=element("summary",label+` (${schedule[key].length})`);
      const body=element("div");body.className="table-wrap";
      const controls=element("div");controls.className="actions";const search=element("input");search.type="search";search.placeholder="Find records";search.setAttribute("aria-label","Search "+label);
      const previous=element("button","Previous"),next=element("button","Next"),count=element("span");previous.type=next.type="button";count.setAttribute("aria-live","polite");let page=0;
      const draw=()=>{const query=search.value.trim().toLowerCase();const filtered=schedule[key].filter(r=>!query||fields.some(([,k])=>String(field(r,k)).toLowerCase().includes(query)));const pages=Math.max(1,Math.ceil(filtered.length/24));page=Math.min(page,pages-1);
        body.innerHTML=table(filtered.slice(page*24,(page+1)*24),displayColumns(key,fields));count.textContent=filtered.length?((page*24+1)+"–"+Math.min((page+1)*24,filtered.length)+" of "+filtered.length):"No matching records";previous.disabled=page===0;next.disabled=page>=pages-1;};
      search.oninput=()=>{page=0;draw();};previous.onclick=()=>{page--;draw();};next.onclick=()=>{page++;draw();};controls.append(search,previous,next,count);draw();details.append(overview,controls,body);host.append(details);
    }
  };
  try{refresh();}catch(e){host.replaceChildren(element("p","Schedule unavailable: "+String(e.message||e)));}
  return refresh;
}
