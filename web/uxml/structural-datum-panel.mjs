// Drafting labels/datum are editable independently of the structural axes.
// No coordinate translation, model support or actual elevation is guessed.
import {V21} from './structural-xml.mjs';
import {inspectStructuralDocument} from './structural-contract.mjs';
import {buildSourceGA} from './structural-ga.mjs';
const finite=Number.isFinite;
export function stageDrawingReferenceEdit(source,{xLabels=[],yLabels=[],levelNames=[],datumMeaning,beamReference}){
 if(source?.schemaVersion!==V21||!inspectStructuralDocument(source).geometryValid)throw Error('Valid native v2.1 drawing required');
 const d=structuredClone(source),g=d.GridSystem,datum=d.Header.datumContract;let changed=0;
 const relabel=(rows,names)=>{if(names.length!==rows.length)throw Error('Grid count changed');const map=new Map(),seen=new Set();for(let i=0;i<rows.length;i++){const n=String(names[i]).trim();if(!n||n.length>40||seen.has(n))throw Error('Grid labels must be unique and nonblank within each axis');seen.add(n);map.set(rows[i].label,n);if(n!==rows[i].label){rows[i].label=n;changed++;}}return map};
 const x=relabel(g.xGrids,xLabels),y=relabel(g.yGrids,yLabels);
 if(levelNames.length!==g.levels.length)throw Error('Level count changed');
 for(let i=0;i<g.levels.length;i++){const s=String(levelNames[i]).trim();if(!s||s.length>100)throw Error('Level name must be supplied');if(s!==g.levels[i].name){g.levels[i].name=s;changed++;}}
 for(const sheet of d.DrawingContract?.sheets??[])for(const v of sheet.views??[])if(v.kind==='ELEVATION'&&v.gridLabel){const axis=v.planeAxis??(Math.abs(v.lookDir?.[1]??0)>=Math.abs(v.lookDir?.[0]??0)?'Y':'X'),map=axis==='Y'?y:x;if(map.has(v.gridLabel))v.gridLabel=map.get(v.gridLabel);}
 if(!['UNDERSIDE_BASE_PLATE','TOP_OF_GROUT','TOP_OF_CONCRETE','UNVERIFIED_LOCAL_ZERO'].includes(datumMeaning)||!['CENTROID','TOP_OF_STEEL'].includes(beamReference))throw Error('Select explicit datum and elevation basis');
 if(datum.zZeroMeaning!==datumMeaning||datum.beamElevationReference!==beamReference){changed++;datum.zZeroMeaning=datumMeaning;datum.beamElevationReference=beamReference;datum.status='ASSUMED_HOLD';let i=1;while(d.HoldLedger.some(h=>h.holdId==='H-DATUM-'+i))i++;const id='H-DATUM-'+i;
  const p=d.Anchors.find(a=>a.point&&[a.point.x,a.point.y,a.point.z].every(finite))?.point;
  if(!p)throw Error('No actual source anchor for datum hold');
  d.HoldLedger.push({holdId:id,category:'PLANT_DATUM',status:'OPEN_HOLD',skipAllowed:true,uiFieldKey:'reviewDrawingDatum',uiControlType:'SELECT',uiOptions:['REVIEW_REQUIRED'],defaultApplied:'REVIEW_REQUIRED',affectedEntityIds:d.Components.map(c=>c.id),cloudAnchorMm:structuredClone(p),description:'Drawing datum interpretation edited. No coordinate transform or TOS recalculation applied. Confirm survey and physical elevations before publication.'});}
 if(!changed)throw Error('No drawing reference changes');
 if(d.Header.steelSectionsCurrentAnalysis){d.Header.steelSectionsCurrentAnalysis.sourceDrawingAuthority='DRAWING_REFERENCE_EDIT_REVIEW_REQUIRED';}
 return {document:d,changed,ga:buildSourceGA(d)};
}
const el=(d,t,s)=>{const x=d.createElement(t);if(s!==undefined)x.textContent=s;return x};
export function mountDrawingReferenceEditor(host,{onApply}){
 const d=host.ownerDocument,fields=el(d,'div'),status=el(d,'p','Load native source drawing.');status.dataset.uxmlDatum='status';status.setAttribute('role','status');
 const mk=(s,k)=>{const b=el(d,'button',s);b.type='button';b.dataset.uxmlDatum=k;return b};
 const stage=mk('Preview grid/datum labels','stage'),apply=mk('Apply source drawing labels','apply'),img=el(d,'img');img.style.width='100%';img.alt='Staged GA drawing preview';img.hidden=true;
 host.replaceChildren(el(d,'p','Drawing labels only; source XYZ and analytical model remain unchanged. Datum interpretation changes open a review hold.'),fields,stage,apply,status,img);
 let source=null,pending=null,rowInputs=[],choices={},url=null;
 function clear(){pending=null;apply.disabled=true;if(url)URL.revokeObjectURL(url);url=null;img.hidden=true;}
 function textField(label,value,key){let l=el(d,'label',label+' '),i=el(d,'input');i.value=value;i.dataset.uxmlDatum=key;l.append(i);fields.append(l);return i}
 function select(label,values,value,key){let l=el(d,'label',label+' '),s=el(d,'select');s.dataset.uxmlDatum=key;for(const v of values){let o=el(d,'option',v);o.value=v;s.append(o)}s.value=value;l.append(s);fields.append(l);return s}
 function setSource(doc){source=doc;clear();fields.replaceChildren();stage.disabled=!doc?.GridSystem;rowInputs=[];if(stage.disabled){status.textContent='No native drawing contract.';return;}
  const g=doc.GridSystem;rowInputs=[g.xGrids.map((r,i)=>textField('X grid @ '+r.coordMm+' mm',r.label,'x-'+i)),g.yGrids.map((r,i)=>textField('Y grid @ '+r.coordMm+' mm',r.label,'y-'+i)),g.levels.map((r,i)=>textField('Level @ '+r.nominalZMm+' mm',r.name,'level-'+i))];
  choices.datum=select('Z zero meaning',['UNDERSIDE_BASE_PLATE','TOP_OF_GROUT','TOP_OF_CONCRETE','UNVERIFIED_LOCAL_ZERO'],doc.Header.datumContract.zZeroMeaning,'meaning');
  choices.beam=select('Beam level reference',['CENTROID','TOP_OF_STEEL'],doc.Header.datumContract.beamElevationReference,'reference');status.textContent='Source drawing reference review.';
 }
 stage.onclick=()=>{clear();try{const [xLabels,yLabels,levelNames]=rowInputs.map(a=>a.map(i=>i.value));pending=stageDrawingReferenceEdit(source,{xLabels,yLabels,levelNames,datumMeaning:choices.datum.value,beamReference:choices.beam.value});url=URL.createObjectURL(new Blob([pending.ga.svg],{type:'image/svg+xml'}));img.src=url;img.hidden=false;status.textContent=pending.changed+' drawing reference changes; no structural coordinate changes.';apply.disabled=false;}catch(e){status.textContent=e.message}};
 apply.onclick=()=>{if(!pending)return;const doc=pending.document;clear();onApply(doc)};
 setSource(null);return {setSource};
}
