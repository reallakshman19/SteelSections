// Distinct component receipt scopes. Never reuse a member UR or infer capacity
// from reaction/demand, nor display a mixed geotech/structural ratio as concrete.
import {urBin} from "./workbench-utilization-overlay.mjs";
const finite=v=>typeof v==="number"&&Number.isFinite(v)&&v>=0;
const textStatus=v=>typeof v==="string"?v:"NOT_EVALUATED";
const own=(o,k)=>o&&Object.hasOwn(o,k)?o[k]:undefined;
export const HEAT_SCOPES=[
 ["steel","Steel members"],["baseplates","Baseplate / anchors"],["aci_breakout","ACI isolated anchor limit states"],
 ["joints","Internal member-end connections"],["footing_bearing","Foundation SLS bearing"],
 ["footing_rc","Foundation RC structural screens"],["sleepers","Sleepers (explicit family)"]
];
const RC_METRICS=[["flexure","Reported concrete flexure UR","Flexure UR"],["shear","Reported concrete shear UR","Shear UR"],["punching","Reported concrete punching UR","Punching UR"],["pedestal","Reported pedestal UR","Pedestal UR"]];
const SL_METRICS=[["bearing","SLS soil bearing"],["sliding","Reported sliding check"],["rc_flexure","RC flexural screen"],["rc_shear","RC shear screen"],["steel","Steel sleeper screen"]];
export function componentScopeOptions(model,result,scope,metric){
 const factors=result?.combination_factors??{};
 if(scope==="aci_breakout")return {metrics:[["clause:US.ACI.TENSION","ACI tension concrete breakout"],["clause:US.ACI.SHEAR","ACI edge shear concrete breakout"],["clause:US.ACI.STEEL.TENSION","ACI source product tension steel"],["clause:US.ACI.STEEL.SHEAR","ACI source product shear steel"],["clause:US.ACI.PRYOUT","ACI source product pryout"],["clause:US.ACI.PULLOUT","ACI pullout source applicability"],["clause:US.ACI.SPLITTING","ACI source splitting / installation geometry"],["clause:US.ACI.BEARING","ACI isolated concrete bearing"],["clause:US.ACI.INTERACTION","ACI anchor interaction (declared or source-derived strengths)"]],combos:Object.keys(factors.ULS??{})};
 if(scope==="baseplates")return {metrics:[["governing","Returned combined baseplate/anchor check"]],combos:[]};
 if(scope==="joints")return {metrics:[["governing","Explicit joint case check"],...(model.code_basis==="AISC360_ASCE7_ACI318"?[["clause:US.J2.WELD","J2 weld metal rupture"],["clause:US.J2.BASE","J2 base metal rupture"],["clause:US.J3.SHEAR","J3 bolt shear"],["clause:US.J3.TENSION","J3 combined bolt tension"],["clause:US.J2.GROUP.WELD","J2 eccentric weld group"],["clause:US.J3.GROUP.SHEAR","J3 eccentric bolt shear"],["clause:US.J3.GROUP.BEARING","J3 plate bearing"],["clause:US.J3.GROUP.TEAROUT","J3 exact tearout"]]:[])],combos:Object.keys(factors.ULS??{})};
 if(scope==="footing_bearing")return {metrics:model.code_basis==="AISC360_ASCE7_ACI318"?[["clause:US.ACI.PAD.BEARING","ACI isolated gross SLS soil bearing"]]:[["bearing","SLS allowable bearing ratio"]],combos:Object.keys(factors.SLS??{})};
 if(scope==="footing_rc")return model.code_basis==="AISC360_ASCE7_ACI318"?{metrics:[["clause:US.ACI.PAD.FLEXURE.X","ACI pad flexure X"],["clause:US.ACI.PAD.FLEXURE.Z","ACI pad flexure Z"],["clause:US.ACI.PAD.SHEAR.X","ACI pad shear X"],["clause:US.ACI.PAD.SHEAR.Z","ACI pad shear Z"],["clause:US.ACI.PAD.PUNCHING","ACI pad punching"]],combos:Object.keys(factors.ULS??{})}:{metrics:RC_METRICS,combos:[]};
 if(scope==="sleepers"&&model.code_basis==="AISC360_ASCE7_ACI318")return {metrics:[["clause:US.ACI.SLEEPER.FLEXURE","ACI RC sleeper flexure"],["clause:US.ACI.SLEEPER.SHEAR","ACI RC sleeper shear"]],combos:Object.keys(factors.ULS??{})};
 if(scope==="sleepers")return {metrics:SL_METRICS,combos:Object.keys((metric==="bearing"||metric==="sliding"?factors.SLS:factors.ULS)??{})};
 return {metrics:[],combos:[]};
}
function datum({id,kind,selectId=id,end=null,code,scope,source,status="NOT_EVALUATED",ratio=null,combo=null,lower=false,warning="",knownFail=false,scopeStatus=null,anchor}){
 status=textStatus(status);ratio=finite(ratio)?ratio:null;
 const fail=knownFail||status==="FAIL"||ratio!==null&&ratio>1;
 const otherFailure=knownFail&&scopeStatus!==null&&scopeStatus!=="FAIL";const hard=fail&&ratio===null&&!otherFailure;const review=ratio!==null&&!fail;
 let label=ratio===null?(otherFailure?"N/E !":fail?"FAIL":"N/E"):(fail&&ratio<=1?"! ":"")+(lower?"≥":"")+String(urBin(Number(ratio.toPrecision(3)))!==urBin(ratio)?ratio:Number(ratio.toPrecision(3)))+(review?"*":"");
 return {id,kind,selectId,end,code,scope,sourcePath:source,status:otherFailure?scopeStatus:fail?"FAIL":ratio===null?"NOT_EVALUATED":"REVIEW",overallFailure:otherFailure,ratio,rawRatio:ratio,combo,lowerBound:lower,
  fail,review,hardFailure:hard,style:otherFailure?(ratio===null?"missing":urBin(ratio)+"-review"):fail?(ratio!==null&&ratio>1?"u5":"hard"):ratio===null?"missing":urBin(ratio)+"-review",label,warning,anchor};
}
function selectMax(cases,names,getRatio,getStatus,acceptPartial=false){
 const values=names.flatMap(n=>{const c=own(cases,n),s=getStatus(c),u=getRatio(c);
   return finite(u)&&(["REVIEW","PASS","FAIL"].includes(s)||acceptPartial&&s==="NOT_EVALUATED")?[{name:n,u,s}]:[];});
 const peak=values.reduce((a,b)=>!a||b.u>a.u?b:a,null);
 const knownFail=names.some(n=>getStatus(own(cases,n))==="FAIL");
 return {ratio:peak?.u??null,combo:peak?.name??null,status:knownFail?"FAIL":peak?"REVIEW":"NOT_EVALUATED",knownFail,
  lower:Boolean(peak&&(values.length<names.length||values.some(v=>v.s==="NOT_EVALUATED")))};
}
const memberPoint=(m,end)=>end==="i"?[m.xi_m,m.yi_m,m.zi_m]:[m.xj_m,m.yj_m,m.zj_m];
export function componentHeatData(model,result,scope,{combo="",metric="governing",registry=null}={}){
 const c=result?.component_design??{},code=model.code_basis??result?.steel_design?.code_basis??null,all=[];
 const ul=Object.keys(result?.combination_factors?.ULS??{}),sl=Object.keys(result?.combination_factors?.SLS??{});
 const named=names=>combo?(names.includes(combo)?[combo]:[]):names;
 if(scope==="aci_breakout"){
  const selected=metric.slice(7),names=named(ul);
  for(const sp of model.supports??[]){
   const group=(registry?.receipts??[]).filter(r=>r.entity_kind==="supports"&&r.entity_id===sp.id&&names.includes(r.combo_id)&&r.check_id.startsWith("US.ACI."));
   const rows=group.filter(r=>r.check_id===selected&&r.evaluation==="EVALUATED"&&finite(r.utilization)),g=rows.reduce((a,b)=>!a||b.utilization>a.utilization?b:a,null);
   const diagnostic=group.filter(r=>r.check_id===selected&&finite(r.diagnostic_utilization)).reduce((a,b)=>!a||b.diagnostic_utilization>a.diagnostic_utilization?b:a,null);
   const ownFail=rows.some(r=>r.status==="FAIL")||diagnostic?.status==="FAIL",unlinkedFail=!group.length&&own(c.connections,sp.id)?.status==="FAIL",other=group.filter(r=>r.check_id!==selected&&r.status==="FAIL").reduce((a,b)=>!a||b.utilization>a.utilization?b:a,null);
   const item=datum({id:sp.id,kind:"supports",code:"ACI 318M-19",scope:"Exact isolated anchor limit state; whole anchorage not evaluated",source:g||diagnostic?"clause_registry.receipts["+(g??diagnostic).receipt_id+"]":"clause_registry.receipts",status:ownFail?"FAIL":g?"REVIEW":"NOT_EVALUATED",ratio:g?.utilization,combo:(g??diagnostic)?.combo_id,lower:rows.length<names.length&&!!g,anchor:sp.xyz_m,warning:(g?.reason??diagnostic?.reason??"No current assessed source-declared breakout.")+(other?" Other isolated breakout failed.":unlinkedFail?" A known component failure is reported; exact clause receipt unavailable.":""),knownFail:!!other||unlinkedFail,scopeStatus:ownFail?"FAIL":g?"REVIEW":"NOT_EVALUATED"});
   item.receiptId=(g??diagnostic)?.receipt_id??null;if(!g&&diagnostic){item.rawRatio=diagnostic.diagnostic_utilization;item.label=ownFail?"DIAG FAIL":"N/E diag";}item.otherFailureReceiptId=other?.receipt_id??null;item.otherFailureLabel=other?.clause??null;all.push(item);
  }
 }else if(scope==="baseplates"){
  for(const s of model.supports??[]){
   const r=own(c.connections,s.id),status=textStatus(r?.status),valid=["REVIEW","PASS","FAIL"].includes(status);
   if(["aci_source_declared_static_breakout","aci_source_declared_base_limits"].includes(r?.screen_tier)){all.push(datum({id:s.id,kind:"supports",code,scope:"Combined baseplate / anchor design NOT_EVALUATED",source:"component_design.connections."+s.id,status:"NOT_EVALUATED",ratio:null,anchor:s.xyz_m,knownFail:status==="FAIL",scopeStatus:"NOT_EVALUATED",warning:r.reason+" Use ACI isolated anchor scope for actual clause UR."}));continue;}
   all.push(datum({id:s.id,kind:"supports",code,scope:"Reported baseplate / anchor combined screen",source:"component_design.connections."+s.id,
    status,ratio:valid?r?.gov_ur:null,combo:r?.detail?.["Gov. Combo"]??null,anchor:s.xyz_m,
    warning:r?.reason??r?.advisory??"Physical host or baseplate resistance not evaluated; support restraint is not capacity."}));
  }
 }else if(scope==="joints"){
  const supports=new Set((model.supports??[]).map(s=>s.port_id)),inc=new Map(),members=new Map((model.members??[]).map(m=>[m.id,m]));
  for(const m of members.values())for(const end of ["i","j"]){const p=end==="i"?m.ni_port:m.nj_port;if(!inc.has(p))inc.set(p,[]);inc.get(p).push({m,end});}
  const reported=c.joint_connections?.checks??[];
  for(const [port,ends] of inc)if(!supports.has(port)&&ends.length>=2)for(const {m,end} of ends){
   const matches=reported.filter(q=>q.member_id===m.id&&q.end===end),r=matches.length===1?matches[0]:null;
   if(metric.startsWith("clause:")){
    const names=named(ul),cid=metric.slice(7);
    const group=(registry?.receipts??[]).filter(x=>{if(x.entity_kind!=="member_end"||!names.includes(x.combo_id))return false;try{const pair=JSON.parse(x.entity_id);return Array.isArray(pair)&&pair.length===2&&pair[0]===m.id&&pair[1]===end;}catch{return false;}});
    const entityId=group[0]?.entity_id??JSON.stringify([m.id,end]);
    const rows=group.filter(x=>x.check_id===cid),valid=rows.filter(x=>x.evaluation==="EVALUATED"&&finite(x.utilization));
    const peak=valid.reduce((a,b)=>!a||b.utilization>a.utilization?b:a,null),diag=rows.filter(x=>finite(x.diagnostic_utilization)).reduce((a,b)=>!a||b.diagnostic_utilization>a.diagnostic_utilization?b:a,null);
    const bound=rows.filter(x=>finite(x.conservative_screen_ur)).reduce((a,b)=>!a||b.conservative_screen_ur>a.conservative_screen_ur?b:a,null);
    const picked=peak??diag??bound;
    const ownFail=rows.some(x=>x.status==="FAIL"),other=group.find(x=>x.check_id!==cid&&x.status==="FAIL");
    const item=datum({id:m.id+" / "+end,kind:"joint_end",selectId:m.id,end,code,scope:"Isolated AISC Chapter J limit state; not whole joint",source:picked?"clause_registry.receipts["+picked.receipt_id+"]":"clause_registry.receipts",status:ownFail?"FAIL":peak?"REVIEW":"NOT_EVALUATED",ratio:peak?.utilization,combo:picked?.combo_id,lower:valid.length<names.length&&!!peak,warning:picked?.reason??"No assessed source-declared connection path.",knownFail:!!other,scopeStatus:ownFail?"FAIL":peak?"REVIEW":"NOT_EVALUATED",anchor:memberPoint(m,end)});
    item.entityId=entityId;item.receiptId=picked?.receipt_id??null;if(!peak&&!diag&&bound){item.label="BOUND · N/E";item.rawRatio=null;}if(!peak&&diag){item.rawRatio=diag.diagnostic_utilization;item.label=ownFail?"DIAG FAIL":"N/E diag";}item.otherFailureReceiptId=other?.receipt_id??null;item.otherFailureLabel=other?.clause??null;all.push(item);continue;
   }
   const q=selectMax(r?.cases,named(ul),v=>v?.ur,v=>textStatus(v?.status));
   all.push(datum({id:m.id+" / "+end,kind:"joint_end",selectId:m.id,end,code,scope:"Isolated explicit internal member-end connection check",source:"component_design.joint_connections.checks/"+m.id+"/"+end,
    ...q,knownFail:q.knownFail||(!combo&&r?.status==="FAIL"),warning:r?.reason??"Unconfigured or partial connection resistance is not inferred.",anchor:memberPoint(m,end)}));
  }
 }else if(scope==="footing_bearing"||scope==="footing_rc"){
  for(const f of model.foundations??[]){
   const row=own(c.foundations,f.id),base={id:f.id,kind:"foundations",code,anchor:null,source:"component_design.foundations."+f.id};
   if(metric.startsWith("clause:")){
    const cid=metric.slice(7),names=named(scope==="footing_bearing"?sl:ul);
    const group=(registry?.receipts??[]).filter(r=>r.entity_kind==="foundations"&&r.entity_id===f.id&&names.includes(r.combo_id)&&r.check_id.startsWith("US.ACI.PAD."));
    const rows=group.filter(r=>r.check_id===cid),valid=rows.filter(r=>r.evaluation==="EVALUATED"&&finite(r.utilization)),peak=valid.reduce((a,b)=>!a||b.utilization>a.utilization?b:a,null);
    const ownFail=rows.some(r=>r.status==="FAIL"),other=group.find(r=>r.check_id!==cid&&r.status==="FAIL");
    const item=datum({...base,scope:"Isolated ACI square pad limit state; not whole foundation",source:peak?"clause_registry.receipts["+peak.receipt_id+"]":"clause_registry.receipts",status:ownFail?"FAIL":peak?"REVIEW":"NOT_EVALUATED",ratio:peak?.utilization,combo:peak?.combo_id,warning:peak?.reason??row?.reason??"No current assessed ACI foundation declaration.",knownFail:!!other,scopeStatus:ownFail?"FAIL":peak?"REVIEW":"NOT_EVALUATED"});
    item.receiptId=peak?.receipt_id??null;item.otherFailureReceiptId=other?.receipt_id??null;item.otherFailureLabel=other?.clause??null;all.push(item);continue;
   }

   if(scope==="footing_bearing"){
    const q=selectMax(row?.cases,named(sl),v=>v?.state==="SLS"?v?.bearing?.ur:null,v=>v?.state==="SLS"?textStatus(v?.bearing?.status):"NOT_EVALUATED");
    all.push(datum({...base,...q,scope:"SLS allowable soil bearing only, not structural concrete or ULS geotechnical strength",warning:row?.bearing_basis??"Explicit SLS allowable and equilibrated contact required."}));
   }else{
    const struct=row?.structural_design,field=RC_METRICS.find(x=>x[0]===metric)?.[2],status=textStatus(struct?.status??struct?.Status);
    // Legacy combined foundation screens can contain demand-based placeholder
    // flexure = 1 with missing installed bars. Do not expose it as resistance.
    const valid=field&&["REVIEW","PASS","FAIL"].includes(status)&&!struct?.coverage_gaps?.length;
    const u=valid?struct[field]:null;
    all.push(datum({...base,status:finite(u)&&u>1?"FAIL":finite(u)?"REVIEW":"NOT_EVALUATED",scopeStatus:finite(u)&&u>1?"FAIL":finite(u)?"REVIEW":"NOT_EVALUATED",knownFail:status==="FAIL",ratio:u,scope:"Reported RC "+(field??"selected limit state")+"; not soil bearing",source:base.source+".structural_design."+field,
      warning:(status==="FAIL"&&!(finite(u)&&u>1)?"Overall footing structural screen FAILED; selected metric does not establish that failure. ":"")+(struct?.reason??((Array.isArray(struct?.coverage_gaps)?struct.coverage_gaps.join("; "):"")||"Concrete screen is bounded; only explicitly covered structural resistance is shown."))}));
   }
  }
 }else if(scope==="sleepers"){
  for(const s of model.sleepers??[]){
   const r=own(c.sleepers,s.id),names=named(metric==="bearing"||metric==="sliding"?sl:ul),cases=r?.cases;
   if(metric.startsWith("clause:")){
    const group=(registry?.receipts??[]).filter(x=>x.entity_kind==="sleepers"&&x.entity_id===s.id&&names.includes(x.combo_id)),cid=metric.slice(7),rows=group.filter(x=>x.check_id===cid),peak=rows.filter(x=>x.evaluation==="EVALUATED"&&finite(x.utilization)).reduce((a,b)=>!a||b.utilization>a.utilization?b:a,null);
    const bound=rows.filter(x=>finite(x.conservative_screen_ur)).reduce((a,b)=>!a||b.conservative_screen_ur>a.conservative_screen_ur?b:a,null);
    const picked=peak??diag??bound;
    const ownFail=rows.some(x=>x.status==="FAIL"),other=group.find(x=>x.check_id!==cid&&x.status==="FAIL");
    const item=datum({id:s.id,kind:"sleepers",code,scope:"Isolated ACI simple-span RC sleeper only",source:peak?"clause_registry.receipts["+peak.receipt_id+"]":"clause_registry.receipts",status:ownFail?"FAIL":peak?"REVIEW":"NOT_EVALUATED",ratio:peak?.utilization,combo:peak?.combo_id,warning:peak?.reason??r?.reason??"Source declaration not assessed.",knownFail:!!other,scopeStatus:ownFail?"FAIL":peak?"REVIEW":"NOT_EVALUATED"});
    item.receiptId=peak?.receipt_id??null;item.otherFailureReceiptId=other?.receipt_id??null;item.otherFailureLabel=other?.clause??null;all.push(item);continue;
   }
   let q;
   if(metric==="bearing")q=selectMax(cases,names,v=>v?.state==="SLS"?v?.bearing_ur_sls:null,v=>v?.state==="SLS"&&finite(v?.bearing_ur_sls)?"REVIEW":"NOT_EVALUATED");
   else if(metric==="sliding")q=selectMax(cases,names,v=>v?.sliding_ur,v=>textStatus(v?.sliding_status));
   else if(metric==="rc_flexure"||metric==="rc_shear")q=selectMax(cases,names,v=>v?.rc_check?.[metric==="rc_flexure"?"flexure_ur":"shear_ur"],v=>textStatus(v?.rc_check?.status),true);
   else q=selectMax(cases,names,v=>v?.steel_screen?.gov_ur,v=>textStatus(v?.steel_screen?.status)); 
   all.push(datum({id:s.id,kind:"sleepers",code,scope:"Sleeper "+(SL_METRICS.find(x=>x[0]===metric)?.[1]??"selected check")+" only",source:"component_design.sleepers."+s.id+".cases",...q,
    warning:r?.basis??"Sleeper selected family not evaluated; no shadow resistance or undefined zero."}));
  }
 }
 return all;
}
