// Orthographic XYZ projection, batched SVG paths and stable entity picking.
const NS="http://www.w3.org/2000/svg";
const V=(x,y,z)=>[x,y,z];
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const sub=(a,b)=>a.map((x,i)=>x-b[i]);
const add=(a,b)=>a.map((x,i)=>x+b[i]);
const scale=(a,k)=>a.map(x=>x*k);
const finite3=p=>Array.isArray(p)&&p.length===3&&p.every(Number.isFinite);
const el=(tag,attrs={})=>{const e=document.createElementNS(NS,tag);for(const [k,v] of Object.entries(attrs))e.setAttribute(k,v);return e;};

export function cameraAxes(yaw,pitch){
  const a=yaw*Math.PI/180,b=pitch*Math.PI/180;
  return {right:V(Math.cos(a),0,-Math.sin(a)),up:V(-Math.sin(a)*Math.sin(b),Math.cos(b),-Math.cos(a)*Math.sin(b)),depth:V(Math.sin(a)*Math.cos(b),Math.sin(b),Math.cos(a)*Math.cos(b))};
}

export function projectPoint(p,axes){
  return [dot(p,axes.right),-dot(p,axes.up),dot(p,axes.depth)];
}

function addBox(lines,id,kind,center,dx,dy,dz){
  const v=[];
  for(const a of [-1,1])for(const b of [-1,1])for(const c of [-1,1])
    v.push(add(center,add(scale(dx,a),add(scale(dy,b),scale(dz,c)))));
  for(let i=0;i<8;i++)for(const step of [1,2,4])if((i&step)===0)lines.push({id,kind,a:v[i],b:v[i|step]});
}

export function sceneLines(model){
  const lines=[];
  for(const m of model.members||[]){
    const a=V(m.xi_m,m.yi_m,m.zi_m), b=V(m.xj_m,m.yj_m,m.zj_m);
    if(finite3(a)&&finite3(b))lines.push({id:m.id,kind:m.role==="brace"?"brace":"steel",a,b});
  }
  const supports=new Map((model.supports||[]).map(s=>[s.id,s]));
  for(const f of model.foundations||[]){
    const ss=(f.support_ids||[]).map(id=>supports.get(id)).filter(s=>s&&finite3(s.xyz_m));
    if(!ss.length||!Array.isArray(f.center_xz_m)||!f.center_xz_m.every(Number.isFinite)||
      ss.some(s=>Math.abs(s.xyz_m[1]-ss[0].xyz_m[1])>1e-6)||
      ![f.B_m,f.L_m,f.h_m,f.pedestal_m,f.pedestal_h_m].every(x=>Number.isFinite(x)&&x>0))continue;
    const y=ss[0].xyz_m[1], [x,z]=f.center_xz_m;
    addBox(lines,f.id,"foundation",V(x,y-f.pedestal_h_m-f.h_m/2,z),V(f.B_m/2,0,0),V(0,f.h_m/2,0),V(0,0,f.L_m/2));
    for(const s of ss)addBox(lines,f.id,"foundation",V(s.xyz_m[0],y-f.pedestal_h_m/2,s.xyz_m[2]),V(f.pedestal_m/2,0,0),V(0,f.pedestal_h_m/2,0),V(0,0,f.pedestal_m/2));
  }
  for(const s of model.sleepers||[]){
    const a=s.p1_xyz_m,b=s.p2_xyz_m;
    if(!finite3(a)||!finite3(b))continue;
    const d=sub(b,a),h=Math.hypot(d[0],d[2]);
    if(h>0&&Math.abs(d[1])<1e-6&&[s.width_m,s.depth_m].every(x=>Number.isFinite(x)&&x>0)){
      addBox(lines,s.id,"sleeper",scale(add(a,b),.5),scale(d,.5),V(0,s.depth_m/2,0),V(-d[2]*s.width_m/(2*h),0,d[0]*s.width_m/(2*h)));
    }else lines.push({id:s.id,kind:"sleeper",a,b});
  }
  return lines;
}

export function projectedScene(lines,axes,width,height,zoom=1,pan=[0,0]){
  let lo=[Infinity,Infinity],hi=[-Infinity,-Infinity];
  const projected=lines.map(l=>{
    const a=projectPoint(l.a,axes),b=projectPoint(l.b,axes);
    for(const p of [a,b])for(let i=0;i<2;i++){lo[i]=Math.min(lo[i],p[i]);hi[i]=Math.max(hi[i],p[i]);}
    return {...l,a,b};
  });
  if(!projected.length)return [];
  const s=zoom*Math.min((width-46)/Math.max(.01,hi[0]-lo[0]),(height-46)/Math.max(.01,hi[1]-lo[1]));
  const screen=p=>[(p[0]-(lo[0]+hi[0])/2)*s+width/2+pan[0],(p[1]-(lo[1]+hi[1])/2)*s+height/2+pan[1],p[2]];
  return projected.map(l=>({...l,a:screen(l.a),b:screen(l.b)})).filter(l=>{
    const {a,b}=l;
    return Math.max(a[0],b[0])>=-2&&Math.min(a[0],b[0])<=width+2&&Math.max(a[1],b[1])>=-2&&Math.min(a[1],b[1])<=height+2;
  });
}

function distance(p,a,b){
  const dx=b[0]-a[0],dy=b[1]-a[1],den=dx*dx+dy*dy;
  const t=den?Math.max(0,Math.min(1,((p[0]-a[0])*dx+(p[1]-a[1])*dy)/den)):0;
  return Math.hypot(p[0]-a[0]-t*dx,p[1]-a[1]-t*dy);
}
const segment=l=>`M${l.a[0].toFixed(1)},${l.a[1].toFixed(1)}L${l.b[0].toFixed(1)},${l.b[1].toFixed(1)}`;

export function createSpatialView(host,onSelect){
  const svg=el("svg",{viewBox:"0 0 900 520",role:"img","aria-label":"Orthographic XYZ structural model",width:"100%","touch-action":"none"});
  svg.style.touchAction="none";
  const colors={foundation:"#a59b8b",sleeper:"#b77932",steel:"#193e62",brace:"#15938b",selected:"#dc2626"};
  const paths={};
  for(const [k,color] of Object.entries(colors)){
    const p=el("path",{fill:"none",stroke:color,"stroke-width":k==="selected"?4:k==="steel"?2.4:1.5,"stroke-linecap":"round"});
    paths[k]=p;svg.append(p);
  }
  host.replaceChildren(svg);
  let scene=[],visible=[],yaw=35,pitch=25,zoom=1,pan=[0,0],selected=null,frame=0,drag=null;
  function draw(){
    frame=0;visible=projectedScene(scene,cameraAxes(yaw,pitch),900,520,zoom,pan);
    const data={foundation:[],sleeper:[],steel:[],brace:[],selected:[]};
    for(const l of visible){data[l.kind].push(segment(l));if(l.id===selected)data.selected.push(segment(l));}
    for(const k of Object.keys(paths))paths[k].setAttribute("d",data[k].join(""));
  }
  function queue(){if(!frame)frame=requestAnimationFrame(draw);}
  function coords(e){const p=svg.createSVGPoint();p.x=e.clientX;p.y=e.clientY;const q=p.matrixTransform(svg.getScreenCTM().inverse());return [q.x,q.y];}
  svg.addEventListener("pointerdown",e=>{drag={x:e.clientX,y:e.clientY,moved:0,pan:e.shiftKey||e.button===1};svg.setPointerCapture(e.pointerId);});
  svg.addEventListener("pointermove",e=>{if(!drag)return;const dx=e.clientX-drag.x,dy=e.clientY-drag.y;drag.x=e.clientX;drag.y=e.clientY;drag.moved+=Math.hypot(dx,dy);if(drag.pan){pan[0]+=dx;pan[1]+=dy;}else{yaw+=dx*.35;pitch=Math.max(-90,Math.min(90,pitch+dy*.35));}queue();});
  svg.addEventListener("pointerup",e=>{if(!drag)return;if(drag.moved<5){const p=coords(e);let best=null;for(const l of visible){const d=distance(p,l.a,l.b);if(d<8&&(!best||d<best.d))best={id:l.id,d};}selected=best?.id??null;onSelect(selected);queue();}drag=null;});
  svg.addEventListener("pointercancel",()=>{drag=null;});
  svg.addEventListener("wheel",e=>{e.preventDefault();zoom=Math.max(.1,Math.min(100,zoom*Math.exp(-e.deltaY*.001)));queue();},{passive:false});
  return {
    setModel(model){scene=sceneLines(model);selected=null;onSelect(null);queue();},
    view(name){const poses={iso:[35,25],front:[0,0],back:[180,0],left:[90,0],right:[-90,0],top:[0,90],bottom:[0,-90]};[yaw,pitch]=poses[name]||poses.iso;zoom=1;pan=[0,0];queue();},
    fit(){zoom=1;pan=[0,0];queue();},
    zoom(f){zoom=Math.max(.1,Math.min(100,zoom*f));queue();}
  };
}
