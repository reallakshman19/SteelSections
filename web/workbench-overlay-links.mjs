// Typed semantic shortcuts. Display text is never an identity; labels are
// bound to the current canonical model and existing editor transactions.
export const MEMBER_LABEL_FIELDS = Object.freeze([
  Object.freeze({key:"section",caption:"Section",control:"edit-sec"}),
  Object.freeze({key:"role",caption:"Role",control:"edit-role"}),
  Object.freeze({key:"rotation_deg",caption:"Rotation",control:"edit-rot",unit:"°"}),
]);
const DOFS=["UX","UY","UZ","RX","RY","RZ"];
const RELEASES=["Rxi","Ryi","Rzi","Rxj","Ryj","Rzj"];
const flag6=v=>Array.isArray(v)&&v.length===6&&v.every(x=>typeof x==="boolean");
const point=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
const fmt=v=>Number(v.toPrecision(10)).toString();
function readOnly(key,caption,control,value,unit=""){return {key,caption,control,value,unit,readOnly:true};}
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
  return [];
}
export function labelIdentity(target) {return JSON.stringify([target.kind,target.id,target.field,target.caseId??null,target.station??null,target.component??null]);}
export function resolveOverlayTarget(model,target) {
  if(!target||!["members","joint_ports","supports"].includes(target.kind)||typeof target.id!=="string"||typeof target.field!=="string"||target.caseId!=null||target.station!=null||target.component!=null)return null;
  const matches=(model?.[target.kind]??[]).filter(m=>m.id===target.id);
  if(matches.length!==1)return null;
  const entity=matches[0],field=fieldsFor(model,target.kind,entity).find(f=>f.key===target.field),value=field?.value;
  if(!field||!(typeof value==="boolean"||Number.isFinite(value)||(typeof value==="string"&&value.trim())))return null;
  return {entity,target:{kind:target.kind,id:entity.id,field:field.key},field,value,route:field.route??"inspector-box"};
}
export function memberOverlayLabels(model,id) {
  return MEMBER_LABEL_FIELDS.map(field=>resolveOverlayTarget(model,{kind:"members",id,field:field.key})).filter(Boolean);
}
export function modelOverlayLabels(model,kind,id){
  const rows=(model?.[kind]??[]).filter(x=>x.id===id);
  return rows.length===1?fieldsFor(model,kind,rows[0]).map(f=>resolveOverlayTarget(model,{kind,id,field:f.key})).filter(Boolean):[];
}
export function labelCaption(link,preview=undefined) {
  const value=preview===undefined?link.value:preview;
  const show=link.field.flag==="release"?(value===true?"Released":value===false?"Retained":String(value)):link.field.flag==="restraint"?(value===true?"Fixed":value===false?"Not fixed":String(value)):String(value);
  return link.field.caption+": "+show+(link.field.unit??"")+(preview!==undefined?" · draft":"")+(link.field.readOnly?" · read only":"");
}
export function targetForControl(model,id,control,kind="members") {
  return modelOverlayLabels(model,kind,id).find(l=>l.field.control===control)?.target??null;
}
