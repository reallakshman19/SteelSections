// Canonical semantic label targets. Never resolve from visible label text;
// navigation is read-only, while input Apply/undo remains owned by its editor.
export const MEMBER_LABEL_FIELDS = Object.freeze([
  Object.freeze({key:"section",caption:"Section",control:"edit-sec"}),
  Object.freeze({key:"role",caption:"Role",control:"edit-role"}),
  Object.freeze({key:"rotation_deg",caption:"Rotation",control:"edit-rot",unit:"°"}),
]);
export function labelIdentity(target) {
  return JSON.stringify([target.kind,target.id,target.field,target.caseId??null,target.station??null,target.component??null]);
}
export function resolveOverlayTarget(model,target) {
  if(!target||target.kind!=="members"||typeof target.id!=="string"||typeof target.field!=="string")return null;
  const matches=(model?.members??[]).filter(m=>m.id===target.id);
  const field=MEMBER_LABEL_FIELDS.find(f=>f.key===target.field);
  if(matches.length!==1||!field||target.caseId!=null||target.station!=null||target.component!=null)return null;
  const entity=matches[0],value=entity[field.key];
  if(field.key==="rotation_deg"? !Number.isFinite(value):typeof value!=="string"||!value.trim())return null;
  return {entity,target:{kind:"members",id:entity.id,field:field.key},field,value,route:"inspector-box"};
}
export function memberOverlayLabels(model,id) {
  return MEMBER_LABEL_FIELDS.map(field=>resolveOverlayTarget(model,{kind:"members",id,field:field.key})).filter(Boolean);
}
export function labelCaption(link,preview=undefined) {
  const value=preview===undefined?link.value:preview;
  return link.field.caption+": "+String(value)+(link.field.unit??"")+(preview!==undefined?" · draft":"");
}
export function targetForControl(model,id,control) {
  const field=MEMBER_LABEL_FIELDS.find(f=>f.control===control);
  return field?resolveOverlayTarget(model,{kind:"members",id,field:field.key})?.target??null:null;
}
