import {mountPackageAttachments,runOneExchangeTask} from './attachment-panel.mjs';
import {canonicalWorkbenchJSON} from '../workbench-report-schedule.mjs';
import {resolveFullResultEnvelope} from '../workbench-results-explorer.mjs';
const el=(d,tag,s,key)=>{let x=d.createElement(tag);if(s!==undefined)x.textContent=s;if(key)x.dataset.uxmlCurrent=key;return x};
export function mountWorkbenchExchange(host,{getModel,getSections,getBoundResult,onRestore}){
 const d=host.ownerDocument,b=(s,k)=>{let x=el(d,'button',s,k);x.type='button';x.className='secondary';return x};
 const desc=el(d,'p','Editable rich v1 geometry and analysis metadata. Native v2.1 is available only when physical drawing source geometry matches. No fabricated cut lengths, capacities or construction approval.');
 const preview=b('Preview current model UXML','preview'),cancel=b('Cancel preview','cancel'),exportBtn=b('Download current rich UXML','export'),gzip=b('Download UXML.gz','gzip'),pkg=b('Download full UXMLZ handover','package'),ga=b('Download workpoint GA SVG','ga'),native=b('Download matched native v2.1 drawing + analysis','native'),receipt=b('Download export receipt','receipt');
 const file=el(d,'input',undefined,'file');file.type='file';file.accept='.uxml,.xml,.gz,.uxmlz,application/gzip,application/zip';const label=el(d,'label','Re-import rich analysis inputs; imported results are historical');label.append(file);
 const restore=b('Restore editable inputs (local solve required)','restore'),status=el(d,'p','No exchange preview yet.','status');status.setAttribute('role','status');const summary=el(d,'p','','summary');
 const density=el(d,'input',undefined,'density');density.type='number';density.min='1';density.step='any';density.placeholder='Optional, e.g. 7850';const denLabel=el(d,'label','Source plate density kg/m³ for package MTO estimate (optional) ');denLabel.append(density);
 const attachmentsHost=el(d,'div');host.replaceChildren(desc,preview,cancel,status,summary,exportBtn,gzip,pkg,native,ga,receipt,denLabel,label,restore,attachmentsHost);
 const attachmentPanel=mountPackageAttachments(attachmentsHost,{task:runOneExchangeTask,download:(name,body,mime)=>download(name,body,mime),prefix:'uxmlCurrentAttachment'});let pending=null,imported=null,epoch=0,worker=null,rejectWorker=null;
 const clear=()=>{pending=null;exportBtn.disabled=gzip.disabled=pkg.disabled=native.disabled=ga.disabled=receipt.disabled=true;summary.textContent='';};clear();restore.disabled=cancel.disabled=true;
 const stopWorker=()=>{worker?.terminate();worker=null;if(rejectWorker){const reject=rejectWorker;rejectWorker=null;reject(Error('Cancelled exchange'));}};
 function task(request){return new Promise((resolve,reject)=>{stopWorker();const w=new Worker(new URL('./workbench-exchange-worker.mjs',import.meta.url),{type:'module'});worker=w;rejectWorker=reject;const finish=()=>{if(worker===w){worker=null;rejectWorker=null;}w.terminate();};w.onmessage=e=>{finish();e.data.ok?resolve(e.data.value):reject(Error(e.data.error));};w.onerror=e=>{finish();reject(Error(e.message||'Exchange worker failed'));};w.postMessage(request);});}
 const download=(name,body,mime)=>{const u=URL.createObjectURL(new Blob([body],{type:mime})),a=d.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),2000)};
 const guard=()=>{try{if(pending&&canonicalWorkbenchJSON(getModel())===pending.snapshot&&getBoundResult()?.payload===pending.payload)return true;}catch{}clear();status.textContent='Model or result changed; prior exchange stale. Preview again.';return false};
 function begin(){const token=++epoch;stopWorker();clear();attachmentPanel.clear();imported=null;restore.disabled=true;cancel.disabled=false;return token}
 cancel.onclick=()=>{++epoch;stopWorker();clear();attachmentPanel.clear();imported=null;restore.disabled=cancel.disabled=true;status.textContent='Exchange cancelled. Current model unchanged.';};
 preview.onclick=async()=>{const token=begin();status.textContent='Preparing current structural exchange in background…';
  try{const m=getModel(),snapshot=canonicalWorkbenchJSON(m),raw=getBoundResult();const payload=raw?.payload?await resolveFullResultEnvelope(raw.payload):null;if(token!==epoch)return;
    const data=await task({kind:'export',model:m,sections:getSections(),bound:raw?{model:raw.model,payload}:null});
    if(token!==epoch)return;if(canonicalWorkbenchJSON(getModel())!==snapshot||getBoundResult()?.payload!==raw?.payload)throw Error('Model or result changed during preview');
    pending={snapshot,payload:raw?.payload,data};const r=data.receipt;
    status.textContent=r.state;summary.textContent=r.physicalPieces+' physical pieces / '+r.analyticalSegments+' FE segments · '+r.coverage.includedMemberDetails+' member result records included · '+r.coverage.withheldMemberDetails+' withheld · native drawing: '+r.nativeDrawingState+' · GA: '+r.gaState+' · gzip: '+(r.gzipBytes===null?r.gzipState:(r.gzipBytes/1024).toFixed(1)+' KB');
    exportBtn.disabled=receipt.disabled=pkg.disabled=false;gzip.disabled=!data.gzip;ga.disabled=!data.ga;native.disabled=!data.nativeXml;
  }catch(e){if(token===epoch){clear();status.textContent=e.message;}}finally{if(token===epoch)cancel.disabled=true;}
 };
 exportBtn.onclick=()=>{if(guard())download('steel-current-analysis-DRAFT.uxml',pending.data.xml,'application/xml')};
 gzip.onclick=()=>{if(guard()&&pending.data.gzip)download('steel-current-analysis-DRAFT.uxml.gz',pending.data.gzip,'application/gzip')};
 pkg.onclick=async()=>{if(!guard())return;const token=epoch,prior=pending,n=density.value.trim()===''?null:density.valueAsNumber;if(n!==null&&(!Number.isFinite(n)||n<=0)){status.textContent='Enter positive plate density or leave it blank.';return;}
   pkg.disabled=true;cancel.disabled=false;status.textContent='Preparing compressed project handover…';
   try{const r=await task({kind:'current-package',modelXml:prior.data.xml,nativeXml:prior.data.nativeXml,ga:prior.data.ga,density:n});if(token!==epoch||pending!==prior||!guard())return;if((density.value.trim()===''?null:density.valueAsNumber)!==n){status.textContent='Package density changed; regenerate the handover.';return;}download('steel-project-handover-DRAFT.uxmlz',r.bytes,'application/zip');status.textContent='UXMLZ: '+r.manifest.entries.length+' files; model exact, optional results historical. '+(r.manifest.metadata.withheldEntries?.length??0)+' optional files withheld.';}
   catch(e){if(token===epoch)status.textContent=e.message;}finally{if(token===epoch){cancel.disabled=true;pkg.disabled=!pending;}}};
 native.onclick=()=>{if(guard()&&pending.data.nativeXml)download('steel-native-v21-source-matched-DRAFT.uxml',pending.data.nativeXml,'application/xml')};
 ga.onclick=()=>{if(guard()&&pending.data.ga)download('steel-current-workpoint-GA-DRAFT.svg',pending.data.ga,'image/svg+xml')};
 receipt.onclick=()=>{if(guard())download('steel-current-export-receipt.json',JSON.stringify(pending.data.receipt,null,2),'application/json')};
 file.onchange=async()=>{const token=begin();const f=file.files?.[0];if(!f){cancel.disabled=true;return;}status.textContent='Checking imported inputs in background…';try{const snapshot=canonicalWorkbenchJSON(getModel());const r=await task({kind:'restore',file:f});if(token!==epoch)return;status.textContent=r.state;attachmentPanel.setPackage(f,r.packageManifest,r.verifiedEntries);if(r.model){imported={model:r.model,snapshot};restore.disabled=false;summary.textContent='Exact editable inputs recovered. Historical result: '+r.historicalResult+'. Local analysis must be run again.'}else summary.textContent='Use ordinary source geometry draft for unbound or modified geometry.';}catch(e){if(token===epoch)status.textContent=e.message;}finally{if(token===epoch){file.value='';cancel.disabled=true;}}};
 restore.onclick=()=>{try{if(!imported||canonicalWorkbenchJSON(getModel())!==imported.snapshot)throw Error('Model changed since import preview; choose file again');onRestore(imported.model);status.textContent='Editable analytical inputs restored. Local solve required.';imported=null;restore.disabled=true;}catch(e){status.textContent=e.message}};
}
