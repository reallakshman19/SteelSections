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
export function parseNativeBatch(raw,model){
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

const schemaGuide=`JSON fields: project (exact current project ID), source (actual document/schedule reference), operations (array of records).
Connection: family "joint-connection", member_id, end ("i"/"j"), type, plane ("x"/"y"/"z"), reference, offset_nuv_mm [n,u,v], geometry_uv_mm ([u,v] bolts or [u1,v1,u2,v2] welds), parameters (exact native resistance keys for chosen type/code). Optional plate_bounds_uv_mm [umin,umax,vmin,vmax] AND plate_reference; optional bolt bearing_rows [[part,u+,u-,v+,v-]] in kN (null=unspecified).
Physical stub: family "physical-stub", host_member_id, load_id, station_mm from i, face_mode ("top_flange_center"/"explicit"), optional base_xyz_mm only for explicit, axis, major_axis (signed +/-X/Y/Z), height_mm, section (exact sourced designation), force_mode ("tip"/"measured"), optional force_xyz_mm only for measured, exclude_self_weight true, actions_by_case object of named signed global FX/FY/FZ (kN), MX/MY/MZ (kN·m).
Foundation: family "foundation-reinforcement", target_id, groups object with bottom (bar_x_mm,spacing_x_mm,bar_z_mm,spacing_z_mm), top (top_bar_x_mm,top_spacing_x_mm,top_bar_z_mm,top_spacing_z_mm), starter (count,diameter_mm,cover_mm,link_mm). Each included group must contain all four fields; all null clears; omitted group retained.
Sleeper: family "sleeper-reinforcement", target_id, faces object with bottom/top/side_positive/side_negative; included face requires bar_mm,count,cover_mm (all null clears; cover_mm null = existing declared sleeper cover; omitted face retained).
No implicit ID remapping or application; exact numeric values, no unit conversions. Native engineering restrictions still apply. Review all rows then confirm once before Apply. No inferred connection resistance, stability, reinforcement development or stub stiffness.`;
export function openNativeBatch({document:doc,getModel,getSections,commit,canEdit,onStatus,loadBearingCatalog,bearingContext}){
  doc.querySelector("[data-native-batch]")?.remove();
  const make=(tag,label)=>{const e=doc.createElement(tag);if(label!==undefined)e.textContent=label;return e;};
  const dialog=make("dialog");dialog.dataset.nativeBatch="true";dialog.className="wb-reviewed-batch";dialog.style.width="min(1040px,94vw)";
  dialog.setAttribute("aria-label","Review native engineering batch");
  const title=make("h3","Review native engineering batch"),project=make("p","Exact project: "+String(getModel().project_id??"Not supplied"));
  const help=make("details"),summary=make("summary","Explicit JSON field schema and units");
  const types=["weld","bolt","us_longitudinal_fillet","us_single_bearing_bolt","us_eccentric_bearing_group","us_eccentric_fillet_group"];
  const parameterKeys=types.filter(type=>jointParams(type,getModel().code_basis).length).map(type=>type+": "+jointParams(type,getModel().code_basis).map(([k,label])=>k+" ("+label+")").join("; "));
  const guide=make("pre",schemaGuide+"\n\nNative resistance parameter keys for the current profile (only matching types admitted):\n"+parameterKeys.join("\n"));
  guide.style.whiteSpace="pre-wrap";help.append(summary,guide);
  const label=make("label","Native engineering schedule JSON "),input=make("textarea");label.style.display="block";
  input.rows=9;input.spellcheck=false;input.style.width="100%";input.setAttribute("aria-label","Native engineering schedule JSON");label.append(input);
  const status=make("output");status.setAttribute("aria-live","polite");status.dataset.nativeBatchStatus="";
  const table=make("div"),confirm=make("input");confirm.type="checkbox";confirm.setAttribute("aria-label","Confirm native batch engineering review");
  const confirmLabel=make("label"," I reviewed every actual target, source, dimensions, face/station, signed action and capacity; apply this exact group.");
  confirmLabel.prepend(confirm);
  let staged=null,working=false;
  function invalidate(){staged=null;confirm.checked=false;table.replaceChildren();status.textContent="Review this exact source and target schedule before applying.";}
  input.addEventListener("input",invalidate);
  const button=(name,fn)=>{const b=make("button",name);b.type="button";b.onclick=async()=>{if(working)return;working=true;try{await fn();}catch(e){status.textContent="REVIEW · "+(e.message||e);}finally{working=false;}};return b;};
  const tools=make("div");tools.className="wb-tools";
  tools.append(button("Review native batch",async()=>{
    invalidate();if(!canEdit())fail("Review pending canonical JSON edits first.");
    const model=getModel(),raw=input.value;
    const isCurrent=()=>getModel()===model&&input.value===raw&&canEdit();
    staged=await stageNativeBatch(model,raw,{sections:getSections(),loadBearingCatalog,bearingContext,isCurrent});
    if(!isCurrent()){invalidate();fail("Model or schedule changed; review again.");}
    const t=make("table"),head=t.createTHead().insertRow(),body=t.createTBody();
    for(const h of ["Family","Exact target","Before","Proposed"])head.append(make("th",h));
    for(const r of staged.changes){
      const row=body.insertRow();row.insertCell().textContent=r.family;row.insertCell().textContent=r.target;
      for(const [key,text] of [["before","View exact previous record"],["after","View exact proposed record"]]){
        const value=r[key],cell=row.insertCell();
        if(value===null){cell.textContent="Not supplied";continue;}
        const pre=v=>{const p=make("pre",JSON.stringify(v,null,2));p.style.whiteSpace="pre-wrap";p.style.overflowWrap="anywhere";return p;};
        if(r.family.endsWith("reinforcement")){cell.append(pre(value));continue;}
        let synopsis;
        if(r.family==="physical-stub"){
          const p=value.physical_stub;
          synopsis={host_id:p.host_id,host_station_mm:p.host_station_mm,stub_section:p.stub_section,height_mm:p.height_mm,
            base_xyz_m:p.base_xyz_m,tip_xyz_m:p.tip_xyz_m,force_xyz_m:p.force_xyz_m,axial_axis_global:p.axial_axis_global,
            major_axis_global:p.major_axis_global,raw_actions_by_case:p.raw_actions_by_case,self_weight_mode:p.self_weight_mode};
        }else{
          const {connection_context,bearing_context,...physical}=value;synopsis=physical;
        }
        const d=make("details");d.append(make("summary",text),pre(value));cell.append(pre(synopsis),d);
      }
    }
    table.append(t);status.textContent="Reviewed "+staged.changes.length+" operations · "+staged.source+" · Preview only; canonical model unchanged.";
  }),button("Apply reviewed native batch",()=>{
    const s=assertNativeBatch(staged,{model:getModel(),raw:input.value,sections:getSections(),canEdit:canEdit(),confirmed:confirm.checked});
    commit(s.model,"reviewed_native_batch",s.options);onStatus("Applied "+s.changes.length+" reviewed native operations in one canonical revision; rerun analysis.");dialog.close();
  }),button("Download reviewed source JSON",()=>{
    if(!staged||staged.raw!==input.value)fail("Review the exact source before downloading.");
    const url=URL.createObjectURL(new Blob([staged.raw],{type:"application/json"})),a=make("a");a.href=url;a.download="reviewed-native-source.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }),button("Close",()=>dialog.close()));
  dialog.append(title,project,help,label,tools,table,confirmLabel,status);
  dialog.addEventListener("close",()=>dialog.remove());doc.body.append(dialog);dialog.show();return dialog;
}
