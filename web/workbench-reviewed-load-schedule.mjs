import {reviewedLoadHeader,stageReviewedLoadSchedule,assertReviewedLoadSchedule,describeReviewedLoad} from './workbench-reviewed-load-plan.mjs';

// The reviewed schedule lives in the existing member-load workflow and never
// replaces either single-record editor or the legacy new-point bulk register.
export function openReviewedLoadSchedule({document:doc,getModel,commit,canEdit,onStatus}){
  doc.querySelector('[data-reviewed-load-schedule]')?.remove();
  const el=(tag,text)=>{const node=doc.createElement(tag);if(text!==undefined)node.textContent=text;return node;};
  const dialog=el('dialog');dialog.className='wb-reviewed-batch';dialog.dataset.reviewedLoadSchedule='true';
  dialog.setAttribute('aria-label','Review multi-target load schedule');
  const input=el('textarea');input.setAttribute('aria-label','Reviewed load schedule TSV');input.rows=9;input.spellcheck=false;
  input.style.width='100%';input.style.boxSizing='border-box';
  const initialProject=getModel().project_id;
  const scope=el('p','Exact project: '+initialProject+' · paste an explicit source reference and exact member/load IDs.');
  const instructions=el('details');instructions.append(el('summary','Schedule columns, field keys and engineering units'),
    el('p','Paste TSV with the project and source rows first. The seven columns then identify kind (point/line), operation (add/edit), member ID, load ID, field, named case and value. Leave case blank for geometry/datum fields. Add a separate row for every field; duplicate fields or missing targets invalidate the full review.'),
    el('p','Point: axes = global; from_end = i/j; station_mm; name; interface_kind; action_reference; ecc_x_mm, ecc_y_mm, ecc_z_mm; case rows fx_kn, fy_kn, fz_kn, mx_knm, my_knm, mz_knm. New point loads need name, datum and all offsets. Named edits preserve omitted data.'),
    el('p','Line: axes = local/global; start_mm and end_mm from i; for every supplied named case give start_x_kn_m, start_y_kn_m, start_z_kn_m, end_x_kn_m, end_y_kn_m, end_z_kn_m. Omitted existing cases are unchanged on edits. No implicit zero or unit conversion.'),
    el('p','Use the native editor to remove individual components or cases, and the dedicated import/environmental tools to edit source-linked generated actions.'));
  const tableHost=el('div'),status=el('output');status.setAttribute('aria-live','polite');
  let staged=null;
  const apply=el('button','Apply reviewed load schedule');apply.type='button';apply.disabled=true;
  const download=el('button','Download reviewed load schedule');download.type='button';download.className='secondary';download.disabled=true;
  const invalidate=()=>{staged=null;apply.disabled=true;download.disabled=true;tableHost.replaceChildren();status.textContent='Review exact targets before applying.';};
  input.addEventListener('input',invalidate);
  const button=(text,fn)=>{const b=el('button',text);b.type='button';b.onclick=()=>{try{fn();}catch(e){status.textContent='REVIEW · '+(e.message||e);}};return b;};
  const current=()=>assertReviewedLoadSchedule(staged,getModel(),input.value,canEdit());
  const review=()=>{
    invalidate();
    if(!canEdit())throw Error('Apply or discard pending canonical JSON edits first.');
    staged=stageReviewedLoadSchedule(getModel(),input.value);
    const table=el('table'),head=table.createTHead().insertRow();
    for(const label of ['Exact target','Before','Proposed'])head.append(el('th',label));
    const body=table.createTBody();
    for(const r of staged.changes){
      const row=body.insertRow();row.dataset.reviewedLoadId=r.id;
      const target=row.insertCell();target.style.whiteSpace='pre-wrap';target.textContent=r.operation+' '+r.kind+'\n'+r.memberId+'\n'+r.id;
      for(const record of [r.before,r.after]){const cell=row.insertCell();cell.style.whiteSpace='pre-wrap';cell.textContent=describeReviewedLoad(staged.base,r,record);}
    }
    tableHost.append(table);apply.disabled=false;download.disabled=false;
    status.textContent=staged.changes.length+' exact loads reviewed · source: '+staged.source+'. Preview only; no canonical changes.'+
      (staged.uncombined.length?' Cases not included in a nonzero combination: '+staged.uncombined.join(', ')+'. Review combinations.':'');
  };
  download.onclick=()=>{
    try{
      const s=current(),url=URL.createObjectURL(new Blob([s.tsv],{type:'text/tab-separated-values;charset=utf-8'})),link=el('a');
      link.href=url;link.download='reviewed-load-schedule-'+s.project.replace(/[^a-zA-Z0-9_.-]/g,'_')+'.tsv';
      doc.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
    }catch(e){status.textContent='REVIEW · '+(e.message||e);}
  };
  apply.onclick=()=>{
    // Disable before synchronous canonical commit, so double activation cannot
    // apply the same schedule to a second model revision.
    apply.disabled=true;download.disabled=true;
    try{
      const s=current();
      if(commit(s.next,s.reason)===false)throw Error('The model did not accept this load schedule.');
      onStatus('Applied reviewed load schedule to '+s.changes.length+' exact loads · '+s.source+'. Re-run analysis.');
      dialog.close();
    }catch(e){staged=null;status.textContent='REVIEW · '+(e.message||e);}
  };
  const actions=el('div');actions.className='wb-tools';
  actions.append(button('Review load schedule',review),apply,download,button('Close',()=>dialog.close()));
  dialog.append(el('h3','Review multi-target load schedule'),scope,input,
    button('Insert empty schedule headings',()=>{if(input.value.trim())throw Error('Clear the current draft before inserting blank headings.');input.value=reviewedLoadHeader(getModel().project_id);invalidate();}),
    instructions,actions,tableHost,status);
  dialog.addEventListener('close',()=>dialog.remove());doc.body.append(dialog);dialog.show();input.focus();return dialog;
}
