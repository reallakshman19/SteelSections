// OV07 preparation: source-only physical component review. Distinct families
// never share an invented comparable overall resistance or inferred demand.
import {namedResultCombos,signedDisplayScale,signedColorBin} from "./workbench-signed-heatmap.mjs";
const own=(o,k)=>o&&Object.hasOwn(o,k)?o[k]:undefined;
const finite=Number.isFinite;
const validUR=v=>typeof v==="number"&&finite(v)&&v>=0?v:null;
const point=p=>Array.isArray(p)&&p.length===3&&p.every(finite);
const status=v=>typeof v==="string"&&v.trim()?v:"NOT_EVALUATED";
const numeric=v=>finite(v)?v:null;
const mid=(a,b)=>a.map((x,i)=>(x+b[i])/2);
export const COMPONENT_MODES=Object.freeze(["baseplate","foundation","sleeper","joint-status","joint-face"]);
export const COMPONENT_METRICS=Object.freeze({
 baseplate:[["governing","Reported baseplate governing UR"],["case","Named ULS baseplate screen UR"]],
 foundation:[["status","Foundation assessment status"],["bearing","Named SLS allowable bearing UR"]],
 sleeper:[["status","Sleeper assessment status"],["rc-flexure","Reported RC flexure summary UR"],["rc-shear","Reported RC shear summary UR"],["sliding","Reported sliding summary UR"],["steel","Reported steel sleeper summary UR"],["bearing","Named SLS bearing UR"]],
 "joint-status":[["status","Configured member-end joint status"],["case-status","Named ULS face check status"],["case-ur","Named isolated face check UR"]],
 "joint-face":["Fn","Fu","Fv","Mn","Mu","Mv"].map((x,i)=>[x,"Reported "+x+" ("+(i<3?"kN":"kN·m")+")"]),
});
const validCase=(result,group,caseId)=>namedResultCombos(result,group).includes(caseId)&&!namedResultCombos(result,group==="ULS"?"SLS":"ULS").includes(caseId);
export function componentSourceIdentity(row){
 return JSON.stringify([row.mode,row.kind,row.id,row.end??null,row.portId??null,row.metric,row.group??null,row.caseId??null]);
}
function rowBase(mode,kind,id,metric,anchor,rec,overrides={}){
 return {mode,kind,id,metric,anchor,status:status(rec?.status),overallStatus:status(rec?.status),value:null,unit:null,group:null,caseId:null,
  reason:rec?.reason??rec?.advisory??rec?.basis??"No reported assessment for this exact entity",...overrides};
}
function footingAnchor(f,model){
 // Same center as the existing modeled foundation prism. If geometry or
 // attached-support level is unavailable/ambiguous, do not invent elevation.
 if(!Array.isArray(f.center_xz_m)||f.center_xz_m.length!==2||!f.center_xz_m.every(finite)||![f.B_m,f.L_m,f.h_m,f.pedestal_m,f.pedestal_h_m].every(x=>finite(x)&&x>0))return null;
 const ids=f.support_ids??[];if(!ids.length||new Set(ids).size!==ids.length)return null;
 const ss=ids.map(id=>(model.supports??[]).filter(s=>s.id===id));
 if(ss.some(s=>s.length!==1||!point(s[0].xyz_m)))return null;
 const y=ss[0][0].xyz_m[1];if(ss.some(s=>Math.abs(s[0].xyz_m[1]-y)>1e-6))return null;
 return [f.center_xz_m[0],y-f.pedestal_h_m-f.h_m/2,f.center_xz_m[1]];
}
function baseplateRow(model,result,s,metric,caseId){
 const rec=own(result?.component_design?.connections,s.id),anchor=point(s.xyz_m)?s.xyz_m:null;
 const base=rowBase("baseplate","supports",s.id,metric,anchor,rec,{portId:s.port_id,scope:"Baseplate component screen",tier:rec?.screen_tier??null});
 if(metric==="governing")return {...base,value:validUR(rec?.gov_ur),unit:"UR",caseId:typeof rec?.detail?.["Gov. Combo"]==="string"?rec.detail["Gov. Combo"]:null,group:"ULS",basis:"Reported governing baseplate screen; not member or foundation utilization"};
 if(!validCase(result,"ULS",caseId))return {...base,status:"NOT_EVALUATED",reason:"No exact named ULS combination"};
 const refined=own(rec?.refined_by_combo,caseId),analytical=own(rec?.analytical_by_combo,caseId),actual=refined??analytical;
 return {...base,group:"ULS",caseId,status:status(actual?.status),value:validUR(actual?.ur),unit:"UR",tier:refined?"refined reported case":analytical?"analytical reported case":null,
  basis:"Reported case-specific baseplate screen; no substitution for an absent refined case value",reason:actual?.reason??rec?.advisory??"Named baseplate case not reported"};
}
function foundationRow(model,result,f,metric,caseId){
 const rec=own(result?.component_design?.foundations,f.id),base=rowBase("foundation","foundations",f.id,metric,footingAnchor(f,model),rec,{scope:"Foundation assessment",structuralStatus:status(rec?.structural_design?.Status)});
 if(metric==="status")return {...base,basis:"Reported foundation family status; no aggregate UR inferred",value:null,unit:null};
 if(!validCase(result,"SLS",caseId))return {...base,status:"NOT_EVALUATED",reason:"No exact named SLS bearing case",unit:"UR"};
 const c=own(rec?.cases,caseId),b=c?.state==="SLS"?c.bearing:null;
 return {...base,scope:"Foundation SLS allowable bearing only",group:"SLS",caseId,value:b?validUR(b.ur):null,unit:"UR",status:status(b?.status),
  basis:b?.basis??"SLS allowable bearing only; not an overall foundation resistance",reason:b?.reason??rec?.basis??"No reported SLS bearing assessment"};
}
const sleeperSummary={"rc-flexure":"rc_flexure_ur","rc-shear":"rc_shear_ur",sliding:"sliding_ur",steel:"steel_ur"};
function sleeperRow(model,result,s,metric,caseId){
 const rec=own(result?.component_design?.sleepers,s.id),anchor=point(s.p1_xyz_m)&&point(s.p2_xyz_m)?mid(s.p1_xyz_m,s.p2_xyz_m):null;
 const base=rowBase("sleeper","sleepers",s.id,metric,anchor,rec,{scope:"Sleeper component screen"});
 if(metric==="status")return {...base,basis:"Reported sleeper family status; no overall UR inferred",value:null,unit:null};
 if(metric==="bearing"){
  if(!validCase(result,"SLS",caseId))return {...base,status:"NOT_EVALUATED",reason:"No exact named SLS bearing case",unit:"UR"};
  const c=own(rec?.cases,caseId);
  return {...base,scope:"Sleeper SLS allowable bearing only",caseId,group:"SLS",status:status(c?.status),value:validUR(c?.bearing_ur_sls),unit:"UR",basis:"Named reported bearing ratio; displayed status is the reported sleeper case status, not a separate bearing approval"};
 }
 const key=sleeperSummary[metric];
 return {...base,scope:"Reported sleeper "+metric+" summary only",value:validUR(own(rec?.summary_urs,key)),unit:"UR",
  basis:"Reported independent summary term; not a concurrent governing vector or overall sleeper resistance"};
}
const faceKeys=["Fn","Fu","Fv","Mn","Mu","Mv"];
function jointRows(model,result,mode,metric,caseId){
 const ports=new Map((model.joint_ports??[]).map(p=>[p.id,p])),supportPorts=new Set((model.supports??[]).map(s=>s.port_id)),incidence=new Map();
 for(const m of model.members??[])for(const end of ["i","j"]){const port=end==="i"?m.ni_port:m.nj_port;if(!incidence.has(port))incidence.set(port,[]);incidence.get(port).push({m,end});}
 const records=result?.component_design?.joint_connections?.checks??[],rows=[],byEnd=new Map();
 for(const row of records){const key=JSON.stringify([row.member_id,row.end]);if(!byEnd.has(key))byEnd.set(key,[]);byEnd.get(key).push(row);}
 for(const [portId,ends] of incidence){
  if(!ports.has(portId)||supportPorts.has(portId)||ends.length<2)continue;
  const p=ports.get(portId),anchor=point(p.xyz_m)?p.xyz_m:null;
  for(const {m,end}of ends){
   const matched=byEnd.get(JSON.stringify([m.id,end]))??[];
   const rec=matched.length===1?matched[0]:null,validBinding=rec?.port_id===portId;
   const base=rowBase(mode,"members",m.id,metric,anchor,validBinding?rec:null,{end,portId,scope:"Isolated member-end face connection; marker at joint port",reason:matched.length>1?"Duplicate member-end result definitions; no unique receipt":rec?.reason??rec?.bearing_basis_reason??rec?.basis??"Unconfigured member end; no component receipt"});
   if(mode==="joint-status"&&metric==="status"){rows.push({...base,basis:"Reported configured member-end status; unconfigured ends not evaluated"});continue;}
   const c=validBinding&&validCase(result,"ULS",caseId)?own(rec?.cases,caseId):null;
   const named={...base,group:"ULS",caseId,status:status(c?.status),face:rec?.plane??null,offset_nuv_mm:Array.isArray(rec?.offset_nuv_mm)?rec.offset_nuv_mm:null,reason:c?.reason??base.reason,faceActions:Array.isArray(c?.face_actions)&&c.face_actions.length===6?c.face_actions.map(numeric):null};
   if(mode==="joint-face"){
    const i=faceKeys.indexOf(metric);rows.push({...named,value:validBinding&&i>=0?numeric(c?.face_actions?.[i]):null,unit:i<3?"kN":"kN·m",basis:"Exact reported signed member-on-connection local face action; face plane/offset retained, marker at canonical joint port; no pooled envelope"});
   }else rows.push({...named,value:metric==="case-ur"?validUR(c?.ur):null,unit:metric==="case-ur"?"UR":null,basis:"Reported isolated named face check only; no overall joint resistance inferred"});
  }
 }
 return rows;
}
export function componentRows(model,result,{mode,metric,caseId=null}={}){
 if(!model||!result||!COMPONENT_MODES.includes(mode)||!COMPONENT_METRICS[mode].some(([k])=>k===metric))return [];
 if(mode==="baseplate")return (model.supports??[]).map(s=>baseplateRow(model,result,s,metric,caseId));
 if(mode==="foundation")return (model.foundations??[]).map(f=>foundationRow(model,result,f,metric,caseId));
 if(mode==="sleeper")return (model.sleepers??[]).map(s=>sleeperRow(model,result,s,metric,caseId));
 return jointRows(model,result,mode,metric,caseId);
}
export function componentStatusCategory(row){
 if(row.status==="FAIL")return "fail";
 if(row.status==="REVIEW")return "review";
 if(row.status==="PASS")return "pass";
 return "missing";
}

export function componentCaseGroup(mode,metric){
 if(mode==="foundation"||mode==="sleeper")return metric==="bearing"?"SLS":null;
 if(mode==="baseplate")return metric==="case"?"ULS":null;
 if(mode==="joint-face"||mode==="joint-status"&&metric!=="status")return "ULS";
 return null;
}
export function componentCaption(r){
 const v=r.value===null?(r.unit?"Not reported":""):String(r.value)+(r.unit?" "+r.unit:"");
 return [r.id+(r.end?"/"+r.end:""),r.metric,v,r.group&&r.caseId?r.group+" "+r.caseId:null,r.status,r.scope].filter(Boolean).join(" · ");
}
export function componentLink(row){
 return {target:{kind:row.kind,id:row.id,field:"result_component",caseId:row.caseId,component:row.metric,sampleKey:componentSourceIdentity(row)},field:{caption:row.metric,readOnly:true,control:"component-source",unit:row.unit},value:row.value,route:"results-box",componentRow:row};
}
export function componentPaintKey(r,scale,bands=[.5,.8,.95,1]){
 if(r.mode==="joint-face")return signedColorBin(r.value,scale);
 const status=componentStatusCategory(r);
 if(r.metric==="status"||r.metric==="case-status")return status;
 if(status==="fail"||status==="review"||status==="missing")return status;
 if(r.value===null)return "missing";
 if(r.value>1)return "fail";
 return ["blue","teal","yellow","orange"][bands.findIndex(x=>r.value<=x)]??"missing";
}
export function buildComponentView(model,result,{mode,metric,caseId,bands=[.5,.8,.95,1]}={}){
 const rows=componentRows(model,result,{mode,metric,caseId});
 const scale=mode==="joint-face"?signedDisplayScale(rows):null,byKey=new Map(),byEntity=new Map();
 for(const row of rows){
  row.paintKey=componentPaintKey(row,scale,bands);
  const key=componentSourceIdentity(row),entity=row.kind+"\u0000"+row.id;
  byKey.set(key,row);if(!byEntity.has(entity))byEntity.set(entity,[]);byEntity.get(entity).push(row);
 }
 return {mode,metric,caseId,rows,scale,bands,byKey,byEntity,key:JSON.stringify([mode,metric,caseId,bands])};
}
