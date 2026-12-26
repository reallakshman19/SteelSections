import {civilQuantityCSV} from "./structural-quantity.mjs";
import {buildCivilHandover,civilHandoverCSV,civilSupportPlanSVG} from './structural-civil.mjs';
import {canonicalWorkbenchJSON} from '../workbench-report-schedule.mjs';
import {resolveFullResultEnvelope} from '../workbench-results-explorer.mjs';
const e=(doc,tag,t)=>{let x=doc.createElement(tag);if(t!==undefined)x.textContent=t;return x};
const key=(x,id)=>{x.dataset.uxmlCivil=id;return x};
const button=(d,t,id)=>{const b=key(e(d,'button',t),id);b.type='button';b.className='secondary';return b};
export function mountCivilHandover(host,{getModel,getBoundResult}){
 const d=host.ownerDocument;const status=key(e(d,'p','Explicitly review current model for civil handover. Geometry-only if there is no current solve.'),'status');status.setAttribute('role','status');status.setAttribute('aria-live','polite');
 const preview=button(d,'Preview current civil handover','preview'),csv=button(d,'Download signed load CSV','csv'),json=button(d,'Download civil JSON','json'),svg=button(d,'Download support plan SVG','svg'),mto=button(d,'Download civil MTO CSV','mto');
 const summary=key(e(d,'p',''),'summary'),img=key(d.createElement('img'),'plan');img.style.width='100%';img.alt='Provisional source support plan';img.hidden=true;host.replaceChildren(e(d,'p','Signed named ULS/SLS load cases at support datum, separate from GA. Geometry and actual reactions only; no inferred baseplate/anchor/footing capacity.'),preview,status,summary,img,csv,json,svg,mto);
 let receipt=null,modelSnapshot=null,payloadSnapshot=null,url=null,epoch=0;
 function clear(){receipt=null;modelSnapshot=payloadSnapshot=null;summary.textContent='';if(url)URL.revokeObjectURL(url);url=null;img.hidden=true;csv.disabled=json.disabled=svg.disabled=mto.disabled=true;}
 clear();
 function current(){try{return receipt&&canonicalWorkbenchJSON(getModel())===modelSnapshot&&getBoundResult()?.payload===payloadSnapshot}catch{return false}}
 const download=(name,body,mime)=>{const u=URL.createObjectURL(new Blob([body],{type:mime})),a=d.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),2000)};
 function guard(){if(current())return true;clear();status.textContent='Model or result changed. Preview again; prior civil data is stale.';return false;}
 preview.onclick=async()=>{let token=++epoch;clear();status.textContent='Preparing current civil source receipt…';
  try{const model=getModel(),snapshot=canonicalWorkbenchJSON(model),raw=getBoundResult();let payload=null,warning=null;try{payload=raw?.payload?await resolveFullResultEnvelope(raw.payload):null;}catch(e){warning=e.message||String(e);}if(token!==epoch)return;
    if(canonicalWorkbenchJSON(getModel())!==snapshot||getBoundResult()?.payload!==raw?.payload){status.textContent='Model or result changed during preview.';return;}
    receipt=buildCivilHandover(model,raw?{model:raw.model,payload}:null);modelSnapshot=snapshot;payloadSnapshot=raw?.payload;
    summary.textContent=`${receipt.supports.length} supports · ${receipt.cases.length} concurrent named vectors · ${receipt.holds.length} holds`;
    status.textContent=receipt.status+(warning?" | "+warning+"; geometry-only quantities remain available.":"");summary.textContent+=" | "+receipt.quantityRegister.summary.knownGrossFrameConcreteM3.toFixed(3)+" m3 known gross frame concrete; separate trench excluded."
    url=URL.createObjectURL(new Blob([civilSupportPlanSVG(receipt)],{type:'image/svg+xml'}));img.src=url;img.hidden=false;csv.disabled=json.disabled=svg.disabled=mto.disabled=false;
  }catch(e){if(token===epoch){clear();status.textContent=e.message;}}
 };
 csv.onclick=()=>{if(guard())download('civil-support-loads-DRAFT.csv',civilHandoverCSV(receipt),'text/csv')};
 json.onclick=()=>{if(guard())download('civil-support-handover-DRAFT.json',JSON.stringify(receipt,null,2),'application/json')};
 mto.onclick=()=>{if(guard())download('civil-quantity-DRAFT.csv',civilQuantityCSV(receipt.quantityRegister),'text/csv')};
 svg.onclick=()=>{if(guard())download('civil-support-plan-DRAFT.svg',civilSupportPlanSVG(receipt),'image/svg+xml')};
 return {invalidate:()=>{++epoch;clear();status.textContent='Source changed; preview current model again.';}};
}
