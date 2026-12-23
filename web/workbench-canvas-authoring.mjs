// Typed intent helpers shared by the SVG brush, numeric authoring and explicit snap picks.
// Never convert a nearby coordinate into a port identity.
export function canvasSectionRows(rows,model){
  const byName=new Map();
  for(const r of rows??[])if(r&&typeof r.name==="string"&&r.name.trim())byName.set(r.name,r);
  for(const r of model?.custom_sections??[])if(r&&typeof r.name==="string"&&r.name.trim()){
    const global=byName.get(r.name);
    if(global&&!global.custom)byName.set(r.name,{...r,custom:true,case_custom:true,conflict:true});
    else byName.set(r.name,{...r,custom:true,case_custom:true});
  }
  return [...byName.values()].sort((a,b)=>a.name.localeCompare(b.name));
}
export function resolveCanvasSection(rows,model,name){
  if(!name)throw Error("Choose a section from the repository catalogue first.");
  const r=canvasSectionRows(rows,model).find(row=>row.name===name);
  if(!r||r.conflict)throw Error("Unresolved section identity: "+name+". Select an exact available section.");
  if(r.published_supplement&&!r.supplement_sha256)throw Error("Published section binding unavailable.");
  const local=r.custom&&!r.case_custom?structuredClone(r):null;
  return {section:r.name,sectionBinding:r.published_supplement?r.supplement_sha256:undefined,customSection:local??undefined};
}
const valid=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
export function exactCanvasTarget(snap,model){
  if(!snap||!valid(snap.xyz))throw Error("Choose an exact point or explicit port.");
  if(snap.kind==="ambiguous")throw Error("Choose the actual port or a new independent workplane point.");
  if(snap.kind==="port"){
    const p=model.joint_ports?.find(p=>p.id===snap.portId);
    if(!p||!valid(p.xyz_m)||p.xyz_m.some((x,i)=>Math.abs(x-snap.xyz[i])>1e-6))throw Error("Port changed; pick it again.");
    return p.id;
  }
  if(snap.kind!=="workplane")throw Error("Unrecognised canvas point.");
  return [...snap.xyz];
}
export function axisEndpoint(start,axis,lengthMm){
  if(!valid(start)||!["X+","X-","Y+","Y-","Z+","Z-"].includes(axis)||typeof lengthMm!=="number"||!Number.isFinite(lengthMm)||lengthMm<20)throw Error("Choose an axis and a finite member length of at least 20 mm.");
  const p=[...start],i="XYZ".indexOf(axis[0]);p[i]+=lengthMm/1000*(axis[1]==="+"?1:-1);
  return {kind:"workplane",portId:null,xyz:p.map(x=>Math.round(x*1e6)/1e6)};
}
export function snapCanvasPlane(point,plane,offsetM,step){
  if(!valid(point)||!["XY","YZ","XZ"].includes(plane)||!Number.isFinite(offsetM)||!Number.isFinite(step)||step<0)throw Error("Invalid workplane or snap.");
  const normal={XY:2,YZ:0,XZ:1}[plane];
  return point.map((x,i)=>Math.round((i===normal?offsetM:step>0?Math.round(x/step)*step:x)*1e6)/1e6);
}
export function chooseProjectedPort(candidates,threshold=11,ambiguity=2){
  const rows=candidates.filter(x=>Number.isFinite(x.distance)&&x.distance<threshold).sort((a,b)=>a.distance-b.distance||String(a.portId).localeCompare(String(b.portId)));
  if(!rows.length)return null;
  const equal=rows.filter(x=>x.distance-rows[0].distance<=ambiguity);
  if(equal.length===1)return rows[0];
  return {kind:"ambiguous",portId:null,xyz:[...equal[0].xyz],screen:[...equal[0].screen],candidates:equal};
}
