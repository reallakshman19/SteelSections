/** Explicit centreline member attachment. No snapping or coordinate-based connectivity. */
import { arrayStationPortIds, deriveWorkbenchGrid } from "./workbench-store.mjs";
import { publishedBindings, validateSavedBindings } from "./published-supplement.mjs";

const directions={"+X":[1,0,0],"-X":[-1,0,0],"+Y":[0,1,0],"-Y":[0,-1,0],"+Z":[0,0,1],"-Z":[0,0,-1]};
const minEdge=0.02; // Same minimum as the workbench member authoring tool.
const at=(a,b,t)=>a.map((v,i)=>v+(b[i]-v)*t);
const delta=(a,b)=>a.map((v,i)=>v-b[i]);
const norm=a=>Math.hypot(...a);
const xyz=(m,e)=>["x","y","z"].map(axis=>m[axis+e+"_m"]);
const fin3=a=>Array.isArray(a)&&a.length===3&&a.every(Number.isFinite);
const flags=()=>Array(6).fill(false);
const arrayOwned=x=>Boolean(x?.provenance?.array_def_id||x?.provenance?.array_instance_id);
/**
 * Explicit ownership only. A linked host may be edited after separately
 * detaching its own station; a cross-station or unresolved host cannot.
 */
export function attachmentHostOwner(model,hostId){
  const matches=(model.members??[]).filter(m=>m.id===hostId);
  if(matches.length!==1) throw Error("Select one existing physical host member");
  const host=matches[0];
  const ends=[host.ni_port,host.nj_port].map(id=>{
    const p=(model.joint_ports??[]).filter(x=>x.id===id);
    if(p.length!==1) throw Error("Host needs two explicitly declared end ports");
    return p[0];
  });
  const seen=[host,...ends].some(arrayOwned);
  if(!seen)return null;
  const instanceId=host.provenance?.array_instance_id;
  const records=(model.array_instances??[]).filter(i=>i.id===instanceId);
  const inst=records[0];
  if(!instanceId||records.length!==1||!inst.array_def_id||
     (model.array_defs??[]).filter(d=>d.id===inst.array_def_id).length!==1)
    throw Error("Array-owned member has unresolved station ownership; cannot attach");
  if([host,...ends].some(x=>{
    const p=x.provenance??{};
    return (p.array_def_id&&p.array_def_id!==inst.array_def_id)||
           (p.array_instance_id&&p.array_instance_id!==instanceId);
  })) throw Error("Cross-station array members cannot receive an attachment");
  const expresslyBound=ends.every(p=>p.provenance?.array_instance_id===instanceId&&
    p.provenance?.array_def_id===inst.array_def_id);
  if(!expresslyBound){
    const bound=arrayStationPortIds(model,instanceId);
    if(!ends.every(p=>bound.has(p.id)))throw Error("Both host endpoints must belong to the same array station");
  }
  return {instanceId, arrayDefId:inst.array_def_id, detached:inst.detached===true};
}
// Property editing is not geometric attachment. Independently authored
// members may use generated array ports without acquiring station ownership.
// Generated records with missing/contradictory provenance still fail closed.
const independentPropertySources=new Set(["exact_canvas_authoring","canvas_authoring","canvas_bay_bracing","canvas_split","centreline_attachment"]);
const ownerExact=(rows,id,what)=>{const hits=(rows??[]).filter(x=>x.id===id);if(hits.length!==1)throw Error("Missing or ambiguous "+what+": "+id);return hits[0];};
export function memberPropertyOwner(model,memberId){
  const m=ownerExact(model.members,memberId,"member");
  const p=m.provenance??{};
  if(!arrayOwned(m)&&independentPropertySources.has(p.source)){
    ownerExact(model.joint_ports,m.ni_port,"member i-port");ownerExact(model.joint_ports,m.nj_port,"member j-port");
    if((model.array_instances??[]).some(i=>Object.hasOwn(i.override_ownership??{},memberId)||memberId.startsWith(i.id+"__")))
      throw Error("Member has conflicting explicit array override ownership.");
    return null;
  }
  if(m.role!=="tie"||!p.array_def_id)return attachmentHostOwner(model,memberId);
  const own=ownerExact(model.array_instances,p.array_instance_id,"owning array station");
  const definition=ownerExact(model.array_defs,p.array_def_id,"array definition");
  if(own.array_def_id!==definition.id)throw Error("Tie has inconsistent owning array station.");
  const pa=ownerExact(model.joint_ports,m.ni_port,"tie i-port"),pb=ownerExact(model.joint_ports,m.nj_port,"tie j-port");
  if(pa.provenance?.array_instance_id===pb.provenance?.array_instance_id)return attachmentHostOwner(model,memberId);
  if(pa.provenance?.array_instance_id!==own.id||[pa,pb].some(p=>p.provenance?.array_def_id!==definition.id))throw Error("Tie source/endpoints have ambiguous array ownership.");
  const other=ownerExact(model.array_instances,pb.provenance.array_instance_id,"tie j-station");
  if(other.array_def_id!==definition.id)throw Error("Tie endpoints do not share an exact array definition.");
  return {instanceId:own.id,arrayDefId:definition.id,detached:own.detached===true};
}
const ownershipFields=owner=>owner?{array_def_id:owner.arrayDefId,array_instance_id:owner.instanceId}:{};
const rigidPort=p=>p?.connection_kind==="welded_moment"&&!p.releases_6dof?.some(Boolean)
  &&!Object.keys(p.stiffness_6dof??{}).length&&!p.eccentric_offset_xyz_m?.some(Boolean);

function unique(base,used){
  let id=base;
  for(let n=2;used.has(id);n++) id=base+"-"+n;
  used.add(id);
  return id;
}
function withEnd(m,e,port){
  return {...m,[`n${e}_port`]:port.id,[`x${e}_m`]:port.xyz_m[0],
    [`y${e}_m`]:port.xyz_m[1],[`z${e}_m`]:port.xyz_m[2]};
}

export const ATTACHMENT_BASIS="Centreline model only. No flange-face offset, local weld, host local resistance or new brace credit is assumed.";

/**
 * Return a new project plus inserted identifiers; caller commits once.
 * Stations are millimetres from the selected member's i-end, not an array station.
 * Catalogue input is optional for legacy/custom designations, but a new reserved
 * published section must be known to the versioned catalogue.
 */
export function attachMember(model,opts){
  if(model?.schema!=="steel-sections/workbench-v2") throw Error("Expected workbench-v2 model JSON");
  const {hostId,location,stationMm,heightMm,direction,section,rotationDeg,faceOffsetMm=0,sections=[]}=opts??{};
  if(!["i","j","station"].includes(location)) throw Error("Select an explicit host end or interior station");
  if(!Number.isFinite(heightMm)||heightMm/1000<minEdge) throw Error("Enter a finite height of at least 20 mm");
  if(!Object.hasOwn(directions,direction)) throw Error("Select an explicit global direction");
  if(typeof section!=="string"||!section.trim()||section!==section.trim()) throw Error("Select an exact section designation");
  if(!Number.isFinite(rotationDeg)) throw Error("Enter a finite section rotation");
  if(faceOffsetMm!==0) throw Error("Flange-face offsets are not modelled. Select the centreline basis or use a separately justified model.");
  const mm=(model.members??[]).filter(m=>m.id===hostId);
  if(mm.length!==1) throw Error("Select one existing physical host member");
  const host=mm[0];
  const a=xyz(host,"i"),b=xyz(host,"j"),L=norm(delta(b,a));
  if(!fin3(a)||!fin3(b)||!Number.isFinite(L)||L<=1e-6) throw Error("Host geometry is invalid");
  const ends=[host.ni_port,host.nj_port].map((id,i)=>{
    const pp=model.joint_ports.filter(p=>p.id===id);
    if(pp.length!==1||!fin3(pp[0].xyz_m)||norm(delta(pp[0].xyz_m,i?b:a))>1e-6)
      throw Error("Host end does not match an existing explicit joint port");
    return pp[0];
  });
  const owner=attachmentHostOwner(model,hostId);
  if(owner&&!owner.detached) throw Error(`Array-owned host station ${owner.instanceId} is linked; detach it explicitly before attaching`);
  const ownership=ownershipFields(owner);
  const inside=location==="station";
  const s=inside?stationMm/1000:(location==="i"?0:L);
  if(inside&&(!Number.isFinite(stationMm)||s<minEdge||L-s<minEdge))
    throw Error("Interior station must be at least 20 mm from both member ends; select the end explicitly if intended");
  if(inside&&model.metadata?.include_self_weight!==false&&Math.abs(b[0]-a[0])<1e-6&&Math.abs(b[2]-a[2])<1e-6)
    throw Error("Interior split of a vertical host with nodal self-weight is not supported; its weight allocation would change");
  if(inside&&host.pinned) throw Error("Interior split of a pin-ended axial idealization is not supported");
  if(!inside&&(!rigidPort(ends[location==="i"?0:1])||host.pinned||host[`releases_${location}`]?.some(Boolean)))
    throw Error("Selected end is not an unreleased centreline joint of this host");
  const d=directions[direction];
  if(Math.abs(delta(b,a).reduce((sum,x,i)=>sum+x*d[i],0))/L>1-1e-10)
    throw Error("Branch direction is collinear with the host; use the normal member editor for extensions");
  const splitRatio=s/L;
  const base=inside?at(a,b,splitRatio):ends[location==="i"?0:1].xyz_m;
  const tip=base.map((v,i)=>v+d[i]*heightMm/1000);
  if(!inside) {
    const endpointId=ends[location==="i"?0:1].id;
    if(model.members.some(m=>{
      const e=m.ni_port===endpointId?"j":m.nj_port===endpointId?"i":null;
      if(!e) return false;
      const chord=delta(xyz(m,e),base), length=norm(chord);
      return length>minEdge-1e-9&&chord.reduce((sum,v,i)=>sum+v*d[i],0)/length>1-1e-10;
    })) throw Error("A connected member already occupies this branch direction; no overlapping member was created");
  }
  if(!fin3(base)||!fin3(tip)||norm(delta(tip,base))<minEdge-1e-9) throw Error("Attachment coordinates are out of range");
  const draft=structuredClone(model);
  const usedPorts=new Set(draft.joint_ports.map(p=>p.id));
  const usedMembers=new Set(draft.members.map(m=>m.id));
  const memberId=unique(hostId+"-BRANCH",usedMembers);
  const makePort=(id,coord,kind)=>({id,xyz_m:[...coord],connection_kind:"welded_moment",releases_6dof:flags(),
    stiffness_6dof:null,eccentric_offset_xyz_m:[0,0,0],spec:"",
    provenance:{...ownership,source:"centreline_attachment",attachment_role:kind,attachment_member_id:memberId}});
  const joint=inside?makePort(unique(hostId+"-ATTACH",usedPorts),base,"host_station"):ends[location==="i"?0:1];
  const tipPort=makePort(unique(memberId+"-TIP",usedPorts),tip,"free_tip");
  const splitMemberId=inside?unique(hostId+"-CONT",usedMembers):null;
  if(inside){
    const index=draft.members.findIndex(m=>m.id===hostId), existing=draft.members[index];
    const span=existing.provenance?.physical_span_m??L;
    if(!Number.isFinite(span)||span<L-1e-6) throw Error("Host physical span basis is invalid");
    const full={...existing,physical_span_id:existing.physical_span_id||hostId,
      Le_x_m:existing.Le_x_m??L,Le_y_m:existing.Le_y_m??L,L_ltb_m:existing.L_ltb_m??L,
      provenance:{...existing.provenance,...ownership,physical_span_m:span}};
    const first={...withEnd(full,"j",joint),releases_j:flags()};
    const second={...withEnd(full,"i",joint),id:splitMemberId,releases_i:flags()};
    draft.members.splice(index,1,first,second);
    draft.joint_ports.push(joint);
    draft.interface_loads=(draft.interface_loads??[]).map(load=>{
      if(load.target_type!=="member"||load.target_id!==hostId)return load;
      const r=load.station_ratio;
      if(!Number.isFinite(r)||r<0||r>1||!fin3(load.xyz_m)||norm(delta(load.xyz_m,at(a,b,r)))>1e-6)
        throw Error(`Load ${load.id} does not have a valid explicit station on the selected host`);
      // A numerically identical station is the explicit analytical joint. The
      // original target xyz, signed components and eccentric datum stay intact.
      if(Math.abs(r-splitRatio)*L<=1e-12)return {...load,target_type:"port",target_id:joint.id,station_ratio:null};
      return r<splitRatio?{...load,station_ratio:r/splitRatio}:
        {...load,target_id:splitMemberId,station_ratio:(r-splitRatio)/(1-splitRatio)};
    });
    const checks=draft.design_opts?.joint_connection_checks;
    if(Array.isArray(checks)) draft.design_opts.joint_connection_checks=checks.map(x=>
      x?.member_id===hostId&&x.end==="j"?{...x,member_id:splitMemberId}:x);
  }
  // Upgrade only these original endpoint bindings on a legacy detached
  // snapshot. Keep all source keys; no scene or unrelated station changes.
  if(owner) for(const p of draft.joint_ports)
    if(p.id===host.ni_port||p.id===host.nj_port) p.provenance={...p.provenance,...ownership};
  draft.joint_ports.push(tipPort);
  const provenance={...ownership,source:"centreline_attachment",host_member_id:hostId,
    host_physical_span_id:host.physical_span_id||hostId,host_station_mm:inside?stationMm:s*1000,
    host_location:location,attachment_basis:"centreline_only",connection_scope:"not_evaluated",
    restraint_basis:"ideal_fixed_free_screening_host_restraint_unverified"};
  draft.members.push(withEnd(withEnd({id:memberId,section,rotation_deg:rotationDeg,rotated_90:false,
    role:Math.abs(d[1])===1?(d[1]>0?"post":"hanger"):"beam",physical_span_id:memberId,
    Le_x_m:2*heightMm/1000,Le_y_m:2*heightMm/1000,L_ltb_m:heightMm/1000,restraint_directions:{},releases_i:flags(),releases_j:flags(),
    is_cantilever:true,pinned:false,provenance},"i",joint),"j",tipPort));
  const previous=model.metadata?.published_section_bindings;
  if(previous) validateSavedBindings([...(model.members??[]),...(model.sleepers??[])].map(x=>x.section),previous);
  const names=[...draft.members,...(draft.sleepers??[])].map(x=>x.section);
  const known=[...sections];
  for(const [name,supplement_sha256] of Object.entries(previous??{}))
    if(!known.some(row=>row.name===name))known.push({name,published_supplement:true,supplement_sha256});
  const bindings=publishedBindings(names,known,previous);
  if(Object.keys(bindings).length) draft.metadata={...draft.metadata,published_section_bindings:bindings};
  draft.grid=deriveWorkbenchGrid(draft);
  const overlap=model.joint_ports.some(p=>fin3(p.xyz_m)&&
    ((inside&&norm(delta(p.xyz_m,base))<=1e-9)||norm(delta(p.xyz_m,tip))<=1e-9));
  return {model:draft,memberId,jointPortId:joint.id,tipPortId:tipPort.id,splitMemberId,existingHostId:hostId,
    warnings:[ATTACHMENT_BASIS,...(owner?[`Detached station ${owner.instanceId} keeps this attachment outside array generation.`]:[]),...(overlap?["A coincident existing port remains independently connected; no automatic merge."]:[])]};
}

/**
 * Define the physical application point in global mm for a new raw interface
 * action. This changes no geometry or stiffness. The canonical solver, not the
 * editor, transports moment by r × F. Already moved loads are rejected.
 */
export function globalInterfaceLoad(model, load, forcePointMm) {
  if(model?.schema!=="steel-sections/workbench-v2"||!fin3(forcePointMm))
    throw Error("Enter three finite global application coordinates in mm");
  if(!load||!fin3(load.xyz_m)||!["port","member"].includes(load.target_type))
    throw Error("Select an explicit analytical load target and coordinates");
  if((load.action_reference!=null&&load.action_reference!=="interface")
      ||(load.eccentricity_xyz_m!=null&&(!fin3(load.eccentricity_xyz_m)||load.eccentricity_xyz_m.some(Boolean))))
    throw Error("Enter raw interface actions, not a pretransported moment or already offset load");
  let expected;
  if(load.target_type==="port"){
    const pp=model.joint_ports.filter(p=>p.id===load.target_id);
    if(pp.length===1) expected=pp[0].xyz_m;
  } else {
    const mm=model.members.filter(m=>m.id===load.target_id);
    const s=load.station_ratio;
    if(mm.length===1&&Number.isFinite(s)&&s>=0&&s<=1)
      expected=at(xyz(mm[0],"i"),xyz(mm[0],"j"),s);
  }
  if(!fin3(expected)||norm(delta(load.xyz_m,expected))>1e-6)
    throw Error("Analytical load coordinates do not match the selected explicit target");
  const eccentricity_xyz_m=delta(forcePointMm.map(x=>x/1000),load.xyz_m);
  if(!fin3(eccentricity_xyz_m))throw Error("Global force application offset is out of range");
  return {...structuredClone(load),action_reference:"interface",eccentricity_xyz_m};
}
