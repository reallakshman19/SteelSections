const own=(o,k)=>o&&Object.hasOwn(o,k)?o[k]:undefined;
const finite=Number.isFinite;
export const ACTION_STATIONS = [
  ["N_compression_kn","N (+ compression)","kN"],["Fy_kn","Vy","kN"],["Fz_kn","Vz","kN"],
  ["Mx_torsion_knm","T (about local x)","kN·m"],["My_knm","My","kN·m"],["Mz_knm","Mz","kN·m"],
];
const REACTIONS = ["Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm"];
export const UTILIZATION_KEYS = {
  fail:{label:"Fail / UR > 1",stroke:"#a5232a",dash:"10 3",symbol:"▲"},
  review:{label:"Review required",stroke:"#8c5400",dash:"2 3",symbol:"◆"},
  pass:{label:"Reported pass",stroke:"#086657",dash:"none",symbol:"●"},
  missing:{label:"Not evaluated / not reported",stroke:"#586475",dash:"8 3 2 3",symbol:"○"},
};
export function workbenchResultBody(raw) {
  if (!raw) return null;
  return raw.result?raw.result:raw.action_contract_version==="WORKBENCH-V2"?raw:null;
}
export function utilizationFor(result,id) {
  const r=own(result?.steel_design?.members,id);
  const ur=finite(r?.["Gov. UR"])&&r["Gov. UR"]>=0?r["Gov. UR"]:null;
  const status=r?.Status;
  const category=status==="FAIL"?"fail":!["PASS","REVIEW"].includes(status)||ur===null?"missing":
    ur>1?"fail":status==="PASS"?"pass":"review";
  return {category,status:typeof status==="string"?status:(result?.steel_design?.status==="NOT_EVALUATED"?"NOT_EVALUATED":"NOT_REPORTED"),ur,
    combo:typeof r?.["Gov. Combo"]==="string"?r["Gov. Combo"]:null,
    lowerBound:r?.["Gov. UR is lower bound"]===true,
    warning:typeof r?.["Review warnings"]==="string"?r["Review warnings"]:null};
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
function comboOptions(result){return ["ULS","SLS"].flatMap(group=>Object.keys(result?.combination_factors?.[group]||{}).map(combo=>({group,combo})));}
export function renderResultsExplorer(host,{
  model,result:raw,selectedId=null,selectedKind=null,onSelect=()=>{},onOverlay=()=>{},onStatus=()=>{},
}={}) {
  const result=workbenchResultBody(raw);
  if(!result){
    states.delete(host);
    host.replaceChildren(text("p","No current frame result. Solve this model to explore member actions, reactions and displacement."));
    onOverlay({mode:"off"});return false;
  }
  let s=states.get(host);
  if(!s||s.result!==result||s.model!==model)s={result,model,mode:"off",comboByMember:new Map(),force:0,overlayIndex:0,reactionIndex:0,scale:1};
  states.set(host,s);
  const comboList=comboOptions(result);
  const slsOptions=comboList.filter(x=>x.group==="SLS");
  const overlayCombos=s.mode==="deflection"?slsOptions:comboList;
  const chosenOverlay=overlayCombos[s.overlayIndex]||overlayCombos[0];
  function emit(){
    onOverlay(s.mode==="off"?{mode:"off"}:{mode:s.mode,combo:chosenOverlay?.combo,group:chosenOverlay?.group,result,model,scale:s.scale});
  }
  const repeat=()=>{
    const active=document.activeElement;
    const focused=host.contains(active)?active.getAttribute("aria-label"):null;
    renderResultsExplorer(host,{model,result:raw,selectedId,selectedKind,onSelect,onOverlay,onStatus});
    if(focused)Array.from(host.querySelectorAll("select")).find(x=>x.getAttribute("aria-label")===focused)?.focus({preventScroll:true});
  };
  const pieces=[text("h3","Visual results explorer")];
  pieces.push(text("p",`Frame displacement: ${format(result.max_defl_mm)} mm / ${format(result.defl_limit_mm)} mm limit${typeof result.defl_ok==="boolean"?(result.defl_ok?" · within limit":" · exceeds limit"):""}${result.deflection_peak?.combo?" · "+result.deflection_peak.combo:""}. No design approval inferred.`));
  if(finite(result.weight_kg))pieces.push(text("p","Reported steel weight basis: "+format(result.weight_kg)+" kg."));
  const modes=[["off","Off"]];
  if(result.steel_design?.members&&Object.keys(result.steel_design.members).length)modes.push(["utilization","Member utilization / review status"]);
  if(result.reactions&&comboList.length)modes.push(["reactions","Signed global reaction force arrows"]);
  if(result.node_displacements_all&&slsOptions.length)modes.push(["deflection","SLS deflected nodal chords"]);
  pieces.push(selectOf("Result overlay",modes,s.mode,v=>{s.mode=v;s.overlayIndex=0;repeat();}));
  if(s.mode==="utilization"){
    const legend=text("ul","");legend.setAttribute("aria-label","Utilization line legend");
    for(const [key,item]of Object.entries(UTILIZATION_KEYS)){const row=text("li",item.symbol+" "+item.label+" · "+({fail:"long dash",review:"short dash",pass:"solid line",missing:"dash-dot"})[key]);legend.append(row);}
    pieces.push(legend,text("p","Blue selection halo is independent of the coloured/dashed utilization line."));
  }
  if(s.mode==="reactions"||s.mode==="deflection"){
    pieces.push(selectOf("Overlay combination",overlayCombos.map((v,i)=>[String(i),v.group+" · "+v.combo]),String(overlayCombos.indexOf(chosenOverlay)),v=>{s.overlayIndex=Number(v);repeat();}));
    if(s.mode==="deflection"){
      pieces.push(selectOf("Displacement display scale",[[1,"1× actual"],[10,"10×"],[50,"50×"],[100,"100×"]],String(s.scale),v=>{s.scale=Number(v);repeat();}));
      pieces.push(text("p","Dashed displaced end-to-end chords; this is not the recovered interior bending shape. Selected node translations are available below in mm."));
    }else pieces.push(text("p","Arrow directions follow forces on the structure (kN); lengths scaled to the largest returned support force in this combination. Moments are listed, not drawn."));
  }
  const member = selectedKind==="members"&&(model?.members||[]).find(m=>m.id===selectedId);
  const body=own(result.members,selectedId);
  if(member){
    const u=utilizationFor(result,selectedId);
    pieces.push(text("h4","Member "+selectedId+" · "+member.section));
    pieces.push(text("p",`${UTILIZATION_KEYS[u.category].symbol} ${u.status} · Governing UR ${u.lowerBound?"≥ ":""}${format(u.ur)}${u.combo?" · "+u.combo:" · governing combination not reported"}`));
    if(u.warning)pieces.push(text("p",u.warning));
    const combos=Object.keys(body?.combo_forces||{});
    if(combos.length){
      const active=s.comboByMember.get(selectedId)??(combos.includes(u.combo)?u.combo:combos[0]);
      pieces.push(selectOf("Member action combination",combos.map(n=>[n,n]),active,v=>{s.comboByMember.set(selectedId,v);repeat();}));
      const rows=solvedStationActions(result,selectedId,active);
      if(rows.length){
        pieces.push(selectOf("Diagram component",ACTION_STATIONS.map((a,i)=>[i,a[1]+" ("+a[2]+")"]),String(s.force),v=>{s.force=Number(v);repeat();}));
        pieces.push(plotSamples(rows,s.force));
        pieces.push(text("p","Exact returned cut samples in member-local axes. No interpolation, continuous extrema, or unreported one-sided load jumps are implied."));
        const t=dataTable(["x (m)",...ACTION_STATIONS.map(a=>a[1]+" ("+a[2]+")")],rows.map(r=>[format(r.x),...r.values.map(format)]));
        pieces.push(t);
      }else pieces.push(text("p","No signed cut stations were returned for this combination."));
    } else pieces.push(text("p","Member details were not returned in this browser result. If available, use Download full analysis JSON."));
  }else pieces.push(text("p","Pick a member in the model to see its signed cut samples and governing utilization."));
  const support=selectedKind==="supports"&&(model?.supports||[]).find(v=>v.id===selectedId);
  const selectedPort=support?.port_id||(selectedKind==="joint_ports"?selectedId:null);
  if(selectedPort){
    pieces.push(text("h4", "Joint / support "+selectedPort));
    const rOpts=comboList;
    const choice=rOpts[s.reactionIndex]||rOpts[0];
    if(choice){
      pieces.push(selectOf("Support / displacement combination",rOpts.map((v,i)=>[String(i),v.group+" · "+v.combo]),String(rOpts.indexOf(choice)),v=>{s.reactionIndex=Number(v);repeat();}));
      const val=solvedReactions(result,selectedPort,choice.combo,choice.group);
      const d=nodeTranslation(result,selectedPort,choice.combo);
      if(val)pieces.push(dataTable(["Actions on structure",...REACTIONS.map((k,i)=>k.split("_")[0]+" ("+(i<3?"kN":"kN·m")+")")],[[choice.combo,...val.map(format)]]));
      else pieces.push(text("p","No support reaction was returned at this port for the named combination."));
      if(d)pieces.push(dataTable(["Translation (mm)","Global X","Global Y","Global Z"],[[choice.combo,...d.map(v=>format(v*1000))]]));
    }
  }
  if(raw?.resultExport)pieces.push(text("p","Large result: only fields available in the browser summary are shown; download full verified JSON for omitted details."));
  const jump = text("form","");
  const jLabel=text("label","Find exact member, support, or joint ID ");
  const input=text("input","");input.type="search";jLabel.append(input);
  const btn=text("button","Select ID");btn.type="submit";jump.append(jLabel,btn);
  jump.onsubmit=e=>{e.preventDefault();const id=input.value.trim();const kinds=["members","supports","joint_ports"].filter(key=>(model?.[key]||[]).some(r=>r.id===id));if(kinds.length===1)onSelect(id,kinds[0]);else onStatus(kinds.length?"ID is shared by entity types; pick the exact entity in the model.":"No matching entity ID.");};
  pieces.unshift(jump);
  host.replaceChildren(...pieces);
  emit();
  return true;
}
