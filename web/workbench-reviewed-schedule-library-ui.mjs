import {savedScheduleNames,retainedTargetMapping,SCHEDULE_RECORD_PREFIX} from './workbench-reviewed-schedule-library.mjs';

const el=(doc,tag,text)=>{const node=doc.createElement(tag);if(text!==undefined)node.textContent=text;return node;};
export function browserScheduleStorage(doc){
  try{return doc.defaultView?.localStorage??null;}catch{return null;}
}
// A direct, project-context action; absent when no saved schedules exist.
// First option is intentionally blank, never a previously accepted mapping.
export function mountSchedulePicker({anchor,getModel,open,onStatus}){
  const doc=anchor.ownerDocument,storage=browserScheduleStorage(doc);
  const label=el(doc,'label','Saved load schedule '),select=el(doc,'select');
  select.dataset.wb='saved-load-schedule';
  select.setAttribute('aria-label','Review saved load schedule');select.style.maxWidth='12rem';label.hidden=true;
  label.append(select);anchor.after(label);
  let lastProject,lastNames='';
  function refresh(){
    const project=getModel()?.project_id;
    if(!storage)return;
    try{
      const names=savedScheduleNames(storage,project),signature=JSON.stringify(names);
      if(project===lastProject&&signature===lastNames)return;
      lastProject=project;lastNames=signature;
      const placeholder=el(doc,'option','Choose exact saved schedule');placeholder.value='';
      select.replaceChildren(placeholder);
      for(const name of names){const option=el(doc,'option',name);option.value=name;select.append(option);}
      label.hidden=!names.length;
    }catch(e){label.hidden=true;onStatus('Saved schedule library unavailable · '+(e.message||e));}
  }
  select.onchange=()=>{
    const name=select.value;select.value='';
    if(name)open(name,storage);
  };
  doc.defaultView?.addEventListener('storage',event=>{
    if(!event.key||event.key.startsWith(SCHEDULE_RECORD_PREFIX))refresh();
  });
  refresh();
  return {refresh,storage};
}
export function renderScheduleRemapping(doc,record,onReview,onChange){
  const details=el(doc,'details');details.append(el(doc,'summary','Explicitly remap saved member and load IDs'),
    el(doc,'p','Each row is bound to its original member/load. Edit only the intended target IDs; unchanged IDs retain their exact source identities. Member mappings must remain one-to-one. No automatic matching or station scaling.'));
  const fields=retainedTargetMapping(record).map((m,i)=>{
    const group=el(doc,'fieldset'),legend=el(doc,'legend',m.memberId+' / '+m.id);
    const member=el(doc,'input'),load=el(doc,'input');
    member.value=m.targetMemberId;load.value=m.targetId;
    member.oninput=onChange;load.oninput=onChange;
    member.setAttribute('aria-label','Target member ID for '+m.id);load.setAttribute('aria-label','Target load ID for '+m.id);
    member.dataset.remapMember=String(i);load.dataset.remapLoad=String(i);
    const ml=el(doc,'label','Target member ID '),ll=el(doc,'label','Target load ID ');
    ml.append(member);ll.append(load);group.append(legend,ml,ll);details.append(group);
    return {m,member,load};
  });
  const button=el(doc,'button','Preview explicit ID remap');button.type='button';button.className='secondary';
  button.onclick=()=>onReview(fields.map(({m,member,load})=>({...m,targetMemberId:member.value,targetId:load.value})));
  details.append(button);return details;
}
function memberText(m){
  if(!m)return 'Not present';
  return m.id+' · '+m.section+' · i '+m.ni_port+' ('+[m.xi_m,m.yi_m,m.zi_m].join(', ')+' m) · j '+m.nj_port+' ('+[m.xj_m,m.yj_m,m.zj_m].join(', ')+' m)';
}
export function renderScheduleCustody(doc,record,model,review){
  const host=el(doc,'section');
  host.append(el(doc,'p','Saved revision '+record.model_revision+' → current revision '+model.revision+' · canonical model '+review.modelStatus+'. Source: '+record.source+'.'));
  if(review.modelStatus==='stale')host.append(el(doc,'p','REVIEW · The canonical model changed after saving. Use the current exact before/proposed engineering preview; the original revision is not evidence of current approval.'));
  const details=el(doc,'details');details.append(el(doc,'summary','Saved-to-current target custody'));
  const list=el(doc,'ul');
  for(const c of review.comparisons){
    const m=c.mapping,item=el(doc,'li',m.memberId+'/'+m.id+' → '+m.targetMemberId+'/'+m.targetId+
       (c.targetChanged?' · explicitly remapped':' · exact IDs retained')+
       (c.memberChanged?' · member changed':' · member unchanged')+
       (c.loadChanged?' · prior load changed':' · prior load unchanged'));
    if(c.targetChanged||c.memberChanged||c.loadChanged){
      const witness=el(doc,'details');witness.append(el(doc,'summary','Saved and current record witnesses'),
        el(doc,'p','Saved member: '+memberText(c.savedMember)),el(doc,'p','Current member: '+memberText(c.currentMember)),
        el(doc,'pre',JSON.stringify({saved_member:c.savedMember,current_member:c.currentMember,saved_before:c.savedBefore,current_before:c.currentBefore},null,2)));
      witness.querySelector('pre').style.whiteSpace='pre-wrap';item.append(witness);
      details.open=true;
    }
    list.append(item);
  }
  details.append(list);host.append(details);return host;
}
