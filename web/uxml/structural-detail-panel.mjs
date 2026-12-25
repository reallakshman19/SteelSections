import {structuralTemplateGroups,stageTypicalTemplateEdit,buildStructuralTakeoff,buildStructuralDetailSheet,sourceMtoCSV} from './structural-details.mjs';
const elem=(d,tag,txt,cls)=>{const e=d.createElement(tag);if(txt!==undefined)e.textContent=txt;if(cls)e.className=cls;return e};
const key=(e,id)=>{e.dataset.uxmlDetail=id;return e};
const btn=(d,t,k)=>{let e=key(elem(d,'button',t,'secondary'),k);e.type='button';return e};
const f=x=>Number.isFinite(x)?String(Number(x.toFixed(3))):'Not supplied';
const dl=(d,name,text,type)=>{const u=URL.createObjectURL(new Blob([text],{type})),a=d.createElement('a');a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),2000)};
export function mountSourceDetails(host,{onApply}={}){
 const d=host.ownerDocument;const status=key(elem(d,'p','Load native v2.1 or matched rich carrier to review source templates.','wb-health-summary'),'status');status.setAttribute('role','status');
 const select=key(d.createElement('select'),'template'),editor=key(elem(d,'div'),'fields'),img=key(d.createElement('img'),'preview');img.style.width='100%';img.alt='Provisional source detail';img.hidden=true;
 const review=btn(d,'Preview group edit','stage'),apply=btn(d,'Apply typical source edit','apply'),details=btn(d,'Download all detail sheets SVG','download'),detailReceipt=btn(d,'Download detail receipt','receipt');
 const labels=elem(d,'label','Structural template group');labels.append(select);
 const density=key(d.createElement('input'),'density');density.type='number';density.min='1';density.step='any';density.placeholder='Optional; e.g. 7850';
 const densityLabel=elem(d,'label','Explicit gross steel plate density kg/m³ (estimate only)');densityLabel.append(density);
 const summary=key(elem(d,'p','','muted'),'mto-summary'),mtoSave=btn(d,'Download item MTO CSV','mto-csv'),mtoFull=btn(d,'Download MTO JSON','mto-json');
 host.replaceChildren(elem(d,'h4','Typical structural detail groups'),elem(d,'p','Source drawing templates only. Edits are staged and remain provisional; no structural releases, supports or results are changed.','muted'),labels,editor,review,apply,img,details,detailReceipt,status,elem(d,'h4','Source material take-off'),densityLabel,summary,mtoSave,mtoFull);
 let source=null,groups=[],staged=null,fields=[],url=null,detailData=null,mto=null;
 function clearStage(){staged=null;apply.disabled=true;}
 function clearImg(){if(url)URL.revokeObjectURL(url);url=null;img.hidden=true;img.removeAttribute('src')}
 function preview(doc,only=null){clearImg();detailData=buildStructuralDetailSheet(doc,{templateId:only});url=URL.createObjectURL(new Blob([detailData.svg],{type:'image/svg+xml'}));img.src=url;img.hidden=false;}
 function updateMto(){
  mto=null;if(!source){summary.textContent='No source MTO.';mtoSave.disabled=mtoFull.disabled=true;return;}
  const v=density.value.trim()===''?null:density.valueAsNumber;
  try{mto=buildStructuralTakeoff(source,{densityKgM3:v});const s=mto.summary;
   summary.textContent=`${s.physicalPieces} physical pieces; ${f(s.knownCutMm/1000)} m known gross cut; ${f(s.knownRolledGrossKg)} kg rolled; ${s.steelPlatePieces} known steel plate pieces; ${s.unresolvedMaterialPieces??0} unresolved material pieces; ${f(s.knownSteelPlateGrossKgEstimate)} kg estimated plates; gross steel subtotal ${f(s.grossSteelSubtotalEstimate)} kg; ${s.knownBoltCount} bolts; ${f(s.knownDeclaredLinearWeldMm/1000)} m declared seam. ${mto.holds.length} quantity holds; not procurement.`;mtoSave.disabled=mtoFull.disabled=false;
  }catch(e){summary.textContent=e.message;mtoSave.disabled=mtoFull.disabled=true;}
 }
 function field(group,id,row,name,label){
  if(!Object.hasOwn(row,name)||typeof row[name]!=='number')return;
  const l=elem(d,'label',label+' ');const input=d.createElement('input');input.type='number';input.step='any';input.value=String(row[name]);input.dataset.templateField=name;input.dataset.templateRow=id;input.dataset.templateGroup=group;input.oninput=clearStage;l.append(input);editor.append(l);fields.push({group,id,name,input,old:row[name]});
 }
 function selected(){
  clearStage();fields=[];editor.replaceChildren();const g=groups.find(x=>x.template.templateId===select.value);if(!g){review.disabled=true;clearImg();return;}
  review.disabled=false;const t=g.template;editor.append(elem(d,'p',`${g.instances.length} structural instances; ${t.detailRef} ${t.family}. Group edit affects every linked instance. Review before apply.`,'muted'));
  for(const p of t.parts??[]){if(!['BASE_PLATE','RECT_PLATE','GROUT_PAD'].includes(p.shape))continue;editor.append(elem(d,'h5',p.partKey));for(const [name,label] of [['lengthXjMm','Length Xj (mm)'],['widthYjMm','Width Yj (mm)'],['heightZjMm','Height Zj (mm)'],['thicknessMm','Thickness (mm)']])field('parts',p.partKey,p,name,label)}
  for(const b of t.boltGroups??[]){editor.append(elem(d,'h5',b.groupKey));for(const [name,label] of [['diameterMm','Bolt diameter (mm)'],['holeDiameterMm','Hole diameter (mm)'],['rows','Rows'],['cols','Columns'],['pitchZjMm','Pitch Zj (mm)'],['gaugeXjMm','Gauge Xj (mm)'],['gaugeYjMm','Gauge Yj (mm)']])field('boltGroups',b.groupKey,b,name,label)}
  for(const w of t.welds??[])field('welds',w.weldKey,w,'legMm','Weld leg (mm)');
  preview(source,t.templateId);status.textContent='Source typical geometry; not current design. No solver mechanics have been applied.';
 }
 function setSource(doc){
   source=doc;groups=[];select.replaceChildren();clearStage();fields=[];editor.replaceChildren();clearImg();detailData=null;
   if(doc)try{groups=structuralTemplateGroups(doc)}catch(e){status.textContent=e.message;}
   for(const g of groups){const o=elem(d,'option',`${g.template.detailRef} · ${g.instances.length} instances · ${g.template.family}`);o.value=g.template.templateId;select.append(o);}
   review.disabled=details.disabled=detailReceipt.disabled=!groups.length;select.disabled=!groups.length;
   if(groups.length)selected();else status.textContent='No supported structural template groups in this source.';
   updateMto();
 }
 select.onchange=selected;density.oninput=updateMto;
 review.onclick=()=>{clearStage();if(!source||!select.value)return;const patch={parts:{},boltGroups:{},welds:{}};
   try{let changes=0;for(const r of fields){if(r.input.value.trim()===''||!Number.isFinite(r.input.valueAsNumber))throw Error('Enter explicit numeric values');let n=r.input.valueAsNumber;if(n===r.old)continue;changes++;(patch[r.group][r.id]??={})[r.name]=n;}
   if(!changes)throw Error('No changed fields to preview');staged=stageTypicalTemplateEdit(source,select.value,patch);preview(staged.document,select.value);status.textContent=`Staged ${changes} parameter changes across ${staged.instanceCount} instances; new ${staged.holdId}. ${staged.warnings.join('; ')}`;apply.disabled=false;
   }catch(e){status.textContent=e.message;}
 };
 apply.onclick=()=>{if(!staged||!source)return;const draft=staged.document;clearStage();onApply?.(draft);};
 details.onclick=()=>{if(source&&groups.length)dl(d,'structural-typical-details-DRAFT.svg',buildStructuralDetailSheet(source).svg,'image/svg+xml')};
 detailReceipt.onclick=()=>{if(source&&groups.length)dl(d,'structural-typical-details-receipt.json',JSON.stringify(buildStructuralDetailSheet(source).receipt,null,2),'application/json')};
 mtoSave.onclick=()=>{if(mto)dl(d,'structural-source-MTO-DRAFT.csv',sourceMtoCSV(mto),'text/csv')};
 mtoFull.onclick=()=>{if(mto)dl(d,'structural-source-MTO-DRAFT.json',JSON.stringify(mto,null,2),'application/json')};
 setSource(null);return {setSource,getDensity:()=>density.value.trim()===''?null:density.valueAsNumber};
}
