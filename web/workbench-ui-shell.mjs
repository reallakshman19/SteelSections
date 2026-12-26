// Presentation and session helpers. No engineering calculations or model defaults.
export function mountToolDirectory(nav,search){
  const doc=nav.ownerDocument;
  const controls=doc.createElement("div");controls.className="wb-directory-controls";
  const filter=doc.createElement("input");filter.type="search";filter.placeholder="Find a tool…";filter.setAttribute("aria-label","Search workbench tools");
  const all=doc.createElement("button");all.type="button";all.className="secondary";all.textContent="All tools";
  controls.append(filter,all);nav.before(controls);
  let group="",active="";
  function refresh(){
    const ids=new Set(search(filter.value).map(x=>x.id));
    for(const b of nav.querySelectorAll("[data-hud]")){
      b.hidden=!ids.has(b.dataset.hud);
      // Keep other workflow routes reachable by scrolling vertically.
      b.style.order=b.dataset.hud===active?"-2":b.dataset.workflowGroup===group?"-1":"0";
    }
  }
  filter.oninput=refresh;
  all.onclick=()=>{filter.value="";group="";refresh();filter.focus();};
  return {refresh,selectGroup(id){group=id;filter.value="";refresh();},setActive(id,key){group=id;active=key;refresh();if(!filter.value)nav.scrollTop=0;}};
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
  function open(){
    if(mounted||pending)return pending;
    host.textContent="Loading tool…";
    pending=Promise.resolve().then(initialize).then(value=>{instance=value;mounted=true;},error=>{
      host.textContent="Tool unavailable: "+String(error.message||error);
      const retry=host.ownerDocument.createElement("button");retry.textContent="Retry";retry.type="button";retry.onclick=open;host.append(retry);
    }).finally(()=>{pending=null;});
    return pending;
  }
  return {open,invoke(method,...args){return instance?.[method]?.(...args);}};
}

// Relocate the original controls, not copies. Restoring the standard profile
// returns them to their exact document order and preserves their values.
export function mountDisplayDisclosure(toolbar,nodes){
  const d=toolbar.ownerDocument,details=d.createElement("details");
  details.className="wb-display-disclosure";details.hidden=true;
  const summary=d.createElement("summary");summary.textContent="Display options";
  const content=d.createElement("div");content.className="wb-display-options";
  details.append(summary,content);toolbar.append(details);
  const anchors=nodes.map(node=>{const a=d.createComment("display return");node.before(a);return a;});
  return {setCompact(value){
    details.hidden=!value;
    if(value){for(const node of nodes)content.append(node);}
    else{details.open=false;nodes.forEach((node,i)=>anchors[i].after(node));}
  }};
}
