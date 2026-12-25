import {isPipeSourceLoad} from "./workbench-pipe-custody.mjs";
/** Local, versioned subassemblies with explicit analytical boundaries. */
import {deriveWorkbenchGrid} from "./workbench-store.mjs";
import {geometryDiff,renderGeometryDiagram} from "./workbench-geometry-preview.mjs";

export const ASSEMBLY_SCHEMA="steel-sections/assembly-library-v1";
const MODEL="steel-sections/workbench-v2", KEY="steel-sections:assembly-library:v1";
const limit=64, repetitions=20, epsilon=1e-6, maxBytes=1_000_000, libraryLimit=40;
const actions=["FX","FY","FZ","MX","MY","MZ"];
const axes=["x","y","z"], kinds=["members","joint_ports","supports","interface_loads"];
const dofs=["DX","DY","DZ","RX","RY","RZ"];
const roles=["column","post","hanger","beam","girder","brace","sleeper","tie"];
const portKinds=["welded_moment","bolted_endplate","pinned","rigid","major_pin","biaxial_pin","free","pinned_gusset"];
const own=(ob,k)=>Object.hasOwn(ob??{},k);
const object=x=>x&&typeof x==="object"&&!Array.isArray(x);
const id=x=>typeof x==="string"&&x.trim()===x&&x.length>0&&x.length<=160&&!/[\u0000-\u001f]/.test(x);
const vector=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
const flags=v=>Array.isArray(v)&&v.length===6&&v.every(x=>typeof x==="boolean");
const roundTrip=x=>structuredClone(x);
const coordinates=(m,e)=>axes.map(a=>m[a+e+"_m"]);
const distance=(a,b)=>Math.hypot(...a.map((v,i)=>v-b[i]));
const empty=o=>!Object.keys(o??{}).length;
const length=s=>new TextEncoder().encode(s).byteLength;
const indexed=(rows,label)=>{const m=new Map();for(const r of rows){if(!id(r?.id)||m.has(r.id))throw Error("Invalid or duplicate "+label+" ID");m.set(r.id,r)}return m};
const same=(a,b)=>JSON.stringify(a,(_k,x)=>object(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x)===JSON.stringify(b,(_k,x)=>object(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x);
const owner=x=>["array_def_id","array_instance_id","attachment_member_id","attachment_host_id"].some(k=>own(x.provenance,k));
const span=m=>m.physical_span_id||m.id;
const siteCredit=["restraint_basis","restraint_verified","moment_gradient_qualified","le_factor"];
const hasSiteCredit=m=>!empty(m.restraint_directions)||siteCredit.some(k=>own(m.provenance,k))||
  [m.Le_x_m,m.Le_y_m,m.L_ltb_m].some(v=>v!=null);
const finiteMap=(map,keys,positive=false)=>map==null||(object(map)&&Object.entries(map).every(([k,v])=>keys.includes(k)&&Number.isFinite(v)&&(!positive||v>0)));
const name=x=>{if(!id(x)||x.length>80)throw Error("Enter an assembly name of 1–80 characters.");return x};
const now=()=>new Date().toISOString();
const isStubLoad=(load,receipts={})=>own(receipts,load.id)||/^Physical stub ·/.test(load.label??"");

function sectionBasis(model,members){
  const used=new Set(members.map(m=>m.section));
  const customs=(model.custom_sections??[]).filter(s=>used.has(s.name??s.designation));
  const bindings=Object.fromEntries(Object.entries(model.metadata?.published_section_bindings??{}).filter(([k])=>used.has(k)));
  return {custom_sections:roundTrip(customs),bindings};
}

function checkSnapshot(s){
  if(!object(s)||s.schema!==ASSEMBLY_SCHEMA)throw Error("Expected a version 1 assembly JSON.");
  name(s.name);
  if(!vector(s.origin_xyz_m)||!object(s.source)||!id(s.source.project_id)||!Number.isInteger(s.source.revision)||s.source.revision<0||
     !object(s.omissions)||!Array.isArray(s.custom_sections)||s.custom_sections.length>limit||!object(s.bindings)||!object(s.load_combinations)||typeof s.legacy_combinations_json!=="string")
    throw Error("Invalid assembly origin, source, or policy metadata.");
  if(kinds.some(k=>!Array.isArray(s[k]))||s.members.length<1||s.members.length>limit||s.joint_ports.length>2*limit||
     s.supports.length>s.joint_ports.length||s.interface_loads.length>256)throw Error("Assembly limits: 1–64 members, 128 ports/supports, 256 interface loads.");
  const members=indexed(s.members,"member"), ports=indexed(s.joint_ports,"port");
  indexed(s.supports,"support");indexed(s.interface_loads,"load");
  const used=new Set(), incident=new Map();
  for(const m of members.values()){
    const a=ports.get(m.ni_port),b=ports.get(m.nj_port), len=a&&b&&vector(a.xyz_m)&&vector(b.xyz_m)?distance(a.xyz_m,b.xyz_m):0;
    if(!a||!b||a===b||len<0.02-epsilon||!id(m.section)||!roles.includes(m.role)||!Number.isFinite(m.rotation_deg??0)||
       typeof (m.rotated_90??false)!=="boolean"||((m.rotation_deg??0)!==0&&m.rotated_90)||
       [m.Le_x_m,m.Le_y_m,m.L_ltb_m].some(v=>v!=null&&(!Number.isFinite(v)||v<=0))||
       !vector(coordinates(m,"i"))||!vector(coordinates(m,"j"))||distance(a.xyz_m,coordinates(m,"i"))>epsilon||distance(b.xyz_m,coordinates(m,"j"))>epsilon||
       !flags(m.releases_i)||!flags(m.releases_j)||[0,3].some(i=>m.releases_i[i]&&m.releases_j[i])||
       !id(span(m))||owner(m))throw Error("Invalid, array-owned, or unresolved member "+m.id+".");
    for(const [e,p] of [["i",a],["j",b]]){used.add(p.id);if(!incident.has(p.id))incident.set(p.id,[]);incident.get(p.id).push([m,e]);}
  }
  for(const p of ports.values()){
    if(!used.has(p.id)||!vector(p.xyz_m)||!flags(p.releases_6dof)||!portKinds.includes(p.connection_kind)||
       p.releases_6dof.some(Boolean)||!empty(p.stiffness_6dof)||!vector(p.eccentric_offset_xyz_m)||p.eccentric_offset_xyz_m.some(Boolean)||
       owner(p)||p.spec)throw Error("Port "+p.id+" has unsupported joint-level offset, spring, release, spec, or ownership. Member releases are supported.");
    if(["pinned","major_pin","biaxial_pin","free"].includes(p.connection_kind)&&
       !incident.get(p.id).some(([m,e])=>m.pinned||m["releases_"+e].some(Boolean)))
      throw Error("Port "+p.id+" requires an explicit compatible member-end release.");
  }
  let stack=[s.members[0].ni_port], seen=new Set();
  while(stack.length){const p=stack.pop();if(seen.has(p))continue;seen.add(p);for(const [m] of incident.get(p))stack.push(m.ni_port,m.nj_port);}
  if(seen.size!==ports.size)throw Error("Select one connected assembly (connectivity is by explicit ports, not coordinates).");
  const supported=new Set();
  for(const r of s.supports){
    const p=ports.get(r.port_id);
    if(!p||supported.has(p.id)||!vector(r.xyz_m)||distance(r.xyz_m,p.xyz_m)>epsilon||
       !flags(r.restraint_6dof)||!finiteMap(r.spring_stiffness_6dof,dofs,true)||
       Object.entries(r.spring_stiffness_6dof??{}).some(([k])=>r.restraint_6dof[dofs.indexOf(k)])||
       !Object.entries(r.spring_directions??{}).every(([k,v])=>own(r.spring_stiffness_6dof,k)&&[null,"+","-"].includes(v))||
       !["floor_post","overhead_hanger","ceiling_hanger","wall_bracket"].includes(r.orientation)||
       r.foundation_id!=null||r.sleeper_id!=null||!empty(r.baseplate)||owner(r))
      throw Error("Invalid or coupled template support "+r.id+".");
    supported.add(p.id);
  }
  for(const l of s.interface_loads){
    if(isPipeSourceLoad(l))throw Error("Source-linked pipe actions cannot be copied or mirrored. Capture geometry without loads; re-import original source at the intended location.");
    if(isStubLoad(l))throw Error("A physical-stub equivalent load needs its project receipt and cannot be included in an assembly.");
    const m=members.get(l.target_id), p=ports.get(l.target_id), t=l.station_ratio;
    const x=l.target_type==="member"&&m&&Number.isFinite(t)&&t>=0&&t<=1?
      coordinates(m,"i").map((v,i)=>v+t*(coordinates(m,"j")[i]-v)):
      l.target_type==="port"&&t==null?p?.xyz_m:null;
    if(!x||!vector(l.xyz_m)||distance(x,l.xyz_m)>epsilon||!vector(l.eccentricity_xyz_m)||
       !["target","interface",null].includes(l.action_reference)||
       (l.eccentricity_xyz_m.some(Boolean)&&!l.action_reference)||
       !["shoe","guide","stop","anchor"].includes(l.interface_kind)||
       (l.friction_mu!=null&&(!Number.isFinite(l.friction_mu)||l.friction_mu<0))||
       !object(l.actions_by_case)||!Object.entries(l.actions_by_case).every(([k,v])=>id(k)&&object(v)&&finiteMap(v,actions))||owner(l))
      throw Error("Invalid target, datum or signed actions for load "+l.id+".");
  }
  const usedSections=new Set(s.members.map(m=>m.section)), custom=new Set();
  for(const q of s.custom_sections){
    const key=q?.name??q?.designation;
    const required=["mass_kg_m","D","B","t","T","A","Ixx","Iyy","Zxx","Zyy","Sxx","Syy","rxx","ryy","J"];
    const near=(a,b)=>Math.abs(a-b)<=.02*Math.max(Math.abs(a),Math.abs(b));
    if(!usedSections.has(key)||custom.has(key)||key!==q.name||
       !["UC","UB","PFC","SHS","RHS","CHS","EA"].includes(q.section_type)||
       required.some(k=>!Number.isFinite(q[k])||q[k]<=0)||
       !near(q.rxx,Math.sqrt(q.Ixx/q.A))||!near(q.ryy,Math.sqrt(q.Iyy/q.A))||!near(q.mass_kg_m,7850*q.A))
      throw Error("Invalid, incompatible or duplicate custom section identity/properties.");
    custom.add(key);
  }
  if(Object.entries(s.bindings).some(([k,v])=>!usedSections.has(k)||typeof v!=="string"||!(/^[0-9a-f]{64}$/).test(v)))
    throw Error("Invalid published section-source binding.");
  for(const [k,v] of Object.entries(s.load_combinations)){
    if(!["ULS","SLS"].includes(k)||!object(v)||Object.entries(v).some(([n,f])=>!id(n)||!object(f)||!Object.keys(f).length||!finiteMap(f,Object.keys(f))))
      throw Error("Invalid stored load combination basis.");
  }
  return s;
}

/** Capture only explicit ports and whole physical spans. Capacity/array links are not cloned. */
export function captureAssembly(model,{name:label,memberIds,includeLoads=false,includeSupports=false}={}){
  if(model?.schema!==MODEL)throw Error("Expected a workbench-v2 project.");
  if(!Array.isArray(memberIds)||memberIds.length<1||memberIds.length>limit||new Set(memberIds).size!==memberIds.length)
    throw Error("Enter 1–64 distinct member IDs.");
  const ids=new Set(memberIds), available=new Map(model.members.map(m=>[m.id,m])), members=memberIds.map(k=>available.get(k));
  if(members.some(m=>!m))throw Error("An assembly member ID is missing.");
  const allSpans=new Set(members.map(span)), portIds=new Set(members.flatMap(m=>[m.ni_port,m.nj_port]));
  const others=model.members.filter(m=>!ids.has(m.id));
  if(others.some(m=>allSpans.has(span(m))))throw Error("Select every segment of each physical span.");
  const boundary=new Set(others.flatMap(m=>[m.ni_port,m.nj_port]).filter(p=>portIds.has(p)));
  const ports=model.joint_ports.filter(p=>portIds.has(p.id));
  const matchingSupports=model.supports.filter(r=>portIds.has(r.port_id));
  const lineLoads=(model.member_line_loads??[]).filter(l=>ids.has(l.member_id));
  if(includeLoads&&lineLoads.length)throw Error("Assembly line-load copy is not yet qualified. Capture without loads or use full project JSON; line-load IDs are explicitly listed as omitted.");
  const matchingLoads=model.interface_loads.filter(l=>l.target_type==="member"?ids.has(l.target_id):l.target_type==="port"&&portIds.has(l.target_id));
  if(includeLoads&&matchingLoads.some(isPipeSourceLoad))throw Error("Source-linked pipe actions cannot be copied or mirrored. Capture geometry without loads; re-import original source at the intended location.");
  const stubLoads=matchingLoads.filter(l=>isStubLoad(l,model.metadata?.physical_stubs));
  if(includeLoads&&stubLoads.length)throw Error("Physical-stub equivalent loads need their project receipts. Capture without loads, then author the stubs in the target if needed.");
  const supportAllowed=r=>!boundary.has(r.port_id)&&r.foundation_id==null&&r.sleeper_id==null&&empty(r.baseplate);
  const loadAllowed=l=>l.target_type==="member"||!boundary.has(l.target_id);
  const support=includeSupports?matchingSupports.filter(supportAllowed):[];
  const loads=includeLoads?matchingLoads.filter(loadAllowed):[];
  const jointChecks=(model.design_opts?.joint_connection_checks??[]).filter?.(d=>ids.has(d.member_id)||portIds.has(d.port_id))??[];
  const detail={
    external_boundary_ports:[...boundary],excluded_support_ids:matchingSupports.filter(r=>!support.includes(r)).map(r=>r.id),
    excluded_load_ids:[...matchingLoads.filter(l=>!loads.includes(l)).map(l=>l.id),...lineLoads.map(l=>l.id)],
    excluded_stub_load_ids:stubLoads.map(l=>l.id),
    excluded_joint_check_count:jointChecks.length, member_restraint_recheck_count:members.filter(hasSiteCredit).length,
    basis:"No external ties, array ownership, site foundations, baseplates, connection checks or verified bracing/restraint credit are carried."
  };
  const p0=ports.find(p=>p.id===members[0].ni_port);
  return checkSnapshot(roundTrip({schema:ASSEMBLY_SCHEMA,name:name(label),captured_at:now(),
    source:{project_id:model.project_id??"Workbench",revision:model.revision??0},origin_xyz_m:p0?.xyz_m,
    omissions:detail,...sectionBasis(model,members),members,joint_ports:ports,supports:support,interface_loads:loads,
    load_combinations:model.load_combinations??{},legacy_combinations_json:model.analysis?.combinations_json??""}));
}

export function parseAssemblyJSON(raw){
  if(typeof raw!=="string"||length(raw)>maxBytes)throw Error("Use a single assembly JSON no larger than 1 MB.");
  return checkSnapshot(JSON.parse(raw));
}

function reservedNames(model){
  return new Set([
    ...kinds.flatMap(k=>(model[k]??[]).map(x=>x.id)),
    ...(model.members??[]).map(span),
    ...["foundations","sleepers","array_defs","array_instances"].flatMap(k=>(model[k]??[]).map(x=>x.id))
  ]);
}
function spaceIndex(){
  const buckets=new Map();
  return {
    add(p,isNew){
      if(!vector(p))throw Error("Invalid coordinate in target project.");
      const q=p.map(x=>Math.floor(x/epsilon));
      if(q.some(x=>!Number.isSafeInteger(x)))throw Error("Placement is outside the checked coordinate range.");
      const key=q.join(":");
      if(isNew)for(const x of [-1,0,1])for(const y of [-1,0,1])for(const z of [-1,0,1]){
        if((buckets.get([q[0]+x,q[1]+y,q[2]+z].join(":"))??[]).some(v=>distance(p,v)<=epsilon))
          throw Error("A placed port overlaps an existing or repeated port. Move the anchor or change spacing; automatic joining is disabled.");
      }
      if(!buckets.has(key))buckets.set(key,[]);
      buckets.get(key).push(p);
    }
  };
}

function sectionIndex(sections){
  if(sections instanceof Map)return sections;
  if(Array.isArray(sections))return new Map(sections.map(x=>[typeof x==="string"?x:x?.name??x?.designation,x]));
  return new Map(Object.entries(sections??{}));
}
function verifyMirror(s,sections){
  const idx=sectionIndex(sections);
  if(s.custom_sections.length)throw Error("Mirror does not support custom or unverified section symmetry.");
  for(const m of s.members){
    const info=idx.get(m.section), d=coordinates(m,"i").map((v,i)=>v-coordinates(m,"j")[i]);
    if(!info||!(/^(UB|UC) \d+x\d+x\d+(?:\.\d+)?$/).test(m.section)||(m.rotation_deg??0)!==0||m.rotated_90||
       d.filter(x=>Math.abs(x)>epsilon).length!==1||!empty(m.restraint_directions))
      throw Error("Mirror is limited to verified unrotated, orthogonal rolled UB/UC members without directional restraint metadata: "+m.id+".");
  }
  if(s.supports.some(r=>r.orientation!=="floor_post"||Object.values(r.spring_directions??{}).some(Boolean)))
    throw Error("Mirror supports only ground-oriented restraints with bilateral springs.");
}

/** Place copies into fresh identities, one caller-owned commit; never alter target project in place. */
export function placeAssembly(model,s,opts={}){
  if(model?.schema!==MODEL)throw Error("Expected a workbench-v2 project.");
  checkSnapshot(s);
  const {anchor, repeat=1, step=[0,0,0], mirror="none",sections=[],includeLoads=true,includeSupports=true}=opts;
  if(!vector(anchor)||!vector(step)||!Number.isInteger(repeat)||repeat<1||repeat>repetitions||
     (repeat>1&&Math.hypot(...step)<=epsilon))throw Error("Use finite anchor/step XYZ and a count of 1–20. Repeat needs a nonzero step.");
  if(!["none","X","Z"].includes(mirror))throw Error("Only X or Z reflection is supported; vertical Y stays unchanged.");
  if(mirror!=="none")verifyMirror(s,sections);
  const midx=mirror==="X"?0:mirror==="Z"?2:-1, reflect=(v,axial=false)=>v.map((t,i)=>midx===-1?t:(i===midx?-1:1)*(axial?-1:1)*t);
  const targetBindings=model.metadata?.published_section_bindings??{}, dstSections=sectionIndex(sections);
  const targetCustom=new Map((model.custom_sections??[]).map(q=>[q.name??q.designation,q]));
  const sourceCustom=new Map(s.custom_sections.map(q=>[q.name??q.designation,q]));
  const publishKeys=new Set();
  for(const m of s.members){
    const k=m.section, info=dstSections.get(k), binding=s.bindings[k], existing=targetBindings[k], published=info?.supplement_sha256;
    if(existing&&existing!==binding||binding&&published!==binding)
      throw Error("Section source mismatch or unavailable published snapshot for "+k+".");
    if(published&&!binding)throw Error("Assembly lacks the exact published source for "+k+".");
    if(binding)publishKeys.add(k);
    if(sourceCustom.has(k)&&((targetCustom.has(k)&&!same(targetCustom.get(k),sourceCustom.get(k)))||
       (!targetCustom.has(k)&&info)))throw Error("Custom section identity conflicts for "+k+".");
    if(!sourceCustom.has(k)&&targetCustom.has(k))throw Error("Target custom section shadows assembly source for "+k+".");
    if(!sourceCustom.has(k)&&!info)throw Error("Section is not available in the current catalogue: "+k+".");
  }
  if(includeLoads&&s.interface_loads.length){
    const src=s.load_combinations, dst=model.load_combinations??{}, destinationLegacy=model.analysis?.combinations_json??"";
    if(!same(src,dst)||(!(src.ULS&&src.SLS)&&s.legacy_combinations_json.trim()!==destinationLegacy.trim()))
      throw Error("The target has a different load-combination basis. Place without loads or align the target explicitly.");
    const caseNames=new Set(s.interface_loads.flatMap(l=>Object.entries(l.actions_by_case)
      .filter(([,v])=>Object.values(v).some(Boolean)).map(([k])=>k)));
    if(src.ULS&&src.SLS||destinationLegacy.trim()){
      const effective=src.ULS&&src.SLS?src:JSON.parse(destinationLegacy);
      const mapped=new Set(Object.values(effective).flatMap(c=>Object.values(c).flatMap(f=>Object.keys(f).filter(k=>f[k]!==0))));
      if([...caseNames].some(k=>!mapped.has(k)))throw Error("Named target combinations do not use every copied action case.");
    } else if([...caseNames].some(k=>!["D","T","W","H","E"].includes(k))){
      throw Error("The target automatic combination basis does not use every copied action case.");
    }
    if(!(src.ULS&&src.SLS)){
      const targetActive=new Set(model.interface_loads.flatMap(l=>Object.keys(l.actions_by_case)));
      const incoming=new Set(s.interface_loads.flatMap(l=>Object.keys(l.actions_by_case)));
      if(["H","E"].some(k=>incoming.has(k)&&!targetActive.has(k)))
        throw Error("Copied actions would activate a new project-wide automatic Hydro/Seismic case. Place without loads or define explicit target combinations first.");
    }
  }
  const draft=roundTrip(model), used=reservedNames(model), pIndex=spaceIndex();
  for(const p of draft.joint_ports)pIndex.add(p.xyz_m,false);
  const added={members:[],joint_ports:[],supports:[],interface_loads:[]};
  const spanLengths=new Map();
  const statedSpans=new Map();
  for(const m of s.members){
    const key=span(m), length=distance(coordinates(m,"i"),coordinates(m,"j"));
    spanLengths.set(key,(spanLengths.get(key)??0)+length);
    const stated=m.provenance?.physical_span_m;
    if(Number.isFinite(stated))statedSpans.set(key,Math.max(stated,statedSpans.get(key)??0));
  }
  if(sourceCustom.size){
    draft.custom_sections??=[];
    for(const [k,q] of sourceCustom)if(!targetCustom.has(k))draft.custom_sections.push(roundTrip(q));
  }
  if(publishKeys.size){draft.metadata??={};draft.metadata.published_section_bindings={...targetBindings};
    for(const k of publishKeys)draft.metadata.published_section_bindings[k]=s.bindings[k];
  }
  const unique=(old,k)=>{const base=old.slice(0,125)+"~"+k;let v=base;for(let i=2;used.has(v);i++)v=base+"-"+i;used.add(v);return v};
  for(let j=0;j<repeat;j++){
    const place=x=>reflect(x.map((v,i)=>v-s.origin_xyz_m[i])).map((v,i)=>v+anchor[i]+j*step[i]);
    const remap=(rows,k)=>new Map(rows.map(r=>[r.id,unique(r.id,k)]));
    const ports=remap(s.joint_ports,"P"), members=remap(s.members,"M"), spans=new Map();
    const provenance=(x)=>({...x.provenance,assembly_source_project:s.source.project_id,assembly_source_id:x.id});
    const placedPorts=new Map();
    const put=(k,x)=>{draft[k].push(x);added[k].push(x.id);return x};
    for(const p of s.joint_ports){
      const x=place(p.xyz_m);pIndex.add(x,true);
      const rid=ports.get(p.id),n=put("joint_ports",{...roundTrip(p),id:rid,xyz_m:x,provenance:provenance(p)});
      placedPorts.set(rid,n);
    }
    for(const m of s.members){
      const old=span(m);if(!spans.has(old))spans.set(old,unique(old,"SPAN"));
      const n={...roundTrip(m),id:members.get(m.id),physical_span_id:spans.get(old),provenance:provenance(m)};
      // A component copied to a new location is not evidence of the old
      // project's restraint verification. Keep the full physical span;
      // retain longer numerical assumptions but discard all short bracing
      // credit and stale qualification flags.
      const fullSpan=Math.max(spanLengths.get(old),statedSpans.get(old)??0);
      const oldFactor=n.provenance.le_factor;
      for(const k of siteCredit)delete n.provenance[k];
      n.provenance.physical_span_m=fullSpan;
      n.provenance.restraint_basis="unverified_assembly_full_span_no_brace_credit";
      n.provenance.restraint_verified=false;
      n.provenance.moment_gradient_qualified=false;
      if(Number.isFinite(oldFactor)&&oldFactor>1.)n.provenance.le_factor=oldFactor;
      n.restraint_directions={};
      for(const k of ["Le_x_m","Le_y_m","L_ltb_m"])n[k]=Math.max(fullSpan,n[k]??0);
      for(const e of ["i","j"]){
        const pid=ports.get(m["n"+e+"_port"]); n["n"+e+"_port"]=pid;
        for(const [i,a] of axes.entries())n[a+e+"_m"]=placedPorts.get(pid).xyz_m[i];
      }
      put("members",n);
    }
    if(includeSupports)for(const r of s.supports){
      const p=ports.get(r.port_id);
      put("supports",{...roundTrip(r),id:unique(r.id,"SUP"),port_id:p,xyz_m:[...placedPorts.get(p).xyz_m]});
    }
    if(includeLoads)for(const l of s.interface_loads){
      const loads=Object.fromEntries(Object.entries(l.actions_by_case).map(([k,row])=>[k,Object.fromEntries(Object.entries(row).map(([c,v])=>{
        const i=actions.indexOf(c);
        return [c,midx<0?v:v*((i%3===midx?-1:1)*(i>=3?-1:1))];
      }))]));
      put("interface_loads",{...roundTrip(l),id:unique(l.id,"LOAD"),
        target_id:(l.target_type==="member"?members:ports).get(l.target_id),xyz_m:place(l.xyz_m),
        eccentricity_xyz_m:reflect(l.eccentricity_xyz_m),actions_by_case:loads});
    }
  }
  draft.grid=deriveWorkbenchGrid(draft);
  return {model:draft,added};
}

const byName=new Map();
let storageLoaded=false,storageWarning="";
function loadLocal(){
  if(storageLoaded)return;
  storageLoaded=true;
  try {
    const raw=localStorage.getItem(KEY);if(!raw)return;
    if(length(raw)>maxBytes)throw Error("Local assembly library exceeds 1 MB.");
    const rows=JSON.parse(raw);if(!Array.isArray(rows)||rows.length>libraryLimit)throw Error("Invalid local assembly library.");
    for(const item of rows){try{checkSnapshot(item);byName.set(item.name,item)}catch{storageWarning="Some saved assemblies were invalid and were skipped."}}
  } catch(err){storageWarning="Local library unavailable; import/export JSON still works. "+err.message;}
}
function persist(){
  try {
    const raw=JSON.stringify([...byName.values()]);
    if(length(raw)>maxBytes)throw Error("Local library storage limit reached.");
    localStorage.setItem(KEY,raw);
    storageWarning="";
  } catch(err){storageWarning="This session only; export your assembly JSON. "+err.message;}
  return storageWarning;
}
function addLocal(s,replace){
  if(byName.has(s.name)&&s.name!==replace)throw Error("That library name already exists. Choose a different name.");
  if(!replace&&byName.size>=libraryLimit)throw Error("Library has 40 assemblies; remove one or export it first.");
  if(replace)byName.delete(replace);
  byName.set(s.name,s);
  return persist();
}

const el=(tag,text="")=>{const n=document.createElement(tag);n.textContent=text;return n};
const input=(label,value="",type="text")=>{const w=el("label",label+" "),n=el("input");n.type=type;n.value=value;n.setAttribute("aria-label",label);w.append(n);return {w,n}};
const button=(text,fn)=>{const b=el("button",text);b.type="button";b.addEventListener("click",fn);return b};
const field=(text,entries)=>{const w=el("label",text+" "),n=el("select");n.setAttribute("aria-label",text);
 for(const [value,label] of entries){const o=el("option",label);o.value=value;n.append(o)}w.append(n);return {w,n}};
const nums=(t,label)=>{
  const p=t.value.trim().split(/[\s,]+/);
  if(p.length!==3||p.some(x=>x===""||!Number.isFinite(Number(x))))throw Error("Enter three "+label+" coordinates in metres.");
  return p.map(Number);
};

export function renderAssemblyLibrary(host,{model,selectedId,getSelectedId=()=>selectedId,getModel=()=>model,onCommit,onStatus=()=>{},onSelect=()=>{},sections=[],onPreview=()=>{}}={}){
  loadLocal();
  host.replaceChildren();
  const wrap=el("div"),heading=el("h3","Assembly library"),status=el("p",storageWarning);
  status.setAttribute("role","status");
  const tell=s=>{status.textContent=s;onStatus(s)};
  const run=f=>()=>{try{f()}catch(e){tell(e.message||String(e))}};
  const nm=input("Name"),ids=input("Member IDs (comma separated)",model?.members?.some(m=>m.id===selectedId)?selectedId:"");
  const saveLoads=input("Include internal loads","","checkbox"),saveSupports=input("Include uncoupled support restraints","","checkbox");
  const templates=field("Saved assembly",[["","Choose saved assembly"]]);
  const anchor=input("Anchor XYZ (m)"),count=input("Copies","1","number"),step=input("Repeat step XYZ (m)","0, 0, 0");
  count.n.min="1";count.n.max=String(repetitions);count.n.step="1";
  const reflection=field("Mirror",[["none","No mirror"],["X","Reflect X at anchor"],["Z","Reflect Z at anchor"]]);
  const useLoads=input("Place saved loads","","checkbox"),useSupports=input("Place saved supports","","checkbox");
  useLoads.n.checked=useSupports.n.checked=true;
  const preview=el("p");let current=null,staged=null;
  const editor=el("textarea");editor.rows=7;editor.spellcheck=false;editor.setAttribute("aria-label","Assembly JSON editor");
  const advanced=el("details");advanced.append(el("summary","Import, export or edit template JSON"),editor);
  const updateList=(value="")=>{while(templates.n.options.length>1)templates.n.remove(1);
    for(const x of byName.keys()){const o=el("option",x);o.value=x;templates.n.append(o)}templates.n.value=value;};
  const view=x=>{
    clearPlacement();current=x;nm.n.value=x?.name??"";
    editor.value=x?JSON.stringify(x,null,2):"";
    preview.textContent=x?[
      x.members.length+" members",x.joint_ports.length+" ports",x.interface_loads.length+" loads",x.supports.length+" restraints",
      "Source "+x.source.project_id+" r"+x.source.revision,
      (x.omissions.external_boundary_ports?.length??0)+" external boundary ports detached",
      (x.omissions.excluded_support_ids?.length??0)+" supports, "+(x.omissions.excluded_load_ids?.length??0)+" loads and "+(x.omissions.excluded_joint_check_count??0)+" connection checks excluded",
      (x.omissions.member_restraint_recheck_count??0)+" member restraint declarations require re-verification on placement",
      (x.omissions.excluded_stub_load_ids?.length??0)+" physical-stub equivalent loads excluded"
    ].join(" · "):"No saved template selected.";
  };
  const memberIDs=()=>ids.n.value.trim().split(/[,\n]+/).map(x=>x.trim()).filter(Boolean);
  templates.n.onchange=()=>view(byName.get(templates.n.value));
  const capture=(transient=false)=>captureAssembly(getModel(),{name:nm.n.value.trim()||(transient?"Current selection":""),memberIds:memberIDs(),includeLoads:saveLoads.n.checked,includeSupports:saveSupports.n.checked});
  const save=button("Save selected assembly",run(()=>{const x=capture(),warning=addLocal(x);updateList(x.name);view(x);tell(warning||"Saved locally. Placement has not changed your model.");}));
  const rename=button("Rename saved assembly",run(()=>{if(!current)throw Error("Choose a saved assembly.");const x={...current,name:name(nm.n.value.trim())},warning=addLocal(x,current.name);updateList(x.name);view(x);tell(warning||"Template name updated.");}));
  const remove=button("Remove saved assembly",run(()=>{if(!current)throw Error("Choose a saved assembly.");byName.delete(current.name);const warning=persist();updateList();view(null);tell(warning||"Removed the saved template; placed members are unchanged.");}));
  const load=button("Import JSON as new",run(()=>{const x=parseAssemblyJSON(editor.value),warning=addLocal(x);updateList(x.name);view(x);tell(warning||"Imported template. Placement is separate.");}));
  const replace=button("Save edited JSON to selected template",run(()=>{if(!current)throw Error("Choose a saved assembly.");const x=parseAssemblyJSON(editor.value),warning=addLocal(x,current.name);updateList(x.name);view(x);tell(warning||"Saved validated template JSON locally.");}));
  const download=button("Download selected JSON",run(()=>{
    if(!current)throw Error("Choose a saved assembly.");
    const url=URL.createObjectURL(new Blob([JSON.stringify(current,null,2)+"\n"],{type:"application/json"}));
    const a=el("a");a.href=url;a.download=current.name.replace(/[^\w.-]+/g,"-")+".assembly.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }));
  const file=el("input");file.type="file";file.accept=".json,application/json";file.setAttribute("aria-label","Choose assembly JSON");
  file.onchange=async()=>{try{const f=file.files[0];if(!f)return;if(f.size>maxBytes)throw Error("Assembly JSON exceeds 1 MB.");editor.value=await f.text();tell("JSON loaded for review. Choose Import JSON as new.");}catch(e){tell(e.message)}finally{file.value=""}};
  advanced.append(file,load,replace,download);
  const placement=el("section");placement.className="wb-geometry-review";placement.hidden=true;placement.dataset.geometryStage="assembly";
  const apply=button("Apply reviewed assembly preview",run(()=>{
    if(!staged||getModel()!==staged.base||staged.signature!==placementSignature())throw Error("Assembly preview stale; preview current inputs again.");
    commitPlacement(staged);
  }));apply.disabled=true;apply.dataset.geometryApply="assembly";
  const placementSignature=()=>JSON.stringify([anchor.n.value,count.n.value,step.n.value,reflection.n.value,useLoads.n.checked,useSupports.n.checked,ids.n.value,saveLoads.n.checked,saveSupports.n.checked,nm.n.value,templates.n.value]);
  function clearPlacement(){staged=null;placement.hidden=true;apply.disabled=true;onPreview(null);}
  function makePlacement(x){
    const base=getModel();
    if(typeof onCommit!=="function")throw Error("Model editing is unavailable.");
    const r=placeAssembly(base,x,{anchor:nums(anchor.n,"anchor"),repeat:Number(count.n.value),step:nums(step.n,"step"),mirror:reflection.n.value,
      sections,includeLoads:useLoads.n.checked,includeSupports:useSupports.n.checked});
    return {base,r,x,signature:placementSignature(),diff:geometryDiff(base,r.model)};
  }
  function showPlacement(x){
    clearPlacement();
    const p=makePlacement(x);staged=p;placement.hidden=false;apply.disabled=false;
    placement.replaceChildren(el("h4","Assembly · exact proposed placement"),el("p",p.r.added.members.length+" independent members · "+p.r.added.joint_ports.length+" independent ports · "+p.r.added.interface_loads.length+" signed loads · "+p.r.added.supports.length+" restraints. No model edit."));
    const v=el("div"),u=el("div");placement.append(v,u);
    renderGeometryDiagram(v,p.diff.lines,{axes:[0,1],label:"Assembly elevation XY",markers:p.diff.markers});
    renderGeometryDiagram(u,p.diff.lines,{axes:[0,2],label:"Assembly plan XZ",markers:p.diff.markers});
    const bounds=el("p","Source project "+x.source.project_id+" revision "+x.source.revision+" · exact port IDs and physical spans remapped per copy; no geometric join.");placement.append(bounds);
    for(const m of p.r.model.members.filter(m=>p.r.added.members.includes(m.id)).slice(0,24)){const row=el("p",m.id+" · "+m.section+" · "+m.ni_port+" → "+m.nj_port+" · span "+m.physical_span_id);row.className="muted";placement.append(row);}
    const names=[...new Set(p.r.model.members.filter(m=>p.r.added.members.includes(m.id)).map(m=>m.section))];
    for(const name of names){const c=sections.find(r=>r.name===name),binding=x.bindings?.[name];placement.append(el("p",name+" · "+(binding?"Published source "+binding:c?.source||"Exact stored custom or catalogue identity")));}
    placement.append(apply);onPreview(p.diff);tell("Exact assembly placement staged; review independent port IDs before Apply.");
  }
  function commitPlacement(p){
    if(getModel()!==p.base||p.signature!==placementSignature())throw Error("Model or placement changed; preview again.");
    clearPlacement();onCommit(p.r.model,"assembly_place");onSelect(p.r.added.members[0],"members");
    tell("Placed "+p.r.added.members.length+" members with independent ports, "+p.r.added.interface_loads.length+" loads and "+p.r.added.supports.length+" restraints. Review or Undo; no analysis was run.");
  }
  function place(x){commitPlacement(makePlacement(x));}
  for(const n of [anchor.n,count.n,step.n,reflection.n,useLoads.n,useSupports.n,ids.n,saveLoads.n,saveSupports.n,nm.n])n.addEventListener("input",clearPlacement);
  const c=el("fieldset");c.append(el("legend","Capture an actual connected assembly"),nm.w,ids.w,
    button("Add currently selected member",run(()=>{
      const live=getModel();const id=getSelectedId();if(!live.members.some(m=>m.id===id))throw Error("Select an actual member in the workbench first.");
      ids.n.value=[...new Set([...memberIDs(),id])].join(", ");clearPlacement();
    })),saveLoads.w,saveSupports.w,save);
  const d=el("fieldset");d.append(el("legend","Local reusable templates"),templates.w,rename,remove,preview,advanced);
  const p=el("fieldset");p.append(el("legend","Place independent copies"),anchor.w,count.w,step.w,reflection.w,useLoads.w,useSupports.w,
    button("Place saved assembly",run(()=>{if(!current)throw Error("Choose a saved assembly.");place(current)})),
    button("Copy current member selection",run(()=>place(capture(true)))),
    button("Preview saved assembly",run(()=>{if(!current)throw Error("Choose a saved assembly.");showPlacement(current)})),
    button("Preview current member selection",run(()=>showPlacement(capture(true)))),placement);
  updateList();view(null);
  const origin=el("p","Copies use the first member's i-port as the anchor. Coordinates are in metres. Coincident ports are rejected; crossing centre lines do not connect. Site foundations, coupled supports and connection checks are excluded. Source-project brace credit is not reused. Target analysis settings are unchanged. Mirror is limited to orthogonal, unrotated rolled UB/UC.");
  wrap.append(heading,origin,c,d,p,status);host.append(wrap);
}
