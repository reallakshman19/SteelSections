// Versioned handover package. The model remains ordinary editable UXML.
// Result attachments are historical and only individually verified/decoded
// when requested; no attachment is loaded as active solver output.
import {parseStructuralXml,writeStructuralXml,V21} from './structural-xml.mjs';
import {buildUxmlZip,openUxmlZip,readUxmlContainer,sha256Bytes,asBytes,TRANSPORT_LIMITS} from './uxml-transport.mjs';
import {buildSourceGA} from './structural-ga.mjs';
import {buildStructuralTakeoff,buildStructuralDetailSheet,sourceMtoCSV} from './structural-details.mjs';
import {buildSteelHandover,steelFramingPlanSVG,steelDeclaredDetailsSVG} from './structural-steel.mjs';
import {buildCivilQuantities,civilQuantityCSV,declaredConnectionCSV} from './structural-quantity.mjs';
import {restoreWorkbenchRichUxml} from './workbench-exchange.mjs';
import {engineeringDigest} from './engineering-result-metadata.mjs';
const analysisCarrier='steelSectionsAnalysisExchange',memberCarrier='steelSectionsPhysicalMember';
const json=x=>JSON.stringify(x);
const validDensity=x=>x==null||typeof x==='number'&&Number.isFinite(x)&&x>0;
const entry=(path,role,mediaType,label,bytes)=>({path,role,mediaType,label,bytes});
const j=(path,role,label,value)=>entry(path,role,'application/json',label,json(value));
const xml=(path,role,label,value)=>entry(path,role,'application/xml',label,writeStructuralXml(value,{compactAttributes:true}));
const sv=(path,label,value)=>entry(path,'drawing','image/svg+xml',label,value);
const csv=(path,label,value)=>entry(path,'mto','text/csv',label,value);
function addDrawingFiles(entries,source,{density=null,ga=null,includeNative=false}={}){
 const coverage={ga:'NOT_AVAILABLE',details:'NOT_AVAILABLE',mto:'NOT_AVAILABLE',densityKgM3:density};
 if(!validDensity(density))throw Error('Explicit positive plate density required or leave it blank');
 if(ga){entries.push(sv('drawings/general-arrangement.svg','Provisional general arrangement',ga));coverage.ga='INCLUDED';if(source?.Components?.length<=500)try{entries.push(j('drawings/ga-index.json','receipt','Source GA view coverage and geometry identity',buildSourceGA(source).receipt));}catch(e){coverage.gaIndex='HELD: '+e.message;}}
 else if(source?.Components?.length<=500){try{const g=buildSourceGA(source);entries.push(sv('drawings/general-arrangement.svg','Provisional general arrangement',g.svg),j('drawings/ga-index.json','receipt','Source GA view coverage and geometry identity',g.receipt));coverage.ga='INCLUDED'}catch(e){coverage.ga='HELD: '+e.message}}
 else coverage.ga='PRESENTATION_BUDGET_WITHHELD';
 if(source?.schemaVersion===V21){
   if(includeNative)entries.push(xml('drawings/native-v21.uxml','drawing','Matched native drawing contract',source));
   try{const d=buildStructuralDetailSheet(source);if(d.receipt.details.length){entries.push(sv('drawings/connections.svg','All numbered structural connection sheets',d.svg),j('drawings/detail-index.json','receipt','Structural detail sheet index',d.receipt));coverage.details='INCLUDED'}}catch(e){coverage.details='HELD: '+e.message}
   try{const m=buildStructuralTakeoff(source,{densityKgM3:density??null});entries.push(csv('mto/source-items.csv','Provisional source item quantities',sourceMtoCSV(m)),j('mto/source-receipt.json','mto','Source MTO quantities and holds',m));coverage.mto='INCLUDED_PROVISIONAL'}catch(e){coverage.mto='HELD: '+e.message}
 }
 return coverage;
}
// Keep the authoritative model even if a presentation/result supplement
// exceeds the bounded package budget. Withheld attachment paths stay explicit.
function selectOptionalEntries(entries,modelBytes,limits=TRANSPORT_LIMITS){
 const budget=Math.min(limits.expandedBytes,limits.archiveBytes)-limits.manifestBytes-1024*1024;
 let total=asBytes(modelBytes).length;const accepted=[],withheld=[];
 for(const e of entries){
   const bytes=asBytes(e.bytes);
   if(bytes.length>limits.entryBytes||accepted.length>=limits.entries-2||total+bytes.length>budget){withheld.push({path:e.path,role:e.role,bytes:bytes.length,reason:'OPTIONAL_ATTACHMENT_BUDGET'});continue;}
   accepted.push({...e,bytes});total+=bytes.length;
 }
 return {accepted,withheld};
}
function markDrawingWithheld(coverage,withheld){
 for(const r of withheld){if(r.path==='drawings/general-arrangement.svg'||r.path==='drawings/ga-index.json')coverage.ga='OPTIONAL_ATTACHMENT_BUDGET';if(r.path==='drawings/analytical-level-ga.svg')coverage.currentPlan='OPTIONAL_ATTACHMENT_BUDGET';if(r.path==='drawings/declared-connections.svg'||r.path.startsWith('mto/declared-connection'))coverage.currentDetails='PARTIAL_ATTACHMENT_BUDGET';if(r.path.startsWith('mto/civil-'))coverage.civilMto='PARTIAL_ATTACHMENT_BUDGET';if(r.path==='drawings/connections.svg'||r.path==='drawings/detail-index.json')coverage.details='PARTIAL_ATTACHMENT_BUDGET';if(r.path.startsWith('mto/'))coverage.mto='PARTIAL_ATTACHMENT_BUDGET';}
}
const resultFields={clauseRegistry:['clauses','Code-clause results'],componentDesign:['components','Component design results'],physicalSpanServiceability:['serviceability','Physical-span serviceability'],civilHandover:['civil','Signed civil handover'],nodeDisplacements:['node-displacements','Nodal displacements'],coupledSleeperStudies:['coupled-sleeper','Coupled sleeper, contact and resistance receipts'],engineeringRecords:['engineering-records','Native result fields and exact scoped engineering records'],independentStudies:['independent-studies','Independent modal (unsigned), shell and analytical study receipts'],steelHandover:['steel','Signed steel handover and explicit holds']};
async function detachResultRecords(doc,entries){
 const header=doc.Header[analysisCarrier],run=header.run,locations=[];
 if(!run||typeof run!=='object')throw Error('Current analysis metadata missing');
 for(const [field,[slug,label]] of Object.entries(resultFields)){
  if(Object.hasOwn(run,field)){const path='analysis/'+slug+'.json';entries.push(j(path,'analysis',label,run[field]));locations.push({field,path,semanticSha256:await engineeringDigest(run[field])});delete run[field];}
 }
 // Chunk whole physical-member records, not arbitrary JSON byte fragments.
 // Chunk size is a target; large individual records remain intact.
 const encoder=new TextEncoder(),blocks=[],current=[];let size=0;const flush=()=>{if(!current.length)return;const path='analysis/member-results/part-'+String(blocks.length+1).padStart(4,'0')+'.json';const rows=current.splice(0);entries.push(j(path,'analysis','Physical member results '+(blocks.length+1),rows));blocks.push({path,members:rows.length});size=0};
 for(const c of doc.Components){const x=c.derived?.[memberCarrier];if(x&&Object.hasOwn(x,'memberResults')){
   const row={componentId:c.id,physicalMemberKey:x.physicalMemberKey,memberIds:x.sourceSegments.map(s=>s.id),memberResults:x.memberResults,resultState:x.resultState};const n=encoder.encode(json(row)).length;
   if(current.length&&(current.length>=64||size+n>1024*1024))flush();current.push(row);size+=n;delete x.memberResults;x.resultAttachment='PACKAGE_INDEX';}}
 flush();
 for(const block of blocks){const row=entries.find(e=>e.path===block.path);block.semanticSha256=await engineeringDigest(JSON.parse(row.bytes));}
 if(['CURRENT_SOURCE_BOUND','SOURCE_RESULT_CONTRACT_UNVERIFIED'].includes(run.state)){entries.push(j('analysis/run.json','analysis','Analysis method and current-run provenance at export',run));locations.push({field:'runMetadata',path:'analysis/run.json',semanticSha256:await engineeringDigest(run)});}
 header.packageResults={version:'steel-sections/analysis-attachments-v1',state:run.state==='CURRENT_SOURCE_BOUND'?'HISTORICAL_ATTACHMENTS_AT_IMPORT':run.state==='SOURCE_RESULT_CONTRACT_UNVERIFIED'?'HISTORICAL_UNVERIFIED_SOURCE_ATTACHMENTS':'NO_CURRENT_SOLVE',fields:locations,memberBlocks:blocks,coverage:header.coverage,historyPolicy:'Never restore active solver results; verify attachments on demand.'};
 return header.packageResults;
}
export async function buildCurrentHandover({modelXml,nativeXml=null,ga=null,density=null}){
 const doc=parseStructuralXml(modelXml);if(!doc.Header?.[analysisCarrier])throw Error('Native workbench rich input carrier required');
 const entries=[],coverage=await detachResultRecords(doc,entries),h=doc.Header[analysisCarrier];
 // Quantity rows from the actual analytical workbench, separate from source MTO.
 entries.push(j('mto/analytical-quantity-schedule.json','mto','Analytical workpoint quantities; not cut or procurement',h.quantitySchedule??[]));
 let drawing=null;
 if(nativeXml){drawing=parseStructuralXml(nativeXml);const ext=drawing.Header?.steelSectionsCurrentAnalysis;
   // The native drawing companion references the same package results rather
   // than duplicating them; exact source geometry and original holds remain.
   if(ext){for(const field of Object.keys(resultFields))if(ext.run)delete ext.run[field];for(const p of ext.physicalMapping??[])delete p.memberResults;ext.packageResults=coverage;ext.compatibility='Companion model.uxml supplies exact editable inputs; optional package result blocks are historical.';}}
 const drawingCoverage=addDrawingFiles(entries,drawing??doc,{density,ga,includeNative:!!drawing});
 const recoveredInput=await restoreWorkbenchRichUxml(doc);
 if(recoveredInput.state==='EXACT_INPUT_RESTORED'){
   const m=recoveredInput.model;
   // Separate actual canonical geometry package attachments; source v2.1 drawing
   // and its MTO remain independent and must never be summed with these records.
   if(m.members.length<=500){try{
    const sections=(h.sectionDefinitions??[]).map(s=>s.properties).filter(Boolean),steel=buildSteelHandover(m,sections,null,{maxActionRows:0,modelDigest:h.inputModelDigest,detailDensityKgM3:density??null});
    entries.push(sv('drawings/analytical-level-ga.svg','Analytical level GA (current workpoints, not fabrication)',steelFramingPlanSVG(steel)),
      j('mto/declared-connection-receipt.json','mto','Current declared connection quantities; separate from source MTO',steel.declaredDetails),
      csv('mto/declared-connection-items.csv','Current declared connection quantities',declaredConnectionCSV(steel.declaredDetails)));
    if(steel.declaredDetails.details.length)entries.push(sv('drawings/declared-connections.svg','Actual declared planar connection detail sheets',steelDeclaredDetailsSVG(steel)));
    drawingCoverage.currentPlan='INCLUDED_PROVISIONAL';drawingCoverage.currentDetails=steel.declaredDetails.omitted?'PARTIAL_PRESENTATION_BUDGET':'INCLUDED_DECLARATIONS_AND_HOLDS';
   }catch(e){drawingCoverage.currentPlan=drawingCoverage.currentDetails='HELD: '+e.message}}
   else drawingCoverage.currentPlan=drawingCoverage.currentDetails='PRESENTATION_BUDGET_WITHHELD';
   try{const civil=buildCivilQuantities(m);entries.push(j('mto/civil-receipt.json','mto','Declared frame concrete / separate trench quantities',civil),csv('mto/civil-items.csv','Declared civil gross quantities and holds',civilQuantityCSV(civil)));drawingCoverage.civilMto='INCLUDED_PROVISIONAL'}catch(e){drawingCoverage.civilMto='HELD: '+e.message}
 }
 let model=writeStructuralXml(doc,{compactAttributes:true}),selection=selectOptionalEntries(entries,model);
 if(selection.withheld.length){markDrawingWithheld(drawingCoverage,selection.withheld);const omitted=new Set(selection.withheld.map(x=>x.path));coverage.fields=coverage.fields.filter(x=>!omitted.has(x.path));coverage.memberBlocks=coverage.memberBlocks.filter(x=>!omitted.has(x.path));coverage.withheldEntries=selection.withheld.map(x=>({...x,field:coverage.fields.find(f=>f.path===x.path)?.field??Object.entries(resultFields).find(([,v])=>'analysis/'+v[0]+'.json'===x.path)?.[0]??null}));model=writeStructuralXml(doc,{compactAttributes:true});}
 const recovered=await restoreWorkbenchRichUxml(parseStructuralXml(model));
 if(recovered.state!=='EXACT_INPUT_RESTORED'||recovered.historicalIntegrity?.state==='HISTORICAL_METADATA_INCONSISTENT')throw Error('Package model self-check failed: '+recovered.state);
 selection.accepted.unshift(entry('model.uxml','model','application/xml','Editable analytical workbench input model',model));
 const archive=await buildUxmlZip(selection.accepted,{scope:'CURRENT_WORKBENCH_INPUT_HANDOVER',inputModelDigest:h.inputModelDigest,geometryDigest:h.geometryDigest,sourceAnalysisState:h.run.state,results:coverage,drawingCoverage,withheldEntries:selection.withheld,modelSha256:await sha256Bytes(model),authority:'DRAFT_NOT_FOR_CONSTRUCTION',resultHistoryPolicy:'Results are historical; local solve required.'});
 // Verify the model on every generated package. Optional files have immutable
 // hashes in the manifest and are independently verified upon opening.
 const reopened=await readUxmlContainer(archive.bytes);if(reopened.text!==model)throw Error('Package model byte recovery failed');
 return {...archive,modelXml:model};
}
export async function buildSourceHandover({sourceXml,compatibleXml=null,ga=null,density=null}){
 const doc=parseStructuralXml(sourceXml),entries=[];
 if(compatibleXml)entries.push(entry('drawings/compatible-v1.uxml','drawing','application/xml','Editable compatible v1 source',compatibleXml));
 const drawingCoverage=addDrawingFiles(entries,doc,{density,ga});
 const selection=selectOptionalEntries(entries,sourceXml);markDrawingWithheld(drawingCoverage,selection.withheld);selection.accepted.unshift(entry('model.uxml','model','application/xml','Original structural source drawing model',sourceXml));
 const archive=await buildUxmlZip(selection.accepted,{scope:'SOURCE_DRAWING_HANDOVER',sourceAnalysisState:'EXTERNAL_UNVERIFIED_OR_NOT_RUN',drawingCoverage,withheldEntries:selection.withheld,modelSha256:await sha256Bytes(sourceXml),authority:'DRAFT_NOT_FOR_CONSTRUCTION',resultHistoryPolicy:'Imported data never becomes solver results.'});
 const reopened=await readUxmlContainer(archive.bytes);if(reopened.text!==sourceXml)throw Error('Source package model byte recovery failed');
 return archive;
}
export async function readHandoverAttachment(input,path){
 const pkg=await openUxmlZip(input);if(path===pkg.manifest.model)throw Error('Use model import or plain XML download');
 const item=pkg.manifest.entries.find(x=>x.path===path);if(!item)throw Error('Attachment not listed');
 const bytes=await pkg.readEntry(path);let semanticVerification='NOT_APPLICABLE_OR_LEGACY';
 if(item.role==='analysis'){const modelBytes=await pkg.readEntry(pkg.manifest.model),doc=parseStructuralXml(new TextDecoder().decode(modelBytes)),index=doc.Header?.[analysisCarrier]?.packageResults;const expected=[...(index?.fields??[]),...(index?.memberBlocks??[])].find(row=>row.path===path)?.semanticSha256;
   if(expected){let value;try{value=JSON.parse(new TextDecoder().decode(bytes));}catch{throw Error('Historical attachment JSON not valid');}if(await engineeringDigest(value)!==expected)throw Error('Historical attachment semantic digest differs from source-bound model index');semanticVerification='MODEL_INDEX_SEMANTIC_SHA256_VERIFIED';}
 }
 return {bytes,item,verification:'SHA256_VERIFIED_HISTORICAL_ATTACHMENT',semanticVerification};
}
