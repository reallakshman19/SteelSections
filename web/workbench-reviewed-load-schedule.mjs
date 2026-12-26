import {reviewedLoadHeader,stageReviewedLoadSchedule,assertReviewedLoadSchedule,describeReviewedLoad} from './workbench-reviewed-load-plan.mjs';

import {readSavedSchedule,writeSavedSchedule,makeSavedSchedule,previewSavedSchedule,scheduleRecordKey,deleteSavedSchedule,retainedTargetMapping} from './workbench-reviewed-schedule-library.mjs';
import {browserScheduleStorage,renderScheduleRemapping,renderScheduleCustody} from './workbench-reviewed-schedule-library-ui.mjs';

// Keep custody visible over successive textarea input events; a fresh saved
// record resets the flag, not a subsequent keystroke in the detached draft.
export function reviewedLoadDraftInputNotice(previouslyDetached,attachedSavedRecord){
  const detached=!!previouslyDetached||!!attachedSavedRecord;
  return {detached,message:detached
    ?'Manually edited draft, detached from the saved record. Review its current source and exact targets.'
    :'Review exact targets before applying.'};
}

// The reviewed schedule lives in the existing member-load workflow and never
// replaces either single-record editor or the legacy new-point bulk register.
export function openReviewedLoadSchedule({document:doc,getModel,commit,canEdit,onStatus,savedName=null,storage=browserScheduleStorage(doc),onLibraryChange=()=>{}}){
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
  const savedContext=el('div'),remapHost=el('div');
  let staged=null,activeSaved=null,reviewOrigin=null,remapPending=false,detachedDraft=false,epoch=0;
  const apply=el('button','Apply reviewed load schedule');apply.type='button';apply.disabled=true;
  const download=el('button','Download reviewed load schedule');download.type='button';download.className='secondary';download.disabled=true;
  const save=el('button','Save reviewed schedule');save.type='button';save.className='secondary';save.disabled=true;
  const savedLabel=el('label','Saved schedule name '),savedInput=el('input');
  savedInput.setAttribute('aria-label','Saved schedule name');savedLabel.append(savedInput);
  const replaceLabel=el('label','Explicitly replace same name '),replace=el('input');
  replace.type='checkbox';replaceLabel.append(replace);
  const library=el('details');library.append(el('summary','Save reviewed schedule for reuse'),
    el('p','Local project library · stored as reviewed draft only. Open on the current model for a new before/proposed preview; no automatic Apply.'),
    savedLabel,replaceLabel,save);
  library.hidden=!storage;
  const invalidate=()=>{epoch++;staged=null;reviewOrigin=null;apply.disabled=true;download.disabled=true;save.disabled=true;tableHost.replaceChildren();status.textContent='Review exact targets before applying.';};
  const detach=()=>{activeSaved=null;savedContext.replaceChildren();remapHost.replaceChildren();remapPending=false;};
  input.addEventListener('input',()=>{
    const notice=reviewedLoadDraftInputNotice(detachedDraft,activeSaved);
    detachedDraft=notice.detached;detach();invalidate();
    status.textContent=notice.message;
  });
  const attempt=async fn=>{try{await fn();}catch(e){status.textContent='REVIEW · '+(e.message||e);}};
  const button=(text,fn)=>{const b=el('button',text);b.type='button';b.onclick=()=>attempt(fn);return b;};
  const current=()=>{
    if(activeSaved&&storage.getItem(activeSaved.key)!==activeSaved.raw)throw Error('Saved record changed since preview. Reopen the record or explicitly edit a separate draft.');
    return assertReviewedLoadSchedule(staged,getModel(),input.value,canEdit());
  };
  const drawReview=(stage,reuse=null)=>{
    staged=stage;
    const table=el('table'),head=table.createTHead().insertRow();
    for(const label of ['Exact target','Before','Proposed'])head.append(el('th',label));
    const body=table.createTBody();
    for(const r of staged.changes){
      const row=body.insertRow();row.dataset.reviewedLoadId=r.id;
      const target=row.insertCell();target.style.whiteSpace='pre-wrap';target.textContent=r.operation+' '+r.kind+'\n'+r.memberId+'\n'+r.id;
      for(const record of [r.before,r.after]){const cell=row.insertCell();cell.style.whiteSpace='pre-wrap';cell.textContent=describeReviewedLoad(staged.base,r,record);}
    }
    tableHost.append(table);
    if(reuse) {
      tableHost.append(renderScheduleCustody(doc,activeSaved.record,getModel(),reuse));
      reviewOrigin=reuse.origin;
    }
    apply.disabled=false;download.disabled=false;save.disabled=!storage;
    status.textContent=staged.changes.length+' exact loads reviewed · source: '+staged.source+'. Preview only; no canonical changes.'+
      (reuse?(reuse.modelStatus==='stale'?' REVIEW · saved model revision/hash is stale; inspect current exact preview.':' Saved record matches the current canonical model.'):(detachedDraft?' Separate detached draft reviewed on the current model.':''))+
      (staged.uncombined.length?' Cases not included in a nonzero combination: '+staged.uncombined.join(', ')+'. Review combinations.':'');
  };
  const assertEditable=()=>{if(!canEdit())throw Error('Apply or discard pending canonical JSON edits first.');};
  const reviewSaved=async(mapping=activeSaved?.mapping)=>{
    invalidate();const token=epoch,model=getModel(),loaded=activeSaved;
    assertEditable();
    if(!loaded||storage.getItem(loaded.key)!==loaded.raw)throw Error('Named saved record changed. Reopen the library selection.');
    const preview=await previewSavedSchedule(loaded.record,model,mapping);
    if(token!==epoch||!dialog.isConnected)return;
    if(getModel()!==model||!canEdit()||storage.getItem(loaded.key)!==loaded.raw)throw Error('Canonical model or saved record changed while preparing the preview. Review again.');
    activeSaved.mapping=preview.origin.mapping;input.value=preview.tsv;remapPending=false;
    drawReview(preview.stage,preview);
  };
  const review=()=>{
    if(activeSaved){
      if(remapPending)throw Error('Preview explicit ID remap before applying the edited target IDs.');
      return reviewSaved();
    }
    invalidate();assertEditable();
    drawReview(stageReviewedLoadSchedule(getModel(),input.value));
  };
  const showSavedRecord=loaded=>{
    activeSaved={...loaded,mapping:retainedTargetMapping(loaded.record)};
    remapPending=false;detachedDraft=false;savedInput.value=loaded.record.name;
    const caption=el('p','Opened saved reviewed draft: '+loaded.record.name+' · source model revision '+loaded.record.model_revision+' · '+loaded.record.source);
    const remove=button('Delete this saved draft',()=>{
      deleteSavedSchedule(storage,activeSaved.key,activeSaved.raw);detach();invalidate();onLibraryChange();
      status.textContent='Saved draft removed. Current textarea is still a separate source draft; review before applying.';
    });
    savedContext.replaceChildren(caption,remove);
    remapHost.replaceChildren(renderScheduleRemapping(doc,loaded.record,
      mapping=>attempt(()=>reviewSaved(mapping)),()=>{
        remapPending=true;invalidate();status.textContent='Target mapping changed. Preview explicit ID remap again.';
      }));
  };
  const openSaved=async name=>{
    const model=getModel();invalidate();const token=epoch;
    if(!storage)throw Error('Local saved schedule storage is unavailable; paste an exact schedule directly.');
    const loaded=await readSavedSchedule(storage,model.project_id,name);
    if(token!==epoch||!dialog.isConnected)return;
    if(model!==getModel())throw Error('Current model changed while opening saved record. Choose the record again.');
    showSavedRecord(loaded);input.value=loaded.record.tsv;
    await reviewSaved();
  };
  save.onclick=()=>attempt(async()=>{
    const s=current(),name=savedInput.value,replaceRequested=replace.checked;
    const key=scheduleRecordKey(s.project,name),prior=storage.getItem(key);
    const record=await makeSavedSchedule(s,getModel(),input.value,canEdit(),name,reviewOrigin);
    await writeSavedSchedule(storage,record,{replace:replaceRequested,expectedPrior:prior,assertCurrent:()=>{
      if(current()!==s||savedInput.value!==name||replace.checked!==replaceRequested||!dialog.isConnected)
        throw Error('Reviewed source, model or save choice changed while preparing the saved draft.');
    }});
    onLibraryChange();replace.checked=false;
    if(activeSaved?.key===key){
      showSavedRecord({record,key,raw:storage.getItem(key)});await reviewSaved();
    }
    status.textContent='Saved reviewed draft '+name+' · no canonical changes. Choose this exact name on the project toolbar to reuse it.';
  });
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
    apply.disabled=true;download.disabled=true;save.disabled=true;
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
    button('Insert empty schedule headings',()=>{if(input.value.trim())throw Error('Clear the current draft before inserting blank headings.');input.value=reviewedLoadHeader(getModel().project_id);detach();invalidate();}),
    instructions,savedContext,remapHost,actions,tableHost,library,status);
  dialog.addEventListener('close',()=>dialog.remove());doc.body.append(dialog);dialog.show();input.focus();if(savedName)attempt(()=>openSaved(savedName));return dialog;
}
