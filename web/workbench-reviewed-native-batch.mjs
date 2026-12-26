// UI for exact native engineering preview; the domain planner remains shared.
import {stageNativeBatch,assertNativeBatch} from "./workbench-reviewed-native-plan.mjs";
import {jointParams} from "./workbench-joint-connection-plan.mjs";
import {readSavedNativeBatch,makeSavedNativeBatch,writeSavedNativeBatch,deleteSavedNativeBatch,nativeBatchRecordKey,nativeRecordOrigin,previewSavedNativeBatch} from "./workbench-reviewed-native-library.mjs";
import {browserNativeBatchStorage,renderNativeBatchCustody} from "./workbench-reviewed-native-library-ui.mjs";
import {mountNativeBatchPortable} from "./workbench-native-batch-portable-ui.mjs";
export {parseUniqueJSON,parseNativeBatch,nativeBatchSectionBasis,stageNativeBatch,assertNativeBatch} from "./workbench-reviewed-native-plan.mjs";
const fail=m=>{throw Error(m);};
const schemaGuide=`JSON fields: project (exact current project ID), source (actual document/schedule reference), operations (array of records).
Connection: family "joint-connection", member_id, end ("i"/"j"), type, plane ("x"/"y"/"z"), reference, offset_nuv_mm [n,u,v], geometry_uv_mm ([u,v] bolts or [u1,v1,u2,v2] welds), parameters (exact native resistance keys for chosen type/code). Optional plate_bounds_uv_mm [umin,umax,vmin,vmax] AND plate_reference; optional bolt bearing_rows [[part,u+,u-,v+,v-]] in kN (null=unspecified).
Physical stub: family "physical-stub", host_member_id, load_id, station_mm from i, face_mode ("top_flange_center"/"explicit"), optional base_xyz_mm only for explicit, axis, major_axis (signed +/-X/Y/Z), height_mm, section (exact sourced designation), force_mode ("tip"/"measured"), optional force_xyz_mm only for measured, exclude_self_weight true, actions_by_case object of named signed global FX/FY/FZ (kN), MX/MY/MZ (kN·m).
Foundation: family "foundation-reinforcement", target_id, groups object with bottom (bar_x_mm,spacing_x_mm,bar_z_mm,spacing_z_mm), top (top_bar_x_mm,top_spacing_x_mm,top_bar_z_mm,top_spacing_z_mm), starter (count,diameter_mm,cover_mm,link_mm). Each included group must contain all four fields; all null clears; omitted group retained.
Sleeper: family "sleeper-reinforcement", target_id, faces object with bottom/top/side_positive/side_negative; included face requires bar_mm,count,cover_mm (all null clears; cover_mm null = existing declared sleeper cover; omitted face retained).
No implicit ID remapping or application; exact numeric values, no unit conversions. Native engineering restrictions still apply. Review all rows then confirm once before Apply. No inferred connection resistance, stability, reinforcement development or stub stiffness.`;
export function openNativeBatch({document:doc,getModel,getSections,commit,canEdit,onStatus,loadBearingCatalog,bearingContext,
  initialSavedName=null,storage=browserNativeBatchStorage(doc),onLibraryChange=()=>{}}){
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
  const table=make("div"),savedContext=make("div"),portableHost=make("div"),confirm=make("input");
  confirm.type="checkbox";confirm.setAttribute("aria-label","Confirm native batch engineering review");
  const confirmLabel=make("label"," I reviewed every actual target, source, dimensions, face/station, signed action and capacity; apply this exact group.");
  confirmLabel.prepend(confirm);
  const savedName=make("input");savedName.setAttribute("aria-label","Saved native batch name");
  const nameLabel=make("label","Saved native batch name ");nameLabel.append(savedName);
  const replace=make("input");replace.type="checkbox";replace.setAttribute("aria-label","Explicitly replace same native batch name");
  const replaceLabel=make("label"," Explicitly replace same native batch name");replaceLabel.prepend(replace);
  const library=make("details");library.append(make("summary","Save reviewed native batch for reuse"),
    make("p","Project-local named draft only. A saved batch is not a confirmed engineering edit; reopen on the current model for a new review."),
    nameLabel,replaceLabel);library.hidden=!storage;
  let staged=null,working=false,epoch=0,activeSaved=null,detachedDraft=false,portableUI=null;
  function invalidate(){
    epoch++;staged=null;confirm.checked=false;table.replaceChildren();status.textContent="Review this exact source and target schedule before applying.";
  }
  const detachSaved=()=>{activeSaved=null;savedContext.replaceChildren();};
  input.addEventListener("input",()=>{
    detachedDraft=detachedDraft||!!activeSaved||!!portableUI?.hadArtifact();
    detachSaved();portableUI?.detach();invalidate();
    if(detachedDraft)status.textContent="Source edited · detached separate draft; saved record and original portable bytes unchanged. Review again.";
  });
  const button=(name,fn)=>{const b=make("button",name);b.type="button";b.onclick=async()=>{
    if(working)return;working=true;try{await fn();}catch(e){status.textContent="REVIEW · "+(e.message||e);}finally{working=false;}
  };return b;};
  const requireEditable=()=>{if(!canEdit())fail("Review pending canonical JSON edits first.");};
  const current=(forApply=false)=>{
    if(activeSaved&&storage.getItem(activeSaved.key)!==activeSaved.raw)fail("Saved native record changed since preview. Reopen it or explicitly edit a separate draft.");
    return assertNativeBatch(staged,{model:getModel(),raw:input.value,sections:getSections(),canEdit:canEdit(),confirmed:!forApply||confirm.checked});
  };
  const drawReview=(plan,reuse=null)=>{
    staged=plan;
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
    table.append(t);
    if(reuse)table.append(renderNativeBatchCustody(doc,activeSaved.record,getModel(),reuse));
    status.textContent="Reviewed "+staged.changes.length+" operations · "+staged.source+" · Preview only; canonical model unchanged."+
      (reuse?(reuse.modelStatus==="stale"?" REVIEW · saved revision/hash is stale. Inspect current exact preview.":" Saved record matches the current canonical model."):(detachedDraft?" Separate detached draft reviewed on the current model.":""));
  };
  const review=async()=>{
    invalidate();requireEditable();
    const token=epoch,model=getModel(),raw=input.value,loaded=activeSaved;
    const isCurrent=()=>dialog.isConnected&&epoch===token&&getModel()===model&&input.value===raw&&canEdit()&&
      (!loaded||storage.getItem(loaded.key)===loaded.raw);
    if(!isCurrent())fail("Model, schedule or saved record changed; review again.");
    const options={sections:getSections(),loadBearingCatalog,bearingContext,isCurrent};
    const reuse=loaded?await previewSavedNativeBatch(loaded.record,model,options):null;
    const plan=reuse?.stage??await stageNativeBatch(model,raw,options);
    if(!isCurrent()){invalidate();fail("Model, schedule or saved record changed; review again.");}
    drawReview(plan,reuse);
  };
  const showSaved=loaded=>{
    activeSaved=loaded;detachedDraft=false;savedName.value=loaded.record.name;replace.checked=false;
    const caption=make("p","Opened saved native draft: "+loaded.record.name+" · source model revision "+loaded.record.model_revision+" · "+loaded.record.source);
    const remove=button("Delete this saved native batch",()=>{
      deleteSavedNativeBatch(storage,activeSaved.key,activeSaved.raw);detachSaved();invalidate();detachedDraft=true;
      onLibraryChange();status.textContent="Saved draft deleted. Source text remains a separate draft; review again.";
    });
    savedContext.replaceChildren(caption,remove);
  };
  const openSaved=async name=>{
    invalidate();requireEditable();const token=epoch,model=getModel();
    if(!storage)fail("Local native batch library unavailable; paste an exact schedule directly.");
    const loaded=await readSavedNativeBatch(storage,model.project_id,name);
    if(!dialog.isConnected||epoch!==token)return;
    if(getModel()!==model||!canEdit())fail("Current model changed while opening saved native batch. Choose again.");
    showSaved(loaded);input.value=loaded.record.raw;
    await portableUI?.restore(loaded.record.portable);
    if(!dialog.isConnected||epoch!==token||getModel()!==model||storage.getItem(loaded.key)!==loaded.raw)
      fail("Model, schedule or saved record changed while opening. Review again.");
    await review();
  };
  library.append(button("Save reviewed native batch",async()=>{
    if(!storage)fail("Local native batch library unavailable.");
    const s=current(),name=savedName.value,replaceRequested=replace.checked,key=nativeBatchRecordKey(s.schedule.project,name);
    const prior=storage.getItem(key),artifact=portableUI?.artifact()??null,loaded=activeSaved;
    const record=await makeSavedNativeBatch(s,{model:getModel(),raw:input.value,sections:getSections(),canEdit:canEdit(),
      name,portable:artifact,origin:loaded?nativeRecordOrigin(loaded.record):null});
    await writeSavedNativeBatch(storage,record,{replace:replaceRequested,expectedPrior:prior,assertCurrent:()=>{
      if(current()!==s||savedName.value!==name||replace.checked!==replaceRequested||!dialog.isConnected||
        JSON.stringify(portableUI?.artifact()??null)!==JSON.stringify(artifact))
        fail("Reviewed source, model, portable artifact or save choice changed. Review again.");
    }});
    onLibraryChange();replace.checked=false;
    if(activeSaved?.key===key){
      showSaved({record,key,raw:storage.getItem(key)});await review();
    }
    status.textContent="Saved reviewed native draft "+name+" · no canonical changes. Choose this exact name on the project toolbar to reuse it.";
  }));
  portableUI=mountNativeBatchPortable(portableHost,{
    getModel,input,onImportAttempt:invalidate,onImport:receipt=>{
      detachedDraft=detachedDraft||!!activeSaved;detachSaved();invalidate();input.value=receipt.raw;
      status.textContent="Imported exact portable source draft. Review native targets before applying."+(detachedDraft?" Saved named draft unchanged.":"");
    },
    canExport:()=>{try{current();return true;}catch{return false;}},
    onStatus:text=>{status.textContent=text;}
  });
  const tools=make("div");tools.className="wb-tools";
  tools.append(button("Review native batch",review),button("Apply reviewed native batch",()=>{
    const s=current(true);
    commit(s.model,"reviewed_native_batch",s.options);onStatus("Applied "+s.changes.length+" reviewed native operations in one canonical revision; rerun analysis.");dialog.close();
  }),button("Download reviewed source JSON",()=>{
    const s=current();
    const url=URL.createObjectURL(new Blob([s.raw],{type:"application/json"})),a=make("a");a.href=url;a.download="reviewed-native-source.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }),button("Close",()=>dialog.close()));
  dialog.append(title,project,help,label,savedContext,portableHost,tools,table,confirmLabel,library,status);
  dialog.addEventListener("close",()=>dialog.remove());doc.body.append(dialog);dialog.show();
  if(initialSavedName)openSaved(initialSavedName).catch(e=>{status.textContent="REVIEW · "+(e.message||e);});
  return dialog;
}
