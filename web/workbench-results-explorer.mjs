import {FORCE_FIELDS,DISP_FIELDS,exactField,diagramGeometry,governingReceiptLinks} from "./member-diagram-fields.mjs";
import {deflectionReceipt,equilibriumReceipt,equilibriumStatusText} from "./engineering-status.mjs";
import {renderClauseExplorer} from "./workbench-clause-explorer.mjs";
import {jointMemberAxes} from "./workbench-joint-editor.mjs";
import {UR_BINS,UR_FILTERS,heatFilterMatches,heatScopes,scopedMemberHeatDatum} from "./workbench-utilization-overlay.mjs";
import {HEAT_SCOPES,componentScopeOptions,componentHeatData} from "./workbench-component-heat.mjs";
const own=(o,k)=>o&&Object.hasOwn(o,k)?o[k]:undefined;
const finite=Number.isFinite;
import {ACTION_STATIONS} from "./workbench-result-metrics.mjs";
export {ACTION_STATIONS};
const REACTIONS = ["Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm"];
export const UTILIZATION_KEYS = {
  fail:{label:"Fail / UR > 1",stroke:"#a5232a",dash:"10 3",symbol:"▲"},
  review:{label:"Review required",stroke:"#8c5400",dash:"2 3",symbol:"◆"},
  pass:{label:"Reported pass",stroke:"#086657",dash:"none",symbol:"●"},
  missing:{label:"Not evaluated / not reported",stroke:"#586475",dash:"8 3 2 3",symbol:"○"},
};
// Large solve envelopes preserve a block-verified full JSON Blob. Parse only on
// explicit review/report action, authenticate it, and bind to the same input.
const detailedEnvelopes=new WeakMap();
export async function resolveFullResultEnvelope(raw){
  if(!raw?.resultExport)return raw;
  if(detailedEnvelopes.has(raw))return detailedEnvelopes.get(raw);
  const {blob,bytes,sha256}=raw.resultExport;
  if(!(blob instanceof Blob)||blob.size!==bytes||!globalThis.crypto?.subtle||typeof sha256!=="string")throw Error("Full analysis export is unavailable or lacks verified identity.");
  if(bytes>64*1024*1024)throw Error("Full result exceeds the bounded 64 MiB in-browser review limit. Retain the complete verified JSON artifact; use a narrower named-case model for printable review.");
  const buffer=await blob.arrayBuffer();
  const digest=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",buffer)),x=>x.toString(16).padStart(2,"0")).join("");
  if(digest!==sha256)throw Error("Full analysis export SHA-256 verification failed.");
  const full=JSON.parse(new TextDecoder().decode(buffer));
  if(!full.result||full.input_sha256!==raw.input_sha256||full.hashes?.canonical_sha256!==raw.hashes?.canonical_sha256||full.hashes?.canonical_sha256!==full.input_sha256)throw Error("Full analysis export does not match this exact solved input.");
  detailedEnvelopes.set(raw,full);return full;
}
export function workbenchResultBody(raw) {
  if (!raw) return null;
  raw=detailedEnvelopes.get(raw)??raw;
  return raw.result?raw.result:raw.action_contract_version==="WORKBENCH-V2"?raw:null;
}
export function utilizationFor(result,id) {
  const r=own(result?.steel_design?.members,id);
  const ur=finite(r?.["Gov. UR"])&&r["Gov. UR"]>=0?r["Gov. UR"]:null;
  const status=r?.Status;
  if(["PHYSICAL_EQUILIBRIUM_FAIL","PHYSICAL_EQUILIBRIUM_NOT_EVALUATED"].includes(r?.demand_integrity_status))return {category:status==="FAIL"?"fail":"missing",status,ur:null,combo:r["Gov. Combo"]??null,lowerBound:false,warning:r["Review warnings"]};
  const category=status==="FAIL"?"fail":!["PASS","REVIEW"].includes(status)||ur===null?"missing":
    ur>1?"fail":status==="PASS"?"pass":"review";
  return {category,status:typeof status==="string"?status:(result?.steel_design?.status==="NOT_EVALUATED"?"NOT_EVALUATED":"NOT_REPORTED"),ur,
    combo:typeof r?.["Gov. Combo"]==="string"?r["Gov. Combo"]:null,
    lowerBound:r?.["Gov. UR is lower bound"]===true,
    ...(r?.resistance_limit?{hardFailure:r.resistance_limit.reason}:{}),
    warning:typeof r?.["Review warnings"]==="string"?r["Review warnings"]:null};
}
// Source-bound review entries: never use the legacy member diagram gov_combo.
const severityRank={fail:0,review:1,missing:2,pass:3};
const categoryFor=(status)=>status==="FAIL"?"fail":status==="REVIEW"?"review":status==="PASS"?"pass":"missing";
export function resultReviewRows(model,result){
  if(!result)return [];
  const rows=[];
  for(const m of model?.members||[]){
    const u=utilizationFor(result,m.id);
    rows.push({kind:"members",id:m.id,scope:"Steel member",section:m.section,...u});
  }
  for(const [key,kind,scope] of [["connections","supports","Baseplate"],["foundations","foundations","Foundation"],["sleepers","sleepers","Sleeper"]]){
    const source=result.component_design?.[key]||{};
    for(const [id,r] of Object.entries(source)){
      const status=r.status||"NOT_REPORTED",ur=finite(r.gov_ur)&&r.gov_ur>=0?r.gov_ur:null;
      rows.push({kind,id,scope,status,category:categoryFor(status),ur,combo:typeof r.detail?.["Gov. Combo"]==="string"?r.detail["Gov. Combo"]:null,
        warning:r.reason||r.advisory||r.basis||null,section:null,lowerBound:false});
    }
    for(const entity of model?.[kind]??[]){
      if(Object.hasOwn(source,entity.id))continue;
      const missingScope=kind==="supports"?"Support / host":scope;
      const reason=kind==="supports"?
        "Modeled "+(entity.orientation||"support")+" restraint; physical connection/host resistance has not been assessed. No baseplate or foundation inferred.":
        "Modeled "+scope.toLowerCase()+" has no reported component assessment; review applicable design inputs and resistance.";
      rows.push({kind,id:entity.id,scope:missingScope,status:"NOT_EVALUATED",category:"missing",ur:null,combo:null,warning:reason,section:null,lowerBound:false});
    }
  }
  for(const r of result.component_design?.joint_connections?.checks||[]){
    if(typeof r.member_id!=="string"||!["i","j"].includes(r.end))continue;
    const status=r.status||"NOT_REPORTED";
    // Only actual scoped, balanced, named isolated resistance cases count.
    // NOT_EVALUATED and diagnostic ratios never become a governing check.
    const cases=Object.entries(r.cases??{}).filter(([name,c])=>finite(c?.ur)&&c.ur>=0&&["PASS","REVIEW","FAIL"].includes(c.status)&&c.joint_balance?.status==="PASS"&&result.equilibrium_by_combo?.[name]?.status==="PASS");
    const peak=cases.reduce((a,b)=>!a||b[1].ur>a[1].ur?b:a,null);
    const ties=peak?cases.filter(([,c])=>Math.abs(c.ur-peak[1].ur)<=1e-10*Math.max(1,peak[1].ur)).map(([name])=>name):[];
    rows.push({kind:"members",id:r.member_id+" / "+r.end,selectId:r.member_id,selectEnd:r.end,scope:"Internal joint",status,category:categoryFor(status),ur:peak?.[1].ur??null,combo:ties.join(" / ")||null,
      warning:r.reason||r.bearing_basis_reason||r.basis||"Named component cases are available in the connection assessment.",section:r.section||null,lowerBound:!!peak&&cases.length<Object.keys(r.cases??{}).length,
      ...(peak?{scopeNote:"Isolated "+(r.type??"connection")+" resistance screen; whole joint not qualified."}:{})});
  }
  const declared=model?.design_opts?.joint_connection_checks??[];
  if(Array.isArray(declared))for(const check of declared){
    if(typeof check.member_id!=="string"||!["i","j"].includes(check.end)||rows.some(r=>r.scope==="Internal joint"&&r.selectId===check.member_id&&r.selectEnd===check.end))continue;
    rows.push({kind:"members",id:check.member_id+" / "+check.end,selectId:check.member_id,selectEnd:check.end,scope:"Internal joint",status:"NOT_EVALUATED",category:"missing",ur:null,combo:null,warning:"Declared physical connection has no reported assessment; review its applicable resistance.",section:null,lowerBound:false});
  }
  return rows.sort((a,b)=>severityRank[a.category]-severityRank[b.category]||Number(!!b.hardFailure)-Number(!!a.hardFailure)||a.scope.localeCompare(b.scope)||(b.ur??-1)-(a.ur??-1)||a.id.localeCompare(b.id));
}
export function sourceSteelDetails(result,id){
  const r=own(result?.steel_design?.members,id);
  if(!r)return [];
  const keys=["F_comp (kN)","Mx (kN·m)","My (kN·m)","T (kN·m)","Shear UR","Torsion UR","Local UR","Buckling UR","Amplified interaction UR","Amplified interaction status","Pc_x (kN)","Pc_y (kN)","Mcx (kNm)","Mcy (kNm)","Mb (kNm)"];
  const details=keys.filter(k=>finite(r[k])||typeof r[k]==="string").map(k=>[k,r[k]]);
  const limit=r.resistance_limit;
  if(limit){
    details.push(["Resistance limit",limit.reason],["Shear resistance basis",limit.shear_resistance_basis??"Reported solver check"],["Exhausted axes",(limit.axes??[]).join(", ")]);
    for(const [label,values,axes] of [["Bending demand (kN·m)",limit.demand_knm,["major","minor"]],["Shear demand (kN)",limit.shear_demand_kn,["y","z"]],["Shear resistance reported (kN; rounded)",limit.shear_resistance_kn,["y","z"]]]){
      for(const axis of axes)if(finite(values?.[axis]))details.push([label+" · "+axis,values[axis]]);
    }
  }
  return details;
}
export function resultCoverage(result){
  const status=v=>typeof v==="string"?v:"NOT_REPORTED";
  return {overall:status(result?.analysis_status),frame:status(result?.frame_analysis_status),steel:status(result?.steel_design?.status),component:status(result?.component_design?.status),
    deflection:deflectionReceipt(result).status,
    equilibrium:Object.entries(equilibriumReceipt(result).by_combo).map(([combo,e])=>({combo,status:e.status,force_status:e.force_status,moment_status:e.moment_status,force:finite(result?.equilibrium_by_combo?.[combo]?.force_norm_kn)?result.equilibrium_by_combo[combo].force_norm_kn:null,moment:finite(result?.equilibrium_by_combo?.[combo]?.moment_norm_knm)?result.equilibrium_by_combo[combo].moment_norm_knm:null}))};
}
export function solvedStationActions(result,id,combo) {
  const data=own(own(result?.members,id)?.combo_forces,combo)?.signed_station_actions;
  if (!Array.isArray(data)||!data.length) return [];
  return data.filter(s=>finite(s?.x_m)&&s.x_m>=0).map(s=>({
    x:s.x_m, values:ACTION_STATIONS.map(([k])=>finite(s.local?.[k])?s.local[k]:null),
  }));
}
export function solvedReactions(result,port,combo,group) {
  if(group!=="ULS"&&group!=="SLS")return null;
  const row=own(own(result?.reactions,port)?.[group+"_combos"],combo);
  return row ? REACTIONS.map(k=>finite(row[k])?row[k]:null) : null;
}
export function nodeTranslation(result,node,combo) {
  const d=own(own(result?.node_displacements_all,combo),node);
  return Array.isArray(d)&&d.length>=3&&d.slice(0,3).every(finite)?d.slice(0,3):null;
}
const states=new WeakMap();
const text=(tag,value)=>{const n=document.createElement(tag);n.textContent=value;return n;};
const svg=(tag,attrs)=>{const n=document.createElementNS("http://www.w3.org/2000/svg",tag);for(const[k,v]of Object.entries(attrs))n.setAttribute(k,v);return n;};
const format=x=>!finite(x)?"Not available":Object.is(x,-0)?"0":String(+x.toPrecision(8));
function selectOf(label,options,value,change) {
  const wrap=text("label",label+" "),select=text("select","");
  select.setAttribute("aria-label",label);
  for(const [key,title]of options){const o=text("option",title);o.value=key;select.append(o);}
  select.value=value;
  select.onchange=()=>change(select.value);
  wrap.append(select);return wrap;
}
function dataTable(head,rows) {
  const t=text("table",""),thd=text("thead",""),heading=text("tr",""),tb=text("tbody","");
  for(const col of head){const h=text("th",col);h.scope="col";heading.append(h);}
  thd.append(heading);t.append(thd,tb);
  for(const row of rows){const tr=text("tr","");for(const cell of row)tr.append(text("td",cell));tb.append(tr);}
  return t;
}
function plotSamples(rows,component) {
  const [,label,unit]=ACTION_STATIONS[component];
  const data=rows.filter(s=>finite(s.values[component]));
  if(!data.length)return text("p","No returned samples for this component.");
  let len=0,peak=0;
  for(const {x,values} of data){len=Math.max(len,x);peak=Math.max(peak,Math.abs(values[component]));}
  const f=svg("svg",{viewBox:"0 0 420 128",width:"100%",height:128,role:"img","aria-label":label+" signed sampled values in "+unit});
  f.append(svg("path",{d:"M36 64H398",stroke:"currentColor","stroke-dasharray":"4 4"}));
  for(const {x,values}of data){
    const val=values[component],x0=36+(len?x/len:0)*362,y=64-(peak?val/peak:0)*46;
    const marker=svg("circle",{cx:x0,cy:y,r:4,fill:"currentColor"});
    const title=svg("title",{});title.textContent=format(x)+" m · "+format(val)+" "+unit;marker.append(title);f.append(marker);
  }
  const cap=svg("text",{x:38,y:124,fill:"currentColor","font-size":11});cap.textContent="Local x station (m)  ·  "+label+" ("+unit+")";f.append(cap);
  return f;
}
function renderExactField(field){
  const region=text("section","");region.className="wb-native-diagram";
  if(field.status!=="CONTINUOUS_LINEAR"){region.append(text("p",field.status+" · "+field.reason));return region;}
  const g=diagramGeometry(field),f=svg("svg",{viewBox:"0 0 420 144",width:"100%",height:144,role:"img","aria-label":"Native exact "+field.label+" diagram in "+field.unit,"data-native-field":field.family,"data-native-combo":field.combo});
  f.append(svg("path",{d:"M38 65H398",stroke:"#72869a","stroke-dasharray":"4 4"}));
  for(const p of g.paths)f.append(svg("path",{d:p.d,fill:"none",stroke:"#14668e","stroke-width":"2","data-exact-interval":p.x0+":"+p.x1,"data-polynomial-degree":p.degree,"data-rendering":p.exactCubic?"exact-bezier":"coefficient-samples"}));
  for(const j of g.jumps){const line=svg("line",{x1:j.x,x2:j.x,y1:j.y0,y2:j.y1,stroke:"#a5232a","stroke-width":1.5,"stroke-dasharray":"3 2","data-native-jump":j.station});const title=svg("title",{});title.textContent=format(j.station)+" m · left "+format(j.left)+" / right "+format(j.right)+" "+field.unit;line.append(title);f.append(line);}
  for(const e of g.edges){const dot=svg("circle",{cx:e.x,cy:e.y,r:2.8,fill:"#14668e"});const t=svg("title",{});t.textContent=format(e.station)+" m · "+e.side+" limit "+format(e.value)+" "+field.unit;dot.append(t);f.append(dot);}
  const cap=svg("text",{x:38,y:138,fill:"currentColor","font-size":11});cap.textContent=field.label+" · "+field.unit+" · local x 0–"+format(field.L)+" m";f.append(cap);
  region.append(f,text("p","Native linear FEA polynomial intervals. Dashed red marks a one-sided action jump. Cubic or lower displayed as exact Bézier; higher degree displayed by 48 samples of its exact coefficients per interval. No fitted spline."));
  const jrows=g.jumps.map(j=>[format(j.station),format(j.left),format(j.right)]);
  if(jrows.length)region.append(dataTable(["Jump x (m)","Left ("+field.unit+")","Right ("+field.unit+")"],jrows));
  return region;
}
function comboOptions(result){return ["ULS","SLS"].flatMap(group=>Object.keys(result?.combination_factors?.[group]||{}).map(combo=>({group,combo})));}
// The heat click is a one-shot focus token. Persist its exact typed member-end
// scope across subsequent HUD redraws, not the token itself.
export function currentClauseEntity(state,selectedId,selectedKind,focus){
 if(focus){
   if(focus.entityKind==="member_end"&&focus.selectId===selectedId&&selectedKind==="members"){
     state.jointClauseScope={memberId:selectedId,entityId:focus.memberId};
   }else delete state.jointClauseScope;
 }
 const joint=state.jointClauseScope;
 if(joint&&(selectedKind!=="members"||selectedId!==joint.memberId))delete state.jointClauseScope;
 return state.jointClauseScope?{entityId:state.jointClauseScope.entityId,entityKind:"member_end"}:{entityId:selectedId,entityKind:selectedKind};
}
export function resultOverlayModes(result){
 const modes=[["off","Off"]];
 if(result?.steel_design?.members||result?.component_design)modes.push(["utilization_heat","Utilization heat map"]);
 if(result?.steel_design?.members&&Object.keys(result.steel_design.members).length)modes.push(["utilization","Member utilization / review status"],["ur","Numeric reported steel UR"]);
 if(result?.reactions&&comboOptions(result).length)modes.push(["reactions","Signed global reaction force arrows"]);
 if(result?.node_displacements_all&&comboOptions(result).some(x=>x.group==="SLS"))modes.push(["deflection","SLS displaced member shape"],["displacement","SLS signed nodal values"]);
 if(result?.members&&comboOptions(result).some(x=>x.group==="ULS"))modes.push(["station","ULS signed cut samples"],["station-envelope","ULS sampled scalar envelope"]);
 if(result?.reactions&&comboOptions(result).length)modes.push(["reaction-values","Signed support port values"]);
 const cd=result?.component_design;
 if(cd?.connections&&Object.keys(cd.connections).length)modes.push(["baseplate","Baseplate checks"]);
 if(cd?.foundations&&Object.keys(cd.foundations).length)modes.push(["foundation","Foundation checks"]);
 if(cd?.sleepers&&Object.keys(cd.sleepers).length)modes.push(["sleeper","Sleeper checks"]);
 if(cd?.joint_connections)modes.push(["joint-status","Joint member-end checks"],["joint-face","Joint signed face actions"]);
 return modes;
}
export function resultOverlayCombinations(result,mode){return comboOptions(result).filter(x=>["deflection","displacement","foundation","sleeper"].includes(mode)?x.group==="SLS":["station","station-envelope","baseplate","joint-status","joint-face"].includes(mode)?x.group==="ULS":true);}
// Both inspector and canvas toolbar use this same authoritative state.
export function setResultExplorerOverlay(host,{mode,group,combo,scale}={}){
 const s=states.get(host);if(!s||!resultOverlayModes(s.result).some(([k])=>k===mode))return false;
 const options=resultOverlayCombinations(s.result,mode);
 const requested=group!=null||combo!=null;
 const index=requested?options.findIndex(o=>o.group===group&&o.combo===combo):0;
 if(requested&&index<0)return false;
 if(s.mode!==mode){s.mode=mode;s.overlayIndex=0;}
 if(requested)s.overlayIndex=index;
 if([1,10,25,50,100].includes(scale))s.scale=scale;
 return true;
}
export function renderResultsExplorer(host,{
  model,result:raw,selectedId=null,selectedKind=null,revisionLabel="",onSelect=()=>{},onSelectJoint=()=>{},onOverlay=()=>{},onStatus=()=>{},canvasControls=null,clauseFocus=null,onClauseSelection=()=>{},onClauseBenchmark=()=>{},
}={}) {
  const full=raw?.resultExport?detailedEnvelopes.get(raw):null;
  const result=workbenchResultBody(full??raw);
  if(!result){
    states.delete(host);
    onClauseSelection([],null);
    if(canvasControls){canvasControls.mode.replaceChildren(new Option("Model","off"));canvasControls.mode.disabled=true;canvasControls.labels.disabled=true;canvasControls.legend.hidden=true;if(canvasControls.svg)canvasControls.svg.disabled=true;if(canvasControls.png)canvasControls.png.disabled=true;}
    host.replaceChildren(text("p","No current frame result. "+(revisionLabel||"Solve this model to explore member actions, reactions and displacement.")));
    onOverlay({mode:"off"});return false;
  }
  let s=states.get(host);
  if(!s||s.result!==result||s.model!==model)s={result,model,mode:"off",labelMode:"priority",heatScope:"steel",heatCombo:"",heatMetric:"governing",heatFilter:"all",heatThreshold:.9,comboByMember:new Map(),force:0,exactForce:4,dispComboByMember:new Map(),exactDisp:1,overlayIndex:0,reactionIndex:0,reactionDirection:"structure",scale:1,reviewSeverity:"all",reviewScope:"all",reviewSearch:"",reviewLimit:50,reviewSort:"severity"};
  states.set(host,s);
  const cenv=full??raw;const clauseRegistry=cenv?.clause_registry?.input_sha256===cenv?.input_sha256?cenv?.clause_registry:null;
  const comboList=comboOptions(result);
  const availableHeatScopes=HEAT_SCOPES.filter(v=>v[0]!=="aci_breakout"||model.code_basis==="AISC360_ASCE7_ACI318");
  if(!availableHeatScopes.some(v=>v[0]===s.heatScope))s.heatScope="steel";
  let scopes=s.heatScope==="steel"?heatScopes(result,clauseRegistry):componentScopeOptions(model,result,s.heatScope,s.heatMetric);
  if(!scopes.metrics.some(v=>v[0]===s.heatMetric))s.heatMetric=scopes.metrics[0]?.[0]??"governing";
  if(s.heatScope!=="steel")scopes=componentScopeOptions(model,result,s.heatScope,s.heatMetric);
  if(s.heatCombo&&!scopes.combos.includes(s.heatCombo))s.heatCombo="";
  if(!UR_FILTERS.some(v=>v[0]===s.heatFilter))s.heatFilter="all";
  const slsOptions=comboList.filter(x=>x.group==="SLS");
  const overlayCombos=resultOverlayCombinations(result,s.mode);
  const chosenOverlay=overlayCombos[s.overlayIndex]||overlayCombos[0];
  function emit(){
    const identity=raw?.input_sha256??raw?.hashes?.canonical_sha256??null;
    // Heat mode is governing assessed member result only. Do not accidentally
    // label it with the first reaction/displacement combination.
    const isHeat=s.mode==="utilization_heat"||s.mode==="utilization";
    onOverlay(s.mode==="off"?{mode:"off"}:{mode:s.mode,combo:isHeat?null:chosenOverlay?.combo,group:isHeat?null:chosenOverlay?.group,result,model,scale:s.scale,labelMode:s.labelMode,sourceIdentity:identity,clauseRegistry,heatCombo:s.heatCombo,heatMetric:s.heatMetric,heatFilter:s.heatFilter,heatThreshold:s.heatThreshold,heatScope:s.heatScope});
  }
  const repeat=()=>{
    const active=document.activeElement;
    const focused=host.contains(active)?active.getAttribute("aria-label"):null;
    renderResultsExplorer(host,{model,result:raw,selectedId,selectedKind,revisionLabel,onSelect,onSelectJoint,onOverlay,onStatus,canvasControls,clauseFocus,onClauseSelection,onClauseBenchmark});
    if(focused)Array.from(host.querySelectorAll("select")).find(x=>x.getAttribute("aria-label")===focused)?.focus({preventScroll:true});
  };
  const pieces=[text("h3","Visual results explorer")];
  const coverage=resultCoverage(result),summary=text("section","");
  summary.className="wb-review-summary";
  summary.append(text("p",revisionLabel||"Current solved revision"));
  const chips=text("div","");chips.className="wb-review-chips";
  for(const [label,status] of [["Overall",coverage.overall],["Frame",coverage.frame],["Steel",coverage.steel],["Components",coverage.component],["Deflection",coverage.deflection]]){
    const chip=text("strong",label+": "+status);chip.className="wb-review-chip wb-review-"+categoryFor(status);chip.dataset.reviewDomain=label.toLowerCase();chip.dataset.reviewStatus=status;chips.append(chip);
  }
  summary.append(chips);
  const eq=coverage.equilibrium,passes=eq.filter(v=>v.status==="PASS").length;
  const eqDetails=text("details","");eqDetails.append(text("summary","Equilibrium: "+equilibriumStatusText(result)));
  if(eq.length)eqDetails.append(dataTable(["Combination","Status","Force check","|ΔF| kN","Moment check","|ΔM| kN·m"],eq.map(v=>[v.combo,v.status,v.force_status,format(v.force),v.moment_status,format(v.moment)+(v.moment_status==="NOT_EVALUATED"&&v.moment!=null?" (diagnostic)":"")])));
  summary.append(eqDetails,text("p","Each domain has its own coverage. Equilibrium PASS is not design approval."));
  const peak=result.deflection_peak;
  if(peak){
    summary.append(text("p","Reported displacement peak: "+(peak.member||peak.node||"location not reported")+" · "+(peak.combo||"case not reported")+(finite(peak.station_m)?" · station "+format(peak.station_m)+" m":"")+"."));
    const target=peak.member?["members",peak.member]:peak.node?["joint_ports",peak.node]:null;
    if(target&&(model?.[target[0]]||[]).some(x=>x.id===target[1])){
      const b=text("button","Inspect reported displacement peak");b.type="button";b.className="secondary";b.onclick=()=>{
        const k=slsOptions.findIndex(c=>c.combo===peak.combo);
        if(k>=0){s.mode="deflection";s.overlayIndex=k;s.reactionIndex=comboList.findIndex(c=>c.group==="SLS"&&c.combo===peak.combo);}
        onSelect(target[1],target[0]);
      };summary.append(b);
    }
  }
  pieces.push(summary);
  const previewOnly=!!raw?.resultExport&&!full;
  const fieldCoverage=result.member_diagram_fields?.coverage;
  if(fieldCoverage&&fieldCoverage.policy==="SELECTED_ONLY_LARGE_MODEL")pieces.push(text("p","Native diagram scope: large model ("+fieldCoverage.model_members+" members × "+fieldCoverage.named_cases+" named cases). Select the primary member before solving to recover its exact fields. Other engineering results and download remain available."));
  const rows=previewOnly?[]:(s.reviewRows??=resultReviewRows(model,result)),register=text("section","");register.className="wb-review-register";
  register.append(text("h4","Governing results register"));
  const counts=["fail","review","missing","pass"].map(c=>rows.filter(r=>r.category===c).length);
  if(previewOnly){
    const open=text("button","Load complete verified review details");open.type="button";
    open.onclick=async()=>{try{open.disabled=true;await resolveFullResultEnvelope(raw);if(states.get(host)?.result===result&&states.get(host)?.model===model)repeat();}catch(e){open.disabled=false;onStatus(e.message||String(e));}};
    register.append(text("p","Large result preview only; component and member issue counts are withheld until full verified JSON is reviewed."),open);
  }else register.append(text("p",counts[0]+" fail · "+counts[1]+" review · "+counts[2]+" not evaluated / reported · "+counts[3]+" reported pass"));
  const filter=text("div","");filter.className="wb-review-filters";
  const controls=[["Review severity",[["all","All statuses"],["fail","Fail"],["review","Review"],["missing","Not evaluated / reported"],["pass","Pass"]],"reviewSeverity"],["Review scope",[["all","All scopes"],...Array.from(new Set(rows.map(r=>r.scope))).sort().map(v=>[v,v])],"reviewScope"],["Review order",[["severity","Severity first"],["ur","UR within scope"],["id","Exact ID within scope"]],"reviewSort"]];
  const registerBody=text("div","");registerBody.className="wb-review-table-scroll";
  const search=text("input","");search.type="search";search.value=s.reviewSearch;search.placeholder="Member / component ID";search.setAttribute("aria-label","Search result register");
  const renderRows=()=>{
    registerBody.replaceChildren();
    const filtered=rows.filter(r=>(s.reviewSeverity==="all"||r.category===s.reviewSeverity)&&(s.reviewScope==="all"||r.scope===s.reviewScope)&&(r.id+" "+(r.section||"")).toLowerCase().includes(s.reviewSearch.toLowerCase()));
    if(s.reviewSort==="ur")filtered.sort((a,b)=>Number(!!b.hardFailure)-Number(!!a.hardFailure)||a.scope.localeCompare(b.scope)||(b.ur??-1)-(a.ur??-1)||a.id.localeCompare(b.id));
    if(s.reviewSort==="id")filtered.sort((a,b)=>a.scope.localeCompare(b.scope)||a.id.localeCompare(b.id));
    registerBody.append(text("p",filtered.length+" of "+rows.length+" rows · "+({severity:"severity, scope, then descending reported UR",ur:"scope, then descending reported UR",id:"scope, then exact ID"}[s.reviewSort])));
    if(!filtered.length){registerBody.append(text("p",previewOnly?"Complete register not loaded. Load verified details above.":"No matching reported entries; this does not establish safety."));return;}
    const table=dataTable(["Entity / scope","Status","Reported UR","Gov. combo"],[]);
    for(const row of filtered.slice(0,s.reviewLimit)){
      const tr=table.tBodies[0].insertRow();tr.dataset.reviewRow=row.id;tr.dataset.reviewKind=row.kind;tr.dataset.reviewCategory=row.category;
      const td=tr.insertCell(),targetId=row.selectId||row.id;
      if(!s.entityCounts){s.entityCounts=new Map();for(const kind of ["members","supports","foundations","sleepers","joint_ports"]){const counts=new Map();for(const e of model?.[kind]??[])counts.set(e.id,(counts.get(e.id)??0)+1);s.entityCounts.set(kind,counts);}}
      const canSelect=s.entityCounts.get(row.kind)?.get(targetId)===1;
      if(canSelect){
        const b=text("button",row.id);b.type="button";b.className="secondary wb-review-select";b.setAttribute("aria-label","Inspect "+row.scope+" "+row.id);
        b.onclick=()=>{if(row.scope==="Internal joint"){onSelectJoint(targetId,row.selectEnd);return;}if(row.scope==="Steel member"){s.comboByMember.delete(targetId);s.mode="utilization";}onSelect(targetId,row.kind);requestAnimationFrame(()=>host.querySelector("[data-review-selected]")?.scrollIntoView({block:"start"}));};td.append(b);
      }else td.append(text("span",row.id));
      td.append(text("small",row.scope+(row.section?" · "+row.section:"")));if(row.scopeNote)td.append(text("small",row.scopeNote));
      for(const v of [row.status,row.hardFailure?"No residual capacity":(row.lowerBound?"≥ ":"")+format(row.ur),row.combo||"Not reported"])tr.insertCell().textContent=v;
      if(row.hardFailure||row.warning)tr.title=row.hardFailure??row.warning;
    }
    registerBody.append(table);
    if(filtered.length>s.reviewLimit){const more=text("button","Show next 50");more.type="button";more.onclick=()=>{s.reviewLimit+=50;renderRows();};registerBody.append(more);}
  };
  for(const [label,options,key] of controls)filter.append(selectOf(label,options,s[key],v=>{s[key]=v;s.reviewLimit=50;renderRows();}));
  search.oninput=()=>{s.reviewSearch=search.value;s.reviewLimit=50;renderRows();};filter.append(search);register.append(filter,registerBody);
  register.append(text("p","Member UR is the solver's steel-design governing value; component UR is scoped to its reported check, not comparable as a common capacity. Missing values stay missing."));
  renderRows();pieces.push(register);
  if(result.load_case_coverage){
    const lc=result.load_case_coverage;
    pieces.push(text("p","Load case coverage: "+lc.status+" · "+lc.policy+(lc.omitted_from_all.length?" · omitted nonzero cases: "+lc.omitted_from_all.join(", "):"")+" · "+lc.basis));
    pieces.push(dataTable(["Actual case","ULS combinations","SLS combinations"],lc.actual_nonzero_cases.map(c=>[c,lc.combination_membership.ULS[c].join(", ")||"Not covered",lc.combination_membership.SLS[c].join(", ")||"Not covered"])));
  }
  const absolute=result.absolute_translation_screen;
  pieces.push(text("p",`Absolute frame movement: ${format(result.max_defl_mm)} mm / ${format(result.defl_limit_mm)} mm legacy screen${absolute?" · "+absolute.status:typeof result.defl_ok==="boolean"?(result.defl_ok?" · within limit":" · exceeds limit"):""}. Combined deflection: ${coverage.deflection}. No design approval inferred.`));
  if(result.physical_span_serviceability){
    const scope=result.physical_span_serviceability;
    const criterion=r=>r.criterion==="cantilever_transverse_from_root_translation"?"Cantilever · relative to root":r.criterion==="transverse_relative_to_endpoint_chord"?"Beam · relative to span chord":r.reason;
    const rows=scope.spans.flatMap(r=>Object.entries(r.cases??{}).length?Object.entries(r.cases).map(([c,v])=>[r.span_id,c,criterion(r),format(v.max_mm),format(r.limit_mm),v.ur==null?"Not evaluated":format(v.ur),v.coverage==="CONTINUOUS"?"Continuous":v.coverage==="DISCRETE_MESH_REVIEW"?"Discrete mesh · review":"Nodal / incomplete",v.status]):[[r.span_id,"—",criterion(r),"—","—","—","Not evaluated",r.status]]);
    pieces.push(text("p","Physical-span serviceability: "+scope.status+" · "+scope.basis));
    if(rows.length){
      // Keep the complete source array and all exports intact. A large model's
      // thousands of off-screen table cells compete with SVG repaint/layout.
      // Only one bounded page is mounted; no result is truncated or fabricated.
      const pageSize=50;
      const controls=text("div","");controls.className="wb-span-result-controls";
      const search=text("input","");search.type="search";search.placeholder="Span ID or SLS case";search.setAttribute("aria-label","Search physical-span results");search.value=s.spanSearch??"";
      const status=text("select","");status.setAttribute("aria-label","Physical-span result status");
      for(const v of ["all",...new Set(rows.map(r=>r[7]))])status.append(new Option(v==="all"?"All statuses":v,v));
      status.value=s.spanStatus??"all";
      const prev=text("button","Previous 50"),next=text("button","Next 50"),count=text("span","");prev.type=next.type="button";count.setAttribute("aria-live","polite");count.dataset.spanPageCount="";
      const region=text("div","");region.className="wb-span-result-scroll";region.tabIndex=0;region.setAttribute("role","region");region.setAttribute("aria-label","Physical-span serviceability table, scroll for all columns");
      const ordered=[...rows].sort((a,b)=>(severityRank[categoryFor(a[7])]??2)-(severityRank[categoryFor(b[7])]??2));
      const renderPage=()=>{
        const q=search.value.trim().toLowerCase(),filtered=ordered.filter(r=>(status.value==="all"||r[7]===status.value)&&(!q||(r[0]+" "+r[1]).toLowerCase().includes(q)));
        const page=Math.max(0,Math.min(s.spanPage??0,Math.ceil(filtered.length/pageSize)-1));s.spanPage=page;
        const start=page*pageSize,end=Math.min(start+pageSize,filtered.length);
        count.textContent=`${filtered.length?start+1:0}–${end} of ${filtered.length} matching / ${rows.length} total · severity first`;
        prev.disabled=page===0;next.disabled=end>=filtered.length;
        region.replaceChildren(dataTable(["Physical span","SLS case","Criterion","Relative mm","Limit mm","UR","Coverage","Status"],filtered.slice(start,end)));
        region.scrollTop=0;
      };
      search.oninput=()=>{s.spanSearch=search.value;s.spanPage=0;renderPage();};status.onchange=()=>{s.spanStatus=status.value;s.spanPage=0;renderPage();};
      prev.onclick=()=>{s.spanPage--;renderPage();};next.onclick=()=>{s.spanPage++;renderPage();};
      controls.append(search,status,prev,next,count);renderPage();pieces.push(controls,region);
    }
  }
  if(result.deflection_peak?.coverage)pieces.push(text("p",result.deflection_peak.basis+(result.deflection_peak.withheld_member_ids?.length?" · continuous field withheld for released members: "+result.deflection_peak.withheld_member_ids.join(", "):"")));
  if(finite(result.weight_kg))pieces.push(text("p","Reported steel weight basis: "+format(result.weight_kg)+" kg."));
  const modes=resultOverlayModes(result).filter(([key])=>!previewOnly||key!=="utilization_heat");
  if(!modes.some(([key])=>key===s.mode))s.mode="off";
  pieces.push(selectOf("Result overlay",modes,s.mode,v=>{s.mode=v;s.overlayIndex=0;repeat();}));
  const labelChoices=[["priority","Selected + top 10 / failures"],["all","All visible (bounded)"],["off","Off"]];
  const metricName=scopes.metrics.find(v=>v[0]===s.heatMetric)?.[1]??"Governing member UR";
  const heatData=s.mode==="utilization_heat"?(s.heatScope==="steel"?(model.members??[]).map(m=>scopedMemberHeatDatum(result,m.id,{combo:s.heatCombo,metric:s.heatMetric,registry:clauseRegistry})):componentHeatData(model,result,s.heatScope,{combo:s.heatCombo,metric:s.heatMetric,registry:clauseRegistry})):[];
  const filteredHeat=heatData.filter(d=>heatFilterMatches(d,s.heatFilter,s.heatThreshold));
  const heatSettings=()=>{const div=text("div","");div.className="wb-heat-selectors";
    div.append(selectOf("Heat map scope",availableHeatScopes,s.heatScope,v=>{s.heatScope=v;s.heatMetric="governing";s.heatCombo="";s.comboByMember.clear();repeat();}),
      selectOf("Heat map case",[["","Governing envelope"],...scopes.combos.map(n=>[n,n])],s.heatCombo,v=>{s.heatCombo=v;s.comboByMember.clear();repeat();}),
      selectOf("Heat map measure",scopes.metrics.map(([k,l])=>[k,l]),s.heatMetric,v=>{s.heatMetric=v;s.comboByMember.clear();repeat();}),
      selectOf("Heat map filter",UR_FILTERS,s.heatFilter,v=>{s.heatFilter=v;repeat();}));
    if(s.heatFilter==="high"){const threshold=text("input","");threshold.type="number";threshold.min="0";threshold.step=".01";threshold.value=String(s.heatThreshold);threshold.setAttribute("aria-label","Heat map utilization threshold");threshold.title="Highlight this ratio or higher, always retain known failure";threshold.onchange=()=>{const v=Number(threshold.value);if(threshold.value!==""&&Number.isFinite(v)&&v>=0)s.heatThreshold=v;repeat();};div.append(threshold);}
    return div;};
  const createHeatLegend=()=>{const legend=text("div","");legend.className="wb-heat-legend-items";
    for(const item of UR_BINS){const row=text("span",item.label);row.className="wb-heat-swatch";row.style.setProperty("--ur-colour",item.stroke);legend.append(row);}
    const scope=text("span","* / dashed = review · ≥ lower bound · red FAIL / ! = known member failure · gray N/E");scope.className="wb-heat-scope";legend.append(scope);
    const note=text("span",(HEAT_SCOPES.find(v=>v[0]===s.heatScope)?.[1]??"") +" · "+(s.heatCombo||"Envelope")+" · "+metricName+" · "+filteredHeat.length+"/"+heatData.length+" entities highlighted"+(s.heatFilter==="high"?" · threshold "+s.heatThreshold:"")+" · not design approval");note.className="wb-heat-scope";legend.append(note);return legend;};
  if(canvasControls){const {mode,labels,legend}=canvasControls;
    mode.replaceChildren(...modes.map(([v,l])=>new Option(v==="off"?"Model":v==="utilization_heat"?"UR heat map":v==="utilization"?"UR status":v==="deflection"?"Displacement":l,v)));
    mode.value=s.mode;mode.disabled=modes.length<=1;
    mode.onchange=()=>{s.mode=mode.value;s.overlayIndex=0;repeat();};
    labels.replaceChildren(...labelChoices.map(([v,l])=>new Option(l,v)));labels.value=s.labelMode;labels.disabled=s.mode!=="utilization_heat";
    labels.onchange=()=>{s.labelMode=labels.value;repeat();};
    if(canvasControls.svg)canvasControls.svg.disabled=s.mode!=="utilization_heat"||!raw?.input_sha256;if(canvasControls.png)canvasControls.png.disabled=s.mode!=="utilization_heat"||!raw?.input_sha256;
    legend.hidden=s.mode!=="utilization_heat";legend.replaceChildren();if(!legend.hidden)legend.append(heatSettings(),createHeatLegend());
  }
  if(s.mode==="utilization_heat"){
    pieces.push(selectOf("Utilization labels",labelChoices,s.labelMode,v=>{s.labelMode=v;repeat();}),createHeatLegend(),
      text("p","Steel lines, joint markers and component footprints display only the selected scope’s actual returned check; no cross-family capacity equivalence or interpolation. Named cases require exact receipts. ! = known failure, which may be another term in the selected scope. Gray = withheld; filtered geometry retained."));
    const scoped=text("details","");scoped.append(text("summary","Ranked scoped heat-map results"));
    const ordered=filteredHeat.slice().sort((a,b)=>Number(b.fail)-Number(a.fail)||(b.ratio??-1)-(a.ratio??-1)||a.id.localeCompare(b.id));
    const makePage=(count)=>{const old=scoped.querySelector("table");if(old)old.remove();const next=scoped.querySelector("button[data-more-heat]");next?.remove();
      const table=text("table",""),hdr=table.createTHead().insertRow();for(const title of ["Entity","Reported UR","Status","Actual case"])hdr.append(text("th",title));const tb=table.createTBody();
      for(const d of ordered.slice(0,count)){const row=tb.insertRow(),button=text("button",d.id);button.type="button";button.className="secondary";button.onclick=()=>{if(d.combo)s.comboByMember.set(d.selectId??d.id,d.combo);if(d.receiptId){s.clause??={};s.clause.identity=cenv.input_sha256;s.clause.selectedEntity=d.id;s.clause.selection={kind:"receipt",id:d.receiptId};}if(d.kind==="joint_end")onSelectJoint(d.selectId,d.end);else onSelect(d.selectId??d.id,d.kind??"members");};
        row.insertCell().append(button);row.insertCell().textContent=d.label;const statusCell=row.insertCell();statusCell.textContent=d.status;
        if(d.overallFailure){const other=text("button","! Another check failed");other.type="button";other.className="secondary";other.title=d.otherFailureLabel??"Another known member failure";other.onclick=()=>{if(d.otherFailureReceiptId){s.clause??={};s.clause.identity=cenv.input_sha256;s.clause.selectedEntity=d.id;s.clause.selection={kind:"receipt",id:d.otherFailureReceiptId};}onSelect(d.id,"members");};statusCell.append(other);}
        row.insertCell().textContent=d.combo??"Not reported";}
      scoped.append(table);if(ordered.length>count){const more=text("button","Show next 50");more.type="button";more.dataset.moreHeat="1";more.onclick=()=>makePage(count+50);scoped.append(more);}};
    makePage(50);pieces.push(scoped);
  }
  if(s.mode==="ur")pieces.push(text("p","Numeric reported steel UR: use the canvas Overlays controls to choose the governing metric, visual thresholds, result labels and critical navigation. Values are read-only reported checks, not independent maxima."));
  if(s.mode==="utilization"){
    const legend=text("ul","");legend.setAttribute("aria-label","Utilization line legend");
    for(const [key,item]of Object.entries(UTILIZATION_KEYS)){const row=text("li",item.symbol+" "+item.label+" · "+({fail:"long dash",review:"short dash",pass:"solid line",missing:"dash-dot"})[key]);legend.append(row);}
    pieces.push(legend,text("p","Blue selection halo is independent of the coloured/dashed utilization line."));
  }
  if(["reactions","deflection","station","displacement","reaction-values"].includes(s.mode)){
    pieces.push(selectOf("Overlay combination",overlayCombos.map((v,i)=>[String(i),v.group+" · "+v.combo]),String(overlayCombos.indexOf(chosenOverlay)),v=>{s.overlayIndex=Number(v);repeat();}));
    if(s.mode==="deflection"){
      pieces.push(selectOf("Displacement display scale",[[1,"1× actual"],[10,"10×"],[25,"25×"],[50,"50×"],[100,"100×"]],String(s.scale),v=>{s.scale=Number(v);repeat();}));
      pieces.push(text("p","Solid lines: actual recovered native linear displacement shape where qualified. Dashed lines: displaced nodal chords only; interior field not verified. Scale is display-only, selected node translations remain actual mm."));
    }else if(s.mode==="reactions")pieces.push(text("p","Arrow directions follow forces on the structure (kN); lengths scaled to the largest returned support force in this combination. Moments are listed, not drawn."));
    else pieces.push(text("p","Use the canvas Overlays controls for exact metric, signed/absolute display scale and source labels. Cut samples and node/port values are discrete returned quantities."));
  }
  if(s.mode==="utilization_heat"&&s.heatScope!=="steel"&&selectedId){
    const selected=heatData.filter(d=>(d.selectId??d.id)===selectedId&&(d.kind===selectedKind||d.kind==="joint_end"&&selectedKind==="members"));
    for(const d of selected)pieces.push(text("p",d.id+" · "+d.label+" · "+d.scope+" · "+(d.combo??"case not reported")+" · "+d.warning));
  }
  if(["baseplate","foundation","sleeper","joint-status","joint-face"].includes(s.mode))pieces.push(text("p","Select the exact component metric and case from the canvas Overlays controls. Status and reported check scopes are separate; no joint or foundation approval is inferred."));
  if(s.mode==="station-envelope")pieces.push(text("p","Scalar envelope across explicitly selected named ULS cases in the canvas toolbar. Returned sample extrema are not a concurrent vector or continuous extrema."));
  const member = selectedKind==="members"&&(model?.members||[]).find(m=>m.id===selectedId);
  const body=own(result.members,selectedId);
  if(member){
    const u=utilizationFor(result,selectedId);
    const selectedHeading=text("h4","Member "+selectedId+" · "+member.section);selectedHeading.dataset.reviewSelected=selectedId;pieces.push(selectedHeading);
    pieces.push(text("p",`${UTILIZATION_KEYS[u.category].symbol} ${u.status} · Governing UR ${u.lowerBound?"≥ ":""}${format(u.ur)}${u.combo?" · "+u.combo:" · governing combination not reported"}`));
    if(u.warning)pieces.push(text("p",u.warning));
    const selectedHeat=s.mode==="utilization_heat"&&s.heatScope==="steel"?scopedMemberHeatDatum(result,selectedId,{combo:s.heatCombo,metric:s.heatMetric,registry:clauseRegistry}):null;
    if(selectedHeat)pieces.push(text("p","Selected heat-map check: "+selectedHeat.label+" · "+selectedHeat.scope+" · "+(selectedHeat.combo||"case not reported")+(selectedHeat.warning?" · "+selectedHeat.warning:"")));
    const source=sourceSteelDetails(result,selectedId);
    if(source.length){
      const details=text("details","");details.append(text("summary","Reported governing resistance and demand terms"),text("p","Source design check terms for "+(u.combo||"unreported combo")+". These are the reported design terms, not a simultaneous signed cut vector."));
      details.append(dataTable(["Reported term","Value"],source.map(([k,v])=>[k,typeof v==="number"?format(v):v])));
      pieces.push(details);
    }
    const links=governingReceiptLinks(result,clauseRegistry,selectedId);
    const linkBox=text("section","");linkBox.className="wb-native-diagram";linkBox.append(text("h4","Governing source checks"));
    const openReceipt=r=>{
      s.clause??={};s.clause.identity=cenv.input_sha256;s.clause.selectedEntity=r.entity_id;s.clause.selectedKind=r.entity_kind;
      s.clause.selection={kind:"receipt",id:r.receipt_id};s.clause.pendingFocus=["clauseReceiptSelect",r.receipt_id];s.clause.relatedOnly=false;
      if(r.entity_kind==="member_end")s.clause.jointClauseScope={memberId:selectedId,entityId:r.entity_id};else delete s.clause.jointClauseScope;
      repeat();
    };
    function receiptButton(r){const b=text("button",(r.clause||r.check_id)+" · "+r.combo_id+" · UR "+format(r.utilization));b.type="button";b.className="secondary";b.dataset.governingReceipt=r.receipt_id;b.onclick=()=>openReceipt(r);return b;}
    if(links.member.length){linkBox.append(text("p","Steel · exact reported governing ratio and combination:"));for(const r of links.member)linkBox.append(receiptButton(r));}
    else linkBox.append(text("p","Steel · no current clause receipt matches the reported governing ratio and case. Inspect the reported source terms; no governing clause inferred."));
    for(const j of links.joints){const row=text("div","");row.append(text("p","Physical end "+j.end+" · "+j.status+(finite(j.ur)?" · governing isolated UR "+format(j.ur):" · no assessed ratio")));
      if(j.matches.length)for(const r of j.matches)row.append(receiptButton(r));
      else row.append(text("p","No exact mapped governing clause for this isolated joint record."));
      const b=text("button","Inspect physical "+j.end+"-end");b.type="button";b.className="secondary";b.onclick=()=>onSelectJoint(selectedId,j.end);row.append(b);linkBox.append(row);}
    pieces.push(linkBox);
    const axis=jointMemberAxes(member);
    const a=[member.xi_m,member.yi_m,member.zi_m],b=[member.xj_m,member.yj_m,member.zj_m];
    if(axis){pieces.push(text("p","Local station x starts at i "+a.map(format).join(", ")+" m and increases towards j "+b.map(format).join(", ")+" m."),dataTable(["Member local axis","Global X","Global Y","Global Z"],["x","y","z"].map(k=>["+"+k,...axis[k].map(format)])));}
    else pieces.push(text("p","Local axes not reliably reconstructed; do not infer global directions."));
    const combos=Object.keys(body?.combo_forces||{});
    if(combos.length){
      const selected=s.comboByMember.get(selectedId);
      const active=combos.includes(selected)?selected:combos.includes(selectedHeat?.combo)?selectedHeat.combo:(combos.includes(u.combo)?u.combo:combos[0]);
      pieces.push(selectOf("Member action combination",combos.map(n=>[n,n]),active,v=>{s.comboByMember.set(selectedId,v);repeat();}));
      pieces.push(text("p",active===u.combo?"Governing design combination selected.":"Selected action combination is not the reported governing design combination."));
      if(result.member_diagram_fields){
        pieces.push(text("h4","Continuous section-action diagram"),selectOf("Exact section action",FORCE_FIELDS.map((a,i)=>[String(i),a[1]+" ("+a[2]+")"]),String(s.exactForce),v=>{s.exactForce=Number(v);repeat();}));
        pieces.push(renderExactField(exactField(result,selectedId,active,"f",s.exactForce)));
        const sls=Object.keys(result.combination_factors?.SLS??{});
        if(sls.length){const requested=s.dispComboByMember.get(selectedId),dcase=sls.includes(requested)?requested:sls[0];
          pieces.push(text("h4","Continuous member displacement (not physical-span relative deflection)"),selectOf("Exact displacement combination",sls.map(n=>[n,n]),dcase,v=>{s.dispComboByMember.set(selectedId,v);repeat();}));
          pieces.push(selectOf("Exact displacement component",DISP_FIELDS.map((a,i)=>[String(i),a[1]+" ("+a[2]+")"]),String(s.exactDisp),v=>{s.exactDisp=Number(v);repeat();}));
          pieces.push(renderExactField(exactField(result,selectedId,dcase,"d",s.exactDisp)));
        }
        pieces.push(text("h4","Legacy local cut samples · comparison"));
      }
      const rows=solvedStationActions(result,selectedId,active);
      if(rows.length){
        pieces.push(selectOf("Diagram component",ACTION_STATIONS.map((a,i)=>[i,a[1]+" ("+a[2]+")"]),String(s.force),v=>{s.force=Number(v);repeat();}));
        pieces.push(plotSamples(rows,s.force));
        pieces.push(text("p","Exact returned cut samples in member-local axes. No interpolation, continuous extrema, or unreported one-sided load jumps are implied."));
        const t=dataTable(["x (m)",...ACTION_STATIONS.map(a=>a[1]+" ("+a[2]+")")],rows.map(r=>[format(r.x),...r.values.map(format)]));
        pieces.push(t);
      }else pieces.push(text("p","No signed cut stations were returned for this combination."));
    } else {
      const native=result.member_diagram_fields,fields=native?.members?.[selectedId],uls=native?.case_groups?.ULS??[],sls=native?.case_groups?.SLS??[];
      if(fields&&uls.length&&native?.coverage?.preview_selected_only){
        pieces.push(text("h4","Bounded selected-member native fields"),text("p","Only the primary member selected before this solve is included here. Full signed actions and design checks stay in the verified download; no full-result review claimed."));
        const chosen=s.comboByMember.get(selectedId),active=uls.includes(chosen)?chosen:uls[0];
        pieces.push(selectOf("Member action combination",uls.map(n=>[n,n]),active,v=>{s.comboByMember.set(selectedId,v);repeat();}),selectOf("Exact section action",FORCE_FIELDS.map((a,i)=>[String(i),a[1]+" ("+a[2]+")"]),String(s.exactForce),v=>{s.exactForce=Number(v);repeat();}),renderExactField(exactField(result,selectedId,active,"f",s.exactForce)));
        if(sls.length){const chosen=s.dispComboByMember.get(selectedId),active=sls.includes(chosen)?chosen:sls[0];pieces.push(selectOf("Exact displacement combination",sls.map(n=>[n,n]),active,v=>{s.dispComboByMember.set(selectedId,v);repeat();}),selectOf("Exact displacement component",DISP_FIELDS.map((a,i)=>[String(i),a[1]+" ("+a[2]+")"]),String(s.exactDisp),v=>{s.exactDisp=Number(v);repeat();}),renderExactField(exactField(result,selectedId,active,"d",s.exactDisp)));}
      }else pieces.push(text("p","Member details were not returned in this browser result. Download full analysis JSON; for bounded native fields, select this exact member and solve again."));
    }
  }else pieces.push(text("p","Pick a member in the model to see its signed cut samples and governing utilization."));
  const support=selectedKind==="supports"&&(model?.supports||[]).find(v=>v.id===selectedId);
  const selectedPort=support?.port_id||(selectedKind==="joint_ports"?selectedId:null);
  if(selectedPort){
    const heading=text("h4","Joint / support "+selectedPort);heading.dataset.reviewSelected=selectedId;pieces.push(heading);
    const c=support&&own(result.component_design?.connections,support.id);
    if(c)pieces.push(text("p","Baseplate assessment: "+(c.status||"NOT_REPORTED")+" · "+(c.screen_tier||"scope not reported")+" · "+(c.reason||c.advisory||"review documented component coverage")));
    const rOpts=comboList;
    const choice=rOpts[s.reactionIndex]||rOpts[0];
    if(choice){
      pieces.push(selectOf("Support / displacement combination",rOpts.map((v,i)=>[String(i),v.group+" · "+v.combo]),String(rOpts.indexOf(choice)),v=>{s.reactionIndex=Number(v);repeat();}));
      const val=solvedReactions(result,selectedPort,choice.combo,choice.group);
      const d=nodeTranslation(result,selectedPort,choice.combo);
      if(val){
        const origin=own(result.node_coords,selectedPort);
        pieces.push(text("p","Reaction origin (global XYZ m): "+(Array.isArray(origin)&&origin.length===3&&origin.every(finite)?origin.map(format).join(", "):"Not reported")+" · moments about this same origin."));
        pieces.push(selectOf("Reaction direction",[["structure","Support on structure (solver reaction)"],["support","Structure on support (opposite actions)"]],s.reactionDirection,v=>{s.reactionDirection=v;repeat();}));
        const sign=s.reactionDirection==="support"?-1:1;
        pieces.push(dataTable([s.reactionDirection==="support"?"Actions on support":"Actions on structure",...REACTIONS.map((k,i)=>k.split("_")[0]+" ("+(i<3?"kN":"kN·m")+")")],[[choice.combo,...val.map(v=>finite(v)?format(sign*v):"Not available")]]));
        if(s.reactionDirection==="support")pieces.push(text("p","All six signs reversed at the identical origin; overlay arrows remain solver reactions on structure."));
      }
      else pieces.push(text("p","No support reaction was returned at this port for the named combination."));
      if(d)pieces.push(dataTable(["Translation (mm)","Global X","Global Y","Global Z"],[[choice.combo,...d.map(v=>format(v*1000))]]));
    }
  }
  if(previewOnly)pieces.push(text("p","Large result: only fields available in the browser summary are shown; load complete verified review details or download full JSON."));
  const jump = text("form","");
  const jLabel=text("label","Find exact member, support, or joint ID ");
  const input=text("input","");input.type="search";jLabel.append(input);
  const btn=text("button","Select ID");btn.type="submit";jump.append(jLabel,btn);
  jump.onsubmit=e=>{e.preventDefault();const id=input.value.trim();const kinds=["members","supports","joint_ports"].filter(key=>(model?.[key]||[]).some(r=>r.id===id));if(kinds.length===1)onSelect(id,kinds[0]);else onStatus(kinds.length?"ID is shared by entity types; pick the exact entity in the model.":"No matching entity ID.");};
  pieces.unshift(jump);
  // Optional additive contract in the actual solver envelope. Never reconstruct
  // a clause from utilization display fields or attach stale source links.
  const clauseHost=text("section","");
  clauseHost.className="wb-clause-register";clauseHost.dataset.clauseRegister="true";
  s.clause??={};
  const clauseEnvelope=full??raw;
  const {entityId:clauseEntityId,entityKind:clauseEntityKind}=currentClauseEntity(s.clause,selectedId,selectedKind,s.clause.focusToken!==clauseFocus?.token?clauseFocus:null);
  if(clauseFocus&&s.clause.focusToken!==clauseFocus.token&&clauseEnvelope?.clause_registry?.input_sha256===clauseEnvelope?.input_sha256){
    const found=clauseFocus.receiptId?(clauseEnvelope.clause_registry.receipts??[]).find(x=>x.receipt_id===clauseFocus.receiptId&&x.entity_id===clauseFocus.memberId):Object.values(clauseEnvelope.clause_registry.inputs??{}).find(x=>x.entity_kind===selectedKind&&x.owner_id===clauseFocus.memberId&&x.owner_kind===clauseFocus.owner&&x.field===clauseFocus.field&&(!clauseFocus.caseId||x.case_id===clauseFocus.caseId));
    s.clause.identity=clauseEnvelope.input_sha256;s.clause.selectedEntity=clauseEntityId;s.clause.selectedKind=clauseEntityKind;s.clause.focusToken=clauseFocus.token;
    s.clause.selection=found?clauseFocus.receiptId?{kind:"receipt",id:found.receipt_id}:{kind:"input",id:found.input_id}:null;
    if(found)s.clause.pendingFocus=clauseFocus.receiptId?["clauseReceiptSelect",found.receipt_id]:["clauseInput",found.input_id];
    s.clause.relatedOnly=false;
    if(!found)onStatus("No verified dependency for this field in the current result.");
  }
  renderClauseExplorer(clauseHost,{registry:clauseEnvelope?.clause_registry,identity:clauseEnvelope?.input_sha256,asceResult:result,selectedId:clauseEntityId,selectedKind:clauseEntityKind,state:s.clause,onSelect,onSelection:onClauseSelection,onBenchmark:onClauseBenchmark});
  if(clauseEntityKind==="member_end"){const back=text("button","Show member clauses");back.type="button";back.onclick=()=>{delete s.clause.jointClauseScope;s.clause.selection=null;repeat();};clauseHost.prepend(back);}
  pieces.splice(3,0,clauseHost);
  host.replaceChildren(...pieces);
  emit();
  return true;
}
