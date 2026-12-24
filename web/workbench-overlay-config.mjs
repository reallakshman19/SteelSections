// View preferences only; no canonical model or engineering settings are edited.
export const LABEL_GROUPS=Object.freeze(["model","restraints","loads","sources","connections","results"]);
export const LABEL_DEFAULT=Object.freeze({groups:LABEL_GROUPS,scope:"selected",font:11,density:48});
export const OVERLAY_PRESETS=Object.freeze({
 model:{groups:["model","restraints","connections"],scope:"selected",mode:"off"},
 loads:{groups:["loads","sources"],scope:"selected",mode:"off"},
 strength:{groups:["model"],scope:"critical",mode:"utilization"},
 "strength-ur":{groups:["results"],scope:"critical",mode:"ur",density:24},
 "actions":{groups:["results"],scope:"selected",mode:"station"},
 "service-values":{groups:["results"],scope:"selected",mode:"displacement"},
 "support-values":{groups:["results"],scope:"selected",mode:"reaction-values"},
 service:{groups:["model","restraints"],scope:"selected",mode:"deflection"},
 "connection-results":{groups:["results"],scope:"visible",mode:"baseplate",density:24},
 connections:{groups:["connections","restraints"],scope:"selected",mode:"off"},
});
export function normalizeLabelConfig(raw={}){
 return {groups:LABEL_GROUPS.filter(g=>(raw.groups??LABEL_GROUPS).includes(g)),scope:["selected","visible","critical"].includes(raw.scope)?raw.scope:"selected",font:[9,11,13].includes(raw.font)?raw.font:11,density:[24,48,72].includes(raw.density)?raw.density:48};
}
export function labelGroup(link){
 const {kind,field}=link.target;
 if(field==="result_ur"||field==="result_signed"||field==="result_component")return "results";
 if(kind==="interface_loads")return field.startsWith("source")||field.startsWith("line_force_")?"sources":"loads";
 if(kind==="supports"||field.startsWith("release_"))return "restraints";
 if(kind==="joint_ports"&&field==="id")return "connections";
 return "model";
}
export function filterLabelLinks(links,config,overview=false){
 const groups=new Set(config.groups),filtered=links.filter(l=>groups.has(labelGroup(l)));
 if(!overview)return filtered;
 // One representative per enabled group. Full values remain on selection.
 const seen=new Set();return filtered.filter(l=>{const group=labelGroup(l);if(l.target.kind==="members"&&group==="restraints"&&l.value!==true)return false;if(seen.has(group))return false;seen.add(group);return true;});
}
// Deterministic bounded packing in viewport coordinates; never place labels
// beyond the canvas or on top of another label. Prioritize the selected entity.
export function placeOverlayLabels(items,W,H,font=11,density=48){
 const gap=3,h=font+9,w=Math.min(220+Math.max(0,font-11)*12,Math.max(100,W-10));
 const placed=[],clamp=(v,min,max)=>Math.max(min,Math.min(max,v));
 const overlaps=(a,b)=>a.x<b.x+b.w+gap&&a.x+a.w+gap>b.x&&a.y<b.y+b.h+gap&&a.y+a.h+gap>b.y;
 if(!Number.isFinite(W)||!Number.isFinite(H)||W<w+10||H<h+10)return placed;
 for(const item of items){
  if(placed.length>=density)break;
  const [ax,ay]=item.anchor;if(![ax,ay].every(Number.isFinite)||ax<0||ax>W||ay<0||ay>H)continue;
  let found=null;
  const rows=Math.floor((H-10)/(h+gap));
  for(let k=0;k<rows*3&&!found;k++){
   const step=k===0?0:Math.ceil(k/2)*(k%2?1:-1);
   const y=clamp(ay-35+step*(h+gap),5,H-h-5);
   for(const x0 of [ax+14,ax-w-14,ax+w+14,ax-2*w-14]){
    const r={x:clamp(x0,5,W-w-5),y,w,h};
    if(!placed.some(p=>overlaps(r,p))){found={...item,...r};break;}
   }
  }
  if(found)placed.push(found);
 }
 return placed;
}
