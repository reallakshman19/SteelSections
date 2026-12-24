import {UR_BINS} from "./workbench-utilization-overlay.mjs";
import {HEAT_SCOPES} from "./workbench-component-heat.mjs";
const NS="http://www.w3.org/2000/svg";
const el=(tag,attrs={},text=null)=>{const node=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))node.setAttribute(k,String(v));if(text!==null)node.textContent=text;return node;};
export function heatExportSource(snapshot,model,resultIdentity,revision){
 if(!snapshot?.svg||typeof resultIdentity!=="string"||!/^[a-f0-9]{64}$/i.test(resultIdentity)||snapshot.sourceIdentity!==resultIdentity||!model)throw Error("Current verified heat map and matching model identity required.");
 const original=snapshot.svg,box=original.getAttribute("viewBox")?.split(/\s+/).map(Number);
 if(!box||box.length!==4||!box.every(Number.isFinite)||box[2]<=0||box[3]<=0)throw Error("Current SVG view dimensions unavailable");
 const w=Math.max(box[2],1000), h=box[3], header=105;
 const root=el("svg",{width:w,height:h+header,viewBox:"0 0 "+w+" "+(h+header),role:"img","aria-label":"Current utilization overlay with source identity"});
 const data={schema:"steel-sections/heat-view-export/1",project_id:model.project_id??null,revision,canonical_sha256:resultIdentity,model_input_sha256:resultIdentity,code_basis:model.code_basis??null,
 scope:snapshot.scope,metric:snapshot.metric,combo:snapshot.combo,filter:snapshot.filter,threshold:snapshot.threshold,labels:snapshot.labels,view:snapshot.view,count:snapshot.count,engineering_qualified:false};
 root.append(el("metadata",{},JSON.stringify(data)),el("rect",{x:0,y:0,width:w,height:h+header,fill:"#fff"}));
 const label=(y,t,fs=14)=>root.append(el("text",{x:14,y,fill:"#17324c","font-family":"Arial, sans-serif","font-size":fs},t));
 label(18,"SteelSections · "+String(model.project_id??"Unnamed model")+" · revision "+revision+" · "+String(model.code_basis??"Code basis not reported"));
 label(38,(HEAT_SCOPES.find(v=>v[0]===snapshot.scope)?.[1]??snapshot.scope)+" · "+snapshot.metric+" · "+snapshot.combo+" · filter "+snapshot.filter+(snapshot.filter==="high"?" ≥"+snapshot.threshold:""));
 label(56,"Model input SHA-256: "+resultIdentity,12);
 let x=14;for(const bin of UR_BINS){
  root.append(el("line",{x1:x,y1:72,x2:x+22,y2:72,stroke:bin.stroke,"stroke-width":5}));
  root.append(el("text",{x:x+27,y:76,fill:"#26384a","font-size":12,"font-family":"Arial, sans-serif"},bin.label));x+=125;
 }
 label(94,"* / dashed = review or scoped · ≥ lower bound · red FAIL / ! = known (possibly other metric) failure · gray N/E · view only, NOT design approval",12);
 original.setAttribute("x",(w-box[2])/2);original.setAttribute("y",header);original.setAttribute("width",box[2]);original.setAttribute("height",h);original.removeAttribute("tabindex");
 root.append(original);
 return {source:new XMLSerializer().serializeToString(root),width:w,height:h+header,metadata:data};
}
export async function heatExportPng(source){
 const url=URL.createObjectURL(new Blob([source.source],{type:"image/svg+xml;charset=utf-8"}));
 try{
  const img=new Image();img.src=url;await img.decode();
  const c=document.createElement("canvas");c.width=Math.ceil(source.width*2);c.height=Math.ceil(source.height*2);
  const ctx=c.getContext("2d");if(!ctx)throw Error("PNG encoder unavailable");ctx.drawImage(img,0,0,c.width,c.height);
  const blob=await new Promise(resolve=>c.toBlob(resolve,"image/png"));if(!blob)throw Error("PNG encoder failed");return blob;
 }finally{URL.revokeObjectURL(url);}
}
