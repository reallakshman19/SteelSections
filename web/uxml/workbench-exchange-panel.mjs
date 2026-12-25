import {buildWorkbenchRichUxml,restoreWorkbenchRichUxml} from './workbench-exchange.mjs';
import {parseStructuralXml,writeStructuralXml} from './structural-xml.mjs';
import {buildSourceGA} from './structural-ga.mjs';
import {canonicalWorkbenchJSON} from '../workbench-report-schedule.mjs';
import {resolveFullResultEnvelope} from '../workbench-results-explorer.mjs';
const el=(d,tag,s,key)=>{let x=d.createElement(tag);if(s!==undefined)x.textContent=s;if(key)x.dataset.uxmlCurrent=key;return x};
export function mountWorkbenchExchange(host,{getModel,getSections,getBoundResult,onRestore}){
 const d=host.ownerDocument,b=(s,k)=>{let x=el(d,'button',s,k);x.type='button';x.className='secondary';return x};
 const desc=el(d,'p','Editable UXML v1 geometry and typed current analysis metadata. Native v2.1 drawing details require a complete source drawing contract. No fabricated cut lengths, connection capacities or IFC approval.');
 const preview=b('Preview current model UXML','preview'),exportBtn=b('Download current rich UXML','export'),ga=b('Download workpoint GA SVG','ga'),receipt=b('Download export receipt','receipt');
 const file=el(d,'input',undefined,'file');file.type='file';file.accept='.uxml,.xml';const label=el(d,'label','Re-import rich analysis inputs; imported results are historical');label.append(file);
 const restore=b('Restore editable inputs (local solve required)','restore'),status=el(d,'p','No exchange preview yet.','status');status.setAttribute('role','status');const summary=el(d,'p','','summary');
 host.replaceChildren(desc,preview,status,summary,exportBtn,ga,receipt,label,restore);let pending=null,imported=null,epoch=0;
 const clear=()=>{pending=null;exportBtn.disabled=ga.disabled=receipt.disabled=true;summary.textContent='';};clear();restore.disabled=true;
 const download=(name,body,mime)=>{const u=URL.createObjectURL(new Blob([body],{type:mime})),a=d.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),2000)};
 const guard=()=>{try{if(pending&&canonicalWorkbenchJSON(getModel())===pending.snapshot&&getBoundResult()?.payload===pending.payload)return true;}catch{}clear();status.textContent='Model or result changed; prior exchange stale. Preview again.';return false};
 preview.onclick=async()=>{const token=++epoch;clear();imported=null;restore.disabled=true;status.textContent='Preparing current structural exchange…';
  try{const m=getModel(),snapshot=canonicalWorkbenchJSON(m),raw=getBoundResult();const payload=raw?.payload?await resolveFullResultEnvelope(raw.payload):null;
    const data=await buildWorkbenchRichUxml(m,getSections(),raw?{model:raw.model,payload}:null);const xml=writeStructuralXml(data.document);
    const replay=await restoreWorkbenchRichUxml(parseStructuralXml(xml));if(replay.state!=='EXACT_INPUT_RESTORED')throw Error('Self-check failed: '+replay.state);
    if(token!==epoch)return;if(canonicalWorkbenchJSON(getModel())!==snapshot||getBoundResult()?.payload!==raw?.payload)throw Error('Model or result changed during preview');
    pending={snapshot,payload:raw?.payload,data,xml};
    status.textContent=data.receipt.state;summary.textContent=data.receipt.physicalPieces+' physical pieces / '+data.receipt.analyticalSegments+' FE segments · '+data.receipt.coverage.includedMemberDetails+' member result records included · '+data.receipt.coverage.withheldMemberDetails+' withheld · native fabrication contract not asserted';
    exportBtn.disabled=receipt.disabled=false;ga.disabled=false;
  }catch(e){if(token===epoch){clear();status.textContent=e.message;}}
 };
 exportBtn.onclick=()=>{if(guard())download('steel-current-analysis-DRAFT.uxml',pending.xml,'application/xml')};
 ga.onclick=()=>{if(guard()){try{download('steel-current-workpoint-GA-DRAFT.svg',buildSourceGA(pending.data.document).svg,'image/svg+xml')}catch(e){status.textContent=e.message}}};
 receipt.onclick=()=>{if(guard())download('steel-current-export-receipt.json',JSON.stringify(pending.data.receipt,null,2),'application/json')};
 file.onchange=async()=>{const token=++epoch;clear();imported=null;restore.disabled=true;const f=file.files?.[0];if(!f)return;try{const snapshot=canonicalWorkbenchJSON(getModel());if(f.size>64*1024*1024)throw Error('Transport budget exceeded');const r=await restoreWorkbenchRichUxml(parseStructuralXml(await f.text()));if(token!==epoch)return;status.textContent=r.state;if(r.model){imported={model:r.model,snapshot};restore.disabled=false;summary.textContent='Exact editable inputs recovered. Historical result: '+r.historicalResult+'. Local analysis must be run again.'}else summary.textContent='Use ordinary source geometry draft for unbound or modified geometry.';}catch(e){if(token===epoch)status.textContent=e.message;}finally{file.value='';}};
 restore.onclick=()=>{try{if(!imported||canonicalWorkbenchJSON(getModel())!==imported.snapshot)throw Error('Model changed since import preview; choose file again');onRestore(imported.model);status.textContent='Editable analytical inputs restored. Local solve required.';imported=null;restore.disabled=true;}catch(e){status.textContent=e.message}};
}
