// Reviewed multi-target edits using the native individual-domain planners.
// The JSON is an explicit schedule, not a new engineering authority.
import {applyPhysicalStub} from "./workbench-physical-stub.mjs";
import {patchFoundationRebar,patchSleeperFaces,matKeys,topKeys,starterKeys,sleeperFaces} from "./workbench-site-detail.mjs";
import {createWorkbenchStore} from "./workbench-store.mjs";
import {planJointConnection,jointParams} from "./workbench-joint-connection-plan.mjs";

const fail=m=>{throw Error(m);};
const plain=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const exact=(x,required,optional=[],label="Record")=>{
  if(!plain(x))fail(label+" must be an object.");
  for(const k of required)if(!Object.hasOwn(x,k))fail(label+" missing explicit "+k+".");
  for(const k of Object.keys(x))if(!required.includes(k)&&!optional.includes(k))fail(label+" unknown field "+k+".");
};
const str=(x,name)=>{if(typeof x!=="string"||!x.trim()||x!==x.trim())fail("Enter explicit "+name+".");return x;};
const num=(v,label,nullable=false)=>{if(nullable&&v===null)return v;if(!Number.isFinite(v))fail(label+" requires a finite number"+(nullable?" or explicit null.":"."));return v;};
const arr=(x,n,label)=>{if(!Array.isArray(x)||x.length!==n)fail(label+" requires "+n+" entries.");return x.map((v,i)=>num(v,label+" "+(i+1)));};
const unique=(a,id,label)=>{const found=(a??[]).filter(x=>x.id===id);if(found.length!==1)fail("Select one exact "+label+" "+id+".");return found[0];};
const axes=["+X","-X","+Y","-Y","+Z","-Z"];
const choose=(x,allowed,label)=>{if(!allowed.includes(x))fail("Choose explicit "+label+".");return x;};
const familyTypes=["joint-connection","physical-stub","foundation-reinforcement","sleeper-reinforcement"];
const pick=(record,keys,label)=>{
  exact(record,keys,[],label);
  return Object.fromEntries(keys.map(k=>[k,num(record[k],label+" "+k,true)]));
};

// Reject duplicate JSON object keys before using the parsed values. JSON.parse
// otherwise silently replaces earlier engineering terms with later ones.
export function parseUniqueJSON(raw){
  let schedule;try{schedule=JSON.parse(raw);}catch(e){fail("Invalid schedule JSON: "+e.message);}
  const tokens=raw.match(/"(?:[^"\\]|\\.)*"|[{}\[\]:,]/g)??[],stack=[];
  tokens.forEach((t,i)=>{
    if(t==="{")stack.push(new Set());
    else if(t==="[")stack.push(null);
    else if(t==="}"||t==="]")stack.pop();
    else if(t[0]==='"'&&tokens[i+1]===":"&&stack.at(-1)){
      const key=JSON.parse(t),used=stack.at(-1);
      if(used.has(key))fail("Duplicate source field "+key+".");
      used.add(key);
    }
  });
  return schedule;
}
export function parseNativeBatch(raw,model){
  const schedule=parseUniqueJSON(raw);
  exact(schedule,["project","source","operations"],[],"Schedule");
  if(str(schedule.project,"project ID")!==model.project_id)fail("Schedule does not match this exact project.");
  str(schedule.source,"document or schedule reference");
  if(!Array.isArray(schedule.operations)||!schedule.operations.length)fail("Enter at least one explicit operation.");
  return schedule;
}
function jointDraft(model,op){
  exact(op,["family","member_id","end","type","plane","reference","offset_nuv_mm","geometry_uv_mm","parameters"],["plate_bounds_uv_mm","plate_reference","bearing_rows"],"Connection record");
  const memberId=str(op.member_id,"member ID"),end=choose(op.end,["i","j"],"member end"),type=str(op.type,"connection check type");
  unique(model.members,memberId,"member");
  const plane=choose(op.plane,["x","y","z"],"face plane"),reference=str(op.reference,"connection resistance reference");
  const offset=arr(op.offset_nuv_mm,3,"Offset n/u/v (mm)");
  if(!Array.isArray(op.geometry_uv_mm)||!op.geometry_uv_mm.length)fail("Actual effective geometry rows required.");
  const n=["weld","us_longitudinal_fillet","us_eccentric_fillet_group"].includes(type)?4:2;
  const geometry=op.geometry_uv_mm.map(x=>arr(x,n,"Effective geometry (mm)"));
  const keys=jointParams(type,model.code_basis).map(([k])=>k);
  exact(op.parameters,keys,[],"Connection resistance parameters");
  const parameters=Object.fromEntries(keys.map(k=>[k,num(op.parameters[k],k)]));
  const hasOutline=Object.hasOwn(op,"plate_bounds_uv_mm")||Object.hasOwn(op,"plate_reference");
  const outlineValues=hasOutline?arr(op.plate_bounds_uv_mm,4,"Plate u/v bounds (mm)"):null;
  const plateReference=hasOutline?str(op.plate_reference,"documented plate outline reference"):"";
  let bearing="";
  if(Object.hasOwn(op,"bearing_rows")){
    if(type!=="bolt"||!Array.isArray(op.bearing_rows)||!op.bearing_rows.length)fail("Bearing rows require explicit bolt group and actual part values.");
    bearing=op.bearing_rows.map(row=>{
      if(!Array.isArray(row)||row.length!==5)fail("Bearing row requires part name and four signed capacity fields (kN or null).");
      const name=str(row[0],"bearing part name");
      if(/[,\r\n]/.test(name))fail("Bearing part name must not contain coordinate separators.");
      return [name,...row.slice(1).map(v=>num(v,"Bearing capacity (kN)",true)??"")].join(",");
    }).join("\n");
  }
  return {memberId,end,type,plane,reference,offset,geometry,outlineValues,plateReference,parameters,bearing,
    // The domain plan is staged read-only. The explicit UI confirmation is
    // enforced independently at the only canonical commit boundary.
    confirmed:true};
}
function stubDraft(model,op,sections){
  exact(op,["family","host_member_id","load_id","station_mm","face_mode","axis","major_axis","height_mm","section","force_mode","exclude_self_weight","actions_by_case"],["base_xyz_mm","force_xyz_mm"],"Physical stub record");
  const hostId=str(op.host_member_id,"host member ID"),loadId=str(op.load_id,"equivalent load ID");
  unique(model.members,hostId,"member");
  const faceMode=choose(op.face_mode,["top_flange_center","explicit"],"base face datum"),forceMode=choose(op.force_mode,["tip","measured"],"force location datum");
  if(Object.hasOwn(op,"base_xyz_mm")!==(faceMode==="explicit"))fail("Measured base requires explicit base_xyz_mm; verified flange mode does not use XYZ overrides.");
  if(Object.hasOwn(op,"force_xyz_mm")!==(forceMode==="measured"))fail("Measured force requires explicit force_xyz_mm; tip mode does not use XYZ overrides.");
  if(op.exclude_self_weight!==true)fail("Explicitly confirm excluded stub self-weight.");
  if(!plain(op.actions_by_case)||!Object.keys(op.actions_by_case).length)fail("Enter named raw signed action cases.");
  const actionsByCase=Object.fromEntries(Object.entries(op.actions_by_case).map(([k,v])=>{
    str(k,"raw load case name");
    exact(v,[],["FX","FY","FZ","MX","MY","MZ"],"Signed global action case "+k);
    if(!Object.keys(v).length)fail("Enter at least one explicit signed action in "+k+".");
    return [k,Object.fromEntries(Object.entries(v).map(([a,b])=>[a,num(b,a+" in kN or kN·m")]))];
  }));
  return {hostId,loadId,stationMm:num(op.station_mm,"Station from i (mm)"),faceMode,
    facePointMm:faceMode==="explicit"?arr(op.base_xyz_mm,3,"Measured base XYZ (mm)"):undefined,
    axis:choose(op.axis,axes,"signed stub axis"),majorAxis:choose(op.major_axis,axes,"signed major axis"),
    heightMm:num(op.height_mm,"Height (mm)"),section:str(op.section,"exact stub section designation"),sections,
    tipPointMm:forceMode==="measured"?arr(op.force_xyz_mm,3,"Measured force XYZ (mm)"):undefined,
    selfWeightMode:"excluded",actionsByCase};
}
function rebarDraft(model,op,sleeper){
  const name=sleeper?"faces":"groups";
  exact(op,["family","target_id",name],[],sleeper?"Sleeper reinforcement record":"Foundation reinforcement record");
  const id=str(op.target_id,"reinforcement owner ID"),before=unique(sleeper?model.sleepers:model.foundations,id,sleeper?"sleeper":"foundation");
  const allowed=sleeper?Object.fromEntries(sleeperFaces.map(f=>[f,["bar_mm","count","cover_mm"]])):{bottom:matKeys,top:topKeys,starter:starterKeys};
  exact(op[name],[],Object.keys(allowed),"Reinforcement "+name);
  if(!Object.keys(op[name]).length)fail("Name at least one explicit reinforcement "+(sleeper?"face":"group")+".");
  const draft=Object.fromEntries(Object.entries(op[name]).map(([k,v])=>[k,pick(v,allowed[k],k)]));
  const result=sleeper?patchSleeperFaces(model,id,draft):patchFoundationRebar(model,id,draft);
  return {result,before:before.rebar_layout??null,after:unique(sleeper?result.sleepers:result.foundations,id,"reinforcement owner").rebar_layout??null,id};
}
const undoTarget=(family,id)=>JSON.stringify([family,id]);
// Reuse the catalogue identity only for sections that are actually involved.
export function nativeBatchSectionBasis(model,schedule,sections){
  const names=new Set();
  for(const op of schedule.operations)if(op.family==="physical-stub"){
    names.add(op.section);names.add(model.members.find(m=>m.id===op.host_member_id)?.section);
  }
  return JSON.stringify((sections??[]).filter(r=>names.has(r.name)));
}
/** No store access. Planners update a private draft only; a failed operation
 * cannot write an earlier successful record to the canonical project. */
export async function stageNativeBatch(model,raw,{sections,loadBearingCatalog,bearingContext,isCurrent=()=>true}={}){
  const schedule=parseNativeBatch(raw,model),seen=new Set(),changes=[];
  let latest=model;
  for(const [index,op] of schedule.operations.entries()){
    try{
      if(!isCurrent())fail("Model changed while staging batch.");
      if(!plain(op)||!familyTypes.includes(op.family))fail("Choose a supported native operation family.");
      let key,target,before,after,result;
      if(op.family==="joint-connection"){
        const d=jointDraft(latest,op);
        key=undoTarget(op.family,[d.memberId,d.end]);target=d.memberId+" / "+d.end;
        if(seen.has(key))fail("Repeated exact connection end in one review.");
        const out=await planJointConnection(latest,d,{loadBearingCatalog,bearingContext,isCurrent});
        result=out.model;before=out.prior??null;after=out.spec;
      }else if(op.family==="physical-stub"){
        const d=stubDraft(latest,op,sections);
        key=undoTarget(op.family,d.loadId);target=d.hostId+" / "+d.loadId+" / station "+d.stationMm+" mm";
        if(seen.has(key))fail("Repeated exact stub ID in one review.");
        const out=applyPhysicalStub(latest,d);result=out.model;before=null;after={equivalent_load:out.load,physical_stub:out.receipt};
      }else{
        key=undoTarget(op.family,op.target_id);
        if(seen.has(key))fail("Repeated exact reinforcement owner in one review; combine its explicit groups/faces into one row.");
        const out=rebarDraft(latest,op,op.family==="sleeper-reinforcement");
        result=out.result;before=out.before;after=out.after;target=out.id;
      }
      seen.add(key);latest=result;changes.push({family:op.family,target,before,after});
    }catch(e){fail("Operation "+(index+1)+" · "+e.message);}
  }
  if(!isCurrent())fail("Model changed; review current schedule again.");
  const reviewedConnectionEnds=changes.filter(x=>x.family==="joint-connection").map(x=>[x.after.member_id,x.after.end]);
  const options={reviewedConnectionEnds},guard=createWorkbenchStore(model);
  guard.applyCanonicalEdit(latest,"reviewed_native_batch",options);
  // Exact scoped review must survive the same guard as final Apply.
  for(const row of changes.filter(x=>x.family==="joint-connection")){
    const stored=guard.getModel().design_opts.joint_connection_checks.find(x=>x.member_id===row.after.member_id&&x.end===row.after.end);
    if(JSON.stringify(stored)!==JSON.stringify(row.after))fail("Connection custody changed during guarded preview; review its current context.");
  }
  return {base:model,raw,source:schedule.source,schedule,sectionBasis:nativeBatchSectionBasis(model,schedule,sections),model:latest,changes,options};
}
export function assertNativeBatch(stage,{model,raw,sections,canEdit,confirmed}){
  if(!stage||stage.base!==model||stage.raw!==raw||!canEdit||nativeBatchSectionBasis(model,stage.schedule,sections)!==stage.sectionBasis)
    fail("Model, schedule or catalogue changed since preview. Review again; no changes applied.");
  if(!confirmed)fail("Confirm the actual coordinates, capacities, source, target IDs and before/proposed scope first.");
  return stage;
}
