// A non-modal, same-document workbench window. The original live controls
// move into/out of it; no cloned IDs, second form state or OS window claims.
export function createFloatingPanel(host,{key="tool",offset=0,automatic=false,onReturn=()=>{},onRaise=()=>{}}={}){
 const d=host.ownerDocument,win=d.defaultView;
 const panel=d.createElement("section");panel.className="wb-hud wb-floating-panel";panel.hidden=true;panel.dataset.pinned="true";
 panel.setAttribute("role","dialog");panel.setAttribute("aria-modal","false");panel.setAttribute("aria-labelledby","wb-floating-title-"+key);
 panel.innerHTML='<div class="wb-floating-head" tabindex="0" aria-label="Move floating window with arrow keys; Shift plus arrow keys resizes"><strong></strong><div class="wb-floating-actions"><span class="wb-always-top" title="Always above the workbench">Pinned</span><button type="button" data-wb="dock-close" class="secondary" title="Return to inspector" aria-label="Return to inspector">↙ Return</button></div></div><div class="wb-hud-body wb-floating-body"></div><div class="wb-floating-foot">Drag title · resize lower-right corner · Esc returns to inspector</div>';
 const head=panel.querySelector(".wb-floating-head"),body=panel.querySelector(".wb-floating-body"),title=panel.querySelector("strong"),back=panel.querySelector('[data-wb="dock-close"]');
 title.id="wb-floating-title-"+key;
 host.append(panel);
 let content=null,drag=null,manuallyPlaced=false,last={width:460,height:520,left:null,top:null};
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
 function close(){if(!content)return;last=rect();const returned=content;content=null;panel.hidden=true;observer.disconnect();win.removeEventListener("resize",clamp);onReturn(returned);panel.remove();}
 function open(node,label){
  if(content&&content!==node)close();
  content=node;title.textContent=label;for(const [index,item] of node.entries()){body.append(item);item.classList.remove("wb-hud-panel-hidden");if(index===0)item.open=true;}
  panel.hidden=false;onRaise(panel);
  const stage=host.querySelector(".wb-stage")?.getBoundingClientRect(); const left=automatic?8:stage?stage.left+Math.max(12,(stage.width-last.width)/2):24; const top=stage?stage.top+64:72; position(bounds(last.left??left+offset,last.top??top+offset,last.width,last.height));
  head.focus({preventScroll:true});
 }
 head.addEventListener("pointerdown",e=>{
  if(e.button!==0||e.target.closest("button"))return;
  manuallyPlaced=true;
  const r=rect();drag={id:e.pointerId,x:e.clientX,y:e.clientY,left:r.left,top:r.top};head.setPointerCapture(e.pointerId);e.preventDefault();
 });
 head.addEventListener("pointermove",e=>{if(!drag||drag.id!==e.pointerId)return;const r=rect(),p=bounds(drag.left+e.clientX-drag.x,drag.top+e.clientY-drag.y,r.width,r.height);panel.style.left=p.left+"px";panel.style.top=p.top+"px";});
 const end=e=>{if(drag?.id===e.pointerId)drag=null;};
 head.addEventListener("pointerup",end);head.addEventListener("pointercancel",end);head.addEventListener("lostpointercapture",end);
 head.addEventListener("keydown",e=>{if(e.target!==head||!["ArrowLeft","ArrowRight","ArrowUp","ArrowDown"].includes(e.key))return;e.preventDefault();manuallyPlaced=true;const r=rect(),dx=e.key==="ArrowLeft"?-20:e.key==="ArrowRight"?20:0,dy=e.key==="ArrowUp"?-20:e.key==="ArrowDown"?20:0;
  position(bounds(r.left+(e.shiftKey?0:dx),r.top+(e.shiftKey?0:dy),r.width+(e.shiftKey?dx:0),r.height+(e.shiftKey?dy:0)));
 });
 panel.addEventListener("keydown",e=>{if(e.key==="Escape"){e.preventDefault();e.stopPropagation();close();}});
 panel.addEventListener("pointerdown",e=>{onRaise(panel);const r=rect();if(e.clientX>r.left+r.width-22&&e.clientY>r.top+r.height-22)manuallyPlaced=true;});panel.addEventListener("focusin",()=>onRaise(panel));back.onclick=close;
 // A system-opened clause trace should not mask the result label that
 // initiated it, or other reachable result labels. Retain any user placement.
 function avoidLabels(rects,stage){
  if(!automatic||manuallyPlaced||panel.hidden||!stage||!rects.length)return;
  const r=rect(),overlap=(a,b)=>Math.max(0,Math.min(a.left+a.width,b.right)-Math.max(a.left,b.left))*Math.max(0,Math.min(a.top+a.height,b.bottom)-Math.max(a.top,b.top));
  const score=p=>rects.reduce((n,b)=>n+overlap(p,b),0);
  if(score(r)===0)return;
  const xs=[8,stage.left+8,stage.right-r.width-8],ys=[stage.top+8,stage.bottom-r.height-8,r.top];
  let best=r,loss=score(r);
  for(const x of xs)for(const y of ys){const p=bounds(x,y,r.width,r.height),v=score(p);if(v<loss){best=p;loss=v;}}
  if(loss<score(r))position(best);
 }
 const observer=new ResizeObserver(clamp);observer.observe(panel);win.addEventListener("resize",clamp);
 return {open,close,avoidLabels,get content(){return content},get pinned(){return true},focus:()=>{onRaise(panel);head.focus({preventScroll:true})},panel};
}
