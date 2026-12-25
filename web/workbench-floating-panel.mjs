// A non-modal, same-document workbench window. The original live controls
// move into/out of it; no cloned IDs, second form state or OS window claims.
export function createFloatingPanel(host,{onReturn=()=>{},onPin=()=>{}}={}){
 const d=host.ownerDocument,win=d.defaultView;
 const panel=d.createElement("section");panel.className="wb-hud wb-floating-panel";panel.hidden=true;panel.dataset.pinned="true";
 panel.setAttribute("role","dialog");panel.setAttribute("aria-modal","false");panel.setAttribute("aria-labelledby","wb-floating-title");
 panel.innerHTML='<div class="wb-floating-head" tabindex="0" aria-label="Move floating window with arrow keys; Shift plus arrow keys resizes"><strong id="wb-floating-title">Engineering tool</strong><div class="wb-floating-actions"><button type="button" data-wb="float-pin" class="secondary" aria-pressed="true" title="Keep above the workbench">Pinned</button><button type="button" data-wb="float-return" class="secondary" title="Return to inspector" aria-label="Return floating tool to inspector">↘ Dock</button></div></div><div class="wb-hud-body wb-floating-body"></div><div class="wb-floating-foot">Drag title · resize lower-right corner · Esc returns to inspector</div>';
 const head=panel.querySelector(".wb-floating-head"),body=panel.querySelector(".wb-floating-body"),title=panel.querySelector("strong"),pin=panel.querySelector('[data-wb="float-pin"]'),back=panel.querySelector('[data-wb="float-return"]');
 host.append(panel);
 let content=null,drag=null,last={width:460,height:520,left:null,top:null},pinned=true;
 const setPinned=v=>{pinned=Boolean(v);panel.dataset.pinned=String(pinned);pin.setAttribute("aria-pressed",String(pinned));pin.textContent=pinned?"Pinned":"Pin on top";onPin(pinned);};
 function bounds(left,top,width,height){
  const W=win.innerWidth,H=win.innerHeight;
  const w=Math.min(Math.max(280,width),Math.max(0,W-12)),h=Math.min(Math.max(200,height),Math.max(0,H-12));
  return {width:w,height:h,left:Math.max(6,Math.min(W-w-6,left)),top:Math.max(6,Math.min(H-h-6,top))};
 }
 function position(v){for(const [k,x] of Object.entries(v))panel.style[k]=Math.round(x)+"px";}
 function rect(){const r=panel.getBoundingClientRect();return {width:r.width,height:r.height,left:r.left,top:r.top};}
 function clamp(){if(panel.hidden)return;const r=rect(),next=bounds(r.left,r.top,r.width,r.height);
  // Native resize already changed width/height; adjust only on overflow.
  if(Math.abs(next.width-r.width)>1||Math.abs(next.height-r.height)>1||Math.abs(next.left-r.left)>1||Math.abs(next.top-r.top)>1)position(next);
 }
 function close(){if(!content)return;last=rect();const returned=content;content=null;panel.hidden=true;onReturn(returned);}
 function open(node,label){
  if(content&&content!==node)close();
  content=node;title.textContent=label;body.append(node);node.classList.remove("wb-hud-panel-hidden");node.open=true;
  panel.hidden=false;setPinned(true);
  const stage=host.querySelector(".wb-stage")?.getBoundingClientRect(); const left=stage?stage.left+Math.max(12,(stage.width-last.width)/2):24; const top=stage?stage.top+64:72; position(bounds(last.left??left,last.top??top,last.width,last.height));
  head.focus({preventScroll:true});
 }
 head.addEventListener("pointerdown",e=>{
  if(e.button!==0||e.target.closest("button"))return;
  const r=rect();drag={id:e.pointerId,x:e.clientX,y:e.clientY,left:r.left,top:r.top};head.setPointerCapture(e.pointerId);e.preventDefault();
 });
 head.addEventListener("pointermove",e=>{if(!drag||drag.id!==e.pointerId)return;const r=rect(),p=bounds(drag.left+e.clientX-drag.x,drag.top+e.clientY-drag.y,r.width,r.height);panel.style.left=p.left+"px";panel.style.top=p.top+"px";});
 const end=e=>{if(drag?.id===e.pointerId)drag=null;};
 head.addEventListener("pointerup",end);head.addEventListener("pointercancel",end);head.addEventListener("lostpointercapture",end);
 head.addEventListener("keydown",e=>{if(e.target!==head||!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(e.key))return;e.preventDefault();const r=rect(),dx=e.key==="ArrowLeft"?-20:e.key==="ArrowRight"?20:0,dy=e.key==="ArrowUp"?-20:e.key==="ArrowDown"?20:0;
  position(bounds(r.left+(e.shiftKey?0:dx),r.top+(e.shiftKey?0:dy),r.width+(e.shiftKey?dx:0),r.height+(e.shiftKey?dy:0)));
 });
 panel.addEventListener("keydown",e=>{if(e.key==="Escape"){e.preventDefault();e.stopPropagation();close();}});
 pin.onclick=()=>setPinned(!pinned);back.onclick=close;
 const observer=new ResizeObserver(clamp);observer.observe(panel);win.addEventListener("resize",clamp);
 return {open,close,get content(){return content},get pinned(){return pinned},focus:()=>head.focus({preventScroll:true}),panel};
}
