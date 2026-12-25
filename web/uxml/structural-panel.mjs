import {mountPackageAttachments,runOneExchangeTask} from './attachment-panel.mjs';
import {mountDrawingReferenceEditor} from './structural-datum-panel.mjs';
import {mountSourceDetails} from './structural-detail-panel.mjs';
import {stageStructuralDraft} from './structural-draft.mjs';
import {buildSourceGA} from './structural-ga.mjs';
import {parseStructuralXml,writeStructuralXml,V1,V21} from './structural-xml.mjs';
import {inspectStructuralDocument} from './structural-contract.mjs';
import {loadV21Schema,validatePinnedV21} from './structural-schema.mjs';
import {v21ToV1Rich,restoreUneditedV21,inspectRichFreshness} from './structural-compat.mjs';
const create=(doc,tag,text,cls)=>{const el=doc.createElement(tag);if(text!==undefined)el.textContent=text;if(cls)el.className=cls;return el};
const key=(el,id)=>{el.dataset.uxml=id;return el};
const button=(doc,label,id)=>{const b=key(create(doc,'button',label,'secondary'),id);b.type='button';return b};
const download=(doc,name,text,type='application/xml')=>{const u=URL.createObjectURL(new Blob([text],{type}));const a=doc.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),2000);};
const fmt=x=>Number.isFinite(x)?String(Number(x.toFixed(6))):'Not supplied';
// Source exchange preview is intentionally independent of the live analysis
// model. A native v2.1 geometry file does not specify a solve-ready workbench.
export function mountStructuralExchange(host,{getModel=()=>null,onApplyDraft=null}={}){
 const doc=host.ownerDocument;
 const info=create(doc,'p','Read v1 geometry and native v2.1 drawing metadata. This source preview does not modify the current analysis model, assume supports, or approve connection design.','muted');
 const label=create(doc,'label','Select structural UXML');const file=key(doc.createElement('input'),'file');file.type='file';file.accept='.uxml,.xml,.gz,.uxmlz,application/xml,text/xml,application/gzip,application/zip';label.append(file);const loadSample=button(doc,'Load geometry benchmark','sample');
 const status=key(create(doc,'p','No UXML source loaded.','wb-health-summary'),'status');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
 const summary=key(create(doc,'p',''),'summary');
 const actions=create(doc,'div',undefined,'wb-tools');
 const native=button(doc,'Download native v2.1','native'),legacy=button(doc,'Download compatible v1','legacy'),receiptButton=button(doc,'Download validation JSON','receipt'),gzip=button(doc,'Download source UXML.gz','gzip'),pkg=button(doc,'Download full source UXMLZ','package');
 actions.append(native,legacy,gzip,pkg,receiptButton);
 const issues=key(create(doc,'div',undefined,'wb-inspector'),'issues'),members=key(create(doc,'div',undefined,'wb-inspector'),'members');
 const ga=key(create(doc,'div',undefined,'wb-inspector'),'ga');const gaButton=button(doc,'Download source GA SVG','ga-download'),gaReceipt=button(doc,'Download GA receipt','ga-receipt');
 const gaImg=key(doc.createElement('img'),'ga-preview');gaImg.alt='Provisional source general arrangement';gaImg.style.width='100%';gaImg.hidden=true;ga.append(create(doc,'h4','Source GA · NOT FOR CONSTRUCTION'),gaImg,gaButton,gaReceipt);
 const staging=key(create(doc,'div',undefined,'wb-inspector'),'staging');
 const codeLabel=create(doc,'label','Explicit project code profile (draft only)');const code=key(doc.createElement('select'),'code');for(const [value,label] of [['','Select project profile'],['BS5950_BS8110_LEGACY','BS 5950 / BS 8110 legacy'],['EUROCODE_EN1993_EN1992','Eurocode'],['AISC360_ASCE7_ACI318','AISC 360 / ASCE 7 / ACI 318 preview']]){const o=create(doc,'option',label);o.value=value;code.append(o)}codeLabel.append(code);
 const toplabel=create(doc,'label','Topology preview');const topology=key(doc.createElement('select'),'topology');for(const [value,label] of [['independent','Independent unconnected member axes'],['declared_nodes','Use declared v2.1 nodes (still unresolved mechanics)']]){const o=create(doc,'option',label);o.value=value;topology.append(o)}toplabel.append(topology);
 const stageBtn=button(doc,'Stage editable geometry draft','stage'),applyBtn=button(doc,'Apply geometry draft (replace with undo)','apply'),draftText=key(create(doc,'p','No geometry draft staged.','muted'),'draft-summary');
 staging.append(create(doc,'h4','Import as an editable, unsolved workbench draft'),create(doc,'p','Explicit source topology only. No support, load, stiffness, code qualification or connection release is created. Current solution will be invalidated; Undo restores the prior model.','muted'),codeLabel,toplabel,stageBtn,applyBtn,draftText);
 const datumBox=create(doc,'details');datumBox.append(create(doc,'summary','Grid, level and datum reference'),create(doc,'div'));
 const detailsBox=create(doc,'details');detailsBox.append(create(doc,'summary','Typical details and MTO (source)'),create(doc,'div'));const attachmentHost=create(doc,'div');host.replaceChildren(info,label,loadSample,status,summary,actions,ga,staging,datumBox,detailsBox,issues,members,attachmentHost);
 const attachmentPanel=mountPackageAttachments(attachmentHost,{task:runOneExchangeTask,download:(name,bytes,mime)=>download(doc,name,bytes,mime),prefix:'uxmlSourceAttachment'});
 let epoch=0,current=null,gaData=null,gaUrl=null,staged=null;
 const datumPanel=mountDrawingReferenceEditor(datumBox.lastElementChild,{onApply:d=>{const name=current?.filename??'edited source';previewText(writeStructuralXml(d),name);}});
 const detailPanel=mountSourceDetails(detailsBox.lastElementChild,{onApply:d=>{const name=current?.filename??'edited source';previewText(writeStructuralXml(d),name);}});
 const clearDraft=()=>{staged=null;applyBtn.disabled=true;draftText.textContent='No geometry draft staged.'};
 const clearGA=()=>{gaData=null;if(gaUrl)URL.revokeObjectURL(gaUrl);gaUrl=null;gaImg.removeAttribute('src');gaImg.hidden=true;gaButton.disabled=gaReceipt.disabled=true;};
 code.onchange=topology.onchange=clearDraft;
 const reset=()=>{current=null;summary.textContent='';issues.replaceChildren();members.replaceChildren();native.disabled=legacy.disabled=gzip.disabled=pkg.disabled=receiptButton.disabled=stageBtn.disabled=true;attachmentPanel.clear();clearDraft();clearGA();detailPanel.setSource(null);datumPanel.setSource(null)};
 reset();
 const table=(headers,rows)=>{const t=doc.createElement('table');t.style.width='100%';const h=t.createTHead().insertRow();for(const s of headers){const e=create(doc,'th',s);e.scope='col';h.append(e)}const body=t.createTBody();for(const row of rows){const tr=body.insertRow();for(const v of row)tr.insertCell().textContent=String(v??'Not supplied')}return t};
 async function previewText(text,filename='source.uxml',container=null,containerFile=null){
   let token=++epoch;reset();status.textContent='Parsing and validating source…';
   try{
     const source=parseStructuralXml(text),v=inspectStructuralDocument(source);
     if(source.schemaVersion===V21){const schemaCheck=validatePinnedV21(await loadV21Schema(),source);v.issues.unshift(...schemaCheck.issues);v.geometryValid=v.geometryValid&&schemaCheck.valid;v.schemaValidation=schemaCheck.scope;}
     let v1=null,v21=null,freshness={state:'EXTERNAL_UNVERIFIED'};
     if(v.geometryValid){
       if(source.schemaVersion===V21){v21=source;v1=await v21ToV1Rich(source);}
       else{v1=source;freshness=await inspectRichFreshness(source);if(freshness.state==='MATCHED_GEOMETRY'){const restored=await restoreUneditedV21(source);v21=restored.document;freshness=restored.freshness;if(v21){const check=validatePinnedV21(await loadV21Schema(),v21);if(!check.valid){v.issues.unshift(...check.issues);v21=null;}}}}
     }
     if(token!==epoch)return false;
     current={source,v,v1,v21,freshness,filename};
     const stationCount=new Set(v.candidates.map(c=>JSON.stringify([c.hostMemberId,c.pointMm]))).size;
     summary.textContent=`${source.schemaVersion} · ${v.members.length} steel members · ${v.referenceIds.length} reference components · ${fmt(v.totalLengthMm/1000)} m workpoint length · ${stationCount} proposed interior host stations · ${source.Connections?.length??0} source connection records`;
     status.textContent=v.geometryValid?`Source geometry reviewed — ANALYSIS NOT RUN. ${freshness.state==='STALE_GEOMETRY'?'Drawing metadata is historical; reconcile edits before native restoration.':'All engineering holds retained.'}`:'Invalid source references or geometry. Export validation report; no model changes.';
     native.disabled=!v21;legacy.disabled=!v1;gzip.disabled=pkg.disabled=!v.geometryValid;receiptButton.disabled=false;attachmentPanel.setPackage(containerFile,container?.manifest,container?.verifiedEntries);
     stageBtn.disabled=!v.geometryValid||!onApplyDraft;detailPanel.setSource(v21);datumPanel.setSource(v21);
     topology.options[1].disabled=!v21;
     topology.value='independent';code.value='';
     if(v.geometryValid&&v.members.length){try{gaData=buildSourceGA(v21??source);gaUrl=URL.createObjectURL(new Blob([gaData.svg],{type:'image/svg+xml'}));gaImg.src=gaUrl;gaImg.hidden=false;gaButton.disabled=gaReceipt.disabled=false;}catch(e){v.issues.push({severity:'WARNING',code:'GA_PREVIEW',entityId:null,message:'GA preview held: '+e.message});}}
     const errs=v.issues.filter(x=>x.severity==='ERROR').length,holds=v.issues.filter(x=>x.severity==='HOLD').length;
     issues.append(create(doc,'h4',`Validation: ${errs} errors / ${holds} holds`),table(['Status','Source entity','Reason'],v.issues.slice(0,50).map(x=>[x.severity,x.entityId??'Model',x.message])));
     if(v.issues.length>50)issues.append(create(doc,'p','First 50 records; download complete validation receipt.','muted'));
     members.append(create(doc,'h4','Physical member source'),table(['Mark / ID','Section','Length m'],v.members.slice(0,50).map(m=>[m.mark??m.id,m.section,fmt(m.lengthMm/1000)])));
     if(v.members.length>50)members.append(create(doc,'p','First 50 members; download includes full source mapping.','muted'));
     return v.geometryValid;
   }catch(e){if(token!==epoch)return false;reset();status.textContent='UXML rejected: '+e.message;return false;}
 }
 file.onchange=async()=>{const f=file.files?.[0];if(!f)return;const token=++epoch;reset();status.textContent='Reading source…';try{const data=await runOneExchangeTask({kind:'decode-container',file:f});if(token!==epoch)return;await previewText(data.text,f.name,data,f);}catch(e){if(token===epoch){reset();status.textContent='UXML rejected: '+e.message;}}finally{file.value='';}};
 loadSample.onclick=async()=>{const token=++epoch;reset();status.textContent='Loading synthetic geometry benchmark…';try{const r=await fetch(new URL('../../data/examples/UXML_structural_small_v21.uxml',import.meta.url));if(!r.ok)throw Error('Benchmark file unavailable');const t=await r.text();if(token===epoch)await previewText(t,'UXML_structural_small_v21.uxml');}catch(e){if(token===epoch){reset();status.textContent='Benchmark unavailable: '+e.message;}}};
 stageBtn.onclick=()=>{clearDraft();if(!current||!onApplyDraft)return;try{const chosen=current.v21??current.source;const candidate=stageStructuralDraft(chosen,{codeBasis:code.value,topology:topology.value});staged={candidate,model:getModel(),token:epoch};draftText.textContent=`Review: ${candidate.physicalMembers} physical pieces / ${candidate.analyticalSegments} canonical segments / ${candidate.ports} ports; ${candidate.referenceOnly} reference-only; source length ${fmt(candidate.sourceLengthMm/1000)} m. Replace current model, analysis held until reviewed. Undo available.`;applyBtn.disabled=false;}catch(e){draftText.textContent=e.message;}};
 applyBtn.onclick=()=>{if(!staged)return;const pending=staged;clearDraft();if(pending.token!==epoch||pending.model!==getModel()){draftText.textContent='Source or workbench changed since preview. Stage again.';return;}try{onApplyDraft(pending.candidate.model);draftText.textContent='Editable geometry draft applied — analysis held, no supports or connection mechanics assumed.';}catch(e){draftText.textContent=e.message;}};
 gaButton.onclick=()=>{if(gaData)download(doc,'structural-GA-SOURCE-DRAFT.svg',gaData.svg,'image/svg+xml')};
 gaReceipt.onclick=()=>{if(gaData)download(doc,'structural-GA-source-receipt.json',JSON.stringify(gaData.receipt,null,2),'application/json')};
 native.onclick=()=>{if(current?.v21)download(doc,'structural-native-v2.1-DRAFT.uxml',writeStructuralXml(current.v21))};
 legacy.onclick=()=>{if(current?.v1)download(doc,'structural-compatible-v1-DRAFT.uxml',writeStructuralXml(current.v1))};
 gzip.onclick=async()=>{if(!current?.v.geometryValid)return;const token=epoch,prior=current;gzip.disabled=true;status.textContent='Compressing verified source…';try{const r=await runOneExchangeTask({kind:'gzip-source',xml:writeStructuralXml(prior.v21??prior.v1)});if(token!==epoch||prior!==current)return;download(doc,'structural-source-DRAFT.uxml.gz',r.bytes,'application/gzip');status.textContent='Source gzip exported; exact SHA-256 recovery verified.';}catch(e){if(token===epoch)status.textContent=e.message;}finally{if(token===epoch)gzip.disabled=!current?.v.geometryValid;}};
 pkg.onclick=async()=>{if(!current?.v.geometryValid)return;const token=epoch,prior=current;const density=detailPanel.getDensity();if(density!==null&&(!Number.isFinite(density)||density<=0)){status.textContent='Enter positive gross steel density or leave it blank.';return;}pkg.disabled=true;status.textContent='Preparing source handover package…';try{const r=await runOneExchangeTask({kind:'source-package',sourceXml:writeStructuralXml(prior.v21??prior.v1),compatibleXml:prior.v21&&prior.v1?writeStructuralXml(prior.v1):null,ga:gaData?.svg??null,density});if(token!==epoch||prior!==current)return;if(detailPanel.getDensity()!==density){status.textContent='Package density changed; regenerate the handover.';return;}download(doc,'structural-source-DRAFT.uxmlz',r.bytes,'application/zip');status.textContent='Source UXMLZ '+r.manifest.entries.length+' files; model verified, drawings provisional. '+(r.manifest.metadata.withheldEntries?.length??0)+' optional files withheld.';}catch(e){if(token===epoch)status.textContent=e.message;}finally{if(token===epoch)pkg.disabled=!current?.v.geometryValid;}};
 receiptButton.onclick=()=>{if(current)download(doc,'structural-uxml-validation.json',JSON.stringify({file:current.filename,...current.v,freshness:current.freshness,analysisStatus:'NOT_RUN'},null,2),'application/json')};
 return {previewText};
}
