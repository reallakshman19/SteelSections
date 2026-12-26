const demandHeld=r=>["PHYSICAL_EQUILIBRIUM_FAIL","PHYSICAL_EQUILIBRIUM_NOT_EVALUATED"].includes(r?.demand_integrity_status);
// View-only projection of actual solver resistance records, never stress inference.
const finite=x=>typeof x==="number"&&Number.isFinite(x);
export const UR_BINS=Object.freeze([
  {key:"u0",min:0,max:.25,stroke:"#0e766d",label:"0–<0.25"},
  {key:"u1",min:.25,max:.5,stroke:"#31843d",label:"0.25–<0.50"},
  {key:"u2",min:.5,max:.75,stroke:"#b69600",label:"0.50–<0.75"},
  {key:"u3",min:.75,max:.9,stroke:"#d57511",label:"0.75–<0.90"},
  {key:"u4",min:.9,max:1,stroke:"#ae520c",label:"0.90–1.00"},
  {key:"u5",min:1,max:Infinity,stroke:"#c5222b",label:">1.00"}
]);
const missing={stroke:"#667085",dash:"7 4 2 4",label:"N/E or not reported"};
const hard={stroke:"#c5222b",dash:"10 3",label:"Known failure"};
export const UR_STYLES=Object.freeze(Object.fromEntries([
  ...UR_BINS.flatMap(b=>[[b.key,{...b,dash:"none"}],[b.key+"-review",{...b,dash:"3 3"}]]),
  ["missing",missing],["hard",hard],
]));
export function urBin(value){
  if(!finite(value)||value<0)return null;
  return UR_BINS.find(b=>value>=b.min&&(b.key==="u4"?value<=1:b.key==="u5"?value>1:value<b.max))?.key??null;
}
function shortRatio(value){
  if(value===0)return "0";
  // Never round a known ratio > 1 down to an apparently compliant 1.00.
  const rounded=Number(value.toPrecision(3));
  return urBin(rounded)!==urBin(value)?String(value):String(rounded);
}
export function memberHeatDatum(result,id){
  const rows=result?.steel_design?.members;
  const r=rows&&Object.hasOwn(rows,id)?rows[id]:null;
  const status=typeof r?.Status==="string"?r.Status:(result?.steel_design?.status==="NOT_EVALUATED"?"NOT_EVALUATED":"NOT_REPORTED");
  const raw=finite(r?.["Gov. UR"])&&r["Gov. UR"]>=0?r["Gov. UR"]:finite(r?.["Diagnostic Gov. UR"])?r["Diagnostic Gov. UR"]:null;
  if(demandHeld(r)){const fail=status==="FAIL"||raw>1;return {id,status:fail?"FAIL":"NOT_EVALUATED",ratio:null,rawRatio:raw,lowerBound:false,hardFailure:fail,fail,review:false,style:fail?"hard":"missing",label:fail?"DIAG FAIL":"N/E diag",combo:r["Gov. Combo"]??null,code:result?.steel_design?.code_basis??null,sourcePath:"result.steel_design.members."+id,scope:(r.demand_integrity_status==="PHYSICAL_EQUILIBRIUM_FAIL"?"Unbalanced":"Unverified")+" named ULS · diagnostic only",warning:r["Review warnings"]};}
  const lower=r?.["Gov. UR is lower bound"]===true;
  const hardFailure=Boolean(r?.resistance_limit)||status==="FAIL"&&(raw===null||raw<=1);
  const assessed=["PASS","REVIEW","FAIL"].includes(status)&&raw!==null&&!r?.resistance_limit;
  const ratio=assessed?raw:null;
  const fail=status==="FAIL"||(assessed&&ratio>1)||Boolean(r?.resistance_limit);
  const review=assessed&&(status==="REVIEW"||lower);
  let style="missing";
  if(fail&&(hardFailure||ratio===null))style="hard";
  else if(assessed){const b=urBin(ratio);style=b+(review&&!fail?"-review":"");}
  const label=hardFailure?(ratio===null?"FAIL":"FAIL "+(lower?"≥":"")+shortRatio(ratio)):
    fail?(ratio===null?"FAIL":(lower?"≥":"")+shortRatio(ratio)):
    assessed?(lower?"≥":"")+shortRatio(ratio)+(review?"*":""):"N/E";
  return {id,status,ratio,rawRatio:raw,lowerBound:lower,hardFailure,fail,review,style,label,
    combo:typeof r?.["Gov. Combo"]==="string"?r["Gov. Combo"]:null,
    code:r?.code??result?.steel_design?.code_basis??null,
    sourcePath:"result.steel_design.members."+id,
    scope:r?.scope??"Reported governing member utilization; not design approval",
    warning:r?.resistance_limit?.reason??r?.["Review warnings"]??r?.reason??null};
}

export function heatTitle(d){return [d.id,d.code,d.status,d.ratio===null?"No comparable reported ratio":(d.lowerBound?"UR ≥ ":"UR ")+String(d.ratio),d.combo??"Governing case not reported",d.warning,d.scope,d.sourcePath].filter(Boolean).join(" · ");}

/** Deterministic screen-space labels, independent of physical model and code.
 * Candidate is an actual projected member midpoint. Label location may move;
 * anchor never moves and the leader points back to it. No visibility inference.
 */
export function placeHeatLabels(candidates,{width,height,font=13,mode="priority",selectedIds=[],limit,obstacles=[]}={}){
  const selected=new Set(selectedIds);
  const cap=limit??(mode==="all"?150:60);
  const visible=candidates.filter(c=>finite(c.x)&&finite(c.y)&&c.x>=0&&c.x<=width&&c.y>=0&&c.y<=height);
  if(mode==="off")return {labels:[],visible:visible.length,eligible:0,omitted:0,failedOmitted:0};
  const byRatio=(a,b)=>(b.datum.ratio??-1)-(a.datum.ratio??-1)||a.datum.id.localeCompare(b.datum.id);
  const order=visible.slice().sort((a,b)=>{
    const rank=c=>selected.has(c.datum.id)?0:(c.datum.fail||c.datum.overallFailure)?1:c.datum.ratio!==null?2:3;
    return rank(a)-rank(b)||byRatio(a,b);
  });
  let ordinary=0,unknown=0;
  const eligible=mode==="all"?order:order.filter(c=>{
    if(selected.has(c.datum.id)||c.datum.fail||c.datum.overallFailure)return true;
    if(c.datum.ratio!==null)return ordinary++<10;
    return unknown++<5;
  });
  const labels=[],rects=obstacles.filter(b=>[b.x,b.y,b.w,b.h].every(finite)&&b.w>0&&b.h>0).slice(0,500),pad=3;
  // Accommodate ascender/descender bounds of real system fonts on Windows.
  const gap=font*.45,hh=font*1.6;
  function overlaps(b){return rects.some(a=>b.x<a.x+a.w+pad&&b.x+b.w+pad>a.x&&b.y<a.y+a.h+pad&&b.y+b.h+pad>a.y);}
  for(const c of eligible){
    if(labels.length>=cap)break;
    const label=c.datum.label,ww=Math.max(font*1.5,label.length*font*.68)+font*.45;
    // Place next to actual line; try eight positions at three radii, keeping all
    // geometrical data and exact member ID attached to the original anchor.
    let dest=null;
    for(const r of [gap,hh*1.5,hh*2.5,hh*3.5]){
      const positions=[[c.x+r,c.y-hh-r],[c.x+r,c.y+r],[c.x-ww-r,c.y-hh-r],[c.x-ww-r,c.y+r],[c.x-ww/2,c.y-hh-r],[c.x-ww/2,c.y+r],[c.x+r,c.y-hh/2],[c.x-ww-r,c.y-hh/2]];
      for(const [x,y] of positions){
        const rect={x,y,w:ww,h:hh};
        if(x>=2&&y>=2&&x+ww<=width-2&&y+hh<=height-2&&!overlaps(rect)){dest=rect;break;}
      }
      if(dest)break;
    }
    if(!dest)continue;
    rects.push(dest);labels.push({...c,rect:dest,selected:selected.has(c.datum.id)});
  }
  const shown=new Set(labels.map(c=>c.datum.id));
  return {labels,visible:visible.length,eligible:eligible.length,omitted:visible.length-labels.length,
    failedOmitted:visible.filter(c=>(c.datum.fail||c.datum.overallFailure)&&!shown.has(c.datum.id)).length};
}

// Family-specific ratios are source fields, not new computed capacity equations.
export const UR_METRICS=Object.freeze([
 ["governing","Governing member UR",null],
 ["shear","Reported shear UR","Shear UR"],
 ["torsion","Reported torsion UR","Torsion UR"],
 ["local","Reported local interaction UR","Local UR"],
 ["buckling","Reported buckling interaction UR","Buckling UR"],
 ["amplified","Reported amplified interaction UR","Amplified interaction UR"],
 ["h1","AISC H1 interaction (sampled lower bound)","H1 Interaction UR"],
 ["d2","AISC D2 tension (scoped)","D2 Tension UR"],
 ["g2","AISC G2 major-web shear (scoped)","G2 Major Shear UR"],
 ["g6","AISC G6 minor shear (scoped)","G6 Minor Shear UR"],
 ["g5","AISC G5 round HSS shear (scoped)","G5 Round HSS Shear UR"],
 ["e3","AISC E3 flexural compression (scoped)","E3 Flexural Compression UR"],
 ["f2y","AISC F2 major yielding (scoped)","F2 Major Yielding UR"],
 ["f2ltb","AISC F2 unbraced segment flexure","F2 Segment Flexure UR"]
]);
const clauseIndexCache=new WeakMap();
function clauseHeatIndex(registry){
 if(!registry||registry.schema!=="steel-sections/clauses/1")return null;
 if(clauseIndexCache.has(registry))return clauseIndexCache.get(registry);
 const members=new Map(),metrics=new Map(),defs=new Map((registry.definitions??[]).map(d=>[d.check_id,d]));
 for(const r of registry.receipts??[]){
  if(r.entity_kind!=="members")continue;
  const perMember=members.get(r.entity_id)??new Map();members.set(r.entity_id,perMember);
  const rows=perMember.get(r.check_id)??new Map();perMember.set(r.check_id,rows);
  if(rows.has(r.combo_id))throw Error("Duplicate clause heat receipt");
  rows.set(r.combo_id,r);
  if((r.evaluation==="EVALUATED"&&finite(r.utilization)&&r.utilization>=0)||finite(r.diagnostic_utilization)){
   const d=defs.get(r.check_id);
   // Stable registered family wording; the branch H1-1a/-1b belongs to the
   // exact case receipt, never the last examined receipt's menu caption.
   metrics.set(r.check_id,["clause:"+r.check_id,(d?.code??r.code??"")+" "+(d?.clause??r.check_id)+" · "+(d?.mechanism_id??r.mechanism_id)]);
  }
 }
 const idx={members,metrics};clauseIndexCache.set(registry,idx);return idx;
}
function explicitASDCaseNames(result){
 const members=Object.values(result?.steel_design?.members??{});
 return Object.keys(result?.combination_factors?.SLS??{}).filter(k=>members.some(m=>m.case_checks?.[k]?.["Independent source check method"]==="ASD"));
}
export function heatScopes(result,registry=null){
 const actual=[...Object.keys(result?.combination_factors?.ULS??{}),...explicitASDCaseNames(result)];
 const members=Object.values(result?.steel_design?.members??{});
 const combos=actual.filter(name=>members.some(m=>m.case_checks&&Object.hasOwn(m.case_checks,name)));
 const metrics=UR_METRICS.filter(([key,,field])=>key==="governing"||combos.some(name=>members.some(m=>finite(m.case_checks?.[name]?.[field]))));
 const indexed=clauseHeatIndex(registry);
 return {combos,metrics:[...metrics,...(indexed?[...indexed.metrics.values()].sort((a,b)=>a[0].localeCompare(b[0])):[])]};
}
function clauseHeatDatum(result,id,{combo,metric,registry}){
 const names=[...Object.keys(result?.combination_factors?.ULS??{}),...(metric==="clause:US.H1B16"?explicitASDCaseNames(result):[])].filter(k=>!combo||k===combo);
 const base={id,code:result?.steel_design?.code_basis??null,combo:combo||null,ratio:null,rawRatio:null,status:"NOT_EVALUATED",lowerBound:false,hardFailure:false,fail:false,review:false,style:"missing",label:"N/E",scope:"Exact clause receipt, not complete design",sourcePath:"clause_registry.receipts",warning:null,receiptId:null};
 const all=result?.steel_design?.members?.[id]?.case_checks??{};
 const family=clauseHeatIndex(registry)?.members.get(id)??new Map(),cid=metric.slice(7);
 const rows=family.get(cid)??new Map();
 const actual=names.map(k=>rows.get(k)).filter(r=>r?.evaluation==="EVALUATED"&&finite(r.utilization)&&r.utilization>=0);
 const ownFail=names.some(k=>rows.get(k)?.status==="FAIL");
 const otherRows=[...family.entries()].filter(([check])=>check!==cid).flatMap(([,cases])=>names.map(k=>cases.get(k)).filter(r=>r?.status==="FAIL"));
 const knownAny=names.some(k=>all[k]?.Status==="FAIL")||ownFail||otherRows.length>0;
 const otherFailureReceipt=otherRows.reduce((a,b)=>!a||(b.utilization??-1)>(a.utilization??-1)?b:a,null);
 const otherFailureReceiptId=otherFailureReceipt?.receipt_id??null;
 const otherFailureLabel=otherFailureReceipt?otherFailureReceipt.clause+" · "+otherFailureReceipt.combo_id:"A separate reported member check";
 const otherWarning=knownAny&&!ownFail?otherFailureLabel+" failed; selected clause status is unchanged. ":"";
 const diag=names.map(k=>rows.get(k)).filter(r=>finite(r?.diagnostic_utilization)).reduce((a,b)=>!a||b.diagnostic_utilization>a.diagnostic_utilization?b:a,null);
 if(!actual.length&&diag)return {...base,combo:diag.combo_id,receiptId:diag.receipt_id,rawRatio:diag.diagnostic_utilization,fail:ownFail,hardFailure:ownFail,status:ownFail?"FAIL":"NOT_EVALUATED",style:ownFail?"hard":"missing",label:ownFail?"DIAG FAIL":"N/E diag",warning:diag.reason,scope:"Physical equilibrium FAIL; numeric diagnostic only"};
 if(!actual.length)return {...base,fail:ownFail,overallFailure:knownAny&&!ownFail,otherFailureReceiptId,otherFailureLabel,hardFailure:ownFail,status:ownFail?"FAIL":"NOT_EVALUATED",style:ownFail?"hard":"missing",label:ownFail?"FAIL / N/E":"N/E",warning:otherWarning+"Selected clause has no assessed ratio."};
 const g=actual.reduce((a,b)=>b.utilization>a.utilization?b:a);
 const ratio=g.utilization,lower=actual.length!==names.length||actual.some(r=>r.ratio_kind==="SAMPLED_LOWER_BOUND"),fail=ownFail||ratio>1;
 const review=!fail;
 return {...base,code:g.code,combo:g.combo_id,ratio,rawRatio:ratio,receiptId:g.receipt_id,lowerBound:lower,status:fail?"FAIL":"REVIEW",review,fail,
   overallFailure:knownAny&&!fail,otherFailureReceiptId,otherFailureLabel,
   style:fail?(ratio>1?"u5":"hard"):urBin(ratio)+"-review",
   label:(lower?"≥":"")+shortRatio(ratio)+(fail?"":"*"),
   sourcePath:"clause_registry.receipts["+g.receipt_id+"]",scope:"Exact "+g.clause+" · "+g.mechanism_id+" · "+g.validation,warning:otherWarning+(diag?"Unbalanced selected ULS has retained diagnostic ratio "+String(diag.diagnostic_utilization)+". ":"")+(lower?"Lower bound or incomplete selected case coverage. ":"")+(g.reason??"")};
}
export function scopedMemberHeatDatum(result,id,{combo="",metric="governing",registry=null}={}){
 if(metric.startsWith("clause:"))return clauseHeatDatum(result,id,{combo,metric,registry});
 if(!combo&&metric==="governing")return memberHeatDatum(result,id);
 const r=result?.steel_design?.members?.[id];
 const code=result?.steel_design?.code_basis??null;
 const map=r?.case_checks??{};
 const available=[...Object.keys(result?.combination_factors?.ULS??{}),...explicitASDCaseNames(result)];
 const names=combo?(available.includes(combo)?[combo]:[]):available;
 const base={id,code,combo:combo||null,ratio:null,rawRatio:null,status:"NOT_EVALUATED",lowerBound:false,hardFailure:false,fail:false,review:false,style:"missing",label:"N/E",
   scope:"Non-governing case or family not assessed; no envelope substituted",sourcePath:"result.steel_design.members."+id+".case_checks",warning:null};
 if(metric==="governing"){
  const c=names.length===1&&Object.hasOwn(map,combo)?map[combo]:null;
  if(!c)return base;
  const projected=memberHeatDatum({steel_design:{code_basis:code,members:{[id]:c}}},id);
  return {...projected,combo,scope:demandHeld(c)?projected.scope:c.scope??"Actual concurrent member check; not overall envelope or design approval",sourcePath:base.sourcePath+"."+combo};
 }
 const def=UR_METRICS.find(([key])=>key===metric);
 if(!def||!def[2])return base;
 const [,title,field]=def;
 const assessed=names.flatMap(n=>Object.hasOwn(map,n)&&!demandHeld(map[n])&&finite(map[n][field])&&map[n][field]>=0?[{name:n,ratio:map[n][field],check:map[n]}]:[]);
 const knownFailures=names.filter(n=>map[n]?.Status==="FAIL");
 if(names.length===1&&demandHeld(map[names[0]])){const c=map[names[0]],p=memberHeatDatum({steel_design:{code_basis:code,members:{[id]:c}}},id);return {...p,combo:names[0],rawRatio:finite(c[field])?c[field]:p.rawRatio};}
 if(!assessed.length)return {...base,fail:knownFailures.length>0,hardFailure:knownFailures.length>0,status:knownFailures.length?"FAIL":"NOT_EVALUATED",style:knownFailures.length?"hard":"missing",label:knownFailures.length?"FAIL / N/E":"N/E",warning:"Selected family has no meaningful reported ratio; any known member check failure is retained."};
 const governing=assessed.reduce((a,b)=>b.ratio>a.ratio?b:a);
 const ratio=governing.ratio,incomplete=assessed.length<names.length,lower=incomplete||assessed.some(v=>(v.check.metric_lower_bounds?.[field]??v.check["Gov. UR is lower bound"])===true),knownFail=knownFailures.length>0,fail=knownFail||ratio>1;
 const source=governing.check.method_checks?.[metric==="d2"?"D2":metric==="h1"?"H1":""]??governing.check;
 return {...base,code:source.code??base.code,combo:governing.name,ratio,rawRatio:ratio,lowerBound:lower,status:fail?"FAIL":"REVIEW",review:!fail,fail,hardFailure:false,
   style:fail?(ratio>1?"u5":"hard"):urBin(ratio)+"-review",
   label:(knownFail&&ratio<=1?"! ":"")+(lower?"≥":"")+shortRatio(ratio)+(fail?"":"*"),
   sourcePath:base.sourcePath+"."+governing.name+"."+field,
   scope:(source.scope??title)+" (source returned; not a separate design approval)",
   warning:(governing.check["Review warnings"]?governing.check["Review warnings"]+" ":"")+(knownFail?"Known member check failure in selected scope (not necessarily this ratio). ":"")+(incomplete?"Some selected combinations lack a meaningful family ratio; shown maximum is a lower bound. ":"")+(lower&&!incomplete?"Source records a sampled lower bound. ":"")+"Family ratio taken from original reported value, which may be source-rounded. No missing term is inferred."};
}
export const UR_FILTERS=[["all","All entities"],["fail","Known failure"],["high","Above threshold + failures"],["missing","N/E + failures"],["review","Review + failures"]];
export function heatFilterMatches(d,filter,threshold=.9){
 if(filter==="all"||d.fail||d.overallFailure)return true;
 if(filter==="fail")return false;
 if(filter==="high")return d.ratio!==null&&d.ratio>=threshold;
 if(filter==="missing")return d.ratio===null;
 if(filter==="review")return d.review||d.status==="REVIEW";
 return false;
}
