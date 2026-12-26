// Presentation and session helpers. No engineering calculations or model defaults.
import {quickRoutes,toolOrder} from "./workbench-quick-routes.mjs";
export function mountToolDirectory(nav,search){
  const doc=nav.ownerDocument;
  const controls=doc.createElement("div");controls.className="wb-directory-controls";
  const filter=doc.createElement("input");filter.type="search";filter.placeholder="Find a tool…";filter.setAttribute("aria-label","Search workbench tools");
  const all=doc.createElement("button");all.type="button";all.className="secondary";
  all.dataset.wb="context-order";controls.append(filter,all);nav.before(controls);
  let group="",active="",kind=null,count=0,manualGroup=false,contextFirst=true;
  try{contextFirst=localStorage.getItem("steelsections-tool-order")==="workflow"?false:true;}catch{}
  function refresh(){
    const ids=new Set(search(filter.value).map(x=>x.id));
    const context=quickRoutes(kind,count);
    const smart=contextFirst&&!manualGroup;
    all.textContent=smart?"All tools":"Context tools";
    all.title=smart?"Switch to workflow order":"Prioritize tools for the selected entity";
    all.setAttribute("aria-pressed",String(smart));
    for(const b of nav.querySelectorAll("[data-hud]")){
      b.hidden=!ids.has(b.dataset.hud);
      b.style.order=String(toolOrder({id:b.dataset.hud,group:b.dataset.workflowGroup,active,stage:group,context,contextFirst:smart}));
      b.classList.toggle("wb-context-route",smart&&context.includes(b.dataset.hud));
    }
  }
  filter.oninput=()=>{refresh();nav.scrollTop=0;};
  filter.onkeydown=e=>{
    if(e.key!=="Enter")return;
    const matches=[...nav.querySelectorAll("[data-hud]:not([hidden])")];
    if(matches.length===1){e.preventDefault();filter.value="";matches[0].click();refresh();}
  };
  all.onclick=()=>{
    contextFirst=!(contextFirst&&!manualGroup);manualGroup=false;filter.value="";
    try{localStorage.setItem("steelsections-tool-order",contextFirst?"context":"workflow");}catch{}
    refresh();nav.scrollTop=0;
  };
  return {refresh,
    selectGroup(id){group=id;manualGroup=true;filter.value="";refresh();},
    setActive(id,key){group=id;active=key;refresh();if(!filter.value)nav.scrollTop=0;},
    setContext(nextKind,nextCount){
      if(kind===nextKind&&count===nextCount)return;
      const priorRoute=kind==="members"&&count>1?"multi":kind,nextRoute=nextKind==="members"&&nextCount>1?"multi":nextKind;
      const refreshNeeded=priorRoute!==nextRoute||manualGroup;
      kind=nextKind;count=nextCount;manualGroup=false;
      if(refreshNeeded){refresh();if(!filter.value)nav.scrollTop=0;}
    }
  };
}
export function mountExampleSearch(select){
  const doc=select.ownerDocument,wrap=select.closest("label");
  select.setAttribute("aria-label","Examples");
  const input=doc.createElement("input");input.type="search";input.placeholder="Find example…";input.setAttribute("aria-label","Search examples");
  wrap.classList.add("wb-example-control");wrap.insertBefore(input,select);
  const options=Array.from(select.options);
  input.oninput=()=>{
    const words=input.value.trim().toLowerCase().split(/\s+/).filter(Boolean);
    for(const o of options)o.hidden=!!o.value&&!words.every(word=>(o.value+" "+o.textContent).toLowerCase().includes(word));
  };
}
export function createLatestRequest(snapshot){
  let generation=0;
  return {
    begin(){return {generation:++generation,values:snapshot()};},
    current(token){const now=snapshot();return token.generation===generation&&token.values.length===now.length&&token.values.every((v,i)=>Object.is(v,now[i]));},
    invalidate(){generation++;}
  };
}
export function createRecovery(){
  let prior=null;
  return {save(model,raw){prior={model:structuredClone(model),raw};},take(){const copy=prior;prior=null;return copy;}};
}
export function lazyPanel(host,initialize){
  let mounted=false,pending=null,instance=null;
  host.dataset.lazyState="idle";
  function open(){
    if(mounted)return Promise.resolve(instance);
    if(pending)return pending;
    host.dataset.lazyState="loading";
    host.textContent="Loading tool…";
    pending=Promise.resolve().then(initialize).then(value=>{instance=value;mounted=true;host.dataset.lazyState="ready";return instance;},error=>{
      host.dataset.lazyState="error";host.textContent="Tool unavailable: "+String(error.message||error);
      const retry=host.ownerDocument.createElement("button");retry.textContent="Retry";retry.type="button";retry.onclick=open;host.append(retry);
    }).finally(()=>{pending=null;});
    return pending;
  }
  return {open,invoke(method,...args){return instance?.[method]?.(...args);}};
}

// Relocate the original controls, not copies. Restoring the standard profile
// returns them to their exact document order and preserves their values.
export function mountDisplayDisclosure(toolbar,nodes,label="Display options"){
  const d=toolbar.ownerDocument,details=d.createElement("details");
  details.className="wb-display-disclosure";details.hidden=true;
  const summary=d.createElement("summary");summary.textContent=label;
  const content=d.createElement("div");content.className="wb-display-options";
  details.append(summary,content);toolbar.append(details);
  const anchors=nodes.map(node=>{const a=d.createComment("display return");node.before(a);return a;});
  return {setCompact(value,limit=nodes.length){
    const selected=value?Math.min(nodes.length,limit):0;
    details.hidden=!selected;
    if(!selected)details.open=false;
    nodes.forEach((node,i)=>{if(i<selected){if(node.parentNode!==content)content.append(node);}else if(node.previousSibling!==anchors[i])anchors[i].after(node);});
  }};
}
