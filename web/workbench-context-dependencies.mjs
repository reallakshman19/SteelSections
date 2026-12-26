// Read-only context review; links derive from exact canonical IDs, never proximity.
const KINDS = ["members","joint_ports","supports","foundations","sleepers","interface_loads","member_line_loads"];
const LABEL = {members:"Member",joint_ports:"Joint port",supports:"Support",foundations:"Foundation",
  sleepers:"Sleeper",interface_loads:"Point/interface load",member_line_loads:"Native line load"};
const ROUTE = {members:"inspector-box",joint_ports:"joint-context-box",supports:"inspector-box",
  foundations:"foundation-rebar-box",sleepers:"sleeper-box",interface_loads:"inspector-box"};
const targetKinds={member:"members",port:"joint_ports",sleeper:"sleepers",support:"supports"};
const ENV = [["environmental_wind_receipts","Wind","wind"],["environmental_seismic_receipts","Seismic","seismic"],
  ["environmental_external_receipts","External reaction","external"]];
const key=(kind,id)=>JSON.stringify([kind,id]);
const cases=r=>Object.keys(r.actions_by_case??{}).join(", ");
const station=r=>Number.isFinite(r.station_ratio)?` · station ${(r.station_ratio*100).toFixed(2)}% i→j`:"";
const desc=(kind,r)=>kind==="interface_loads"?`${r.target_type} ${r.target_id}${station(r)} · ${cases(r)} · global kN / kN·m`:
  kind==="member_line_loads"?`${r.member_id} · ${r.start_ratio}–${r.end_ratio} i→j ratio · ${r.axes} kN/m · ${cases(r)}`:
  kind==="members"?`${r.section} · ${r.ni_port} → ${r.nj_port}`:
  kind==="joint_ports"?String(r.connection_kind??"")+(r.spec?" · "+r.spec:""):
  kind==="supports"?`Port ${r.port_id??"not specified"}`:
  kind==="foundations"?String(r.foundation_type??""):String(r.sleeper_type??"");

export function reviewContextDependencies(model,kind,id,{resultState="UNSOLVED",revision=null}={}){
  const items=new Map(),links=new Map(),warnings=[];
  for(const type of KINDS)for(const r of model[type]??[]){
    const k=key(type,r.id);
    if(items.has(k)){items.set(k,null);continue;}
    items.set(k,r);
  }
  const add=(a,b,relationship)=>{
    const group=links.get(a)??new Map();group.set(b,{relationship});links.set(a,group);
  };
  const connect=(aKind,a,bKind,b,forward,back)=>{
    if(a==null||a===""||b==null||b==="")return;
    const ka=key(aKind,a),kb=key(bKind,b);add(ka,kb,forward);add(kb,ka,back);
  };
  for(const m of model.members??[]){
    connect("members",m.id,"joint_ports",m.ni_port,"i-end port","Incident i-end member");
    connect("members",m.id,"joint_ports",m.nj_port,"j-end port","Incident j-end member");
  }
  for(const s of model.supports??[]){
    connect("supports",s.id,"joint_ports",s.port_id,"Analytical port","Restraint");
    connect("supports",s.id,"foundations",s.foundation_id,"Foundation owner","Linked support");
    connect("supports",s.id,"sleepers",s.sleeper_id,"Sleeper owner","Linked support");
  }
  for(const f of model.foundations??[])for(const sid of f.support_ids??[])
    connect("foundations",f.id,"supports",sid,"Linked support","Foundation owner");
  for(const s of model.sleepers??[])for(const fid of s.foundation_ids??[])
    connect("sleepers",s.id,"foundations",fid,"Linked foundation","Sleeper owner");
  for(const l of model.interface_loads??[]){
    const tk=targetKinds[l.target_type];if(tk)connect("interface_loads",l.id,tk,l.target_id,"Exact target","Applied point/interface action");
  }
  for(const l of model.member_line_loads??[])
    connect("member_line_loads",l.id,"members",l.member_id,"Exact member","Applied force-per-length action");
  const selected=key(kind,id),record=items.get(selected);
  if(!record)return {kind,id,revision,resultState,exists:false,rows:[],warnings:["Exact selected record missing or ambiguous. No dependency claim."]};
  const rows=[];
  for(const [k,{relationship}] of links.get(selected)??[]){
    const [type,rid]=JSON.parse(k),r=items.get(k);
    if(!r){warnings.push(`Missing or ambiguous ${LABEL[type]} ${rid} (${relationship}).`);continue;}
    rows.push({kind:type,id:rid,label:LABEL[type],relationship,detail:desc(type,r),
      target:type==="member_line_loads"?{kind:"members",id:r.member_id,route:"member-loads-box",lineId:rid}:{kind:type,id:rid,route:ROUTE[type]}});
  }
  const selectedLoads=new Set(rows.filter(r=>r.kind==="interface_loads").map(r=>r.id));
  if(kind==="interface_loads")selectedLoads.add(id);
  for(const [lid,stub] of Object.entries(model.metadata?.physical_stubs??{})){
    if(!selectedLoads.has(lid)&&!(kind==="members"&&stub.host_id===id))continue;
    rows.push({kind:"physical_stub",id:lid,label:"Physical stub receipt",relationship:"Source-to-equivalent action",
      detail:`Host ${stub.host_id} · station ${stub.host_station_mm} mm`,
      target:{kind:"members",id:stub.host_id,route:"physical-stub-box"}});
  }
  for(const [field,label,envTab] of ENV)for(const receipt of model.metadata?.[field]??[]){
    const hits=(receipt.generated_rows??[]).filter(l=>selectedLoads.has(l.id)||(targetKinds[l.target_type]===kind&&l.target_id===id));
    if(hits.length)rows.push({kind:field,id:receipt.batch_id,label:label+" receipt",relationship:"Generated action source",
      detail:hits.map(l=>l.id).join(", "),target:{kind,id,route:"environmental-loads-box",envTab}});
  }
  if(resultState!=="SOLVED")warnings.push(resultState==="STALE"?
    "STALE — previously solved results do not belong to this revision. Re-solve before relying on calculated values.":
    resultState==="RAW DRAFT"?"RAW DRAFT — relationships describe the saved canonical model, not unapplied JSON.":
    "No bound current analysis. This review describes inputs, not verified capacity or demand.");
  return {kind,id,revision,resultState,exists:true,detail:desc(kind,record),rows,warnings};
}

export function openContextDependencies({document:doc,getModel,getState,kind,id,onOpen}){
  const el=(tag,value)=>{const x=doc.createElement(tag);if(value!==undefined)x.textContent=value;return x;};
  const dialog=el("dialog");dialog.className="wb-reviewed-batch wb-dependency-review";
  dialog.dataset.dependencyReview="true";dialog.setAttribute("aria-label","Related engineering records");
  const title=el("h3","Related engineering records"),content=el("div"),tools=el("div");tools.className="wb-tools";
  const close=el("button","Close");close.type="button";close.onclick=()=>dialog.close();
  const refresh=el("button","Refresh current revision");refresh.type="button";refresh.onclick=render;
  function render(){
    const model=getModel(),state=getState(),r=reviewContextDependencies(model,kind,id,state);
    dialog.dataset.resultState=r.resultState;
    content.replaceChildren(el("h4",`${LABEL[kind]??kind} · ${id}`),el("p",`Canonical revision ${r.revision??model.revision??"?"} · ${r.resultState} · ${r.detail??""}`));
    if(r.resultState==="SOLVED")content.append(el("p","Analysis is bound to this revision; this is not a design approval."));
    for(const note of r.warnings){const p=el("p",note);p.className="wb-health-issue";p.setAttribute("role","status");content.append(p);}
    const list=el("ul");list.className="wb-dependency-list";
    for(const row of r.rows){
      const item=el("li"),name=el("strong",`${row.label} · ${row.id}`),relation=el("small",row.relationship+" · "+row.detail);
      const b=el("button","Open "+row.label);b.type="button";b.className="secondary";b.setAttribute("aria-label","Open "+row.label+" "+row.id);
      b.onclick=()=>{if(getModel()!==model){render();return;}dialog.close();onOpen(row.target);};
      item.append(name,relation,b);list.append(item);
    }
    content.append(el("p",r.rows.length+" direct related records. No geometry-proximity inference; no model changes."),list);
  }
  tools.append(refresh,close);dialog.append(title,tools,content);doc.body.append(dialog);render();
  dialog.addEventListener("close",()=>dialog.remove());dialog.showModal();return dialog;
}
