// OV08: standalone view-only snapshot. It does not solve, edit or infer data.
const NS="http://www.w3.org/2000/svg";
const sha=/^[0-9a-f]{64}$/i;
const clean=(v)=>String(v??"").replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g," ").trim();
const exactDigest=(v)=>typeof v==="string"&&sha.test(v)?v.toLowerCase():null;
export function annotationIdentity({projectId,revision,modelDigest,inputDigest,resultDigest,resultCurrent=false,mode="off",metric,caseLabel,scaleLabel,slice,view,theme="light",pendingDraft=false,labels=null,legendFilter=null}={}){
 const model_sha256=exactDigest(modelDigest),input_sha256=resultCurrent&&!pendingDraft?exactDigest(inputDigest):null,result_sha256=resultCurrent&&!pendingDraft?exactDigest(resultDigest):null;
 // A result is described as current only when the exact input/result bytes have
 // an identity and the caller independently verifies the matching revision.
 const state=pendingDraft?"DRAFT / VIEW ONLY":resultCurrent&&input_sha256&&result_sha256?"CURRENT SOLVED RESULT":"MODEL VIEW / NO VERIFIED RESULT";
 return {schema:"steelsections/annotated-view/v1",project_id:clean(projectId)||"Unnamed project",revision:clean(revision)||"Not reported",
  model_sha256,input_sha256,result_sha256,state,mode:state==="CURRENT SOLVED RESULT"?clean(mode)||"off":"off",
  metric:state==="CURRENT SOLVED RESULT"?clean(metric)||null:null,case_label:state==="CURRENT SOLVED RESULT"?clean(caseLabel)||null:null,
  scale_label:state==="CURRENT SOLVED RESULT"?clean(scaleLabel)||null:null,slice:clean(slice)||"All",view:clean(view)||"Current view",theme:theme==="dark"?"dark":"light",labels:labels&&typeof labels==="object"?{scope:clean(labels.scope),groups:Array.isArray(labels.groups)?labels.groups.map(clean):[],font:labels.font,density:labels.density,enabled:!!labels.enabled}:null,legend_filter:clean(legendFilter)||null};
}
export function annotationLines(meta){
 const lines=[meta.project_id+" · Revision "+meta.revision+" · "+meta.state,"View "+meta.view+" · Slice "+meta.slice+" · Theme "+meta.theme,
   "Model SHA-256: "+(meta.model_sha256??"Not verified")];
 if(meta.labels)lines.push("Labels "+(meta.labels.enabled?meta.labels.scope+" · "+meta.labels.groups.join(", ")+" · limit "+meta.labels.density:"Off"));
 if(meta.legend_filter)lines.push("Legend filter: "+meta.legend_filter);
 if(meta.state==="CURRENT SOLVED RESULT"){lines.push("Solver input SHA-256: "+meta.input_sha256,"Result JSON SHA-256: "+meta.result_sha256,
  ["Result layer: "+meta.mode,meta.metric,meta.case_label,meta.scale_label].filter(Boolean).join(" · "));}
 return [...lines,"View snapshot only · no engineering design approval · exact reported source and displayed legend"];
}
export function wrapAnnotation(text,max=108){
 if(!Number.isInteger(max)||max<20)throw Error("Invalid annotation width");
 const words=clean(text).split(/\s+/),rows=[];let line="";
 for(const word of words){
  if(word.length>max){if(line){rows.push(line);line="";}for(let i=0;i<word.length;i+=max)rows.push(word.slice(i,i+max));continue;}
  if((line?line+" "+word:word).length>max){rows.push(line);line=word;}else line=line?line+" "+word:word;
 }
 if(line)rows.push(line);return rows;
}
const props=["fill","fill-opacity","stroke","stroke-opacity","stroke-width","stroke-linecap","stroke-linejoin","stroke-dasharray","stroke-dashoffset","opacity","font-family","font-size","font-weight","font-style","text-anchor","dominant-baseline","paint-order","visibility","display","color","vector-effect","shape-rendering"];
function elem(doc,name,attrs={},text=null){const e=doc.createElementNS(NS,name);for(const [k,v]of Object.entries(attrs))e.setAttribute(k,String(v));if(text!==null)e.textContent=text;return e;}
function inlinePaint(source,clone){
 const doc=source.ownerDocument,w=doc.defaultView;
 const src=[source,...source.querySelectorAll("*")],dst=[clone,...clone.querySelectorAll("*")];
 for(let i=0;i<src.length;i++){
  const a=src[i],b=dst[i],style=w.getComputedStyle(a);
  // Event listeners never clone. Also remove event attributes, interaction
  // metadata, and any external or executable references from the standalone SVG.
  for(const attr of Array.from(b.attributes))if(/^on/i.test(attr.name)||attr.name==="tabindex"||/^(?:xlink:)?href$/i.test(attr.name)&&!attr.value.startsWith("#"))b.removeAttribute(attr.name);
  b.removeAttribute("style");
  for(const k of props){const v=style.getPropertyValue(k);if(v&&!/url\s*\(/i.test(v))b.style.setProperty(k,v);}
  if(["script","foreignObject","image","iframe","audio","video"].includes(b.localName))b.remove();
 }
}
export function annotatedSVG(svg,meta,{legend=[],background=null}={}){
 if(!svg||svg.namespaceURI!==NS||svg.localName!=="svg")throw Error("Expected the live structural SVG viewport.");
 const box=svg.viewBox.baseVal,W=box.width,H=box.height;
 if(!(W>0&&H>0&&W<=5000&&H<=5000))throw Error("Invalid live SVG viewBox.");
 const doc=svg.ownerDocument,w=doc.defaultView;
 const bg=background||w.getComputedStyle(svg).backgroundColor,paint=bg==="rgba(0, 0, 0, 0)"||bg==="transparent"?(meta.theme==="dark"?"#1b2b3b":"#f8fafc"):bg;
 const dark=meta.theme==="dark",ink=dark?"#e6eef7":"#193e62",muted=dark?"#cedbea":"#465d72";
 const font=12,lineHeight=17,max=Math.max(30,Math.floor((W-30)/(font*.59)));
 const info=annotationLines(meta).flatMap(line=>wrapAnnotation(line,max));
 // One legend entry per line, including exact interval and sign/range.
 const allLabels=Array.from(svg.querySelectorAll('[data-layer="interactive-input-labels"] [data-overlay-field]'));const visibleLabels=allLabels.filter(e=>w.getComputedStyle(e).visibility==="visible"&&w.getComputedStyle(e).display!=="none");
 const sources=visibleLabels.map((e,i)=>({number:i+1,entity:e.dataset.overlayEntity,field:e.dataset.overlayField,case_id:e.dataset.overlayCase||null,component:e.dataset.overlayComponent||null,sample_key:e.dataset.overlaySample||null,exact_label:e.getAttribute("aria-label")||""}));
 const legendRows=legend.flatMap(row=>wrapAnnotation(row.label,max-5).map((label,i)=>({label,color:i===0?row.color:null,dash:row.dash})));
 if(sources.length){legendRows.push({label:"Visible source register (numbered canvas labels)",color:null,heading:true});for(const row of sources)for(const line of wrapAnnotation("#"+row.number+" · "+row.entity+" · "+row.exact_label,max-5))legendRows.push({label:line,color:null});}
 const top=14+info.length*lineHeight,bottom=legendRows.length?18+legendRows.length*lineHeight:8,height=top+H+bottom;
 const out=elem(doc,"svg",{xmlns:NS,viewBox:`0 0 ${W} ${height}`,width:W,height,role:"img","aria-label":"SteelSections annotated structural view"});
 out.append(elem(doc,"title",{},meta.project_id+" annotated structural view"),elem(doc,"metadata",{"data-schema":meta.schema},JSON.stringify({...meta,legend,visible_sources:sources})),elem(doc,"rect",{x:0,y:0,width:W,height,fill:paint}));
 info.forEach((s,i)=>out.append(elem(doc,"text",{x:12,y:14+i*lineHeight,fill:i===0?ink:muted,"font-family":"Arial, sans-serif","font-size":font,"font-weight":i===0?"bold":"normal"},s)));
 const clone=svg.cloneNode(true);inlinePaint(svg,clone);
 clone.setAttribute("x","0");clone.setAttribute("y",String(top));clone.setAttribute("width",String(W));clone.setAttribute("height",String(H));clone.setAttribute("overflow","hidden");clone.removeAttribute("tabindex");clone.removeAttribute("touch-action");
 clone.style.removeProperty("display");
 const copyLabels=Array.from(clone.querySelectorAll('[data-layer="interactive-input-labels"] [data-overlay-field]'));
 // Number visible labels only, preserving their exact title and data attributes
 // and adding the full entity/case/value register in both SVG/PNG.
 for(const row of sources){const i=visibleLabels[row.number-1],index=allLabels.indexOf(i),text=copyLabels[index]?.querySelector("text");if(!text)continue;const original=text.textContent;const caption="#"+row.number+" "+original;const size=parseFloat(text.style.fontSize)||11;text.style.fontSize=(size*Math.max(.78,original.length/(caption.length||1)))+"px";text.textContent=caption;}
 out.append(clone);
 for(let i=0;i<legendRows.length;i++){
  const r=legendRows[i],y=top+H+13+i*lineHeight;
  if(r.color)out.append(elem(doc,"line",{x1:12,x2:30,y1:y-4,y2:y-4,stroke:r.color,"stroke-width":3,"stroke-dasharray":r.dash??"none"}));
  out.append(elem(doc,"text",{x:37,y,fill:ink,"font-family":"Arial, sans-serif","font-size":font,"font-weight":r.heading?"bold":"normal"},r.label));
 }
 return {text:new XMLSerializer().serializeToString(out),width:W,height,metadata:meta};
}
export async function annotatedPNG(snapshot,{scale=2}={}){
 if(![1,2].includes(scale)||snapshot.width*scale>8192||snapshot.height*scale>8192)throw Error("Choose a supported PNG export scale.");
 const blob=new Blob([snapshot.text],{type:"image/svg+xml;charset=utf-8"}),url=URL.createObjectURL(blob);
 try{
  const img=new Image();img.src=url;await img.decode();
  const canvas=document.createElement("canvas");canvas.width=Math.ceil(snapshot.width*scale);canvas.height=Math.ceil(snapshot.height*scale);
  const ctx=canvas.getContext("2d");if(!ctx)throw Error("PNG canvas unavailable.");ctx.drawImage(img,0,0,canvas.width,canvas.height);
  return await new Promise((resolve,reject)=>canvas.toBlob(b=>b?resolve(b):reject(Error("PNG encoding failed.")),"image/png"));
 }finally{URL.revokeObjectURL(url);}
}
