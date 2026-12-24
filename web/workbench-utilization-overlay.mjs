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
  const raw=finite(r?.["Gov. UR"])&&r["Gov. UR"]>=0?r["Gov. UR"]:null;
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
    code:result?.steel_design?.code_basis??null,
    sourcePath:"result.steel_design.members."+id,
    scope:"Reported governing member utilization; not design approval",
    warning:r?.resistance_limit?.reason??r?.["Review warnings"]??r?.reason??null};
}

export function heatTitle(d){return [d.id,d.code,d.status,d.ratio===null?"No comparable reported ratio":(d.lowerBound?"UR ≥ ":"UR ")+String(d.ratio),d.combo??"Governing case not reported",d.warning,d.scope].filter(Boolean).join(" · ");}

/** Deterministic screen-space labels, independent of physical model and code.
 * Candidate is an actual projected member midpoint. Label location may move;
 * anchor never moves and the leader points back to it. No visibility inference.
 */
export function placeHeatLabels(candidates,{width,height,font=13,mode="priority",selectedIds=[],limit}={}){
  const selected=new Set(selectedIds);
  const cap=limit??(mode==="all"?150:60);
  const visible=candidates.filter(c=>finite(c.x)&&finite(c.y)&&c.x>=0&&c.x<=width&&c.y>=0&&c.y<=height);
  if(mode==="off")return {labels:[],visible:visible.length,eligible:0,omitted:0,failedOmitted:0};
  const byRatio=(a,b)=>(b.datum.ratio??-1)-(a.datum.ratio??-1)||a.datum.id.localeCompare(b.datum.id);
  const order=visible.slice().sort((a,b)=>{
    const rank=c=>selected.has(c.datum.id)?0:c.datum.fail?1:c.datum.ratio!==null?2:3;
    return rank(a)-rank(b)||byRatio(a,b);
  });
  let ordinary=0,unknown=0;
  const eligible=mode==="all"?order:order.filter(c=>{
    if(selected.has(c.datum.id)||c.datum.fail)return true;
    if(c.datum.ratio!==null)return ordinary++<10;
    return unknown++<5;
  });
  const labels=[],rects=[],pad=3;
  const gap=font*.45,hh=font*1.3;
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
    failedOmitted:visible.filter(c=>c.datum.fail&&!shown.has(c.datum.id)).length};
}
