// Small feature-specific adapters map source names to the original controls.
// All domain checks and canonical commits remain in the owning editor.
import {mountSourceDraft,sourceField} from "./workbench-source-draft.mjs";
const fieldsOf=(controls,options={})=>Object.fromEntries(Object.entries(controls).map(([k,c])=>[k,sourceField(c,options[k])]));
export function mountStubSource(host,{model,target,current,controls,caseControls,update,before}){
  const fields=fieldsOf({...controls,...caseControls},Object.fromEntries(
    ["base_x_mm","base_y_mm","base_z_mm","force_x_mm","force_y_mm","force_z_mm","FX","FY","FZ","MX","MY","MZ"].map(k=>[k,{allowBlank:true}])));
  return mountSourceDraft(host,{target,fields,isCurrent:current,onPopulate:update,before,recordContext:model?{model,feature:"physical-stub"}:null});
}
export function mountJointSource(host,{model,target,current,controls,parameters,update}){
  const fields=fieldsOf({...controls,...parameters},{geometry:{kind:"lines"},bearing:{kind:"lines",allowBlank:true},
    plate_umin_mm:{allowBlank:true},plate_umax_mm:{allowBlank:true},plate_vmin_mm:{allowBlank:true},plate_vmax_mm:{allowBlank:true},plate_reference:{allowBlank:true}});
  return mountSourceDraft(host,{target,fields,isCurrent:current,onPopulate:update,recordContext:model?{model,feature:"joint-connection"}:null});
}
export function mountRebarSource(host,{model,target,current,groups,update,before}){
  const fields=fieldsOf(Object.fromEntries(Object.values(groups).flatMap(Object.entries)),Object.fromEntries(
    Object.values(groups).flatMap(Object.keys).map(k=>[k,{allowBlank:true}])));
  return mountSourceDraft(host,{target,fields,isCurrent:current,onPopulate:update,before,recordContext:model?{model,feature:"foundation-reinforcement"}:null});
}
