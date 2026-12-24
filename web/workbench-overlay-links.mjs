import {componentCaption} from "./workbench-component-overlay.mjs";
import {signedSampleCaption} from "./workbench-signed-heatmap.mjs";
import {urLabel} from "./workbench-ur-heatmap.mjs";
import {environmentalWindIssues} from "./environmental-wind.mjs";
import {environmentalSeismicIssues} from "./environmental-seismic.mjs";
// Typed semantic shortcuts. Display text is never an identity; labels are
// bound to the current canonical model and existing editor transactions.
export const MEMBER_LABEL_FIELDS = Object.freeze([
  Object.freeze({key:"section",caption:"Section",control:"edit-sec"}),
  Object.freeze({key:"role",caption:"Role",control:"edit-role"}),
  Object.freeze({key:"rotation_deg",caption:"Rotation",control:"edit-rot",unit:"°"}),
]);
export const LOAD_COMPONENTS=["FX","FY","FZ","MX","MY","MZ"];
export const generatedLoad=row=>["environmental","environmental_seismic","environmental_external"].includes(row?.interface_kind)||/^(ENVW_|ENVS_|ENVR_)/.test(String(row?.id))||Object.keys(row?.actions_by_case??{}).some(x=>/^(ENVW_|ENVS_|ENVR_)/.test(x));
// Encode exact case code units into a safe DOM key; never interpolate raw case text in selectors.
export const loadActionControl=(caseId,component)=>"overlay-action-"+Array.from({length:caseId.length},(_,i)=>caseId.charCodeAt(i).toString(16).padStart(4,"0")).join("")+"-"+component;
const DOFS=["UX","UY","UZ","RX","RY","RZ"];
const RELEASES=["Rxi","Ryi","Rzi","Rxj","Ryj","Rzj"];
const flag6=v=>Array.isArray(v)&&v.length===6&&v.every(x=>typeof x==="boolean");
const point=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
const fmt=v=>Number(v.toPrecision(10)).toString();
function readOnly(key,caption,control,value,unit=""){return {key,caption,control,value,unit,readOnly:true};}
// Source fields are available only when the existing reviewed-batch integrity
// checker accepts the current raw model. No UDL is substituted into the solver.
export function loadSourceFields(model,row){
  if(!generatedLoad(row))return [];
  const fields=[readOnly("source","Generated source","overlay-load-source",row.interface_kind==="environmental"?"Wind · equivalent point action":row.interface_kind==="environmental_seismic"?"Seismic · equivalent static action":row.interface_kind==="environmental_external"?"Reviewed external action":"Reserved generated action")];
  if(row.interface_kind==="environmental"){
    if(environmentalWindIssues(model).length)return [...fields,readOnly("source_hold","Source status","overlay-load-source-hold","HOLD · wind receipt not current")];
    const receipt=model.metadata.environmental_wind_receipts.find(r=>r.generated_rows.some(l=>l.id===row.id));
    const member=receipt?.members.find(m=>m.load_ids.includes(row.id));
    if(receipt&&member){
      fields.push(readOnly("source_pressure","Reviewed wind pressure","overlay-load-pressure",receipt.inputs.pressure_kPa," kPa"));
      fields.push(readOnly("source_ref","Wind source","overlay-load-source-ref",receipt.basis_snapshot.wind.source_ref));
      if(member.length_m>0&&point(member.total_force_kN))for(const [i,axis]of ["X","Y","Z"].entries())fields.push(readOnly("line_force_"+axis,"Recorded equivalent line F"+axis,"overlay-load-line-"+axis,member.total_force_kN[i]/member.length_m," kN/m"));
    }
  }else if(row.interface_kind==="environmental_seismic"){
    if(environmentalSeismicIssues(model).length)return [...fields,readOnly("source_hold","Source status","overlay-load-source-hold","HOLD · seismic receipt not current")];
    const receipt=model.metadata.environmental_seismic_receipts.find(r=>r.generated_rows.some(l=>l.id===row.id));
    if(receipt){
      fields.push(readOnly("source_acceleration","Reviewed static acceleration","overlay-load-acceleration",receipt.inputs.acceleration_m_s2," m/s²"));
      fields.push(readOnly("source_direction","Direction","overlay-load-direction",receipt.inputs.direction));
      fields.push(readOnly("source_ref","Seismic source","overlay-load-source-ref",receipt.basis_snapshot.seismic.source_ref));
    }
  }
  return fields;
}
function fieldsFor(model,kind,row){
  if(kind==="members"){
    const a=[row.xi_m,row.yi_m,row.zi_m],b=[row.xj_m,row.yj_m,row.zj_m];
    const fields=MEMBER_LABEL_FIELDS.map(f=>({...f,value:row[f.key]}));
    fields.push(readOnly("id","Member ID","overlay-member-id",row.id));
    if(point(a)&&point(b))fields.push(readOnly("length_m","Centreline length","overlay-member-length",fmt(Math.hypot(...b.map((x,i)=>x-a[i])))," m"));
    if(typeof model.grade==="string"&&model.grade.trim())fields.push({key:"project_grade",caption:"Project grade",control:"overlay-project-grade",value:model.grade,route:"settings-box"});
    for(const [i,n]of RELEASES.entries()){
      const end=i<3?row.releases_i:row.releases_j;
      if(flag6(end))fields.push({key:"release_"+n,caption:n+" local release",control:"rel-"+n,value:end[3+(i%3)],flag:"release"});
    }
    return fields;
  }
  if(kind==="joint_ports"){
    const fields=[readOnly("id","Joint ID","overlay-joint-id",row.id)];
    if(point(row.xyz_m))fields.push({key:"xyz_m",caption:"XYZ (mm)",control:"move-xyz",value:row.xyz_m.map(x=>String(x*1000)).join(", "),route:"move-port"});
    return fields;
  }
  if(kind==="supports"){
    const fields=[readOnly("id","Support ID","overlay-support-id",row.id),readOnly("orientation","Orientation","overlay-support-orientation",row.orientation)];
    if(flag6(row.restraint_6dof))for(const [i,dof]of DOFS.entries())fields.push({key:"restraint_"+dof,caption:dof+" global restraint",control:"overlay-restraint-"+dof,value:row.restraint_6dof[i],flag:"restraint"});
    for(const [i,dof]of DOFS.entries()){
      const value=row.spring_stiffness_6dof?.[dof];
      if(Number.isFinite(value)&&value>0)fields.push({key:"spring_"+dof,caption:dof+" spring ("+(row.spring_directions?.[dof]??"bilateral")+")",control:"overlay-spring-"+dof,value,unit:i<3?" kN/m":" kN·m/rad"});
    }
    return fields;
  }
  if(kind==="interface_loads"){
    const ro=generatedLoad(row),station=Number.isFinite(row.station_ratio)?row.station_ratio:null;
    const fields=[readOnly("id","Load ID","overlay-load-id",row.id),readOnly("target","Target","overlay-load-target",row.target_type+" "+row.target_id),
      {key:"label",caption:"Load label",control:"overlay-load-label",value:row.label},
      {key:"action_reference",caption:"Action datum",control:"overlay-load-reference",value:row.action_reference}];
    if(["member","sleeper"].includes(row.target_type)&&station!==null)fields.push({key:"station_ratio",caption:"Station ratio i→j",control:"overlay-load-station",value:station});
    for(const [i,axis] of ["X","Y","Z"].entries())if(Number.isFinite(row.eccentricity_xyz_m?.[i]))fields.push({key:"eccentricity_"+axis,caption:"Eccentricity "+axis,control:"overlay-load-ecc-"+axis,value:row.eccentricity_xyz_m[i],unit:" m"});
    for(const [caseId,actions] of Object.entries(row.actions_by_case??{})){
      for(const component of LOAD_COMPONENTS)if(Number.isFinite(actions?.[component]))fields.push({key:"signed_action",caseId,component,caption:caseId+" · "+component+" global",control:loadActionControl(caseId,component),value:actions[component],unit:component.startsWith("F")?" kN":" kN·m"});
    }
    // Generated actions are exact recorded points, never silently relabelled as UDL.
    if(ro)fields.push(...loadSourceFields(model,row));
    return fields.map(f=>({...f,station,readOnly:ro||!!f.readOnly}));
  }
  return [];
}
export function labelIdentity(target) {return JSON.stringify([target.kind,target.id,target.field,target.caseId??null,target.station??null,target.component??null,target.sampleKey??null]);}
export function resolveOverlayTarget(model,target) {
  if(!target||!["members","joint_ports","supports","interface_loads"].includes(target.kind)||typeof target.id!=="string"||typeof target.field!=="string")return null;
  const matches=(model?.[target.kind]??[]).filter(m=>m.id===target.id);
  if(matches.length!==1)return null;
  const entity=matches[0],field=fieldsFor(model,target.kind,entity).find(f=>f.key===target.field&&(f.caseId??null)===(target.caseId??null)&&(f.station??null)===(target.station??null)&&(f.component??null)===(target.component??null)),value=field?.value;
  if(!field||!(typeof value==="boolean"||Number.isFinite(value)||(typeof value==="string"&&value.trim())))return null;
  return linkFor(entity,target.kind,field);
}
function linkFor(entity,kind,field){
  const value=field?.value;
  if(!field||!(typeof value==="boolean"||Number.isFinite(value)||(typeof value==="string"&&value.trim())))return null;
  return {entity,target:{kind,id:entity.id,field:field.key,...(field.caseId!=null?{caseId:field.caseId}:{}),...(field.station!=null?{station:field.station}:{}),...(field.component!=null?{component:field.component}:{})},field,value,route:field.route??"inspector-box"};
}
export function memberOverlayLabels(model,id) {
  return MEMBER_LABEL_FIELDS.map(field=>resolveOverlayTarget(model,{kind:"members",id,field:field.key})).filter(Boolean);
}
export function modelOverlayLabels(model,kind,id){
  const rows=(model?.[kind]??[]).filter(x=>x.id===id);
  return rows.length===1?fieldsFor(model,kind,rows[0]).map(f=>linkFor(rows[0],kind,f)).filter(Boolean):[];
}
export function labelCaption(link,preview=undefined) {
  if(link.componentRow)return componentCaption(link.componentRow)+" · read only";
  if(link.resultRow)return urLabel(link.resultRow)+" · read only";
  if(link.signedRow)return signedSampleCaption(link.signedRow)+" · read only";
  const value=preview===undefined?link.value:preview;
  const show=preview===""&&link.target.field==="signed_action"?"Not supplied":link.field.flag==="release"?(value===true?"Released":value===false?"Retained":String(value)):link.field.flag==="restraint"?(value===true?"Fixed":value===false?"Not fixed":String(value)):String(value);
  return link.field.caption+": "+show+(link.field.unit??"")+(preview!==undefined?" · draft":"")+(link.field.readOnly?" · read only":"");
}
export function targetForControl(model,id,control,kind="members") {
  return modelOverlayLabels(model,kind,id).find(l=>l.field.control===control)?.target??null;
}

// Preserve the signed numeric value and unit in the visible compact caption;
// the accessible label and title still contain the complete unrounded value.
export function compactLabelCaption(link,preview=undefined,max=34){
  if(link.componentRow){const r=link.componentRow,v=r.value===null?(r.unit?"N/R":""):String(Number(r.value.toPrecision(6)))+" "+(r.unit??"");const tail=" "+v+" · "+(r.mode==="joint-face"?r.caseId:r.status),head=(r.end?r.id+"/"+r.end+" ":"")+r.metric,room=Math.max(5,max-tail.length);return (head.length>room?head.slice(0,room-1)+"…":head)+tail;}
  if(link.signedRow){const r=link.signedRow,v=r.value===null?"N/R":String(Number(r.value.toPrecision(6)));const tail=" "+v+" "+r.unit+" · "+r.caseId+(r.station!==undefined?" x"+Number(r.station.toPrecision(5)):"");const room=Math.max(4,max-tail.length);return (r.metric.length>room?r.metric.slice(0,room-1)+"…":r.metric)+tail;}
  if(link.resultRow){const r=link.resultRow,v=r.value===null?"N/R":(r.lowerBound?"≥":"")+String(Number(r.value.toPrecision(6)));const tail=" "+v+" · "+r.status,room=Math.max(5,max-tail.length);return (r.metric.length>room?r.metric.slice(0,room-1)+"…":r.metric)+tail;}
  const full=labelCaption(link,preview);
  if(full.length<=max)return full;
  const value=preview===undefined?link.value:preview;
  if(Number.isFinite(link.value)&&(Number.isFinite(value)||typeof value==="string"&&value.trim()&&Number.isFinite(Number(value)))){
    const n=Number(value),shown=Number(n.toPrecision(6)).toString();
    const tail=": "+shown+(link.field.unit??"")+(preview!==undefined?" *":"");
    const room=Math.max(6,max-tail.length);
    const caption=link.field.caption;
    return (caption.length>room?caption.slice(0,room-1)+"…":caption)+tail;
  }
  return full.slice(0,max-1)+"…";
}

// Overview is deliberately lightweight: one identity per group, no recompute
// of generated receipt details until the user selects that exact entity.
export function overviewOverlayLabels(model,kind,row){
 if(kind==="interface_loads"){
  const station=Number.isFinite(row.station_ratio)?row.station_ratio:null;
  const fields=[{...readOnly("id","Load ID","overlay-load-id",row.id),station}];
  if(generatedLoad(row))fields.push({...readOnly("source","Generated source","overlay-load-source",row.interface_kind==="environmental"?"Wind · equivalent point action":row.interface_kind==="environmental_seismic"?"Seismic · equivalent static action":row.interface_kind==="environmental_external"?"Reviewed external action":"Reserved generated action"),station});
  return fields.map(f=>linkFor(row,kind,f)).filter(Boolean);
 }
 const f=fieldsFor(model,kind,row);
 return f.map(field=>linkFor(row,kind,field)).filter(Boolean);
}
