// Drawing-source template geometry and take-off, independent of solver capacity.
// No source default is promoted to qualified connection geometry or design.
import {V21} from './structural-xml.mjs';
import {inspectStructuralDocument,structuralScope} from './structural-contract.mjs';
const finite=x=>typeof x==='number'&&Number.isFinite(x);
const pos=x=>finite(x)&&x>0;
const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const arr=x=>Array.isArray(x)?x:[];
const clone=x=>structuredClone(x);
const fail=m=>{throw Error('Structural template: '+m)};
const text=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'})[c]);
const partKey='RECT_PLATE';
const dimensions=['thicknessMm','lengthXjMm','heightZjMm','widthYjMm'];
const boltnums=['diameterMm','holeDiameterMm','rows','cols','firstBoltXjMm','centerZjMm','pitchZjMm','gaugeXjMm','gaugeYjMm','minEdgeEndMm'];
function maps(doc){
 if(doc.schemaVersion!==V21)fail('native v2.1 drawing records required');
 const v=inspectStructuralDocument(doc);if(!v.geometryValid)fail('source graph has invalid geometry/references');
 const members=new Map(doc.Components.map(x=>[x.id,x])),templates=new Map(doc.ConnectionTemplates.map(x=>[x.templateId,x]));
 return {v,members,templates};
}
export function structuralTemplateGroups(doc){
 const {members,templates}=maps(doc);
 const connections=doc.Connections.filter(c=>structuralScope(members.get(c.supportedComponentId))==='STEEL');
 const supports=doc.Supports.filter(c=>structuralScope(members.get(c.componentId))==='STEEL');
 const out=new Map();
 for(const i of [...connections,...supports]){
   if(!out.has(i.templateId))out.set(i.templateId,{template:templates.get(i.templateId),instances:[],connectionCount:0,supportCount:0});
   const g=out.get(i.templateId);g.instances.push(i);if(i.supportedComponentId)g.connectionCount++;else g.supportCount++;
 }
 return [...out.values()];
}
// Preview only fields whose coordinate interpretation is established by source.
// Unknown override records are retained but excluded from automatically calculated quantities.
export function stageTypicalTemplateEdit(doc,templateId,{parts={},boltGroups={},welds={}}={}){
 const g=structuralTemplateGroups(doc).find(x=>x.template.templateId===templateId);if(!g)fail('exact structural template group not found');
 const d=clone(doc),t=d.ConnectionTemplates.find(x=>x.templateId===templateId),warnings=[];
 const update=(rows,patches,key,fields,kind)=>{
   if(!obj(patches))fail('invalid '+kind+' patch');
   for(const [k,patch] of Object.entries(patches)){
     const r=rows.find(v=>v[key]===k);if(!r||!obj(patch))fail('unknown '+kind+' '+k);
     for(const [field,value] of Object.entries(patch)){
       if(!fields.includes(field)||!Object.hasOwn(r,field))fail('unrepresented field '+kind+'.'+field);
       if(!finite(value))fail('explicit finite value needed '+field);
       if(['rows','cols'].includes(field)&&(!Number.isInteger(value)||value<1||value>200))fail('bolt count parameter must be positive integer ≤200');
       if((dimensions.includes(field)||['legMm','diameterMm','holeDiameterMm'].includes(field))&&value<=0)fail(field+' must be positive');
       if(['pitchZjMm','gaugeXjMm','gaugeYjMm','minEdgeEndMm'].includes(field)&&value<0)fail(field+' must be nonnegative');
       r[field]=value;
     }
   }
 };
 update(t.parts,parts,'partKey',dimensions,'part');update(t.boltGroups,boltGroups,'groupKey',boltnums,'bolt group');update(t.welds,welds,'weldKey',['legMm'],'weld');
 for(const b of t.boltGroups){
   if(!Number.isInteger(b.rows)||!Number.isInteger(b.cols)||b.rows<1||b.cols<1||b.rows*b.cols>200)fail('invalid bolt pattern size');
   if(b.holeDiameterMm<b.diameterMm)fail('hole diameter smaller than bolt');
   if(t.family!=='PINNED_BASE_PLATE'&&t.family!=='MOMENT_BASE_PLATE'&&b.rows>1&&!(b.pitchZjMm>0))fail('multi-row web group needs positive pitch');
   if(b.cols>1&&!(b.gaugeXjMm>0||b.gaugeYjMm>0))fail('multi-column group needs positive gauge');
   const plate=t.parts.find(p=>p.shape===partKey);
   if(plate&&finite(plate.originLocalMm?.xj)&&finite(plate.originLocalMm?.zj)){
     const xmin=plate.originLocalMm.xj,xmax=xmin+plate.lengthXjMm,zmin=plate.originLocalMm.zj-plate.heightZjMm/2,zmax=plate.originLocalMm.zj+plate.heightZjMm/2;
     const clearance=b.holeDiameterMm/2;
     for(let i=0;i<b.cols;i++)for(let j=0;j<b.rows;j++){
       const x=b.firstBoltXjMm+i*(b.gaugeXjMm??0),z=b.centerZjMm+(j-(b.rows-1)/2)*(b.pitchZjMm??0);
       if(!finite(x)||!finite(z)||x-clearance<xmin||x+clearance>xmax||z-clearance<zmin||z+clearance>zmax)fail('bolt hole outside declared candidate fin plate');
       if(finite(b.minEdgeEndMm)&&Math.min(x-xmin,xmax-x,z-zmin,zmax-z)+1e-8<b.minEdgeEndMm)warnings.push('Declared edge-distance target not met on '+b.groupKey+'; capacity not established');
     }
   }else{
     const bp=t.parts.find(p=>p.shape==='BASE_PLATE');
     if(bp&&pos(bp.lengthXjMm)&&pos(bp.widthYjMm)&&finite(b.firstBoltXjMm)&&finite(b.gaugeXjMm)&&finite(b.gaugeYjMm)){
       for(let i=0;i<b.cols;i++)for(let j=0;j<b.rows;j++){
         const x=b.firstBoltXjMm+i*b.gaugeXjMm,y=(j-(b.rows-1)/2)*b.gaugeYjMm,r=b.holeDiameterMm/2;
         if(Math.abs(x)+r>bp.lengthXjMm/2||Math.abs(y)+r>bp.widthYjMm/2)fail('anchor hole outside declared baseplate');
       }
     }
     warnings.push('Explicit bolt-pattern plane / base profile perimeter requires review');
   }
 }
 // Preserve original historical forces and any source instance overrides; changing
 // a template does not apply model restraints or silently accept geometry.
 const prior=d.ConnectionTemplates.find(x=>x.templateId===templateId);
 const ids=g.instances.map(v=>v.id);
 for(const rec of [...d.Connections,...d.Supports]){
   if(!ids.includes(rec.id))continue;
   rec.status='PROVISIONAL_DEFAULT_HOLD';
   if(rec.authorityLevel==='SHOP_EXACT')rec.authorityLevel='TYPICAL_STANDARD';
 }
 const point=g.instances[0].jointLocalFrame?.originMm??g.instances[0].anchorPointMm??{x:0,y:0,z:0};
 let index=1;while(d.HoldLedger.some(x=>x.holdId===`H-TEMPLATE-${index}`))index++;
 const holdId=`H-TEMPLATE-${index}`;d.HoldLedger.push({holdId,category:'CONNECTION_INTENT',status:'OPEN_HOLD',skipAllowed:true,uiFieldKey:'reviewTypicalTemplate',uiControlType:'TEXT',uiOptions:['REVIEW_REQUIRED'],defaultApplied:'REVIEW_REQUIRED',affectedEntityIds:ids,cloudAnchorMm:point,description:'Typed typical template edited; confirm candidate fit, source force/capacity and fabrication authority before release.'});
 for(const rec of [...d.Connections,...d.Supports])if(ids.includes(rec.id))rec.holdIds=[...new Set([...arr(rec.holdIds),holdId])];
 return {document:d,template:prior,instanceCount:ids.length,affectedIds:ids,warnings:[...new Set(warnings)],holdId,designStatus:'NOT_EVALUATED',geometryStatus:'PROVISIONAL'};
}
// Exact material-family identity, not a strength or fabrication certification.
// Canonical names in the existing materials catalogue and US code basis are
// supported. Explicit aliases are deliberately finite (no prefix matching).
const materialFamilies=new Map([
 ['S275',['S275','STEEL','data/materials_catalog.json#BS5950_BS8110_LEGACY/steel_grades/S275']],
 ['S355',['S355','STEEL','data/materials_catalog.json#BS5950_BS8110_LEGACY/steel_grades/S355']],
 ['GRADE 50',['Grade 50','STEEL','data/materials_catalog.json#BS5950_BS8110_LEGACY/steel_grades/Grade 50']],
 ['ASTM A36',['ASTM A36','STEEL','data/materials_catalog.json#AISC360_ACI318_GULF/steel_grades/ASTM A36']],
 ['A36',['ASTM A36','STEEL','explicit alias of ASTM A36 in materials catalogue']],
 ['ASTM A992',['ASTM A992','STEEL','data/materials_catalog.json#AISC360_ACI318_GULF/steel_grades/ASTM A992']],
 ['A992',['ASTM A992','STEEL','explicit alias of ASTM A992 in materials catalogue']],
 ['ASTM A572 GR.50',['ASTM A572 Gr.50','STEEL','core/us_code_basis.py#GRADES']],
 ['A572 GR.50',['ASTM A572 Gr.50','STEEL','explicit alias of core/us_code_basis.py#GRADES']],
 ['ASTM A500 GR.B',['ASTM A500 Gr.B','STEEL','data/materials_catalog.json#AISC360_ACI318_GULF/steel_grades/ASTM A500 Gr.B']],
 ['ASTM A500 GR.C',['ASTM A500 Gr.C','STEEL','core/us_code_basis.py#GRADES']],
 ['NON_SHRINK_GROUT',['NON_SHRINK_GROUT','NON_STEEL','explicit source grout material identifier']]
]);
function sourceMaterialFamily(material){
 const key=typeof material==='string'?material.trim().replace(/\s+/g,' ').toUpperCase():'';
 const hit=materialFamilies.get(key);
 return hit?{canonicalMaterial:hit[0],materialFamily:hit[1],materialBasis:hit[2]}:{canonicalMaterial:null,materialFamily:'UNRESOLVED',materialBasis:'Exact material identity not represented; review before quantity aggregation'};
}
export function buildStructuralTakeoff(doc,{densityKgM3=null}={}){
 if(densityKgM3!==null&&!pos(densityKgM3))fail('explicit positive density or no plate mass estimate');
 const {v,members}=maps(doc),secs=new Map(doc.SectionCatalog.map(s=>[s.sectionId,s])),groups=structuralTemplateGroups(doc);
 const rolled=[],parts=[],bolts=[],welds=[],holds=[];
 for(const m of v.members){
  const c=members.get(m.id),s=secs.get(m.section),e=c.physicalEnds;
  const cutValid=e&&[e.cutLengthMm,e.workPointLengthMm,e.startSetbackMm,e.endSetbackMm].every(finite)&&e.cutLengthMm>0&&Math.abs(e.workPointLengthMm-m.lengthMm)<1e-6&&Math.abs(e.cutLengthMm-(m.lengthMm-e.startSetbackMm-e.endSetbackMm))<1e-6;
  const kg=cutValid&&pos(s?.massKgPerM)?e.cutLengthMm*s.massKgPerM/1000:null;
  if(kg===null)holds.push({entityId:m.id,reason:'Cut length or catalogue mass unresolved'});
  rolled.push({memberId:m.id,mark:m.mark,section:m.section,material:m.grade,workpointMm:m.lengthMm,workpointEstimateKg:pos(s?.massKgPerM)?m.lengthMm*s.massKgPerM/1000:null,cutMm:cutValid?e.cutLengthMm:null,cutAuthority:cutValid?'EXPLICIT_SOURCE_CUT_NOT_FABRICATION_APPROVAL':'HELD_NO_SOURCE_CUT',massKgPerM:s?.massKgPerM??null,grossCutKg:kg,cope:!!(e?.startCope||e?.endCope),state:'PROVISIONAL_GROSS'});
 }
 for(const g of groups){
  // Unknown override records may change dimensions/counts; do not re-use a typical
  // quantity for them. They remain in source custody and are individually held.
  const accepted=g.instances.filter(c=>c.overrides==null||obj(c.overrides)&&Object.keys(c.overrides).length===0);
  for(const c of g.instances)if(!accepted.includes(c))holds.push({entityId:c.id,reason:'Populated instance override: quantity withheld pending explicit typed mapping'});
  const count=accepted.length;if(!count)continue;
  for(const p of g.template.parts){
   const width=['BASE_PLATE','GROUT_PAD'].includes(p.shape)?p.widthYjMm:p.shape==='RECT_PLATE'?p.heightZjMm:null;
   const volume=[p.lengthXjMm,width,p.thicknessMm].every(pos)?count*p.lengthXjMm*width*p.thicknessMm/1e9:null;
   const material=sourceMaterialFamily(p.material),steel=material.materialFamily==='STEEL';
   const mass=steel&&volume!==null&&densityKgM3!==null?volume*densityKgM3:null;
   if(material.materialFamily==='UNRESOLVED')holds.push({entityId:g.template.templateId,reason:'Unresolved part material identity: '+p.partKey+' ('+String(p.material??'not supplied')+'); steel subtotal withheld'});
   if(volume===null)holds.push({entityId:g.template.templateId,reason:'Unresolved part solid dimensions: '+p.partKey});
   parts.push({templateId:g.template.templateId,detailRef:g.template.detailRef,partKey:p.partKey,shape:p.shape,material:p.material,...material,steel:material.materialFamily==='UNRESOLVED'?null:steel,count,lengthMm:p.lengthXjMm??null,widthMm:width??null,thicknessMm:p.thicknessMm??null,grossVolumeM3:volume,grossSteelKgEstimate:mass,instanceIds:accepted.map(x=>x.id),state:'PROVISIONAL_GROSS'});
  }
  for(const b of g.template.boltGroups){
   const qty=Number.isInteger(b.rows)&&Number.isInteger(b.cols)&&b.rows>0&&b.cols>0?b.rows*b.cols*count:null;
   if(qty===null)holds.push({entityId:g.template.templateId,reason:'Unresolved bolt pattern count'});
   bolts.push({templateId:g.template.templateId,detailRef:g.template.detailRef,groupKey:b.groupKey,grade:b.grade,diameterMm:b.diameterMm,holeMm:b.holeDiameterMm,rows:b.rows,cols:b.cols,instances:count,quantity:qty,embedmentMm:b.embedmentMm??null,projectionMm:b.projectionMm??null,massKg:null,state:'PROVISIONAL_HARDWARE_COUNT'});
  }
  for(const w of g.template.welds){
   const a=w.seamStartLocalMm,b=w.seamEndLocalMm,len=!w.allAround&&['xj','yj','zj'].every(k=>finite(a?.[k])&&finite(b?.[k]))?Math.hypot(...['xj','yj','zj'].map(k=>b[k]-a[k])):null;
   const sides=w.sides==='BOTH_SIDES'?2:['ARROW_SIDE','OTHER_SIDE'].includes(w.sides)?1:null;
   const total=len!==null&&sides!==null?len*sides*count:null;
   if(total===null)holds.push({entityId:g.template.templateId,reason:'Actual weld seam/perimeter unresolved: '+w.weldKey});
   welds.push({templateId:g.template.templateId,detailRef:g.template.detailRef,weldKey:w.weldKey,legMm:w.legMm,sides:w.sides,instances:count,declaredTotalMm:total,state:'DECLARED_NOT_EFFECTIVE'});
  }
 }
 const sum=(rows,k)=>rows.reduce((s,r)=>s+(finite(r[k])?r[k]:0),0),rolledKnown=sum(rolled,'grossCutKg'),steelParts=parts.filter(p=>p.steel===true),unresolvedMaterialParts=parts.filter(p=>p.materialFamily==='UNRESOLVED');
 return {schema:'steel-sections/source-mto-v1',status:'PROVISIONAL_NOT_PROCUREMENT',densityKgM3,rolled,parts,bolts,welds,holds,referenceIds:v.referenceIds,summary:{physicalPieces:rolled.length,workpointMm:sum(rolled,'workpointMm'),knownWorkpointEstimateKg:sum(rolled,'workpointEstimateKg'),knownCutMm:sum(rolled,'cutMm'),cutCoverage:rolled.filter(r=>r.cutMm!==null).length,knownRolledGrossKg:rolledKnown,rolledMassCoverage:rolled.filter(r=>r.grossCutKg!==null).length,steelPlatePieces:sum(steelParts,'count'),unresolvedMaterialPieces:sum(unresolvedMaterialParts,'count'),knownSteelPlateGrossVolumeM3:sum(steelParts,'grossVolumeM3'),knownSteelPlateGrossKgEstimate:densityKgM3===null?null:sum(steelParts,'grossSteelKgEstimate'),grossSteelSubtotalEstimate:densityKgM3===null||unresolvedMaterialParts.length>0||holds.some(h=>h.reason.includes('quantity withheld'))||rolled.some(r=>r.grossCutKg===null)||steelParts.some(p=>p.grossSteelKgEstimate===null)?null:rolledKnown+sum(steelParts,'grossSteelKgEstimate'),knownBoltCount:sum(bolts,'quantity'),knownDeclaredLinearWeldMm:sum(welds,'declaredTotalMm')},limitations:'Material family mapping is for gross quantity only, not product suitability or grade qualification. No cope/hole deduction, hardware mass, weld effective length, source force or fabrication qualification. Reference trays excluded.'};
}
export function sourceMtoCSV(m){
 const rows=[['category','detail / mark','item','material/grade','quantity','unit','length/volume','mass kg','state','analytical workpoint mm','workpoint estimate kg','declared cut authority']];
 for(const r of m.rolled)rows.push(['ROLLED',r.mark,r.section,r.material,1,'piece',r.cutMm,r.grossCutKg,r.state,r.workpointMm,r.workpointEstimateKg,r.cutAuthority]);
 for(const r of m.parts)rows.push(['PART',r.detailRef,r.partKey,r.material,r.count,'piece',r.grossVolumeM3,r.grossSteelKgEstimate,r.materialFamily==='UNRESOLVED'?'MATERIAL_IDENTITY_HOLD':r.state]);
 for(const r of m.bolts)rows.push(['BOLT',r.detailRef,r.groupKey,r.grade,r.quantity,'piece',null,null,r.state]);
 for(const r of m.welds)rows.push(['WELD',r.detailRef,r.weldKey,null,r.instances,'instance',r.declaredTotalMm,null,r.state]);
 const csv=v=>{let s=String(v??'');if(typeof v==='string'&&/^[\s\u0000-\u001f]*[=+\-@]/u.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"';};
 return rows.map(r=>r.map(csv).join(',')).join('\r\n');
}

const nfmt=x=>finite(x)?String(Number(x.toFixed(3))):'—';
const ln=(x,y,X,Y,c='dim')=>`<line x1="${nfmt(x)}" y1="${nfmt(y)}" x2="${nfmt(X)}" y2="${nfmt(Y)}" class="${c}"/>`;
const tx=(x,y,s,c='lbl',a='start')=>`<text x="${nfmt(x)}" y="${nfmt(y)}" class="${c}" text-anchor="${a}">${text(s)}</text>`;
const bx=(x,y,w,h,c='plate')=>`<rect x="${nfmt(x)}" y="${nfmt(y)}" width="${nfmt(w)}" height="${nfmt(h)}" class="${c}"/>`;
const hole=(x,y,r)=>`<circle cx="${nfmt(x)}" cy="${nfmt(y)}" r="${nfmt(r)}" class="hole"/>`;
const dimension=(x,y,X,Y,s)=>ln(x,y,X,Y)+ln(x-.8,y+.8,x+.8,y-.8)+ln(X-.8,Y+.8,X+.8,Y-.8)+tx((x+X)/2+(x===X?-2:0),(y+Y)/2-1,s,'small','middle');
// Reusable source-template views. No design inference: render dimensions and
// circular holes only if supported geometry/coordinate convention is supplied.
export function buildStructuralDetailSheet(doc,{maxGroups=4,templateId=null}={}){
 const all=structuralTemplateGroups(doc),groups=templateId?all.filter(g=>g.template.templateId===templateId):all;
 const pageSize=Number.isInteger(maxGroups)&&maxGroups>0?Math.min(maxGroups,4):4,pageCount=Math.max(1,Math.ceil(groups.length/pageSize)),pages=[];
 const out=[`<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="${297*pageCount}mm" viewBox="0 0 420 ${297*pageCount}"><style>text{font-family:Arial,sans-serif;fill:#193249}.title{font-size:5px;font-weight:bold}.head{font-size:3.4px;font-weight:bold}.lbl{font-size:2.7px}.small{font-size:2.3px}.hold{font-size:2.5px;font-weight:bold;fill:#a64917}.plate{stroke:#125a83;stroke-width:.5;fill:#c5e4f3}.hole{stroke:#9a271e;stroke-width:.35;fill:white}.dim{stroke:#647481;stroke-width:.25;fill:none}.weld{stroke:#b46c29;stroke-width:.8;fill:none}.host{stroke:#8796a2;stroke-width:.35;fill:none;stroke-dasharray:2 1}</style>`];
 const receipt=[];
 function renderGroup(g,i,pageNumber){
   const t=g.template,x0=i%2*207+10,y0=Math.floor(i/2)*115+24;
   out.push(tx(x0,y0,t.detailRef+'  '+t.family.replaceAll('_',' '),'head'),tx(x0,y0+5,`${g.instances.length} instances • ${g.instances.every(c=>c.status==='CONFIRMED')?'source-confirmed geometry only':'PROVISIONAL / HOLD'}`,'hold'));
   const plateParts=t.parts?.filter(x=>['BASE_PLATE','RECT_PLATE'].includes(x.shape))??[],p=plateParts[0],b=t.boltGroups?.[0],w=t.welds?.[0],base=p?.shape==='BASE_PLATE';
   const L=p?.lengthXjMm,H=base?p?.widthYjMm:p?.heightZjMm;
   const rec={templateId:t.templateId,detailRef:t.detailRef,instances:g.instances.length,geometry:'SOURCE_PROXY',status:'NOT_EVALUATED',page:pageNumber,reason:null,platePartKey:p?.partKey??null,omittedPartKeys:plateParts.slice(1).map(p=>p.partKey),renderedBoltGroups:[],omittedBoltGroups:[],renderedWeldKeys:[],omittedWeldKeys:[]};
   if(!pos(L)||!pos(H)){
     rec.reason='Unsupported/missing source part or hole pattern';rec.omittedBoltGroups=(t.boltGroups??[]).map(x=>x.groupKey);rec.omittedWeldKeys=(t.welds??[]).map(x=>x.weldKey);out.push(tx(x0,y0+25,rec.reason,'hold'));receipt.push(rec);return;
   }
   const xmin=base?-L/2:p.originLocalMm?.xj,zmin=base?-H/2:(p.originLocalMm?.zj-H/2);
   if(!finite(xmin)||!finite(zmin)){rec.reason='Part origin missing';rec.omittedBoltGroups=(t.boltGroups??[]).map(x=>x.groupKey);rec.omittedWeldKeys=(t.welds??[]).map(x=>x.weldKey);out.push(tx(x0,y0+25,rec.reason,'hold'));receipt.push(rec);return;}
   const scale=Math.max(10,L/60,H/55),X=a=>x0+18+(a-xmin)/scale,Y=z=>y0+18+(zmin+H-z)/scale;
   out.push(bx(X(xmin),Y(zmin+H),L/scale,H/scale));
   let bad=0,holes=0;const renderedCentres=[];
   for(const bg of t.boltGroups??[]){
     if(plateParts.length!==1&&bg!==b||!pos(bg.holeDiameterMm)||!Number.isInteger(bg.rows)||!Number.isInteger(bg.cols)||bg.rows<1||bg.cols<1||bg.rows*bg.cols>200){rec.omittedBoltGroups.push(bg.groupKey);continue;}
     let groupHoles=0;
     for(let k=0;k<bg.cols;k++)for(let j=0;j<bg.rows;j++){
       const xx=bg.firstBoltXjMm+k*(bg.gaugeXjMm??0),z=base?(j-(bg.rows-1)/2)*(bg.gaugeYjMm??0):bg.centerZjMm+(j-(bg.rows-1)/2)*(bg.pitchZjMm??0);
       if(!finite(xx)||!finite(z)){bad++;continue}
       const r=bg.holeDiameterMm/2;
       if(xx-r<xmin||xx+r>xmin+L||z-r<zmin||z+r>zmin+H)bad++;
       if(renderedCentres.some(q=>Math.hypot(xx-q[0],z-q[1])<r+q[2]))bad++;
       renderedCentres.push([xx,z,r]);out.push(hole(X(xx),Y(z),r/scale));holes++;groupHoles++;
     }
     rec.renderedBoltGroups.push({id:bg.groupKey,holesRendered:groupHoles,holeDiameterMm:bg.holeDiameterMm});
   }
   for(const wg of t.welds??[]){
     if(!base&&!wg.allAround&&plateParts.length===1&&[wg.seamStartLocalMm?.xj,wg.seamStartLocalMm?.zj,wg.seamEndLocalMm?.xj,wg.seamEndLocalMm?.zj].every(finite)){
       out.push(ln(X(wg.seamStartLocalMm.xj),Y(wg.seamStartLocalMm.zj),X(wg.seamEndLocalMm.xj),Y(wg.seamEndLocalMm.zj),'weld'));rec.renderedWeldKeys.push(wg.weldKey);
     }else rec.omittedWeldKeys.push(wg.weldKey);
   }
   out.push(dimension(X(xmin),Y(zmin)+5,X(xmin+L),Y(zmin)+5,nfmt(L)),dimension(X(xmin)-5,Y(zmin),X(xmin)-5,Y(zmin+H),nfmt(H)),tx(x0+87,y0+22,`PL ${nfmt(L)} × ${nfmt(H)} × ${nfmt(p.thicknessMm)}`,'head'),tx(x0+87,y0+29,`${b.rows*b.cols} × M${nfmt(b.diameterMm)} • hole Ø${nfmt(b?.holeDiameterMm)}`),tx(x0+87,y0+35,base?`Gauge X/Y ${nfmt(b?.gaugeXjMm)} / ${nfmt(b?.gaugeYjMm)}`:`Pitch Z ${nfmt(b?.pitchZjMm)} • Edge ${nfmt(b?.minEdgeEndMm)}`),tx(x0+87,y0+41,w?`${nfmt(w.legMm)} mm ${w.weldType??'weld'} • ${w.allAround?'actual perimeter HOLD':w.sides}`:'Weld not supplied'));
   const first=g.instances[0];
   if(first.resolvedGeometry){out.push(tx(x0+87,y0+47,'Source setback '+nfmt(first.resolvedGeometry.setbackMm)+' mm'));let co=first.resolvedGeometry.cope;if(co)out.push(tx(x0+87,y0+53,`Cope ${nfmt(co.lengthMm)} × ${nfmt(co.depthMm)} R${nfmt(co.radiusMm)} (HOLD)`));}
   if(base)out.push(tx(x0+87,y0+47,'Grout '+nfmt(first.groutMm)+' mm • datum HOLD'),tx(x0+87,y0+53,'Anchor length / capacity HOLD'));
   out.push(tx(x0,y0+91,'1:'+nfmt(scale)+' • source dimensions mm; red holes / amber declared seam.','small'));
   if(bad)out.push(tx(x0,y0+96,'HOLD: '+bad+' hole boundary/overlap conflicts','hold'));
   if(rec.omittedPartKeys.length||rec.omittedBoltGroups.length||rec.omittedWeldKeys.length)out.push(tx(x0,y0+102,'HOLD: omitted part/group/seam IDs in detail index','hold'));
   rec.holesRendered=holes;rec.holeCentresOutside=bad;rec.plateDimensionsMm=[L,H,p.thicknessMm];receipt.push(rec);
 }
 for(let page=0;page<pageCount;page++){
  const chunk=groups.slice(page*pageSize,(page+1)*pageSize),number=page+1;
  out.push(`<g transform="translate(0 ${297*page})"><rect x="2" y="2" width="416" height="293" fill="white" stroke="#35495c" stroke-width=".5"/>`,
    tx(9,10,(doc.Header?.projectId||'STRUCTURAL MODEL')+' — TYPICAL CONNECTION DETAILS','title'),tx(411,10,'DRAFT / NOT FOR CONSTRUCTION','hold','end'),
    tx(9,15,'Source template projection; local plane convention provisional; geometry is not capacity or fabrication approval.','small'));
  chunk.forEach((g,i)=>renderGroup(g,i,number));
  pages.push({page:number,templateIds:chunk.map(g=>g.template.templateId),detailRefs:chunk.map(g=>g.template.detailRef)});
 out.push(ln(6,135,414,135),ln(208,18,208,249),ln(6,251,414,251),tx(9,259,'STRUCTURAL TEMPLATE BASIS','head'),tx(9,266,'Reference-only tray clips excluded. All quantity and geometry approval remains linked to the original template and instance.','lbl'),tx(9,273,'No resistance calculation here. All-around weld length, true cope/cut and hole deductions require actual physical geometry.','hold'),tx(9,284,pageCount>1?'SHT-02 / '+number+' of '+pageCount+(number<pageCount?' • CONTINUED ON NEXT SHEET':' • COMPLETE DETAIL INDEX'):'SHT-02 / 1 of 1','head'),
 tx(411,291,'SHT-02 | Source typical detail projection','small','end'),'</g>');
 }
 out.push('</svg>');
 return {svg:out.join(''),receipt:{schema:'steel-sections/source-detail-draft-v1',sourceOnly:true,details:receipt,pages,pageCount,structuralInstances:all.reduce((s,g)=>s+g.instances.length,0),omittedGroups:0,filteredGroups:all.length-groups.length,status:'NOT_EVALUATED'}};
}
