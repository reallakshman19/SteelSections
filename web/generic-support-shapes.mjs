// Repository-authored centreline templates. No hidden material, load, site,
// connection, design or construction allowances accompany the geometry.
import {createEmptyWorkbench, deriveWorkbenchGrid} from "./workbench-store.mjs";
import {publishedDigestForName,publishedBindings,reservedPublishedName,validateSavedBindings} from "./published-supplement.mjs";

export const GENERIC_SUPPORT_SCHEMA="steel-sections/generic-support-shapes-v1";
export const GENERIC_SUPPORT_R01_SHA256="ed170bcc4eaa258a5a52872ff114bdd40e0d5f86a745845c91ccc9f0be42bde7";
export const GENERIC_SUPPORT_SHA256="ef68f96ef5d128b5ef964d26fc1076e57f8d2d2350c2ebcc0f8191babf3e5b5d";
export const GENERIC_SUPPORT_DIMENSIONS=Object.freeze(["H_mm","L_mm","O_mm","S_mm"]);
export const LEGACY_GENERIC_SHAPES=Object.freeze(["POST","WALL_CANTILEVER","FLOOR_L","T_POST","GOALPOST","OVERHEAD_U","BRACED_L","OVERHUNG_GOALPOST","OVERHEAD_L"]);
const DIGESTS=Object.freeze({R01:GENERIC_SUPPORT_R01_SHA256,R02:GENERIC_SUPPORT_SHA256});
const MODEL="steel-sections/workbench-v2";
const id=x=>typeof x==="string"&&/^[A-Za-z][A-Za-z0-9_-]{0,63}$/.test(x);
const label=x=>typeof x==="string"&&x.trim()&&x.length<=1000&&!/[\u0000-\u001f]/.test(x);
const vec=x=>Array.isArray(x)&&x.length===3&&x.every(Number.isFinite);
const six=v=>Array(6).fill(v);
const dist=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
const near=(a,b)=>Math.abs(a-b)<=.02*Math.max(Math.abs(a),Math.abs(b));
const positive=x=>typeof x==="number"&&Number.isFinite(x)&&x>0;
const knownOrientations=new Set(["floor_post","wall_bracket","overhead_hanger"]);
const knownRoles=new Set(["column","post","hanger","beam","brace"]);
const directions={"X+":[1,0,0],"X-":[-1,0,0],"Z+":[0,0,1],"Z-":[0,0,-1]};
const verifiedCatalogues=new WeakMap();
export const genericCatalogueDigest=catalogue=>verifiedCatalogues.get(catalogue);
function freezeData(o){
  if(o&&typeof o==="object"){
    for(const v of Object.values(o))freezeData(v);
    Object.freeze(o);
  }
  return o;
}
function index(rows,n,field="id",check=id){
  if(!Array.isArray(rows)||!rows.length||rows.length>64)throw Error("Invalid generic catalogue "+n);
  const keys=new Map();
  for(const row of rows){
    if(!check(row?.[field])||keys.has(row[field]))throw Error("Duplicate or invalid "+n+" identity");
    keys.set(row[field],row);
  }
  return keys;
}

export function validateGenericSupportShapes(doc){
  if(doc?.schema!==GENERIC_SUPPORT_SCHEMA||!Object.hasOwn(DIGESTS,doc.revision)||doc.units!=="mm")throw Error("Unsupported generic support catalogue schema or revision");
  const refs=index(doc.references,"reference");
  for(const ref of refs.values())if(![ref.title,ref.basis,ref.scope].every(label))throw Error("A generic reference lacks an explicit basis or scope");
  for(const shape of index(doc.shapes,"shape").values()){
    if(!label(shape.label)||!label(shape.description)||!refs.has(shape.sourceRef))throw Error("Generic shape lacks a label or declared source");
    const params=index(shape.parameters,"parameter"), roles=index(shape.sectionRoles,"section role");
    for(const p of params.values()){
      if(!(doc.revision==="R01"?GENERIC_SUPPORT_DIMENSIONS.slice(0,3):GENERIC_SUPPORT_DIMENSIONS).includes(p.id)||p.unit!=="mm"||!positive(p.min)||!positive(p.max)||p.min>p.max||p.max>1e6||!label(p.label))throw Error("Invalid generic dimension bounds");
    }
    for(const r of roles.values())if(!["post","beam","brace"].includes(r.id)||!label(r.label))throw Error("Invalid generic role descriptor");
    if(shape.explicitBraceEnds!==undefined&&(doc.revision!=="R02"||shape.explicitBraceEnds!==true))throw Error("Invalid explicit brace-end declaration");
    if(shape.componentMode!==undefined&&(doc.revision!=="R02"||shape.componentMode!=="independent_hosted"))throw Error("Invalid generic component mode");
    const nodes=index(shape.nodes,"node"), members=index(shape.members,"member"), hosts=index(shape.hosts,"host","node");
    const seenCoords=new Set(), edges=new Set(), legs=new Map();
    for(const n of nodes.values()){
      const o=Object.hasOwn(n,"u_O")?n.u_O:0, v=n.v_S??0;
      if(Object.keys(n).some(k=>!(doc.revision==="R01"?["id","u_L","u_O","y_H"]:["id","u_L","u_O","y_H","v_S"]).includes(k))||
         ![n.u_L,o,n.y_H,v].every(x=>typeof x==="number"&&Number.isFinite(x)&&Math.abs(x)<=2)||
         (n.u_L!==0&&!params.has("L_mm"))||(o!==0&&!params.has("O_mm"))||(n.y_H!==0&&!params.has("H_mm"))||(v!==0&&!params.has("S_mm")))throw Error("Generic geometry references an undefined dimension or excessive coefficient");
      const key=JSON.stringify([n.u_L,o,n.y_H,v]);
      if(seenCoords.has(key))throw Error("Duplicate generic geometric node coordinates");
      seenCoords.add(key);
      legs.set(n.id,[]);
    }
    for(const h of hosts.values())if(!nodes.has(h.node)||!knownOrientations.has(h.orientation)||!label(h.label))throw Error("Invalid generic host");
    for(const m of members.values()){
      if(!nodes.has(m.i)||!nodes.has(m.j)||m.i===m.j||!roles.has(m.sectionRole)||!knownRoles.has(m.role)||!id(m.span)||
         typeof m.cantilever!=="boolean"||typeof m.pinnedBrace!=="boolean"||m.pinnedBrace!==(m.role==="brace"&&!shape.explicitBraceEnds))throw Error("Invalid generic member topology");
      const key=[m.i,m.j].sort().join("/");
      if(edges.has(key))throw Error("A generic member duplicates an analytical edge");
      edges.add(key);legs.get(m.i).push(m.j);legs.get(m.j).push(m.i);
    }
    const visited=new Set();let components=0;
    for(const node of nodes.keys())if(!visited.has(node)){
      const component=new Set(),queue=[node];components++;
      while(queue.length){const key=queue.pop();if(!visited.has(key)){visited.add(key);component.add(key);queue.push(...legs.get(key));}}
      if(![...component].some(k=>hosts.has(k)))throw Error("Every independent analytical component must have a declared host");
      if(component.size<2)throw Error("An isolated point is not a generic member component");
    }
    if(components!==1&&shape.componentMode!=="independent_hosted")throw Error("Generic shape must be one connected analytical graph");
    if(shape.componentMode==="independent_hosted"&&components!==2)throw Error("Double independent shape must have exactly two hosted components");
    if(shape.explicitBraceEnds&&!shape.members.some(m=>m.role==="brace"))throw Error("Explicit brace intent needs a brace");
    if([...roles.keys()].some(k=>!shape.members.some(m=>m.sectionRole===k)))throw Error("Generic shape has an unused section input");
  }
  return doc;
}

export async function readGenericSupportShapes(fetcher=fetch,revision="R02"){
  if(!Object.hasOwn(DIGESTS,revision))throw Error("Unsupported catalogue revision");
  const r=await fetcher(new URL("../data/generic_support_shapes_"+revision.toLowerCase()+".json",import.meta.url));
  if(!r.ok)throw Error("Repository generic support catalogue is unavailable (HTTP "+r.status+")");
  const bytes=await r.arrayBuffer();
  if(!globalThis.crypto?.subtle)throw Error("Cannot verify the repository catalogue on this origin");
  const actual=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
  if(actual!==DIGESTS[revision])throw Error("Repository generic support catalogue does not match "+revision);
  const result=freezeData(validateGenericSupportShapes(JSON.parse(new TextDecoder().decode(bytes))));
  if(result.revision!==revision)throw Error("Repository catalogue revision mismatch");
  verifiedCatalogues.set(result,actual);
  return result;
}

function customSection(r){
  const required=["mass_kg_m","D","B","t","T","A","Ixx","Iyy","Zxx","Zyy","rxx","ryy","J"];
  if(!label(r?.name)||reservedPublishedName(r.name)||!["UC","UB","PFC","SHS","RHS","CHS","EA"].includes(r.section_type)||
     required.some(k=>!positive(r[k]))||["Sxx","Syy"].some(k=>!positive(r[k])&&!(r.section_type==="EA"&&r[k]===null))||
     !near(r.mass_kg_m,7850*r.A)||!near(r.rxx,Math.sqrt(r.Ixx/r.A))||!near(r.ryy,Math.sqrt(r.Iyy/r.A)))
    throw Error("Invalid explicit custom section definition for generic shape");
  return r;
}
function unique(stem,used){
  let name=stem,n=1;while(used.has(name))name=stem+"-"+(++n);used.add(name);return name;
}
function sectionNames(model){return [...(model.members??[]),...(model.sleepers??[])].map(r=>r.section).filter(x=>typeof x==="string");}

/** Generate an explicit, isolated clone. The caller alone owns committing it. */
export function generateGenericSupportShape(catalogue,opts={}){
  if(!verifiedCatalogues.has(catalogue))throw Error("Load the verified repository support catalogue before generating a shape");
  const {shapeId,params={},sections={},sectionRows=[],customSections=[],projectId="WB-01",baseModel,
    originMm=[0,0,0],direction="X+",restraint,braceEndIntent,hostPortIds={},prefix="GEN-"+shapeId}=opts;
  const shape=catalogue.shapes.find(s=>s.id===shapeId);
  if(!shape)throw Error("Select a known repository generic shape");
  if(!id(prefix)||!vec(originMm)||originMm.some(v=>Math.abs(v)>1e9)||!Object.hasOwn(directions,direction))
    throw Error("Use a valid ID, finite global XYZ (mm), and signed X or Z direction");
  if(!["fixed","geometry-only"].includes(restraint))throw Error("Choose fixed analytical hosts or geometry only explicitly");
  if(shape.explicitBraceEnds?!["rigid","bending-pinned"].includes(braceEndIntent):braceEndIntent!==undefined)
    throw Error("Choose explicit brace bending-end intent for this shape");
  if(Object.keys(params).some(k=>!shape.parameters.some(p=>p.id===k))||
     Object.keys(sections).some(k=>!shape.sectionRoles.some(r=>r.id===k)))
    throw Error("Use only the selected shape dimensions and section roles");
  for(const p of shape.parameters){
    const x=params[p.id];
    if(typeof x!=="number"||!Number.isFinite(x)||x<p.min||x>p.max)throw Error(`Enter ${p.label} between ${p.min} and ${p.max} mm`);
  }
  const base=baseModel??createEmptyWorkbench(projectId);
  if(base.schema!==MODEL||!Array.isArray(base.joint_ports)||!Array.isArray(base.members)||!Array.isArray(base.supports))throw Error("Expected a Workbench v2 target project");
  const draft=structuredClone(base), embedded=new Map();
  for(const r of draft.custom_sections??[]){
    if(embedded.has(r.name))throw Error("Duplicate embedded section identity: "+r.name);
    embedded.set(r.name,r);
  }
  const incoming=new Map();
  for(const row of customSections){
    const r=customSection(row);
    if(incoming.has(r.name)||embedded.has(r.name))throw Error("Custom section name conflicts with a project definition: "+r.name);
    incoming.set(r.name,r);
  }
  const catalogueSections=new Map();
  for(const r of sectionRows){
    if(!r?.name||r.custom||r.case_custom)continue;
    if(catalogueSections.has(r.name))throw Error("Ambiguous loaded section identity: "+r.name);
    catalogueSections.set(r.name,r);
  }
  const sourceRows=new Map(), appendedCustom=new Map();
  for(const role of shape.sectionRoles){
    const name=sections[role.id];
    if(!label(name))throw Error("Select an exact active section for "+role.label);
    const isPublished=reservedPublishedName(name), custom=embedded.get(name)??incoming.get(name), item=catalogueSections.get(name);
    if(isPublished&&(custom||!item?.published_supplement||item.supplement_sha256!==publishedDigestForName(name)))
      throw Error("Missing, conflicting, or stale published section binding: "+name);
    if(!custom&&!item)throw Error("Section unavailable in the loaded catalogue or explicit model custom definitions: "+name);
    if(!isPublished&&item?.published_supplement)throw Error("Unexpected published section identity: "+name);
    if(custom){
      customSection(custom);
      if(incoming.has(name)&&item)throw Error("New custom section would shadow a locked catalogue identity: "+name);
      if(incoming.has(name))appendedCustom.set(name,structuredClone(custom));
      sourceRows.set(role.id,{name,identity:"embedded_custom_unverified",reference:custom.source_line??"model.custom_sections"});
    } else {
      if(!label(item.source)||!positive(item.mass_kg_m)||!positive(item.A))throw Error("Resolved section lacks provenance or validated properties: "+name);
      sourceRows.set(role.id,{name,identity:isPublished?"published_bound":"locked_catalogue",reference:item.source,locator:item.source_line??"",
        ...(isPublished?{published_section_sha256:item.supplement_sha256}:{})});
    }
  }
  const used=new Set(["joint_ports","members","supports","foundations","sleepers","interface_loads","array_defs","array_instances"].flatMap(k=>(draft[k]??[]).map(r=>r.id)));
  for(const m of draft.members)if(m.physical_span_id)used.add(m.physical_span_id);
  const itemPrefix=unique(prefix,used);
  const axis=directions[direction], transverse=[-axis[2],0,axis[0]], hosts=new Map(shape.hosts.map(h=>[h.node,h]));
  const requestedHosts=Object.entries(hostPortIds);
  if(requestedHosts.some(([key,value])=>!hosts.has(key)||typeof value!=="string"||!value)||
     new Set(requestedHosts.map(([,v])=>v)).size!==requestedHosts.length)throw Error("Choose distinct existing ports at the declared host positions");
  const hostByNode=new Map(requestedHosts);
  const activeArrayIds=new Set((draft.array_instances??[]).filter(r=>!r.detached).map(r=>r.id));
  const refs=catalogue.references.find(r=>r.id===shape.sourceRef);
  const provenance={source:"repository_generic_support",catalogue_revision:catalogue.revision,catalogue_sha256:genericCatalogueDigest(catalogue),
    shape_id:shape.id,source_ref:refs.id,source_title:refs.title,basis:"centreline analytical draft; no connection, anchor, foundation or site restraint qualification"};
  const map=new Map(), memberIds=[],portIds=[],supportIds=[],linkedHostPortIds=[];
  for(const n of shape.nodes){
    const xyz=originMm.map((v,i)=>(v+axis[i]*(n.u_L*(params.L_mm??0)+(n.u_O??0)*(params.O_mm??0))+(i===1?n.y_H*(params.H_mm??0):0)+transverse[i]*(n.v_S??0)*(params.S_mm??0))/1000);
    const reuse=hostByNode.get(n.id);
    const same=draft.joint_ports.filter(p=>vec(p.xyz_m)&&dist(p.xyz_m,xyz)<=1e-6);
    if(reuse){
      if(same.length!==1||same[0].id!==reuse)throw Error("Existing host must be the unique exact port at "+n.id+"; no automatic geometry snapping");
      const p=same[0];
      const attached=draft.members.filter(m=>m.ni_port===reuse||m.nj_port===reuse);
      if(!["rigid","welded_moment"].includes(p.connection_kind)||p.releases_6dof?.some(Boolean)||
         Object.keys(p.stiffness_6dof??{}).length||p.eccentric_offset_xyz_m?.some(Boolean)||
         !(attached.length||(draft.supports??[]).some(s=>s.port_id===reuse))||
         [p,...attached].some(x=>activeArrayIds.has(x.provenance?.array_instance_id)))
        throw Error("Existing host is released, offset, inactive, or belongs to a linked array; use an explicit supported/detached host");
      map.set(n.id,p);linkedHostPortIds.push(p.id);
      continue;
    }
    if(same.length)throw Error("Generated port coincides with an existing port: "+n.id+". Select the explicit host or change origin.");
    const p={id:unique(itemPrefix+"-"+n.id,used),xyz_m:xyz,connection_kind:"rigid",releases_6dof:six(false),
      stiffness_6dof:null,eccentric_offset_xyz_m:[0,0,0],spec:"Ideal shared analytical port; no joint capacity declared",provenance:{...provenance,role:n.id}};
    draft.joint_ports.push(p);portIds.push(p.id);map.set(n.id,p);
    if(hosts.has(n.id)&&restraint==="fixed"){
      const h=hosts.get(n.id),sid=unique(itemPrefix+"-SUP-"+n.id,used);
      draft.supports.push({id:sid,port_id:p.id,xyz_m:[...xyz],orientation:h.orientation,restraint_6dof:six(true),
        spring_stiffness_6dof:null,spring_directions:{},baseplate:{},foundation_id:null,sleeper_id:null});
      supportIds.push(sid);
    }
  }
  const spanIds=new Map(),total=new Map();
  for(const m of shape.members){
    const length=dist(map.get(m.i).xyz_m,map.get(m.j).xyz_m);
    if(!Number.isFinite(length)||length<.02-1e-10)throw Error("Generated member is shorter than the 20 mm workbench minimum: "+m.id);
    total.set(m.span,(total.get(m.span)??0)+length);
  }
  for(const m of shape.members){
    if(!spanIds.has(m.span))spanIds.set(m.span,unique(itemPrefix+"-SPAN-"+m.span,used));
    const a=map.get(m.i),b=map.get(m.j),length=total.get(m.span),src=sourceRows.get(m.sectionRole);
    const mid=unique(itemPrefix+"-MEM-"+m.id,used);
    draft.members.push({id:mid,ni_port:a.id,nj_port:b.id,xi_m:a.xyz_m[0],yi_m:a.xyz_m[1],zi_m:a.xyz_m[2],xj_m:b.xyz_m[0],yj_m:b.xyz_m[1],zj_m:b.xyz_m[2],
      section:src.name,role:m.role,rotation_deg:0,rotated_90:false,physical_span_id:spanIds.get(m.span),
      Le_x_m:m.cantilever?2*length:length,Le_y_m:m.cantilever?2*length:length,L_ltb_m:length,restraint_directions:{y:false,z:false,ltb:false},
      is_cantilever:m.cantilever,pinned:m.pinnedBrace,
      releases_i:shape.explicitBraceEnds&&m.role==="brace"&&braceEndIntent==="bending-pinned"?[false,false,false,false,true,true]:six(false),
      releases_j:shape.explicitBraceEnds&&m.role==="brace"&&braceEndIntent==="bending-pinned"?[false,false,false,false,true,true]:six(false),
      provenance:{...provenance,section_identity:src,physical_span_m:length,...(shape.explicitBraceEnds&&m.role==="brace"?{brace_end_intent:braceEndIntent}:{}),
        restraint_basis:"unverified centreline screening: full physical span, 2L bending where cantilever, no site brace credit"}});
    memberIds.push(mid);
  }
  if(appendedCustom.size)draft.custom_sections=[...(draft.custom_sections??[]),...appendedCustom.values()];
  const previous=base.metadata?.published_section_bindings;
  if(previous)validateSavedBindings(sectionNames(base),previous);
  const rows=[...catalogueSections.values()];
  // Existing unchanged published keys do not need the new dialogue to rebind them.
  for(const [name,supplement_sha256] of Object.entries(previous??{}))if(!catalogueSections.has(name))
    rows.push({name,published_supplement:true,supplement_sha256});
  const bindings=publishedBindings(sectionNames(draft),rows,previous);
  if(Object.keys(bindings).length)draft.metadata={...draft.metadata,published_section_bindings:bindings};
  draft.grid=deriveWorkbenchGrid(draft);
  return {model:draft,memberIds,portIds,supportIds,linkedHostPortIds,reference:{...refs},
    warnings:["Generic repository centreline geometry only. No loads, physical connection, anchor, reinforcement or capacity is implied.",
      restraint==="fixed"?"New hosts are explicitly idealized fixed; verify actual support flexibility and site restraint.":"No restraints added to new hosts; geometry-only unless attached to an explicitly chosen existing frame.",
      "Section orientation is the canonical zero-rotation input. Review local axes, physical spans, stability and connectivity before any screening."]};
}
