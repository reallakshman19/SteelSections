import {buildSteelHandover,steelHandoverCSV,steelFramingPlanSVG,steelDeclaredDetailsSVG} from './structural-steel.mjs';
import {canonicalWorkbenchJSON,workbenchSnapshotDigest} from '../workbench-report-schedule.mjs';
import {resolveFullResultEnvelope} from '../workbench-results-explorer.mjs';
const e=(d,t,v)=>{const x=d.createElement(t);if(v!==undefined)x.textContent=String(v);return x};
const key=(n,id)=>{n.dataset.uxmlSteel=id;return n};
const button=(d,t,id)=>{const b=key(e(d,'button',t),id);b.type='button';b.className='secondary';return b;};
const shown=v=>v==null?'—':Number.isFinite(v)?String(Number(v.toPrecision(8))):String(v);
const details=(d,title,headers,rows,total)=>{
 const dl=e(d,'details');dl.append(e(d,'summary',title+' ('+total+')'));
 if(!rows.length){dl.append(e(d,'p','No rows reported.'));return dl;}
 const wrap=e(d,'div');wrap.style.overflowX='auto';const table=e(d,'table'),head=table.createTHead().insertRow(),body=table.createTBody();
 for(const h of headers)head.append(e(d,'th',h));
 for(const row of rows){const tr=body.insertRow();for(const v of row)tr.append(e(d,'td',shown(v)));}
 wrap.append(table);dl.append(wrap);
 if(total>rows.length)dl.append(e(d,'p','First '+rows.length+' shown. Download the receipt or CSV for complete bounded records.'));
 return dl;
};
// Only relevant section inputs participate in freshness; never regenerate a
// quantity from an unrelated browser selector or stale catalogue cache.
function selectedSections(model,rows){
 const wanted=new Set((model.members??[]).map(m=>m.section));
 return (Array.isArray(rows)?rows:[]).filter(r=>wanted.has(r?.name)).map(r=>structuredClone(r));
}
export function mountSteelHandover(host,{getModel,getBoundResult,getSections=()=>[]}){
 const d=host.ownerDocument,status=key(e(d,'p','Preview current steel handover. Geometry only if there is no current solved snapshot.'),'status');
 status.setAttribute('role','status');status.setAttribute('aria-live','polite');
 const preview=button(d,'Preview current steel handover','preview');
 const json=button(d,'Steel JSON','json'),members=button(d,'Member CSV','members'),mto=button(d,'MTO CSV','mto'),actions=button(d,'Signed action CSV','actions'),connections=button(d,'Connection CSV','connections'),svg=button(d,'Framing SVG','svg');
 const detailMto=button(d,'Declared detail MTO CSV','detail-mto'),detailSvg=button(d,'Declared connection SVG','detail-svg');
 const density=e(d,'input');density.type='number';density.min='0';density.step='any';density.setAttribute('aria-label','Explicit steel plate density kg/m3');density.placeholder='Optional, no default';const densityLabel=e(d,'label','Plate density kg/m3 (optional) ');densityLabel.append(density);
 const downloads=[json,members,mto,actions,connections,svg,detailMto,detailSvg],bar=e(d,'div');bar.className='wb-tools';bar.append(...downloads);
 const summary=key(e(d,'p',''),'summary'),img=key(e(d,'img'),'plan'),tables=key(e(d,'div'),'tables');
 img.style.width='100%';img.alt='Draft analytical steel framing plan and elevation';img.hidden=true;
 host.replaceChildren(e(d,'p','Steel member marks, centreline MTO, signed named end/cut actions and declared connections. Separate from Civil handover. DRAFT only; no inferred fabrication cuts or approved procurement weights.'),densityLabel,preview,status,summary,bar,img,tables);
 let receipt=null,modelSnapshot=null,sectionSnapshot=null,payloadSnapshot=null,densitySnapshot=null,url=null,epoch=0;
 const sectionRows=model=>{try{return selectedSections(model,getSections());}catch{return [];}};
 function clear(){receipt=null;modelSnapshot=sectionSnapshot=payloadSnapshot=null;summary.textContent='';tables.replaceChildren();if(url)URL.revokeObjectURL(url);url=null;img.hidden=true;img.removeAttribute('src');for(const b of downloads)b.disabled=true;}
 clear();
 function current(){try{const model=getModel();return !!receipt&&canonicalWorkbenchJSON(model)===modelSnapshot&&canonicalWorkbenchJSON(sectionRows(model))===sectionSnapshot&&getBoundResult()?.payload===payloadSnapshot&&density.value===densitySnapshot;}catch{return false}}
 function guard(){if(current())return true;clear();status.textContent='Model, section source or solved result changed. Preview again; prior steel handover is stale.';return false;}
 function save(name,body,mime){const u=URL.createObjectURL(new Blob([body],{type:mime})),a=e(d,'a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),2000);}
 preview.onclick=async()=>{
  const token=++epoch;clear();preview.disabled=true;status.textContent='Preparing exact current steel source receipt…';
  try{
   const model=getModel(),snapshot=canonicalWorkbenchJSON(model),sections=sectionRows(model),ss=canonicalWorkbenchJSON(sections),raw=getBoundResult();
   const densityValue=density.value,detailDensityKgM3=densityValue.trim()===""?null:Number(densityValue);if(detailDensityKgM3!==null&&!(Number.isFinite(detailDensityKgM3)&&detailDensityKgM3>0))throw Error("Plate density must be positive or blank");
   const digest=await workbenchSnapshotDigest(model),sectionSourceDigest=await workbenchSnapshotDigest(sections);
   let payload=null,warning=null;
   if(raw?.payload)try{payload=await resolveFullResultEnvelope(raw.payload)}catch(err){warning=err.message+' Geometry-only export available; complete analysis JSON remains separate.';}
   if(token!==epoch)return;
   if(canonicalWorkbenchJSON(getModel())!==snapshot||canonicalWorkbenchJSON(sectionRows(getModel()))!==ss||getBoundResult()?.payload!==raw?.payload||density.value!==densityValue){
    status.textContent='Model, section source or result changed during preview.';return;
   }
   receipt=buildSteelHandover(model,sections,payload?{model:raw.model,payload}:null,{modelDigest:digest,sectionSourceDigest,sourceWarning:warning,detailDensityKgM3});
   modelSnapshot=snapshot;sectionSnapshot=ss;payloadSnapshot=raw?.payload;densitySnapshot=densityValue;
   summary.textContent=receipt.physicalSpans.length+' declared span groups · '+receipt.members.length+' member segments · '+shown(receipt.quantityTotals.knownLength)+' m known centreline · '+shown(receipt.quantityTotals.knownMass)+' kg '+(receipt.quantityTotals.completeMass?'source centreline estimate':'known subtotal only')+' · '+receipt.endActions.length+' end vectors · '+receipt.stationActions.length+' cut samples · '+receipt.connections.length+' member-end interfaces · '+receipt.holds.length+' holds/warnings.';
   status.textContent=receipt.status+' · Frame '+receipt.frameAnalysisStatus+' · Steel '+receipt.steelDesignStatus+(warning?' · '+warning:'');
   const rows=receipt.members,mt=receipt.takeoff,cn=receipt.connections;
   tables.append(details(d,'Member schedule',['Mark / ID','Section','Length m','Mass kg','Screen'],rows.slice(0,12).map(r=>[r.mark,r.section,r.length,r.mass,r.steelCheck.status]),rows.length),
    details(d,'Centreline takeoff',['Section','Grade','Span groups','Known length m','Known kg','Coverage'],mt.slice(0,12).map(r=>[r.section,r.grade,r.spans,r.knownLength,r.knownMass,r.unresolved+' unresolved']),mt.length),
    details(d,'Signed local nodal end samples',['Member','Case','End','Fy kN','Mz kNm','Coverage'],receipt.endActions.slice(0,12).map(r=>[r.memberId,r.comboId,r.end,r.nodalMemberEndActions.Fy_kn,r.nodalMemberEndActions.Mz_knm,r.status]),receipt.endActions.length),
    details(d,'Signed concurrent cut samples',['Member','Case','x m','N compression kN','Mz kNm','Coverage'],receipt.stationActions.slice(0,12).map(r=>[r.memberId,r.comboId,r.stationM,r.localCut.N_compression_kn,r.localCut.Mz_knm,r.status]),receipt.stationActions.length),
    details(d,'Provisional declared detail MTO',['Member','Part','Count','Gross volume m3','Estimate kg','Effective line mm','Status'],receipt.declaredDetails.items.slice(0,20).map(r=>[r.memberId,r.part,r.count,r.grossVolumeM3,r.massKg,r.lineLengthMm,r.state]),receipt.declaredDetails.items.length),
    details(d,'Declared connections' ,['Member','End','Port','Intent','Screen'],cn.slice(0,12).map(r=>[r.memberId,r.end,r.portId,r.connectionKind,r.reportedResistanceStatus]),cn.length),
    details(d,'Holds and limitations',['Category','Member / span','Reason'],receipt.holds.slice(0,20).map(r=>[r.category,r.memberId??r.physicalSpanId??'—',r.reason]),receipt.holds.length));
   url=URL.createObjectURL(new Blob([steelFramingPlanSVG(receipt)],{type:'image/svg+xml'}));img.src=url;img.hidden=false;
   for(const b of downloads)b.disabled=false;
  }catch(err){if(token===epoch){clear();status.textContent=err.message||String(err);}}
  finally{if(token===epoch)preview.disabled=false;}
 };
 json.onclick=()=>{if(guard())save('steel-handover-DRAFT.json',JSON.stringify(receipt,null,2),'application/json');};
 for(const [id,b] of [['members',members],['mto',mto],['actions',actions],['connections',connections],['detail-mto',detailMto]])b.onclick=()=>{if(guard())save('steel-'+id+'-DRAFT.csv',steelHandoverCSV(receipt,id),'text/csv')};
 detailSvg.onclick=()=>{if(guard())save('steel-declared-connections-DRAFT.svg',steelDeclaredDetailsSVG(receipt),'image/svg+xml')};
 density.oninput=()=>{++epoch;clear();preview.disabled=false;status.textContent='Plate density changed; preview again.';};
 svg.onclick=()=>{if(guard())save('steel-framing-DRAFT.svg',steelFramingPlanSVG(receipt),'image/svg+xml')};
 return {invalidate:()=>{++epoch;clear();preview.disabled=false;status.textContent='Source changed; preview current model again.';}};
}
