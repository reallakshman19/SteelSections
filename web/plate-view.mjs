// Draw actual solver fields, never interpolated substitute engineering results.
export function plateView(result) {
 const f=result?.fields;if(!f)return null;
 const root=document.createElement("section"),title=document.createElement("h3"),caption=document.createElement("p");
 root.className="plate-2d-panel";
 title.textContent="2D plate mesh — signed displacement and Gauss-point pressure";
 const ref=result.mesh_refinement;
 const washerMm=result.washer_d_m?`${(result.washer_d_m*1000).toFixed(0)} mm washer patch`:"point anchors";
 caption.textContent=`${result.solver} · ${result.nodes} nodes · ${result.elements} elements · ${washerMm} · Outside-washer σ=${(result.outside_washer_bending_stress_mpa??result.max_elastic_bending_stress_mpa).toFixed(2)} MPa · ${ref?.status??"REVIEW"}`;
 root.append(title,caption);
 const cvs=document.createElement("canvas");cvs.width=640;cvs.height=310;cvs.setAttribute("aria-label","Actual plate finite element fields");root.append(cvs);
 const cx=cvs.getContext("2d"), pts=f.nodes_xy_m, xs=pts.map(p=>p[0]),ys=pts.map(p=>p[1]),minx=Math.min(...xs),miny=Math.min(...ys);
 const rangeX=Math.max(...xs)-minx,rangeY=Math.max(...ys)-miny,scale=Math.min(255/rangeX,235/rangeY);
 const coord=(p,o)=>[o+20+(p[0]-minx)*scale,260-(p[1]-miny)*scale];
 const amp=Math.max(...f.w_mm.map(Math.abs),1e-12),maxp=Math.max(...f.pressure_kpa,1e-12);
 const c=(v,max,signed)=>`hsl(${signed?120-120*v/max:240-240*v/max} 75% 47%)`;
 cx.font="13px system-ui";cx.fillStyle="#172b3c";
 cx.fillText("Node w (mm), compression +",16,18);cx.fillText("Gauss-point q (kPa) & washer zone",320,18);
 for(const e of f.elements)for(const o of [0,320]){
  cx.strokeStyle="#a4b5c4";cx.lineWidth=1;cx.beginPath();for(let i=0;i<e.length;i++){const p=coord(pts[e[i]],o);i?cx.lineTo(...p):cx.moveTo(...p);}cx.closePath();cx.stroke();
 }
 const samples=[];
 for(let i=0;i<pts.length;i++){const p=coord(pts[i],0);cx.fillStyle=c(f.w_mm[i],amp,true);cx.beginPath();cx.arc(...p,3,0,Math.PI*2);cx.fill();samples.push([p,`Node ${i}: w=${f.w_mm[i].toPrecision(6)} mm, x/y=${pts[i].join(", ")} m`]);}
 for(let i=0;i<f.gauss_xy_m.length;i++){const p=coord(f.gauss_xy_m[i],320);cx.fillStyle=c(f.pressure_kpa[i],maxp,false);cx.fillRect(p[0]-2.5,p[1]-2.5,5,5);samples.push([p,`Gauss point ${i}: q=${f.pressure_kpa[i].toPrecision(6)} kPa`]);}
 const washPx=f.washer_d_m?Math.max(f.washer_d_m*scale,10):10;
 for(let i=0;i<f.anchor_xy_m.length;i++){
  const p=coord(f.anchor_xy_m[i],320);
  if(f.washer_d_m){cx.strokeStyle="#b91c1c";cx.lineWidth=1.4;cx.strokeRect(p[0]-washPx/2,p[1]-washPx/2,washPx,washPx);}
  cx.strokeStyle="#182435";cx.lineWidth=2;cx.strokeRect(p[0]-4.5,p[1]-4.5,9,9);
  samples.push([p,`Anchor ${i+1}: T=${result.tensions_kn[i].toPrecision(6)} kN (${washerMm})`]);
 }
 cx.fillStyle="#172b3c";cx.fillText(`Range ${Math.min(...f.w_mm).toPrecision(4)} to ${Math.max(...f.w_mm).toPrecision(4)} mm`,16,283);cx.fillText(`0 to ${maxp.toPrecision(4)} kPa`,335,283);
 const info=document.createElement("p");info.textContent="Select a node, Gauss point or anchor for the actual numerical result.";root.append(info);
 cvs.addEventListener("click",ev=>{const r=cvs.getBoundingClientRect(),x=(ev.clientX-r.left)*cvs.width/r.width,y=(ev.clientY-r.top)*cvs.height/r.height;
  const near=samples.reduce((best,s)=>Math.hypot(s[0][0]-x,s[0][1]-y)<Math.hypot(best[0][0]-x,best[0][1]-y)?s:best,samples[0]);if(near)info.textContent=near[1];});
 return root;
}
