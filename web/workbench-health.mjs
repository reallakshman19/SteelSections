import {inspectRawWorkbench} from "./workbench-raw-contract.mjs";
import {pipeCustodyIssues} from "./workbench-pipe-custody.mjs";
// Non-blocking visual preflight over canonical workbench-v2. Graph identity is
// exact port membership, never geometric coincidence. Solver still owns rank,
// unilateral response, equilibrium and applicability checks.
const C=["FX","FY","FZ","MX","MY","MZ"];
const finite3=v=>Array.isArray(v)&&v.length===3&&v.every(Number.isFinite);
const flags=v=>Array.isArray(v)&&v.length===6&&v.every(x=>typeof x==="boolean");
const delta=(a,b)=>a.map((x,i)=>x-b[i]);
const norm=v=>Math.hypot(...v);
const pos=(m,end)=>["x","y","z"].map(a=>m[a+end+"_m"]);
const label={members:"Member",joint_ports:"Joint port",interface_loads:"Load",supports:"Support",sleepers:"Sleeper",foundations:"Foundation"};
export function inspectWorkbenchHealth(model,{result=null,toleranceM=1e-6}={}){
  if(!Number.isFinite(toleranceM)||toleranceM<=0)throw Error("Invalid coordinate inspection tolerance.");
  const issues=[];
  function add(severity,code,collection,id,detail,related=[]){
    issues.push({severity,code,collection,id,detail,related});
  }
  for(const issue of pipeCustodyIssues(model))add("error","PIPE_SOURCE_CUSTODY","interface_loads",issue.id,issue.detail);
  if(model?.metadata?.pipe_hypothetical_scenario)add("warning","HYPOTHETICAL_SOURCE_STUDY",null,null,"Hypothetical study; NOT original verified source actions. "+model.metadata.pipe_hypothetical_scenario.reason);
  for(const finding of inspectRawWorkbench(model)){const m=finding.path.match(/^\$\/(members|supports|interface_loads|joint_ports|sleepers|foundations)\/(\d+)\//),collection=m?.[1],id=collection?model[collection]?.[Number(m[2])]?.id:null;add("error","RAW_INPUT_HOLD",collection??null,id,finding.path+": "+finding.detail);}
  const maps={};
  for(const k of Object.keys(label)){
    const rows=Array.isArray(model?.[k])?model[k]:[],m=maps[k]=new Map();
    for(const row of rows){
      if(!row||typeof row.id!=="string"||!row.id.trim()){add("error","MISSING_ID",k,null,label[k]+" lacks an explicit ID.");continue;}
      if(m.has(row.id))add("error","DUPLICATE_ID",k,row.id,"Duplicate "+label[k]+" ID; references are ambiguous.");
      else m.set(row.id,row);
    }
  }
  const ports=maps.joint_ports,members=maps.members,adj=new Map(),usedPorts=new Set(),supported=new Set(),loaded=new Set();
  const usedMemberPairs=new Map();
  function edge(a,b){if(!adj.has(a))adj.set(a,new Set());if(!adj.has(b))adj.set(b,new Set());adj.get(a).add(b);adj.get(b).add(a);}
  for(const [id,m] of members){
    const a=ports.get(m.ni_port),b=ports.get(m.nj_port),i=pos(m,"i"),j=pos(m,"j");
    if(!a||!b){add("error","MISSING_PORT","members",id,"Member endpoint references missing port: "+[!a?m.ni_port:null,!b?m.nj_port:null].filter(Boolean).join(", ")+".");continue;}
    usedPorts.add(a.id);usedPorts.add(b.id);edge(a.id,b.id);
    if(!finite3(i)||!finite3(j)||!finite3(a.xyz_m)||!finite3(b.xyz_m))add("error","INVALID_GEOMETRY","members",id,"Member/port XYZ is not finite.");
    else{
      if(a.id===b.id||norm(delta(i,j))<=1e-9)add("error","ZERO_LENGTH","members",id,"Zero-length member; explicit endpoints are identical.");
      if(norm(delta(i,a.xyz_m))>toleranceM||norm(delta(j,b.xyz_m))>toleranceM)add("error","ENDPOINT_MISMATCH","members",id,"Member endpoint coordinates differ from declared port; geometry is not connected as drawn.",[a.id,b.id]);
    }
    const pair=JSON.stringify([a.id,b.id].sort());
    if(usedMemberPairs.has(pair))add("warning","PARALLEL_IDENTICAL_SPAN","members",id,"Another member shares both exact endpoints; confirm parallel stiffness is intended.",[usedMemberPairs.get(pair)]);
    else usedMemberPairs.set(pair,id);
    const ri=m.releases_i??Array(6).fill(false),rj=m.releases_j??Array(6).fill(false);
    if(!flags(ri)||!flags(rj))add("error","INVALID_RELEASES","members",id,"End release vectors must be explicit six-DOF booleans.");
    else if(!m.pinned&&((ri[0]&&rj[0])||(ri[3]&&rj[3])))add("error","DOUBLE_AXIAL_OR_TORSION_RELEASE","members",id,"Both ends release axial translation or torsion; invalid member constraint.");
    else if(m.pinned)add("info","PIN_PRESET","members",id,"Legacy axial-only pin preset; explicit rotational flags may be overridden by solver.");
  }
  // Spatial buckets check actual Euclidean distance across cell boundaries.
  // Dense coincidence groups summarized rather than quadratic output.
  const bins=new Map(),coincident=new Map(),seenExact=new Set();
  const referenced=new Set([...maps.supports.values()].map(s=>s.port_id));for(const l of maps.interface_loads.values())if(l.target_type==='port')referenced.add(l.target_id);
  for(const [id,p] of ports){
    if(!finite3(p.xyz_m)){add("error","INVALID_PORT_XYZ","joint_ports",id,"Port XYZ contains invalid coordinates.");continue;}
    const k=p.xyz_m.map(x=>Math.floor(x/toleranceM));let best=null;
    for(let dx=-1;dx<=1&&!best;dx++)for(let dy=-1;dy<=1&&!best;dy++)for(let dz=-1;dz<=1&&!best;dz++){
      const group=bins.get([k[0]+dx,k[1]+dy,k[2]+dz].join(","));
      if(group)for(const candidate of group){if(norm(delta(candidate.xyz_m,p.xyz_m))<=toleranceM){best=candidate;break;}}
    }
    if(best){const g=coincident.get(best.id)||[];g.push(id);coincident.set(best.id,g);}
    // retain one representative per exact cell when coincident; all others
    // still participate in exact graph connectivity, not spatial snapping.
    const key=k.join(","),exact=JSON.stringify(p.xyz_m);if(!seenExact.has(exact)){seenExact.add(exact);if(!bins.has(key))bins.set(key,[p]);else bins.get(key).push(p);}
    if(!usedPorts.has(id)&&!referenced.has(id))
      add("info","UNUSED_PORT","joint_ports",id,"Standalone port; not part of a member yet.");
  }
  for(const [id,g] of coincident){
    add("warning","COINCIDENT_INDEPENDENT_PORTS","joint_ports",id,
      g.length+" additional port(s) at the same coordinates. Distinct IDs are NOT joined automatically; review actual intended connectivity.",g);
  }
  for(const [id,s] of maps.supports){
    if(!ports.has(s.port_id)){add("error","SUPPORT_MISSING_PORT","supports",id,"Support references missing port "+s.port_id+".");continue;}
    if(!usedPorts.has(s.port_id))add("warning","SUPPORT_OFF_FRAME","supports",id,"Support is not on a connected frame member; may intentionally belong to an independent component.",[s.port_id]);
    if(!flags(s.restraint_6dof))add("error","INVALID_SUPPORT_RESTRAINT","supports",id,"Support restraint must specify six boolean DOFs.");
    if(s.restraint_6dof?.some(Boolean)||Object.values(s.spring_stiffness_6dof||{}).some(v=>Number.isFinite(v)&&v>0))supported.add(s.port_id);
    else add("warning","NO_SUPPORT_RESTRAINT","supports",id,"No active declared support restraint; check support intent.");
  }
  const groups={port:"joint_ports",member:"members",sleeper:"sleepers"};
  const combos=Object.values(model?.load_combinations||{}).flatMap(g=>Object.values(g||{}));
  for(const [id,l] of maps.interface_loads){
    const target=maps[groups[l.target_type]]?.get(l.target_id);
    if(!target){add("error","LOAD_TARGET_MISSING","interface_loads",id,"Load target is missing or invalid: "+l.target_type+" "+l.target_id+".");continue;}
    if(l.target_type==="member"){
      loaded.add(target.ni_port);loaded.add(target.nj_port);
      if(!Number.isFinite(l.station_ratio)||l.station_ratio<0||l.station_ratio>1)add("error","INVALID_LOAD_STATION","interface_loads",id,"Station must be explicit and between i and j ends.",[target.id]);
      else if(finite3(l.xyz_m)&&finite3(pos(target,"i"))&&finite3(pos(target,"j"))){
        const a=pos(target,"i"),b=pos(target,"j"),p=a.map((v,k)=>v+(b[k]-v)*l.station_ratio);
        if(norm(delta(l.xyz_m,p))>toleranceM)add("error","LOAD_DATUM_MISMATCH","interface_loads",id,"Load target XYZ disagrees with its member-local station.",[target.id]);
      }
    }else if(l.target_type==="port"){
      loaded.add(target.id);
      if(finite3(l.xyz_m)&&finite3(target.xyz_m)&&norm(delta(l.xyz_m,target.xyz_m))>toleranceM)
        add("error","LOAD_DATUM_MISMATCH","interface_loads",id,"Load coordinates disagree with target port.",[target.id]);
      if(!usedPorts.has(target.id))add("warning","LOAD_ON_ISOLATED_PORT","interface_loads",id,"Load references a port with no connected member; verify separate support/component intent.",[target.id]);
    }
    if(!finite3(l.xyz_m))add("error","INVALID_LOAD_XYZ","interface_loads",id,"Load XYZ is not finite.");
    const e=l.eccentricity_xyz_m??[0,0,0];
    if(!finite3(e))add("error","INVALID_ECCENTRICITY","interface_loads",id,"Eccentricity requires finite signed XYZ.");
    else if(e.some(v=>v!==0)&&!["interface","target"].includes(l.action_reference))add("error","UNKNOWN_ACTION_DATUM","interface_loads",id,"Nonzero eccentricity has no declared action reference; moment transport is ambiguous.");
    const actions=l.actions_by_case||{};
    if(!Object.keys(actions).length)add("warning","NO_CASE_ACTION","interface_loads",id,"Load has no named case actions.");
    for(const [caseName,terms] of Object.entries(actions)){
      if(!terms||Object.entries(terms).some(([k,v])=>!C.includes(k)||!Number.isFinite(v)))add("error","INVALID_SIGNED_ACTION","interface_loads",id,"Unknown or non-finite signed action in case "+caseName+".");
      if(combos.length&&!combos.some(f=>Number.isFinite(f?.[caseName])&&f[caseName]!==0))add("warning","UNCOMBINED_CASE","interface_loads",id,"Case "+caseName+" is absent from nonzero explicit combination factors.");
    }
  }
  // Connected components are exact graph components; unrestrained or multiple
  // components are a prompt to inspect, never a matrix stability certificate.
  const visited=new Set(),components=[];
  for(const id of adj.keys()){
    if(visited.has(id))continue;
    const stack=[id],nodes=[];visited.add(id);
    while(stack.length){const n=stack.pop();nodes.push(n);for(const x of adj.get(n)||[])if(!visited.has(x)){visited.add(x);stack.push(x);}}
    const nSupport=nodes.filter(x=>supported.has(x)).length,hasLoad=nodes.some(x=>loaded.has(x));
    components.push({representative:id,ports:nodes.length,supports:nSupport,hasLoad});
    if(!nSupport)add("warning","UNRESTRAINED_COMPONENT","joint_ports",id,"Exact connected component ("+nodes.length+" ports) has no active declared restraint. Check intentional independent geometry or stability.");
  }
  if(components.length>1)add("info","MULTIPLE_FRAME_COMPONENTS","joint_ports",components[0].representative,
    components.length+" independent frame components use distinct exact port graphs. Multiple supported frames may be intentional.",components.slice(1,20).map(c=>c.representative));
  if(!members.size)add("info","NO_FRAME_MEMBERS",null,null,"No steel frame members; independent sleeper/foundation checks may still be applicable.");
  if(result?.result??result) {
    const r=result.result??result;
    if(r.equilibrium_by_combo)for(const [name,e] of Object.entries(r.equilibrium_by_combo))
      if(e.status!=="PASS")add("warning","EQUILIBRIUM_REVIEW",null,null,"Solved combination "+name+" equilibrium is "+String(e.status||"unknown")+".");
    if(r.analysis_status==="FAIL")add("info","SOLVED_FRAME_FAIL",null,null,"Current overall screening is FAIL; inspect the separate frame, steel and component statuses. Preflight is not design acceptance.");
  } else add("info","NO_CURRENT_SOLVE",null,null,"No current analysis. Run the solver for rank, convergence, equilibrium and assessed component coverage.");
  const rank={error:0,warning:1,info:2};issues.sort((a,b)=>rank[a.severity]-rank[b.severity]||a.code.localeCompare(b.code)||String(a.id).localeCompare(String(b.id)));
  return {issues,components,counts:{error:issues.filter(i=>i.severity==="error").length,warning:issues.filter(i=>i.severity==="warning").length,info:issues.filter(i=>i.severity==="info").length},basis:"Exact canonical preflight; no solver/stability/qualification claim."};
}
const healthViews=new WeakMap();
export function renderWorkbenchHealth(host,{model,result=null,draftPending=false,onSelect=()=>{},onResults=()=>{},onStatus=()=>{}}){
  const doc=host.ownerDocument,e=(tag,text)=>{const o=doc.createElement(tag);if(text!=null)o.textContent=text;return o;};
  const data=inspectWorkbenchHealth(model,{result});
  const graph=data.issues.filter(i=>!["EQUILIBRIUM_REVIEW","SOLVED_FRAME_FAIL","NO_CURRENT_SOLVE"].includes(i.code));
  const gc=k=>graph.filter(i=>i.severity===k).length;
  const title=e("h4","Visual model health"),summary=e("p",gc("error")+" input errors · "+gc("warning")+" graph warnings · "+gc("info")+" graph information · "+data.components.length+" exact frame components");
  summary.className="wb-health-summary";
  const help=e("p","Preflight is advisory and runs on the current model. Independent coincident ports may be intentional. Select an issue to inspect the actual entity. Solve still owns stability, equilibrium and engineering coverage.");help.className="muted";
  const saved=healthViews.get(host),v=saved?.model===model?saved:{model,severity:"all",query:"",limit:250};healthViews.set(host,v);
  const filter=e("select");filter.setAttribute("aria-label","Health severity filter");
  for(const [k,name] of [["all","All finding types"],["error","Input errors"],["warning","Warnings"],["info","Information"]])filter.append(new Option(name,k));
  filter.value=v.severity;
  const query=e("input");query.type="search";query.setAttribute("aria-label","Search model health");query.placeholder="ID, issue or related entity";query.value=v.query;
  const list=e("div");list.className="wb-health-list";
  const render=()=>{list.replaceChildren();const rows=graph.filter(i=>(filter.value==="all"||i.severity===filter.value)&&[i.id,i.code,i.detail,...(i.related||[])].join(" ").toLowerCase().includes(v.query.toLowerCase()));
    list.append(e("p",rows.length+" matching graph findings"));
    for(const item of rows.slice(0,v.limit)){
      const box=e("section");box.className="wb-health-issue wb-health-"+item.severity;
      const heading=e("strong",item.severity.toUpperCase()+" · "+item.code.replaceAll("_"," ")),where=e("div",(label[item.collection]||"Model")+(item.id?" · "+item.id:"")),details=e("p",item.detail);
      box.append(heading,where,details);
      box.dataset.healthCode=item.code;box.dataset.healthEntity=item.id||"";
      if(item.id&&item.collection&&(model[item.collection]||[]).filter(x=>x.id===item.id).length===1){const b=e("button","Inspect "+item.id);b.type="button";b.className="secondary";b.onclick=()=>onSelect(item.id,item.collection);box.append(b);}
      else if(item.id)box.append(e("p","Entity identity is missing or ambiguous; inspect exact canonical input."));
      if(item.related?.length){const d=e("div","Related: ");d.className="muted";
        for(const id of item.related.slice(0,20)){const kinds=Object.keys(label).filter(k=>(model[k]||[]).filter(x=>x.id===id).length===1);
          if(kinds.length===1){const b=e("button",id);b.type="button";b.className="secondary";b.setAttribute("aria-label","Inspect related "+label[kinds[0]]+" "+id);b.onclick=()=>onSelect(id,kinds[0]);d.append(b);}
          else d.append(e("span",id+" (ambiguous) "));
        }
        if(item.related.length>20)d.append(e("span","…"));box.append(d);
      }
      list.append(box);
    }
    if(!rows.length)list.append(e("p","No findings of this type. This does not establish solver readiness."));
    if(rows.length>v.limit){const more=e("button","Show next 250 findings ("+v.limit+" of "+rows.length+")");more.type="button";more.onclick=()=>{v.limit+=250;render();};list.append(more);}
  };
  filter.onchange=()=>{v.severity=filter.value;v.limit=250;render();};query.oninput=()=>{v.query=query.value;v.limit=250;render();};render();
  const sol=e("section");sol.className="wb-health-issue";
  sol.append(e("strong","Solved evidence — separate from graph health"));
  const r=result?.result??result;
  if(r){
    sol.append(e("p","Overall "+(r.analysis_status||"NOT_REPORTED")+" · frame "+(r.frame_analysis_status||"NOT_REPORTED")+" · steel "+(r.steel_design?.status||"NOT_REPORTED")+" · components "+(r.component_design?.status||"NOT_REPORTED")));
    const eq=Object.entries(r.equilibrium_by_combo||{});sol.append(e("p",eq.length?eq.filter(([,v])=>v.status==="PASS").length+"/"+eq.length+" equilibrium combinations PASS":"Equilibrium not reported"));
    const b=e("button","Review actual governing results");b.type="button";b.onclick=onResults;sol.append(b);
  }else sol.append(e("p","No current solve. Graph health does not establish stability, equilibrium or capacity."));
  const pending=e("p",draftPending?"Pending JSON edits are not applied. Health reflects the last canonical model.":"Graph reflects the current canonical model.");pending.className="muted";
  host.replaceChildren(title,summary,help,pending,filter,query,list,sol);
  onStatus("Preflight: "+data.counts.error+" errors, "+data.counts.warning+" warnings; no changes made.");
  return data;
}
