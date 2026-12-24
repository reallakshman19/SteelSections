// Display the solver's reported concurrent governing check, never recalculate
// resistance, use legacy diagram gov_combo, or invent an absent term.
import {utilizationFor,sourceSteelDetails} from "./workbench-results-explorer.mjs";
export const UR_METRICS=Object.freeze([
 ["Gov. UR","Governing steel UR"],
 ["Shear UR","Reported shear UR"],
 ["Torsion UR","Reported torsion UR"],
 ["Local UR","Reported local interaction UR"],
 ["Buckling UR","Reported buckling UR"],
 ["Amplified interaction UR","Reported amplified interaction UR"],
]);
export const UR_DEFAULT_BANDS=Object.freeze([.5,.8,.95,1]);
export const UR_BAND_KEYS=Object.freeze(["blue","teal","yellow","orange","red"]);
export const UR_STYLES=Object.freeze({
 blue:{stroke:"#3279b7",dash:"none",symbol:"●"},
 teal:{stroke:"#087e80",dash:"none",symbol:"●"},
 yellow:{stroke:"#b78b00",dash:"none",symbol:"●"},
 orange:{stroke:"#c36416",dash:"none",symbol:"●"},
 red:{stroke:"#b3202b",dash:"none",symbol:"●"},
 fail:{stroke:"#a5232a",dash:"10 3",symbol:"▲",label:"Reported FAIL / resistance exhausted"},
 review:{stroke:"#8c5400",dash:"2 3",symbol:"◆",label:"Reported REVIEW / source incomplete"},
 lower:{stroke:"#924e13",dash:"6 2 1 2",symbol:"≥",label:"Reported governing UR lower bound"},
 missing:{stroke:"#586475",dash:"8 3 2 3",symbol:"○",label:"Not evaluated / not reported"},
});
const finiteNonnegative=v=>typeof v==="number"&&Number.isFinite(v)&&v>=0;
export function validateURBands(bands){
 if(!Array.isArray(bands)||bands.length!==4||!bands.every(v=>typeof v==="number"&&Number.isFinite(v))||
    !(bands[0]>0&&bands[0]<bands[1]&&bands[1]<bands[2]&&bands[2]<bands[3]&&bands[3]===1))
    throw Error("Visual bands must increase from positive values to the fixed UR = 1 limit.");
 return [...bands];
}
export function urBand(value,bands=UR_DEFAULT_BANDS){
 if(!finiteNonnegative(value))return null;
 const t=validateURBands(bands),i=t.findIndex(x=>value<=x);return UR_BAND_KEYS[i<0?4:i];
}
export function urLegend(bands=UR_DEFAULT_BANDS){
 const t=validateURBands(bands);
 return UR_BAND_KEYS.map((id,i)=>({id,...UR_STYLES[id],label:i===0?`≤ ${t[0]}`:i===4?`> ${t[3]}`:`> ${t[i-1]} to ${t[i]}`}));
}
export function reportedURMetric(result,id,metric="Gov. UR",bands=UR_DEFAULT_BANDS){
 if(!UR_METRICS.some(([key])=>key===metric))throw Error("Unsupported reported steel UR metric.");
 const check=utilizationFor(result,id),details=sourceSteelDetails(result,id);
 const raw=metric==="Gov. UR"?check.ur:details.find(([k])=>k===metric)?.[1];
 const value=finiteNonnegative(raw)?raw:null,band=urBand(value,bands);
 const lowerBound=metric==="Gov. UR"&&check.lowerBound;
 const governing=metric==="Gov. UR";
 // Reported governing combo is the source of these displayed subterms, not
 // an envelope of independently maximized shear/torsion/local/buckling.
 const source=check.combo;
 const paintKey=check.status==="FAIL"||check.hardFailure?"fail":
   value===null||!["PASS","REVIEW"].includes(check.status)?"missing":
   lowerBound?"lower":check.status==="REVIEW"||!source?"review":band;
 return {id,metric,value,band,paintKey,source,governing,lowerBound,overallLowerBound:check.lowerBound,
   status:check.status,overallUR:check.ur,hardFailure:check.hardFailure??null,warning:check.warning??null,
   scope:governing?"Reported governing member UR":"Reported term of governing member check (not independent maximum)"};
}
export function availableURMetrics(result){
 const ids=Object.keys(result?.steel_design?.members??{});
 if(!ids.length)return [];
 return UR_METRICS.filter(([key])=>key==="Gov. UR"||ids.some(id=>reportedURMetric(result,id,key).value!==null));
}
const rank=r=>r.hardFailure?0:r.status==="FAIL"||r.value!==null&&r.value>1?1:r.overallLowerBound||r.status==="REVIEW"?2:r.value!==null&&r.value>.95?3:4;
export function criticalURRows(model,result,metric="Gov. UR"){
 if(!result)return [];
 return (model?.members??[]).map(m=>reportedURMetric(result,m.id,metric))
   .filter(r=>rank(r)<4).sort((a,b)=>rank(a)-rank(b)||(b.value??-1)-(a.value??-1)||a.id.localeCompare(b.id));
}
export function urLabel(row){
 const value=row.value===null?"Not reported":(row.lowerBound?"≥ ":"")+String(row.value);
 return row.metric+": "+value+" · "+row.status+" · "+(row.source??"governing combination not reported")+(row.hardFailure?" · "+row.hardFailure:"");
}
