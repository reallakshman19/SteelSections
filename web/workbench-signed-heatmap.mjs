// OV06 read-only presentation contract. Only values already returned by the
// exact solved result are used; no reconstructed stations or concurrent vectors.
import {ACTION_STATIONS} from "./workbench-result-metrics.mjs";
import {solvedReactions} from "./workbench-results-explorer.mjs";
const own=(o,k)=>o&&Object.hasOwn(o,k)?o[k]:undefined;
const finite=Number.isFinite;
const point=p=>Array.isArray(p)&&p.length===3&&p.every(finite);
export const STATION_METRICS=Object.freeze(ACTION_STATIONS.map(([key,label,unit])=>Object.freeze({key,label,unit})));
export const DISPLACEMENT_METRICS=Object.freeze([
 {key:"DX",label:"Global DX",unit:"mm",index:0},{key:"DY",label:"Global DY",unit:"mm",index:1},{key:"DZ",label:"Global DZ",unit:"mm",index:2},
 {key:"D",label:"Translation resultant",unit:"mm",resultant:[0,1,2]},
 {key:"RX",label:"Global RX",unit:"mrad",index:3},{key:"RY",label:"Global RY",unit:"mrad",index:4},{key:"RZ",label:"Global RZ",unit:"mrad",index:5},
 {key:"R",label:"Rotation resultant",unit:"mrad",resultant:[3,4,5]},
]);
export const REACTION_METRICS=Object.freeze(["FX","FY","FZ","MX","MY","MZ"].map((key,index)=>({key,label:"Global "+key,unit:index<3?"kN":"kN·m",index})));
export const namedResultCombos=(result,group)=>["ULS","SLS"].includes(group)?Object.keys(result?.combination_factors?.[group]??{}):[];
function exactCase(result,group,caseId){
 return typeof caseId==="string"&&caseId.length>0&&namedResultCombos(result,group).includes(caseId)&&
  !namedResultCombos(result,group==="ULS"?"SLS":"ULS").includes(caseId);
}
const metricFor=(metrics,key)=>metrics.find(m=>m.key===key)??null;
export function signedSampleIdentity(s){
 return JSON.stringify([s.quantity,s.id,s.portId??null,s.group,s.caseId,s.component,s.station??null,s.sourceIndex??null,s.direction??null,s.extremum??null]);
}
export function stationSamples(result,member,caseId,component){
 const metric=metricFor(STATION_METRICS,component);
 if(!metric||!member||!exactCase(result,"ULS",caseId))return [];
 const a=[member.xi_m,member.yi_m,member.zi_m],b=[member.xj_m,member.yj_m,member.zj_m];
 if(!point(a)||!point(b))return [];
 const delta=b.map((x,i)=>x-a[i]),len=Math.hypot(...delta);
 if(!(len>0))return [];
 const data=own(own(result?.members,member.id)?.combo_forces,caseId)?.signed_station_actions;
 if(!Array.isArray(data))return [];
 const tol=Math.max(1e-9,len*1e-9),out=[];
 for(const [index,row]of data.entries()){
  const x=row?.x_m;
  if(!finite(x)||x<0||x>len+tol)continue;
  const raw=own(row.local,component),f=Math.min(x/len,1);
  out.push({quantity:"station",id:member.id,group:"ULS",caseId,component,metric:metric.label,unit:metric.unit,station:x,sourceIndex:index,
   value:finite(raw)?raw:null,anchor:a.map((v,i)=>v+f*delta[i]),basis:"Returned member-local cut sample; no continuous extrema or interpolation implied"});
 }
 return out;
}
// Envelope extrema are independent scalar witnesses with actual named case
// and source station identities. Never assemble different maxima as a vector.
export function stationSampleEnvelope(result,member,caseIds,component,mode="minmax"){
 if(!Array.isArray(caseIds)||!caseIds.length||new Set(caseIds).size!==caseIds.length||caseIds.some(c=>!exactCase(result,"ULS",c))||
    !["minmax","absolute"].includes(mode))return [];
 const byCase=caseIds.map(c=>{
  const samples=stationSamples(result,member,c,component);
  const raw=own(own(result?.members,member.id)?.combo_forces,c)?.signed_station_actions;
  return {caseId:c,samples,returned:Array.isArray(raw)?raw.length:0,missing:samples.filter(s=>s.value===null).length};
 });
 const rows=byCase.flatMap(c=>c.samples).filter(s=>s.value!==null);
 if(!rows.length)return [];
 const coverage={
  complete:byCase.every(c=>c.returned>0&&c.samples.length===c.returned&&c.missing===0),
  requestedCases:[...caseIds],casesWithValues:byCase.filter(c=>c.samples.some(s=>s.value!==null)).map(c=>c.caseId),
  missingCases:byCase.filter(c=>!c.samples.some(s=>s.value!==null)).map(c=>c.caseId),
  missingComponents:byCase.reduce((n,c)=>n+c.missing,0),
  rejectedStations:byCase.reduce((n,c)=>n+c.returned-c.samples.length,0),
 };

 let lo=rows[0],hi=rows[0],abs=rows[0];
 for(const row of rows){if(row.value<lo.value)lo=row;if(row.value>hi.value)hi=row;if(Math.abs(row.value)>Math.abs(abs.value))abs=row;}
 const tagged=(row,extremum)=>({...row,extremum,coverage,basis:row.basis+" · "+(coverage.complete?"":"PARTIAL ")+"scalar "+extremum+" of returned samples across selected ULS cases; not a concurrent vector"});
 return mode==="absolute"?[tagged(abs,"maximum absolute (signed source)")]:lo===hi?[tagged(lo,"minimum = maximum")]:[tagged(lo,"minimum"),tagged(hi,"maximum")];
}
export function displacementSample(result,port,caseId,component){
 const m=metricFor(DISPLACEMENT_METRICS,component);
 if(!m||!port||!exactCase(result,"SLS",caseId))return null;
 const raw=own(own(result?.node_displacements_all,caseId),port.id);
 if(!Array.isArray(raw))return null;
 let value=null;
 if(m.resultant){const terms=m.resultant.map(i=>raw[i]);if(terms.every(finite))value=Math.hypot(...terms)*1000;}
 else if(finite(raw[m.index]))value=raw[m.index]*1000;
 const returned=own(result?.node_coords,port.id),anchor=point(returned)?returned:point(port.xyz_m)?port.xyz_m:null;
 return {quantity:"displacement",id:port.id,portId:port.id,group:"SLS",caseId,component,metric:m.label,unit:m.unit,value:finite(value)?value:null,anchor,
  basis:"Exact returned node value; translations m→mm, rotations rad→mrad; not an interior deflection shape"};
}
export function reactionPortSamples(result,model,group,caseId,component,direction="structure"){
 const m=metricFor(REACTION_METRICS,component);
 if(!m||!exactCase(result,group,caseId)||!["structure","support"].includes(direction))return [];
 const ports=new Map();
 for(const sup of model?.supports??[]){if(typeof sup.port_id!=="string"||typeof sup.id!=="string")continue;
  if(!ports.has(sup.port_id))ports.set(sup.port_id,[]);ports.get(sup.port_id).push(sup.id);}
 return [...ports].map(([id,supportIds])=>{
  const raw=solvedReactions(result,id,caseId,group),v=raw?.[m.index],anchor=own(result?.node_coords,id);
  return {quantity:"reaction",id,portId:id,supportIds,group,caseId,component,metric:m.label,unit:m.unit,direction,
   value:finite(v)?(direction==="support"?-v:v):null,anchor:point(anchor)?anchor:null,
   basis:"Port-level global "+(direction==="support"?"structure on support (opposite solver action)":"support on structure (solver reaction)")+"; moments about the same returned node origin; not separately allocated to each support"};
 });
}
export const SIGNED_STYLES=Object.freeze({
 negative3:{stroke:"#174d96",label:"Large negative"},negative2:{stroke:"#478bc7",label:"Medium negative"},negative1:{stroke:"#a8cce8",label:"Small negative"},
 zero:{stroke:"#7a8793",label:"Zero"},
 positive1:{stroke:"#f1b8a8",label:"Small positive"},positive2:{stroke:"#d66c4c",label:"Medium positive"},positive3:{stroke:"#a7232a",label:"Large positive"},
 absolute1:{stroke:"#a8cce8",label:"Small magnitude"},absolute2:{stroke:"#c58c37",label:"Medium magnitude"},absolute3:{stroke:"#a7232a",label:"Large magnitude"},
 missing:{stroke:"#586475",dash:"2 2",label:"Not reported"},
});
export function signedDisplayScale(rows,{mode="auto",max=null,absolute=false}={}){
 if(!["auto","fixed"].includes(mode))throw Error("Choose auto or fixed display scale.");
 if(mode==="fixed"&&(!finite(max)||max<=0))throw Error("Fixed display scale requires a positive maximum magnitude.");
 const values=rows.map(r=>r?.value).filter(finite);let maxAbs=0;
 for(const v of values)maxAbs=Math.max(maxAbs,Math.abs(v));
 return {mode,maxAbs:mode==="fixed"?max:maxAbs,observedMaxAbs:maxAbs,absolute:Boolean(absolute),finiteCount:values.length};
}
export function signedColorBin(value,scale){
 if(!finite(value))return "missing";
 if(value===0)return "zero";
 const norm=scale.maxAbs>0?Math.min(1,Math.abs(value)/scale.maxAbs):1,level=norm<=1/3?1:norm<=2/3?2:3;
 return (scale.absolute?"absolute":value<0?"negative":"positive")+level;
}

// Shape a view-only snapshot once per exact solved result + display choice.
export const SIGNED_MODES=Object.freeze(["station","station-envelope","displacement","reaction-values"]);
export function signedMetrics(mode){return mode==="station"||mode==="station-envelope"?STATION_METRICS:mode==="displacement"?DISPLACEMENT_METRICS:mode==="reaction-values"?REACTION_METRICS:[];}
export function buildSignedView(model,result,{mode,group,caseId,component,caseIds=[],envelope="minmax",direction="structure",scaleMode="auto",scaleMax=null,absolute=false}={}){
 if(!SIGNED_MODES.includes(mode)||!result||!model)return null;
 const metrics=signedMetrics(mode);if(!metrics.some(m=>m.key===component))return null;
 let rows=[],entities=0,missingEntities=0;
 if(mode==="station"||mode==="station-envelope"){
  entities=model.members?.length??0;
  for(const member of model.members??[]){
   const a=mode==="station"?stationSamples(result,member,caseId,component):stationSampleEnvelope(result,member,caseIds,component,envelope);
   if(!a.length||!a.some(s=>s.value!==null))missingEntities++;rows.push(...a);
  }
 }else if(mode==="displacement"){
  entities=model.joint_ports?.length??0;
  for(const port of model.joint_ports??[]){const r=displacementSample(result,port,caseId,component);if(!r||r.value===null)missingEntities++;if(r)rows.push(r);}
 }else{
  rows=reactionPortSamples(result,model,group,caseId,component,direction);entities=new Set((model.supports??[]).map(s=>s.port_id)).size;
  missingEntities=Math.max(0,entities-rows.filter(r=>r.value!==null).length);
 }
 const scale=signedDisplayScale(rows,{mode:scaleMode,max:scaleMax,absolute}),byKey=new Map(),byEntity=new Map();
 for(const s of rows){const key=signedSampleIdentity(s),kind=s.quantity==="station"?"members":"joint_ports";byKey.set(key,s);const entityKey=kind+"\u0000"+s.id;if(!byEntity.has(entityKey))byEntity.set(entityKey,[]);byEntity.get(entityKey).push(s);}
 return {mode,group,caseId,component,caseIds:[...caseIds],envelope,direction,rows,scale,byKey,byEntity,entities,missingEntities,
   partialEntities:new Set(rows.filter(r=>r.coverage&&!r.coverage.complete).map(r=>r.id)).size,
   key:JSON.stringify([mode,group,caseId,component,caseIds,envelope,direction,scaleMode,scaleMax,absolute])};
}
export function signedSourceLink(entity,s){
 return {entity,target:{kind:s.quantity==="station"?"members":"joint_ports",id:s.id,field:"result_signed",caseId:s.caseId,component:s.component,...(s.station!==undefined?{station:s.station}:{}),sampleKey:signedSampleIdentity(s)},field:{caption:s.metric,readOnly:true,control:"signed-source",unit:s.unit},value:s.value,route:"results-box",signedRow:s};
}
export function signedSampleCaption(s){
 const v=s.value===null?"Not reported":(s.value===0?"0":String(s.value));
 const where=s.quantity==="station"?" · x "+s.station+" m · sample "+(s.sourceIndex+1):s.quantity==="reaction"?" · "+(s.direction==="support"?"load on support":"reaction on structure"):" · node";
 return s.metric+": "+v+" "+s.unit+" · "+s.group+" "+s.caseId+where+(s.extremum?" · "+s.extremum:"")+(s.coverage&&!s.coverage.complete?" · PARTIAL":"");
}

export function signedLegend(scale,unit=""){
 const m=scale.maxAbs,a=m/3,b=2*m/3,u=unit?" "+unit:"";
 const limits=scale.absolute?
  {zero:"Exactly 0"+u,absolute1:"0 < |value| ≤ "+a+u,absolute2:a+" < |value| ≤ "+b+u,absolute3:"|value| > "+b+u,missing:"No numerical value returned"}:
  {negative3:"value < "+(-b)+u,negative2:(-b)+" ≤ value < "+(-a)+u,negative1:(-a)+" ≤ value < 0"+u,zero:"Exactly 0"+u,positive1:"0 < value ≤ "+a+u,positive2:a+" < value ≤ "+b+u,positive3:"value > "+b+u,missing:"No numerical value returned"};
 return Object.entries(limits).map(([key,interval])=>({key,interval,label:SIGNED_STYLES[key].label,stroke:SIGNED_STYLES[key].stroke}));
}
