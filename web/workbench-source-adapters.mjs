// Small feature-specific adapters map source names to the original controls.
// All domain checks and canonical commits remain in the owning editor.
import {mountSourceDraft,sourceField} from "./workbench-source-draft.mjs";
const fieldsOf=(controls,options={})=>Object.fromEntries(Object.entries(controls).map(([k,c])=>[k,sourceField(c,options[k])]));
const live=group=>typeof group==="function"?group():group;
export function mountStubSource(host,{model,target,current,controls,caseControls,update,before}){
  const fields=()=>{
    const cases=live(caseControls),all={...live(controls),...cases};
    const allowBlank=Object.keys(all).filter(k=>/^(?:base|force)_[xyz]_mm$|(?:^|_)[FM][XYZ]$/.test(k));
    return fieldsOf(all,Object.fromEntries(allowBlank.map(k=>[k,{allowBlank:true}])));
  };
  return mountSourceDraft(host,{target,fields,isCurrent:current,onPopulate:update,before,recordContext:model?{model,feature:"physical-stub"}:null});
}
export function mountJointSource(host,{model,target,current,controls,parameters,update}){
  const fields=()=>fieldsOf({...live(controls),...live(parameters)},{geometry:{kind:"lines"},bearing:{kind:"lines",allowBlank:true},
    plate_umin_mm:{allowBlank:true},plate_umax_mm:{allowBlank:true},plate_vmin_mm:{allowBlank:true},plate_vmax_mm:{allowBlank:true},plate_reference:{allowBlank:true}});
  return mountSourceDraft(host,{target,fields,isCurrent:current,onPopulate:update,recordContext:model?{model,feature:"joint-connection"}:null});
}
export function mountRebarSource(host,{model,target,current,groups,update,before}){
  const fields=()=>{
    const values=Object.values(live(groups));
    return fieldsOf(Object.fromEntries(values.flatMap(Object.entries)),Object.fromEntries(values.flatMap(Object.keys).map(k=>[k,{allowBlank:true}])));
  };
  return mountSourceDraft(host,{target,fields,isCurrent:current,onPopulate:update,before,recordContext:model?{model,feature:"foundation-reinforcement"}:null});
}
