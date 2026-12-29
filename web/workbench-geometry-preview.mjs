// Review existing canonical generators without making a live model edit.
import {createWorkbenchStore} from "./workbench-store.mjs";
import {resolveCanvasSection} from "./workbench-canvas-authoring.mjs";
import {staleConnections} from "./workbench-connection-freshness.mjs";
import {inspectWorkbenchHealth} from "./workbench-health.mjs";
const kinds=["members","joint_ports","supports","interface_loads","foundations","sleepers","array_instances"];
const map=(m,k)=>new Map((m?.[k]||[]).map(x=>[x.id,x]));
const stable=x=>Array.isArray(x)?x.map(stable):x&&typeof x==="object"?Object.fromEntries(Object.keys(x).sort().map(k=>[k,stable(x[k])])):x;
const same=(a,b)=>JSON.stringify(stable(a))===JSON.stringify(stable(b));
const finite3=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
const point=(m,end)=>["x","y","z"].map(k=>m[k+end+"_m"]);
const line=(m,change)=>({id:m.id,a:point(m,"i"),b:point(m,"j"),section:m.section,role:m.role,change,span:m.physical_span_id??m.id,ni:m.ni_port,nj:m.nj_port});
const geometric=(a,b)=>!same([point(a,"i"),point(a,"j"),a.ni_port,a.nj_port,a.section,a.releases_i,a.releases_j,a.rotation_deg,a.pinned],[point(b,"i"),point(b,"j"),b.ni_port,b.nj_port,b.section,b.releases_i,b.releases_j,b.rotation_deg,b.pinned]);
export function geometryDiff(before,after){
  const changes={};
  for(const k of kinds){const a=map(before,k),b=map(after,k);changes[k]={added:[...b.keys()].filter(id=>!a.has(id)),removed:[...a.keys()].filter(id=>!b.has(id)),changed:[...a.keys()].filter(id=>b.has(id)&&!same(a.get(id),b.get(id)))};}
  const a=map(before,"members"),b=map(after,"members"),lines=[];
  for(const id of changes.members.added)lines.push(line(b.get(id),"added"));
  for(const id of changes.members.removed)lines.push(line(a.get(id),"removed"));
  for(const id of changes.members.changed)if(geometric(a.get(id),b.get(id)))lines.push(line(a.get(id),"removed"),line(b.get(id),"changed"));
  const pm=map(after,"joint_ports"),sm=map(after,"supports"),lm=map(after,"interface_loads");
  const ports=changes.joint_ports.added.map(id=>({id,xyz:pm.get(id).xyz_m,change:"added"}));
  const supports=changes.supports.added.map(id=>({id,xyz:sm.get(id).xyz_m,kind:"support"}));
  const loads=changes.interface_loads.added.map(id=>({id,xyz:lm.get(id).xyz_m,kind:"load"}));
  return {changes,lines:lines.filter(x=>finite3(x.a)&&finite3(x.b)),markers:[...ports,...supports,...loads].filter(x=>finite3(x.xyz))};
}
export function danglingReferences(model){
  const refs=[],maps=Object.fromEntries(kinds.map(k=>[k,map(model,k)])),has=(kind,id)=>maps[kind]?.has(id);
  for(const m of model.members||[])for(const [e,p]of [["i",m.ni_port],["j",m.nj_port]])if(!has("joint_ports",p))refs.push({kind:"member endpoint",id:m.id+" "+e,target:p});
  for(const l of model.interface_loads||[]){const kind={member:"members",port:"joint_ports",sleeper:"sleepers"}[l.target_type];if(!kind||!has(kind,l.target_id))refs.push({kind:"load target",id:l.id,target:l.target_id});}
  for(const f of model.foundations||[])for(const id of f.support_ids||[])if(!has("supports",id))refs.push({kind:"foundation support",id:f.id,target:id});
  for(const s of model.supports||[]){
    if(!has("joint_ports",s.port_id))refs.push({kind:"support port",id:s.id,target:s.port_id});
    if(s.foundation_id&&!has("foundations",s.foundation_id))refs.push({kind:"support foundation",id:s.id,target:s.foundation_id});
    if(s.sleeper_id&&!has("sleepers",s.sleeper_id))refs.push({kind:"support sleeper",id:s.id,target:s.sleeper_id});
  }
  for(const j of model.design_opts?.joint_connection_checks||[]){const member=maps.members.get(j.member_id);
    if(!member||!["i","j"].includes(j.end)||j.port_id!==member[j.end==="i"?"ni_port":"nj_port"])refs.push({kind:"connection end",id:j.member_id+" "+j.end,target:j.port_id});}
  return refs;
}
const key=x=>JSON.stringify([x.kind,x.id,x.target]);
const issueKey=x=>JSON.stringify([x.code,x.collection,x.id,x.related]);
export function stageArrayGeometry(base,definition,stations,options={}){
  const isolated=createWorkbenchStore(base);
  const id=isolated.buildSectionArray(definition,stations,options),model=isolated.getModel();
  const instances=(model.array_instances||[]).filter(x=>x.array_def_id===id);
  const instIds=new Set(instances.map(i=>i.id));
  const arrayMembers=(model.members||[]).filter(x=>x.provenance?.array_def_id===id||instIds.has(x.provenance?.array_instance_id));
  const catalogue=options.sectionCatalogue??[];
  const available=new Set(catalogue.map(row=>row.name));
  for(const section of new Set(arrayMembers.map(member=>member.section))){
    if(!available.has(section))continue;
    const {customSection}=resolveCanvasSection(catalogue,model,section);
    if(customSection)model.custom_sections=[...(model.custom_sections??[]),customSection];
  }
  const diff=geometryDiff(base,model);
  const old=new Set(danglingReferences(base).map(key)),blocked=danglingReferences(model).filter(x=>!old.has(key(x))).map(x=>x.kind+" "+x.id+" → "+x.target);
  const prior=inspectWorkbenchHealth(base),after=inspectWorkbenchHealth(model),prevIssues=new Set(prior.issues.map(issueKey));
  const newIssues=after.issues.filter(x=>!prevIssues.has(issueKey(x)));
  for(const i of newIssues.filter(x=>x.severity==="error"))if(!["LOAD_TARGET_MISSING","MISSING_PORT","SUPPORT_MISSING_PORT"].includes(i.code))blocked.push(i.code+" · "+(i.id||"model")+" · "+i.detail);
  // Captured actions, source signs, moments and eccentricity must not be silently changed by rebuilding.
  const oldLoads=map(base,"interface_loads"),newLoads=map(model,"interface_loads");
  for(const [lid,l]of oldLoads){const n=newLoads.get(lid);
    if(!n||!same([l.actions_by_case,l.action_reference,l.eccentricity_xyz_m,l.interface_kind],[n.actions_by_case,n.action_reference,n.eccentricity_xyz_m,n.interface_kind]))
      blocked.push("Existing load action custody changed: "+lid);
    if(n&&!same(l.xyz_m,n.xyz_m)&&!same(l.target_id,n.target_id))blocked.push("Load target and force datum changed: "+lid);
  }
  const oldSupports=map(base,"supports"),newSupports=map(model,"supports"),siteSupports=new Set((base.foundations||[]).flatMap(f=>f.support_ids||[]));
  for(const [sid,s]of oldSupports){const n=newSupports.get(sid);
    if(n&&(s.foundation_id||s.sleeper_id||siteSupports.has(sid))&&!same(s.xyz_m,n.xyz_m))
      blocked.push("Supported site datum moved: "+sid+" · use explicit station move / foundation policy.");
  }
  const warnings=newIssues.filter(x=>x.severity==="warning").map(x=>x.code+" · "+(x.id||"model")+" · "+x.detail);
  for(const [id,end] of staleConnections(base,model))
    warnings.push("Existing connection basis changed · "+id+" "+end+" · re-solve and reconfirm physical detail.");
  const allLines=arrayMembers.map(m=>line(m,"retained"));
  const selectedDef=(model.array_defs||[]).find(x=>x.id===id);
  return {id,model,base,diff,blocked:[...new Set(blocked)],warnings,instances,allLines,plane:selectedDef.plane,requiresReview:warnings.some(x=>x.startsWith("COINCIDENT_INDEPENDENT_PORTS")||x.startsWith("Existing connection basis changed"))||diff.changes.members.removed.length>0||diff.changes.supports.removed.length>0||diff.changes.interface_loads.changed.length>0};
}
const ns="http://www.w3.org/2000/svg";
const svg=(doc,tag,attrs,t)=>{const n=doc.createElementNS(ns,tag);for(const [k,v]of Object.entries(attrs||{}))n.setAttribute(k,String(v));if(t!=null)n.textContent=t;return n;};
const elem=(doc,tag,text)=>{const n=doc.createElement(tag);if(text!=null)n.textContent=text;return n;};
const fmt=x=>Number.isFinite(x)?String(Number(x.toPrecision(7))):"—";
const colors={retained:"#7890a6",added:"#047b65",changed:"#1469a5",removed:"#b32635"};
export function renderGeometryDiagram(host,lines,{axes=[0,1],axisNames=["X","Y"],label="Exact draft geometry",stations=[],stationAxis=null,markers=[]}={}){
  const doc=host.ownerDocument,view=svg(doc,"svg",{viewBox:"0 0 360 205",width:"100%",height:205,role:"img","aria-label":label,"data-geometry-diagram":label});
  const shown=lines.filter(x=>finite3(x.a)&&finite3(x.b)).slice(0,1800),pts=shown.flatMap(l=>[l.a,l.b]).concat(markers.filter(m=>finite3(m.xyz)).map(m=>m.xyz));
  let u0=0,u1=1,v0=0,v1=1;
  if(pts.length){u0=Math.min(...pts.map(p=>p[axes[0]]));u1=Math.max(...pts.map(p=>p[axes[0]]));v0=Math.min(...pts.map(p=>p[axes[1]]));v1=Math.max(...pts.map(p=>p[axes[1]]));}
  const scale=Math.min(286/Math.max(.01,u1-u0),143/Math.max(.01,v1-v0));
  const project=p=>[180+(p[axes[0]]-(u0+u1)/2)*scale,100-(p[axes[1]]-(v0+v1)/2)*scale];
  view.append(svg(doc,"rect",{x:1,y:1,width:358,height:203,rx:4,fill:"#f8fbfe",stroke:"#c4d5e6"}));
  for(const l of shown){const [x1,y1]=project(l.a),[x2,y2]=project(l.b),color=colors[l.change]||colors.retained;
    const g=svg(doc,"line",{x1,y1,x2,y2,stroke:color,"stroke-width":l.change==="retained"?1.7:2.5,"stroke-dasharray":l.change==="removed"?"5 3":"none","data-preview-member":l.id,"data-preview-change":l.change});
    g.append(svg(doc,"title",{},l.id+" · "+l.section+" · "+l.ni+" → "+l.nj+" · span "+l.span+" · "+l.a.map(fmt).join(",")+" → "+l.b.map(fmt).join(",")+" m"));view.append(g);
  }
  for(const m of markers.slice(0,500)){const [x,y]=project(m.xyz);const attr={fill:m.kind==="load"?"#a16207":"#fff",stroke:"#047b65","stroke-width":1.5,"data-preview-point":m.id};const p=m.kind==="support"?svg(doc,"rect",{x:x-4,y:y-4,width:8,height:8,...attr}):m.kind==="load"?svg(doc,"polygon",{points:`${x},${y-4} ${x+4},${y} ${x},${y+4} ${x-4},${y}`,...attr}):svg(doc,"circle",{cx:x,cy:y,r:3,...attr});p.append(svg(doc,"title",{},m.id+" · "+m.xyz.map(fmt).join(",")+" m"));view.append(p);}
  if(stationAxis===axes[0])for(const s of stations.slice(0,25)){const [x]=project(s.xyz);view.append(svg(doc,"line",{x1:x,y1:12,x2:x,y2:183,stroke:"#91a5b8","stroke-dasharray":"2 5"}),svg(doc,"text",{x,y:195,fill:"#38566e","font-size":9,"text-anchor":"middle"},fmt(s.xyz[stationAxis])+" m"));}
  view.append(svg(doc,"text",{x:9,y:13,fill:"#38566e","font-size":10},axisNames.join(" / ")+" · exact projection (m)"));
  if(lines.length>shown.length)view.append(svg(doc,"text",{x:8,y:181,fill:"#92262c","font-size":10},"Showing "+shown.length+" of "+lines.length+" exact lines"));
  host.replaceChildren(view);return view;
}
export function renderArrayReview(host,stage){
  const doc=host.ownerDocument,head=elem(doc,"h4","Section array · exact draft preview");host.replaceChildren(head);
  const ch=stage.diff.changes;
  host.append(elem(doc,"p",stage.instances.length+" stations · "+ch.members.added.length+" new, "+ch.members.removed.length+" removed, "+ch.members.changed.length+" changed members · "+ch.interface_loads.changed.length+" load records changed."));
  const blocks=elem(doc,"ul");blocks.className="wb-geometry-blocks";
  for(const x of stage.blocked){const li=elem(doc,"li","BLOCKED · "+x);li.dataset.arrayBlock=x;blocks.append(li);}
  for(const x of stage.warnings)blocks.append(elem(doc,"li","REVIEW · "+x));
  if(!stage.blocked.length&&!stage.warnings.length)blocks.append(elem(doc,"li","No new dangling references or graph findings detected. Not design qualification."));
  host.append(blocks);
  const sourceTies=(stage.base.members??[]).filter(m=>m.role==="tie"&&m.provenance?.array_def_id===stage.id);
  const sourceTieIds=new Set(sourceTies.map(t=>t.id));
  const ties=(stage.model.members??[]).filter(m=>m.role==="tie"&&m.provenance?.array_def_id===stage.id);
  const tiePanel=elem(doc,"details");tiePanel.dataset.tieCustody="true";
  tiePanel.append(elem(doc,"summary",`Tie custody · retained ${ties.filter(t=>sourceTieIds.has(t.id)).length} / new ${ties.filter(t=>!sourceTieIds.has(t.id)).length}`));
  tiePanel.append(elem(doc,"p","Existing exact tie IDs retain declared section, roll, releases and lengths. New IDs use explicit/compatible basis. No whole-joint resistance inferred."));
  for(const t of ties.slice(0,100)){const p=elem(doc,"p",`${sourceTieIds.has(t.id)?"Retained":"New"} · ${t.id} · ${t.section} · roll ${t.rotation_deg??0}° · ${t.pinned?"Pinned":"Explicit end DOFs"} · i ${(t.releases_i??[]).map(Number).join("")} / j ${(t.releases_j??[]).map(Number).join("")}`);p.dataset.tieCustodyId=t.id;tiePanel.append(p);}
  if(ties.length>100)tiePanel.append(elem(doc,"p",`Showing 100 of ${ties.length} exact ties. Full model remains available in JSON.`));
  host.append(tiePanel);
  const changeDetails=elem(doc,"details");changeDetails.append(elem(doc,"summary","Review exact changed entity IDs"));
  for(const [kind,ids] of Object.entries(ch))for(const [action,values] of Object.entries(ids))if(values.length)changeDetails.append(elem(doc,"p",kind+" "+action+" ("+values.length+"): "+values.slice(0,25).join(", ")+(values.length>25?" …":"")));
  host.append(changeDetails);
  const axis=({XY:2,YZ:0,XZ:1})[stage.plane],localAxes=stage.plane==="XY"?[0,1]:stage.plane==="YZ"?[2,1]:[0,2],names=["X","Y","Z"];
  const positions=stage.instances.map(i=>({id:i.id,xyz:i.station_xyz_m,detached:i.detached})).sort((a,b)=>a.xyz[axis]-b.xyz[axis]);
  const pick=elem(doc,"select");pick.setAttribute("aria-label","Preview exact array station");
  for(const s of positions){const o=elem(doc,"option",s.id+" · "+fmt(s.xyz[axis])+" m"+(s.detached?" · detached":" · linked"));o.value=s.id;pick.append(o);}
  const cross=elem(doc,"div"),long=elem(doc,"div");
  const chosen=()=>{const i=stage.instances.find(r=>r.id===pick.value);if(!i)return;
    const rows=(stage.model.members||[]).filter(m=>m.provenance?.array_instance_id===i.id&&m.role!=="tie").map(m=>line(m,"retained"));
    const p=(stage.model.joint_ports||[]).filter(x=>x.provenance?.array_instance_id===i.id).map(x=>({id:x.id,xyz:x.xyz_m}));
    renderGeometryDiagram(cross,rows,{axes:localAxes,axisNames:localAxes.map(k=>names[k]),label:"Selected station cross-section",markers:p});
  };pick.onchange=chosen;host.append(pick,cross);chosen();
  const added=new Set(stage.diff.changes.members.added),changed=new Set(stage.diff.changes.members.changed);
  const all=stage.allLines.map(l=>({...l,change:added.has(l.id)?"added":changed.has(l.id)?"changed":"retained"}));
  const removal=stage.diff.lines.filter(l=>l.change==="removed");renderGeometryDiagram(long,[...all,...removal],{axes:[axis,axis===1?2:1],axisNames:[names[axis],names[axis===1?2:1]],label:"Longitudinal exact station and ties",stations:positions,stationAxis:axis});host.append(long);
  const list=elem(doc,"div");list.className="wb-geometry-stations";
  for(let i=0;i<positions.length;i++){const p=positions[i];list.append(elem(doc,"p",p.id+" · "+p.xyz.map(fmt).join(", ")+" m"+(p.detached?" · DETACHED":" · linked")+(i?" · bay "+fmt(p.xyz[axis]-positions[i-1].xyz[axis])+" m":"")));}
  host.append(list,elem(doc,"p","Green added · blue changed · red dashed removed · grey retained. Explicit station and member IDs; overlapping projections are not joined."));
}
