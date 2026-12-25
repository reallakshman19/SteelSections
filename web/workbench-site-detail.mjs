// S08: inspect exact site component geometry and current reported case data.
// No new foundation/sleeper resistance calculations.
const finite=Number.isFinite,positive=v=>finite(v)&&v>0;
const vec=(v,n)=>Array.isArray(v)&&v.length===n&&v.every(finite);
const own=(o,k)=>o&&Object.hasOwn(o,k)?o[k]:undefined;
const fmt=v=>finite(v)?String(Number(v.toPrecision(8))):"Not reported";
const docEl=(doc,t,s)=>{const e=doc.createElement(t);if(s!=null)e.textContent=String(s);return e;};
const ns="http://www.w3.org/2000/svg";
const svg=(doc,t,attrs={},label)=>{const n=doc.createElementNS(ns,t);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,String(v));if(label!=null)n.textContent=label;return n;};
const close=(a,b)=>finite(a)&&finite(b)&&Math.abs(a-b)<=Math.max(1e-8,Math.max(Math.abs(a),Math.abs(b))*1e-8);
const rect=[[-1,-1],[1,-1],[1,1],[-1,1]];
const floor=new Set(["floor_post"]);
export function contactDisplay(f,c){
  const s=c?.soil_contact;
  if(s?.status!=="EQUILIBRIUM")return {available:false,status:s?.status||"NOT_REPORTED",reason:"No equilibrated contact pressure reported."};
  if(!positive(f?.B_m)||!positive(f?.L_m)||!vec(f?.center_xz_m,2)||!vec(s.pressure_coefficients,3)||!Array.isArray(s.vertices)||s.vertices.length<3||
      s.vertices.some(v=>!vec(v,2)||v.some(x=>Math.abs(x)>1+1e-8)))return {available:false,status:"NOT_VERIFIED",reason:"Contact geometry or source coefficients unavailable."};
  const [a,b,d]=s.pressure_coefficients,corner=rect.map(([x,z])=>Math.max(0,a+b*x+d*z));
  const area=Math.abs(s.vertices.reduce((q,v,i)=>{const w=s.vertices[(i+1)%s.vertices.length];return q+v[0]*w[1]-v[1]*w[0];},0))/2*25;
  if(!close(Math.max(...corner),s.q_max)||!close(Math.min(...corner),s.q_min)||!close(area,s.area_pct)||area<=0||area>100+1e-8||
     !s.vertices.every(([x,z])=>a+b*x+d*z>=-1e-7*Math.max(1,Math.abs(a),Math.abs(b),Math.abs(d))))
    return {available:false,status:"NOT_VERIFIED",reason:"Reported contact polygon/pressure values do not reproduce the returned extrema or area."};
  return {available:true,status:s.status,corner,vertices:s.vertices.map(([x,z])=>[f.center_xz_m[0]+x*f.B_m/2,f.center_xz_m[1]+z*f.L_m/2]),
    qMax:s.q_max,qMin:s.q_min,areaPct:s.area_pct,coefficients:s.pressure_coefficients};
}
export function foundationContext(model,id){
  const f=(model?.foundations||[]).find(x=>x.id===id);if(!f)return null;
  const issues=[],supportIds=f.support_ids||[],supports=[];
  for(const sid of supportIds){
    const matches=(model.supports||[]).filter(s=>s.id===sid);
    if(matches.length!==1||!vec(matches[0].xyz_m,3)){issues.push("Missing/ambiguous support "+sid);continue;}
    const s=matches[0];supports.push(s);
    const ports=(model.joint_ports||[]).filter(p=>p.id===s.port_id);
    if(ports.length!==1||!vec(ports[0].xyz_m,3)||s.xyz_m.some((v,i)=>Math.abs(v-ports[0].xyz_m[i])>1e-6))issues.push("Support / reaction port coordinate mismatch: "+sid);
    if(s.foundation_id&&s.foundation_id!==id)issues.push("Conflicting foundation link "+sid);
    if(!floor.has(s.orientation))issues.push("Non-floor support: "+sid+" · "+(s.orientation||"orientation unspecified"));
  }
  if(new Set(supportIds).size!==supportIds.length)issues.push("Duplicate support link.");
  if(!supports.length)issues.push("No explicitly linked support points.");
  if(!vec(f.center_xz_m,2)||![f.B_m,f.L_m,f.h_m,f.pedestal_m].every(positive)||!finite(f.pedestal_h_m)||f.pedestal_h_m<0)issues.push("Explicit valid foundation dimensions required.");
  const commonY=supports.length&&supports.every(s=>Math.abs(s.xyz_m[1]-supports[0].xyz_m[1])<=1e-6)?supports[0].xyz_m[1]:null;
  if(supports.length&&commonY===null)issues.push("Different base elevations: common underside datum not established.");
  if(vec(f.center_xz_m,2)&&positive(f.B_m)&&positive(f.L_m)&&positive(f.pedestal_m)){
    for(const s of supports)if(Math.abs(s.xyz_m[0]-f.center_xz_m[0])+f.pedestal_m/2>f.B_m/2+1e-6||Math.abs(s.xyz_m[2]-f.center_xz_m[1])+f.pedestal_m/2>f.L_m/2+1e-6)issues.push("Pedestal outside footprint: "+s.id);
    for(let i=0;i<supports.length;i++)for(let j=i+1;j<supports.length;j++)if(Math.abs(supports[i].xyz_m[0]-supports[j].xyz_m[0])<f.pedestal_m-1e-6&&Math.abs(supports[i].xyz_m[2]-supports[j].xyz_m[2])<f.pedestal_m-1e-6)issues.push("Overlapping pedestal footprints: "+supports[i].id+" / "+supports[j].id);
  }
  return {foundation:f,supports,issues,commonY,underside:finite(commonY)&&positive(f.h_m)&&finite(f.pedestal_h_m)?commonY-f.h_m-f.pedestal_h_m:null};
}
// Existing native starter_screen perimeter positions only; no resistance or bar-area calculation.
export function starterCentres(pedestal_m,spec){
  if(!spec||![4,8,12].includes(spec.count)||![spec.diameter_mm,spec.cover_mm,spec.link_mm].every(positive)||!positive(pedestal_m))return null;
  const r=pedestal_m*500-spec.cover_mm-spec.link_mm-spec.diameter_mm/2,n=spec.count/4;
  if(2*r/n<=spec.diameter_mm)return null;
  const steps=Array.from({length:n},(_,i)=>-r+i*2*r/n);
  return [...steps.map(x=>[x,-r]),...steps.map(x=>[r,x]),...steps.map(x=>[-x,r]),...steps.map(x=>[-r,-x])];
}
export const matKeys=["bar_x_mm","spacing_x_mm","bar_z_mm","spacing_z_mm"];
export const topKeys=["top_bar_x_mm","top_spacing_x_mm","top_bar_z_mm","top_spacing_z_mm"];
export const starterKeys=["count","diameter_mm","cover_mm","link_mm"];
export function patchFoundationRebar(model,id,draft){
  const next=structuredClone(model),f=next.foundations.find(x=>x.id===id);if(!f)throw Error("Foundation no longer exists.");
  const parse=(values,keys)=>Object.fromEntries(keys.map(k=>[k,values?.[k]===""||values?.[k]==null?null:Number(values[k])]));
  const check=(v,keys)=>{const a=Object.values(v);if(a.some(x=>x!==null)&&a.some(x=>!positive(x)))throw Error("Fill all four positive values in a group, or leave the entire group blank.");return a.every(positive);};
  const b=parse(draft.bottom,matKeys),t=parse(draft.top,topKeys),s=parse(draft.starter,starterKeys);
  const fullB=check(b,matKeys),fullT=check(t,topKeys),fullS=check(s,starterKeys);
  if(fullB&&(b.spacing_x_mm<=b.bar_x_mm||b.spacing_z_mm<=b.bar_z_mm||f.h_m*1000<=f.cover_mm+b.bar_x_mm+b.bar_z_mm/2))throw Error("Bottom bars or spacing do not fit the footing.");
  if(fullT&&(t.top_spacing_x_mm<=t.top_bar_x_mm||t.top_spacing_z_mm<=t.top_bar_z_mm||f.h_m*1000<=f.cover_mm+t.top_bar_x_mm+t.top_bar_z_mm/2))throw Error("Top bars or spacing do not fit the footing.");
  if(fullS&&![4,8,12].includes(s.count))throw Error("Starter count must be 4, 8 or 12.");
  if(fullS&&!starterCentres(f.pedestal_m,s))throw Error("Starter bars overlap or do not fit the pedestal.");
  const layout={...(f.rebar_layout||{})};
  for(const [name,v] of [["bottom",b],["top",t]])if(Object.hasOwn(draft,name))for(const [k,n]of Object.entries(v))if(n===null)delete layout[k];else layout[k]=n;
  if(Object.hasOwn(draft,"starter")){if(fullS)layout.starter_layout={...(layout.starter_layout||{}),...s};else delete layout.starter_layout;}
  f.rebar_layout=Object.keys(layout).length?layout:null;return next;
}
export const sleeperFaces=["bottom","top","side_positive","side_negative"];
export function sleeperFaceLayout(s,face){
  const l=s?.rebar_layout||{},f=l.faces?.[face];
  if(f)return {...f};
  return face==="bottom"&&Object.hasOwn(l,"bar_mm")&&Object.hasOwn(l,"n_bars_tension")?{bar_mm:l.bar_mm,count:l.n_bars_tension}:null;
}
export function patchSleeperFaces(model,id,draft){
  const next=structuredClone(model),s=next.sleepers.find(x=>x.id===id);
  if(!s||s.sleeper_type==="pedestal_steel")throw Error("Select a concrete sleeper.");
  const l={...(s.rebar_layout||{})},faces={...(l.faces||{})};
  for(const face of sleeperFaces){
    if(!Object.hasOwn(draft,face))continue;
    const value=draft[face],parse=v=>v===""||v==null?null:Number(v);
    const bar=parse(value.bar_mm),count=parse(value.count),cover=parse(value.cover_mm);
    if(bar===null&&count===null&&cover===null)delete faces[face];
    else{
      if(!positive(bar)||!Number.isInteger(count)||count<0||(cover!==null&&(!finite(cover)||cover<0)))throw Error("Supply positive bar diameter, explicit nonnegative integer count and optional nonnegative cover for "+face+".");
      const depth=(face.startsWith("side_")?s.width_m:s.depth_m)*1000,c=cover??s.cover_mm;
      if(!finite(c)||depth<=c+bar/2)throw Error("Cover and bar do not fit "+face+" effective depth.");
      faces[face]={bar_mm:bar,count,...(cover===null?{}:{cover_mm:cover})};
    }
    if(face==="bottom"){delete l.bar_mm;delete l.n_bars_tension;}
  }
  if(Object.keys(faces).length)l.faces=faces;else delete l.faces;
  s.rebar_layout=Object.keys(l).length?l:null;return next;
}
export function sleeperContext(model,id){
  const s=(model?.sleepers||[]).find(x=>x.id===id);if(!s)return null;
  const valid=vec(s.p1_xyz_m,3)&&vec(s.p2_xyz_m,3),L=valid?Math.hypot(...s.p2_xyz_m.map((x,i)=>x-s.p1_xyz_m[i])):null;
  const horizontal=positive(L)&&Math.abs(s.p2_xyz_m[1]-s.p1_xyz_m[1])<=1e-6;
  const discrete=["pedestal_rc","pedestal_steel"].includes(s.sleeper_type),stations=(s.pedestal_stations_m||[]).filter(finite);
  const endpoints=horizontal&&stations.length===2&&Math.abs(Math.min(...stations))<=1e-6&&Math.abs(Math.max(...stations)-L)<=1e-6;
  const r=s.pedestal_restraints;
  const explicit=r&&["none","left","right","both"].includes(r.axial)&&["none","both"].includes(r.transverse)&&["none","left","right","both"].includes(r.torsion);
  const loads=(model.interface_loads||[]).filter(x=>x.target_type==="sleeper"&&x.target_id===id);
  const loadIssues=loads.filter(l=>!horizontal||!finite(l.station_ratio)||l.station_ratio<0||l.station_ratio>1||!vec(l.xyz_m,3)||l.xyz_m.some((v,i)=>Math.abs(v-(s.p1_xyz_m[i]+l.station_ratio*(s.p2_xyz_m[i]-s.p1_xyz_m[i])))>1e-6)).map(l=>l.id);
  return {s,L,horizontal,discrete,stations,endpoints,explicit:!!explicit,restraints:explicit?r:null,loads,loadIssues};
}
const table=(doc,head,rows)=>{
 const t=docEl(doc,"table");t.className="wb-site-table";const th=t.createTHead().insertRow();
 for(const h of head){const e=docEl(doc,"th",h);e.scope="col";th.append(e);}
 const tb=t.createTBody();for(const r of rows){const row=tb.insertRow();for(const v of r)row.insertCell().textContent=typeof v==="number"?fmt(v):v??"Not reported";}
 return t;
};
const caseState=new WeakMap();
function caseControl(host,records,id,family,onChange){
 const doc=host.ownerDocument,key=family+"|"+id,old=caseState.get(host)||{};
 const list=Object.keys(records||{}),name=list.includes(old[key])?old[key]:list.find(n=>records[n].state==="SLS")||list[0];
 if(!name)return {name:null,row:null,control:null};
 const label=docEl(doc,"label","Named actual "+family+" combination "),s=docEl(doc,"select");s.setAttribute("aria-label","Named "+family+" combination");
 for(const n of list){const o=docEl(doc,"option",(records[n].state||"—")+" · "+n);o.value=n;s.append(o);}
 s.value=name;s.onchange=()=>{caseState.set(host,{...old,[key]:s.value});onChange();};label.append(s);return {name,row:records[name],control:label};
}
function baseSVG(doc,label){const g=svg(doc,"svg",{viewBox:"0 0 360 220",width:"100%",height:220,role:"img","aria-label":label,"data-site-diagram":label});g.append(svg(doc,"rect",{x:1,y:1,width:358,height:218,rx:4,fill:"#f8fbfe",stroke:"#c4d5e6"}));return g;}
const label=(doc,g,x,y,t)=>g.append(svg(doc,"text",{x,y,fill:"#304d68","font-size":10},t));
const stateBadge=(doc,host,status,freshness)=>{
 const n=docEl(doc,"p",freshness+" · "+status+" — not design qualification.");n.dataset.siteStatus=status;n.dataset.siteFreshness=freshness;n.className="wb-site-status";host.append(n);
};
function foundationPlan(doc,ctx,contact){
 const g=baseSVG(doc,"Foundation XZ plan"),f=ctx.foundation;
 if(!vec(f.center_xz_m,2)||!positive(f.B_m)||!positive(f.L_m)){label(doc,g,10,24,"Explicit footprint unavailable");return g;}
 const [cx,cz]=f.center_xz_m,k=Math.min(285/f.B_m,160/f.L_m),P=([x,z])=>[180+(x-cx)*k,108-(z-cz)*k];
 const a=P([cx-f.B_m/2,cz+f.L_m/2]);g.append(svg(doc,"rect",{x:a[0],y:a[1],width:f.B_m*k,height:f.L_m*k,fill:"#e6edf4",stroke:"#486480","stroke-width":2,"data-foundation-footprint":f.id}));
 if(contact?.available){const p=svg(doc,"polygon",{points:contact.vertices.map(v=>P(v).join(",")).join(" "),fill:"#90cdbf","fill-opacity":.55,stroke:"#047b65","stroke-width":2,"data-contact-polygon":"true"});g.append(p);}
 for(const s of ctx.supports){const [x,y]=P([s.xyz_m[0],s.xyz_m[2]]);
  if(positive(f.pedestal_m))g.append(svg(doc,"rect",{x:x-f.pedestal_m*k/2,y:y-f.pedestal_m*k/2,width:f.pedestal_m*k,height:f.pedestal_m*k,fill:"#f1e4c8",stroke:"#935e18","stroke-width":1.5,"data-pedestal-id":s.id}));
  const mark=svg(doc,"circle",{cx:x,cy:y,r:3,fill:"#173d63","data-site-support":s.id});mark.append(svg(doc,"title",{},s.id+" · "+s.xyz_m.map(fmt).join(", ")+" m"));g.append(mark);
  const short=s.id.length>14?s.id.slice(-12):s.id;
  g.append(svg(doc,"text",{x:x+(x>180?-5:5),y:y-7,fill:"#304d68","font-size":10,"text-anchor":x>180?"end":"start"},short));
  const st=f.rebar_layout?.starter_layout,centres=starterCentres(f.pedestal_m,st);
  if(centres&&s.orientation==="floor_post")for(const [u,v]of centres)g.append(svg(doc,"circle",{cx:x+u*k/1000,cy:y-v*k/1000,r:Math.max(1,st.diameter_mm*k/2000),fill:"#8e3c16","data-starter-centre":s.id,"data-starter-x-mm":u,"data-starter-z-mm":v}));
 }
 if(contact?.available)for(const [i,v]of rect.entries()){
  const [x,y]=P([cx+v[0]*f.B_m/2,cz+v[1]*f.L_m/2]);
  const text=svg(doc,"text",{x:x+(v[0]>0?-4:4),y:y+(v[1]>0?13:-5),fill:"#065849","font-size":10,"text-anchor":v[0]>0?"end":"start","data-contact-corner":i},fmt(contact.corner[i]));g.append(text);
 }
 label(doc,g,8,13,"Global X → / +Z ↑ · B "+fmt(f.B_m)+" m · L "+fmt(f.L_m)+" m");
 label(doc,g,8,211,"Plan; "+(contact?.available?"green = returned contact · corner kPa":"pressure not drawn")+".");
 return g;
}
function foundationElevation(doc,ctx){
 const f=ctx.foundation,g=baseSVG(doc,"Foundation X-Y elevation");
 if(!finite(ctx.commonY)||!finite(ctx.underside)||!positive(f.B_m)||!positive(f.pedestal_m)||!vec(f.center_xz_m,2)||ctx.issues.some(x=>x.startsWith("Non-floor"))){
   label(doc,g,9,24,"Common floor underside not established.");return g;
 }
 const cx=f.center_xz_m[0],y=ctx.commonY,u=ctx.underside,k=Math.min(287/f.B_m,150/Math.max(.01,y-u)),P=(x,z)=>[180+(x-cx)*k,178-(z-u)*k];
 const [x0,y0]=P(cx-f.B_m/2,u+f.h_m);g.append(svg(doc,"rect",{x:x0,y:y0,width:f.B_m*k,height:f.h_m*k,fill:"#e4edf4",stroke:"#47627c","data-footing-section":f.id}));
 for(const s of ctx.supports){const [x,t]=P(s.xyz_m[0],y),[,p]=P(s.xyz_m[0],u+f.h_m);g.append(svg(doc,"rect",{x:x-f.pedestal_m*k/2,y:t,width:f.pedestal_m*k,height:Math.max(1,p-t),fill:"#f1e4c8",stroke:"#935e18","data-pedestal-section":s.id}));}
 label(doc,g,8,13,"Global Y ↑ · common top "+fmt(y)+" m");
 label(doc,g,8,197,"Pad h "+fmt(f.h_m)+" m · pedestal h "+fmt(f.pedestal_h_m)+" m");
 label(doc,g,8,211,"Underside Y "+fmt(u)+" m · X section; Z offsets not shown.");
 return g;
}
export function renderFoundationDetail(host,{model,id,result=null,draftLabel="",stale=false,onSupport=()=>{},onChange=()=>{}}={}){
 const doc=host.ownerDocument,ctx=foundationContext(model,id);host.replaceChildren();
 if(!ctx){host.append(docEl(doc,"p","No selected foundation."));return;}
 const f=ctx.foundation,reported=own(result?.component_design?.foundations,id),geometryConflicts=foundationFootprintConflicts(model).get(id)??[],basis=draftLabel?"DRAFT_UNEVALUATED":reported?"CURRENT_RESULT":stale?"STALE":"NOT_EVALUATED";
 host.append(docEl(doc,"h4",f.id+" · "+f.foundation_type));
 stateBadge(doc,host,geometryConflicts.length?"NOT_EVALUATED":reported?.status||"NOT_EVALUATED",basis);
 if(draftLabel)host.append(docEl(doc,"p",draftLabel+" · no current solved pressure."));else if(stale)host.append(docEl(doc,"p","Previous foundation results cleared after model edit; re-solve."));
 for(const x of ctx.issues)host.append(docEl(doc,"p",x));
 for(const r of geometryConflicts)host.append(docEl(doc,"p",footprintConflictText(id,r)));
 if(reported?.reason)host.append(docEl(doc,"p",reported.reason));
 const selected=caseControl(host,geometryConflicts.length?{}:reported?.cases,id,"foundation",onChange);if(selected.control)host.append(selected.control);
 const c=selected.row,contact=ctx.issues.length||geometryConflicts.length?{available:false,status:"NOT_VERIFIED"}:contactDisplay(f,c);
 host.append(foundationPlan(doc,ctx,contact),foundationElevation(doc,ctx));
 const st=f.rebar_layout?.starter_layout,centres=starterCentres(f.pedestal_m,st);
 host.append(docEl(doc,"p",centres?st.count+" symmetric starter bars / pedestal · "+fmt(st.diameter_mm)+" mm diameter; geometry only, no development/anchorage claim.":"Starter layout not explicitly valid/supplied; no bar centres inferred."));
 for(const [name,keys]of [["Bottom mat",matKeys],["Top mat",topKeys]]){const values=keys.map(k=>f.rebar_layout?.[k]);host.append(docEl(doc,"p",name+" · "+(values.every(positive)?"X Ø"+fmt(values[0])+" @ "+fmt(values[1])+" mm; Z Ø"+fmt(values[2])+" @ "+fmt(values[3])+" mm.":"Not fully supplied.")+" No bar count inferred."));}
 const supportList=docEl(doc,"div");for(const s of ctx.supports){const b=docEl(doc,"button","Inspect "+s.id+" · "+s.orientation);b.type="button";b.className="secondary";b.onclick=()=>onSupport(s.id);supportList.append(b);}host.append(supportList);
 host.append(table(doc,["Declared input","Value"],[["Allowable bearing (kPa)",f.q_allow_kpa],["Soil stiffness (kN/m³)",f.soil_k_kn_m3],["Soil unit weight (kN/m³)",f.soil_gamma_kn_m3],["Groundwater depth (m)",f.gwt_depth_m],["Concrete cube strength (MPa)",f.fcu_mpa],["Rebar yield (MPa)",f.fy_mpa]]));
 if(!c){host.append(docEl(doc,"p","No current named foundation case; solve to review contact and capacity coverage."));return;}
 host.append(docEl(doc,"p","Case "+selected.name+" · "+(c.status||"NOT_REPORTED")+" · soil contact "+(c.soil_contact?.status||"NOT_REPORTED")));
 const p=table(doc,["Reported contact","Current value"],[["Peak pressure (kPa)",contact.available?contact.qMax:null],["Minimum pressure (kPa)",contact.available?contact.qMin:null],["Active area (%)",contact.available?contact.areaPct:null],["Net compression (kN)",c.net_compression_kn],["SLS allowable bearing UR",c.state==="SLS"&&contact.available?c.bearing_ur_sls:null],["Settlement (m)",c.state==="SLS"&&contact.available?c.settlement_m:null],["Bearing scope",c.bearing?.status||"NOT_EVALUATED"],["Structural coverage",reported.structural_design?.Status||reported.structural_design?.status||"NOT_EVALUATED"]]);p.dataset.siteContact=contact.available?"EQUILIBRIUM":"NOT_EVALUATED";host.append(p);
 const stabilityGeom=c.rigid_contact_stability_geometry;
 if(stabilityGeom){host.append(docEl(doc,"p",`Rigid contact stability: ${stabilityGeom.status} | ${stabilityGeom.reason??""}`));if(vec(stabilityGeom.pressure_centroid_relative_xz_m,2)&&vec(stabilityGeom.centroid_to_footprint_edge_m,2))host.append(table(doc,["Current same-case pad pressure geometry","X","Z"],[["Pressure centroid relative to base (m)",...stabilityGeom.pressure_centroid_relative_xz_m],["Pressure centroid to nearest footprint edges (m)",...stabilityGeom.centroid_to_footprint_edge_m],["Integrated pressure first moments (kNm)",...stabilityGeom.pressure_first_moment_xz_knm]]));}
 if(c.state==="ULS")host.append(docEl(doc,"p","ULS pressure is equilibrium output only; SLS allowable bearing comparison is NOT_EVALUATED."));
 if(!contact.available)host.append(docEl(doc,"p",contact.reason||"Pressure withheld; current geometry/origin is not established."));
 if(vec(c.force_kn,3)&&vec(c.moment_at_underside_knm,3))host.append(docEl(doc,"p","Frame reaction resultant in solver sign convention; underside moment includes reported applied offsets. Net soil compression includes the existing foundation load basis."),table(doc,["Reported action","X","Y","Z"],[["Global resultant (kN)",...c.force_kn],["Moment at underside (kN·m)",...c.moment_at_underside_knm]]));
 const gaps=reported.structural_design?.coverage_gaps;if(Array.isArray(gaps)&&gaps.length)host.append(docEl(doc,"p","Structural coverage gaps: "+gaps.join("; ")));
}
function sleeperSketch(doc,ctx){
 const s=ctx.s,g=baseSVG(doc,"Sleeper longitudinal elevation");
 if(!positive(ctx.L)||!positive(s.depth_m)){label(doc,g,10,24,"Explicit sleeper dimensions unavailable.");return g;}
 const k=285/ctx.L,depth=Math.min(66,s.depth_m*k),x=v=>36+v*k;
 g.append(svg(doc,"rect",{x:36,y:70,width:285,height:depth,fill:s.sleeper_type==="pedestal_steel"?"#d9e5ef":"#e6edf4",stroke:"#47627c","stroke-width":2,"data-sleeper-member":s.id}));
 if(ctx.discrete)for(const st of ctx.stations){if(st<0||st>ctx.L)continue;const xx=x(st),yy=70+depth;
   g.append(svg(doc,"path",{d:`M${xx} ${yy} l-9 15 h18 Z`,fill:"#f1e4c8",stroke:"#935e18","data-sleeper-pedestal":st}));}
 else if(s.sleeper_type==="ground_winkler_rc"&&positive(s.soil_k_kn_m3))g.append(svg(doc,"rect",{x:36,y:70+depth,width:285,height:8,fill:"#d3b797",stroke:"#935e18","data-sleeper-ground":"declared"}));
 for(const l of ctx.loads)if(!ctx.loadIssues.includes(l.id)&&finite(l.station_ratio)&&l.station_ratio>=0&&l.station_ratio<=1){const xx=x(l.station_ratio*ctx.L);g.append(svg(doc,"circle",{cx:xx,cy:65,r:4,fill:"#a16207","data-sleeper-load":l.id}));label(doc,g,Math.min(xx+4,290),58,l.id);}
 label(doc,g,10,15,"P1 → P2 local station · "+fmt(ctx.L)+" m · depth "+fmt(s.depth_m)+" m");
 label(doc,g,36,54,"P1");label(doc,g,303,54,"P2");
 if(ctx.discrete){
  for(const [i,end]of ["left","right"].entries()){
   const xx=i?250:36,style=ctx.restraints;
   for(const [j,k]of ["axial","transverse","torsion"].entries()){
    const mode=style?.[k],active=mode==="both"||mode===end;
    const text=style?(active?(k==="transverse"?"PIN":"FIX"):"NONE"):"?";
    const e=svg(doc,"text",{x:xx,y:155+j*16,fill:text==="?"?"#825400":"#304d68","font-size":10,"data-boundary-end":end,"data-boundary-axis":k,"data-boundary-state":text},k+" "+text);g.append(e);
   }
  }
 }else label(doc,g,10,165,positive(s.soil_k_kn_m3)?"Declared Winkler soil; not discrete endpoint restraints.":"Soil modulus not supplied; no soil contact inferred.");
 label(doc,g,10,211,"FIX/PIN only explicit lateral/axial/torsional intent; hold-down not implied.");
 return g;
}
function sleeperPlan(doc,ctx){
 const s=ctx.s,g=baseSVG(doc,"Sleeper XZ plan");
 if(!ctx.horizontal||!positive(s.width_m)){label(doc,g,10,24,"Plan geometry or horizontal local axis not established.");return g;}
 const a=s.p1_xyz_m,b=s.p2_xyz_m,ex=[(b[0]-a[0])/ctx.L,(b[2]-a[2])/ctx.L],ez=[-ex[1],ex[0]],half=s.width_m/2;
 const corners=[[-half,0],[half,0],[half,ctx.L],[-half,ctx.L]].map(([z,x])=>[a[0]+ex[0]*x+ez[0]*z,a[2]+ex[1]*x+ez[1]*z]);
 const xs=corners.map(x=>x[0]),zs=corners.map(x=>x[1]),cx=(Math.max(...xs)+Math.min(...xs))/2,cz=(Math.max(...zs)+Math.min(...zs))/2,k=Math.min(285/Math.max(.01,Math.max(...xs)-Math.min(...xs)),165/Math.max(.01,Math.max(...zs)-Math.min(...zs)));
 const P=([x,z])=>[180+(x-cx)*k,110-(z-cz)*k];g.append(svg(doc,"polygon",{points:corners.map(x=>P(x).join(",")).join(" "),fill:"#e6edf4",stroke:"#486480","stroke-width":2,"data-sleeper-plan":s.id}));
 for(const [i,p]of [a,b].entries()){const [x,y]=P([p[0],p[2]]);g.append(svg(doc,"circle",{cx:x,cy:y,r:3,fill:"#173d63"}));label(doc,g,x+6,y-8,i?"P2":"P1");}
 for(const l of ctx.loads)if(vec(l.xyz_m,3)){const [x,y]=P([l.xyz_m[0],l.xyz_m[2]]);g.append(svg(doc,"circle",{cx:x,cy:y,r:4,fill:"#a16207","data-sleeper-plan-load":l.id}));}
 label(doc,g,8,13,"Global X → / +Z ↑ · width "+fmt(s.width_m)+" m");label(doc,g,8,211,"Exact declared plan; markers are load locations, not magnitudes.");return g;
}
export function renderSleeperDetail(host,{model,id,result=null,draftLabel="",stale=false,onChange=()=>{}}={}){
 const doc=host.ownerDocument,ctx=sleeperContext(model,id);host.replaceChildren();
 if(!ctx){host.append(docEl(doc,"p","No selected sleeper."));return;}
 const s=ctx.s,reported=own(result?.component_design?.sleepers,id);host.append(docEl(doc,"h4",id+" · "+s.sleeper_type));
 stateBadge(doc,host,reported?.status||"NOT_EVALUATED",draftLabel?"DRAFT_UNEVALUATED":reported?"CURRENT_RESULT":stale?"STALE":"NOT_EVALUATED");
 if(draftLabel)host.append(docEl(doc,"p",draftLabel+" · no current result."));else if(stale)host.append(docEl(doc,"p","Previous sleeper results cleared after model edit; re-solve."));
 if(ctx.discrete&&!ctx.endpoints)host.append(docEl(doc,"p","Discrete screen requires two endpoint pedestals. Overhang / multispan not evaluated."));
 if(ctx.discrete&&!ctx.explicit)host.append(docEl(doc,"p","Endpoint restraints UNSPECIFIED — no rigid or pin assumption for axial/transverse/torsion."));
 if(ctx.loadIssues.length)host.append(docEl(doc,"p","Station/XYZ mismatch; longitudinal load markers withheld: "+ctx.loadIssues.join(", ")));
 if(s.sleeper_type==="pedestal_steel")host.append(docEl(doc,"p","Plan and elevation use declared model envelope. Steel section identity is separate; no steel profile dimensions inferred."));
 host.append(docEl(doc,"p","P1 "+s.p1_xyz_m?.map(fmt).join(", ")+" m · P2 "+s.p2_xyz_m?.map(fmt).join(", ")+" m"));
 host.append(sleeperSketch(doc,ctx),sleeperPlan(doc,ctx));
 host.append(table(doc,["Declared input","Value"],[["Section",s.section],["Width (m)",s.width_m],["Depth (m)",s.depth_m],["Soil stiffness (kN/m³)",s.soil_k_kn_m3],["SLS allowable bearing (kPa)",s.q_allow_kpa],["Concrete E (MPa)",s.concrete_E_mpa],["Concrete unit weight (kN/m³)",s.unit_weight_kn_m3]]));
 if(s.sleeper_type!=="pedestal_steel"){
  const rows=sleeperFaces.map(f=>{const x=sleeperFaceLayout(s,f);return [f,x?.bar_mm,x?.count,x?.cover_mm??(x?s.cover_mm:null)];});
  host.append(table(doc,["Declared face","Bar mm","Count","Cover mm"],rows));
 }
 const selected=caseControl(host,reported?.cases,id,"sleeper",onChange);if(selected.control)host.append(selected.control);
 const c=selected.row;if(!c){host.append(docEl(doc,"p","No current named sleeper result. No pressure or endpoint reactions inferred."));return;}
 host.append(docEl(doc,"p","Case "+selected.name+" · "+(c.status||"NOT_REPORTED")+" · "+(c.reason||reported.basis||"")));
 const values=table(doc,["Reported demand / result","Current value"],[["Winkler max pressure (kPa)",s.sleeper_type==="ground_winkler_rc"?c.max_pressure_kpa:null],["Peak displacement (mm)",finite(c.max_displacement_m)?c.max_displacement_m*1000:null],["SLS allowable bearing UR",c.state==="SLS"?c.bearing_ur_sls:null],["P1 vertical reaction (kN)",ctx.discrete?c.left_reaction_kn:null],["P2 vertical reaction (kN)",ctx.discrete?c.right_reaction_kn:null],["Force residual (kN)",c.force_residual_kn],["Moment residual (kN·m)",c.moment_residual_knm],["Other actions / coverage",c.other_actions_not_evaluated?"NOT_EVALUATED":"See actual case scope"]]);values.dataset.siteSleeperCase=selected.name;host.append(values);
 if(c.local_axes&&["axial","vertical","transverse"].every(k=>vec(c.local_axes[k],3)))host.append(table(doc,["Reported local axis","Global X","Global Y","Global Z"],["axial","vertical","transverse"].map(k=>[k,...c.local_axes[k]])));
 for(const key of ["axial_path","torsion_path"])if(c[key])host.append(docEl(doc,"p",key+" · "+(c[key].status||"NOT_REPORTED")+(c[key].basis?" · "+c[key].basis:"")));
 if(c.rc_check?.faces)host.append(table(doc,["Actual RC face","Demand kN·m","Provided mm²","UR","Status"],Object.entries(c.rc_check.faces).map(([f,v])=>[f,v.demand_knm,v.As_prov_mm2,v.utilization,v.status])));
 if(Array.isArray(c.interface_warnings)&&c.interface_warnings.length)host.append(docEl(doc,"p",c.interface_warnings.join("; ")));
 host.append(docEl(doc,"p","Discrete vertical reaction values are as reported, positive upward on the sleeper. No pressure distribution or restraint inferred. No coupled soil-frame feedback or engineering qualification."));
}

// Explicit site geometry creation; no assumed soil, resistance, spring or
// support-to-sleeper load transfer. All records are committed atomically.
function eligibleFloorSupport(model,id){
  const matches=(model.supports??[]).filter(s=>s.id===id);
  if(matches.length!==1)throw Error("Select exact existing support: "+id);
  const s=matches[0],p=(model.joint_ports??[]).filter(p=>p.id===s.port_id);
  if(s.orientation!=="floor_post"||p.length!==1||!vec(s.xyz_m,3)||!vec(p[0].xyz_m,3)||s.xyz_m.some((v,i)=>!close(v,p[0].xyz_m[i])))throw Error("Only an exact floor support with matching port datum is eligible: "+id);
  if(s.foundation_id||s.sleeper_id||(model.foundations??[]).some(f=>f.support_ids?.includes(id)))throw Error("Support already has a foundation or sleeper link: "+id);
  return s;
}
export function availableSiteSupports(model){return (model.supports??[]).filter(s=>{try{eligibleFloorSupport(model,s.id);return true;}catch{return false;}});}
function uniqueSiteIds(model,kind,prefix,sourceIds){
 const used=new Set((model[kind]??[]).map(x=>x.id));return sourceIds.map(id=>{let k=prefix+id,n=2;while(used.has(k))k=prefix+id+"-"+n++;used.add(k);return k;});
}
const fieldsPositive=(input,keys)=>{for(const k of keys)if(!positive(input[k]))throw Error("Enter explicit positive "+k);};
const fieldsNonnegative=(input,keys)=>{for(const k of keys)if(!finite(input[k])||input[k]<0)throw Error("Enter explicit nonnegative "+k);};
const optionalPositive=(input,k)=>{if(input[k]!=null&&!positive(input[k]))throw Error("Enter positive "+k+" or leave unspecified.");};
const validSource=input=>{if(typeof input.reference!=="string"||!input.reference.trim())throw Error("Enter actual project geometry/material input reference.");};
// Match native rectangular pad-body overlap, derived from current canonical
// floor datum. A positive plan overlap with unknown Y is unverified, never
// silently treated as two separate bearing areas.
export function foundationFootprintConflicts(model){
 const tol=1e-8,supports=new Map((model.supports??[]).map(s=>[s.id,s]));
 const vertical=f=>{const ss=(f.support_ids??[]).map(id=>supports.get(id));if(!ss.length||ss.some(s=>!s||s.orientation!=="floor_post"||!vec(s.xyz_m,3)))return null;
  const y=ss[0].xyz_m[1];if(ss.some(s=>Math.abs(s.xyz_m[1]-y)>1e-6)||!positive(f.h_m)||!finite(f.pedestal_h_m))return null;const top=y-f.pedestal_h_m;return [top-f.h_m,top];};
 const bounds=f=>{const [x,z]=f.center_xz_m;return [x-f.B_m/2,x+f.B_m/2,z-f.L_m/2,z+f.L_m/2]};
 const ordered=(model.foundations??[]).filter(f=>vec(f.center_xz_m,2)&&positive(f.B_m)&&positive(f.L_m)).map(f=>[f,bounds(f),vertical(f)]).sort((a,b)=>a[1][0]-b[1][0]||a[0].id.localeCompare(b[0].id));const out=new Map();
 for(let i=0;i<ordered.length;i++){const [f,a,va]=ordered[i];for(let j=i+1;j<ordered.length;j++){const [g,b,vb]=ordered[j];if(b[0]>=a[1]-tol)break;
  const dx=Math.min(a[1],b[1])-Math.max(a[0],b[0]),dz=Math.min(a[3],b[3])-Math.max(a[2],b[2]);if(dx<=tol||dz<=tol)continue;
  const dy=va&&vb?Math.min(va[1],vb[1])-Math.max(va[0],vb[0]):null;if(dy!==null&&dy<=tol)continue;
  const kind=dy===null?"PLAN_OVERLAP_DATUM_UNVERIFIED":"PAD_VOLUME_OVERLAP";
  for(const [main,other,vmain,vother] of [[f,g,va,vb],[g,f,vb,va]]){const hits=out.get(main.id)??[];hits.push({other_foundation_id:other.id,kind,plan_overlap_m2:dx*dz,vertical_overlap_m:dy,pad_y_range_m:vmain,other_pad_y_range_m:vother});out.set(main.id,hits);}
 }}return out;
}
const footprintConflictText=(id,r)=>"Overlapping pad footprint: "+id+" / "+r.other_foundation_id+" · "+fmt(r.plan_overlap_m2)+" m² · "+(r.vertical_overlap_m===null?"vertical datum unverified":fmt(r.vertical_overlap_m)+" m body overlap")+". Independent foundation bearing/resistance NOT_EVALUATED; verify separate elevations or model combined footing.";
export function stageIsolatedPads(model,{supportIds,input}={}){
 if(!Array.isArray(supportIds)||!supportIds.length||new Set(supportIds).size!==supportIds.length)throw Error("Select one or more distinct eligible floor supports.");
 validSource(input);fieldsPositive(input,["B_m","L_m","h_m","pedestal_m","soil_gamma_kn_m3","fcu_mpa","fy_mpa","cover_mm"]);fieldsNonnegative(input,["pedestal_h_m","overburden_m"]);
 for(const k of ["q_allow_kpa","soil_k_kn_m3"])optionalPositive(input,k);
 if(input.mu_soil!=null&&(!finite(input.mu_soil)||input.mu_soil<0))throw Error("Soil friction must be explicit nonnegative or unspecified.");
 if(input.pedestal_m>Math.min(input.B_m,input.L_m)||input.cover_mm>=input.h_m*1000)throw Error("Pedestal footprint or reinforcement cover does not fit pad geometry.");
 const supports=supportIds.map(id=>eligibleFloorSupport(model,id)),ids=uniqueSiteIds(model,"foundations","PAD-",supportIds);
 const draft=structuredClone(model);draft.foundations??=[];draft.metadata={...draft.metadata};const provenance={...(draft.metadata.site_creation_records??{})};
 const pads=supports.map((s,i)=>({id:ids[i],foundation_type:"isolated",support_ids:[s.id],center_xz_m:[s.xyz_m[0],s.xyz_m[2]],B_m:input.B_m,L_m:input.L_m,h_m:input.h_m,pedestal_m:input.pedestal_m,pedestal_h_m:input.pedestal_h_m,column_offsets_xz_m:[[0,0]],overburden_m:input.overburden_m,q_allow_kpa:input.q_allow_kpa??null,soil_k_kn_m3:input.soil_k_kn_m3??null,soil_gamma_kn_m3:input.soil_gamma_kn_m3,soil_gamma_sat_kn_m3:null,mu_soil:input.mu_soil??null,gwt_depth_m:null,fcu_mpa:input.fcu_mpa,fy_mpa:input.fy_mpa,cover_mm:input.cover_mm,rebar_layout:null,uls_dead_factor:null,uls_water_factor:null}));
 const warned=[];
 for(const f of pads){
  draft.foundations.push(f);draft.supports.find(s=>s.id===f.support_ids[0]).foundation_id=f.id;
  provenance[f.id]={kind:"ISOLATED_PAD",support_ids:f.support_ids,reference:input.reference.trim(),basis:"Explicit user-entered geometry and materials; original analytical support and baseplate unchanged."};
 }
 draft.metadata.site_creation_records=provenance;
 const conflicts=foundationFootprintConflicts(draft),seen=new Set();
 for(const id of ids)for(const r of conflicts.get(id)??[]){const pair=[id,r.other_foundation_id].sort().join("\0");if(!seen.has(pair)){seen.add(pair);warned.push(footprintConflictText(id,r));}}
 // Retain informational plan-overlap review even for verified nonintersecting
 // vertical pad bodies; separate elevations do not qualify soil interaction.
 for(const f of pads)for(const g of draft.foundations){if(f.id===g.id||!vec(g.center_xz_m,2))continue;const pair=[f.id,g.id].sort().join("\0");if(seen.has(pair))continue;
  if(Math.abs(f.center_xz_m[0]-g.center_xz_m[0])<(f.B_m+g.B_m)/2-1e-8&&Math.abs(f.center_xz_m[1]-g.center_xz_m[1])<(f.L_m+g.L_m)/2-1e-8){seen.add(pair);warned.push("Overlapping plan footprint: "+f.id+" / "+g.id+". Pad bodies do not intersect at declared elevations; soil interaction is not qualified.");}}
 if(input.q_allow_kpa==null)warned.push("Allowable soil bearing unspecified; not evaluated.");
 if(input.mu_soil==null)warned.push("Soil friction unspecified; sliding not evaluated.");
 warned.push("No reinforcement, anchor, baseplate or soil stiffness inferred. Review applicable code resistance separately.");
 return {model:draft,ids,warnings:[...new Set(warned)]};
}
export function stageLinkedGroundSleeper(model,{supportId,input}={}){
 validSource(input);fieldsPositive(input,["length_m","width_m","depth_m","fcu_mpa","fy_mpa","cover_mm"]);fieldsNonnegative(input,["below_support_m"]);
 for(const k of ["q_allow_kpa","soil_k_kn_m3","concrete_E_mpa","unit_weight_kn_m3"])optionalPositive(input,k);
 if(input.cover_mm>=input.depth_m*1000||!["X","Z"].includes(input.axis))throw Error("Enter actual X/Z direction and fitting cover.");
 if(input.mu_soil!=null&&(!finite(input.mu_soil)||input.mu_soil<0))throw Error("Soil friction must be explicit nonnegative or unspecified.");
 const support=eligibleFloorSupport(model,supportId),[id]=uniqueSiteIds(model,"sleepers","SLEEPER-",[supportId]),c=[support.xyz_m[0],support.xyz_m[1]-input.below_support_m,support.xyz_m[2]],delta=input.axis==="X"?[input.length_m/2,0,0]:[0,0,input.length_m/2];
 const draft=structuredClone(model);draft.sleepers??=[];draft.sleepers.push({id,sleeper_type:"ground_winkler_rc",p1_xyz_m:c.map((v,i)=>v-delta[i]),p2_xyz_m:c.map((v,i)=>v+delta[i]),width_m:input.width_m,depth_m:input.depth_m,section:null,pedestal_stations_m:[],soil_k_kn_m3:input.soil_k_kn_m3??null,q_allow_kpa:input.q_allow_kpa??null,mu_soil:input.mu_soil??null,fcu_mpa:input.fcu_mpa,fy_mpa:input.fy_mpa,cover_mm:input.cover_mm,rebar_layout:null,foundation_ids:[],coupled_tie_ids:[],concrete_E_mpa:input.concrete_E_mpa??null,unit_weight_kn_m3:input.unit_weight_kn_m3??null,pedestal_restraints:null});
 draft.supports.find(s=>s.id===supportId).sleeper_id=id;
 draft.metadata={...draft.metadata,site_creation_records:{...(draft.metadata.site_creation_records??{}),[id]:{kind:"LINKED_GROUND_SLEEPER_GEOMETRY",support_ids:[supportId],reference:input.reference.trim(),basis:"Geometry link only; no support reaction transfer, coupling or soil stiffness inferred."}}};
 return {model:draft,ids:[id],warnings:["Linked support-to-sleeper coupled analysis is NOT_EVALUATED; geometry link is not reaction transfer.","Original support restraint/baseplate unchanged. Supply actual sleeper actions and verify coupled mechanics separately."]};
}
