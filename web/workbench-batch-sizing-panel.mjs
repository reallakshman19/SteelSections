import {planBatchSizing,finishSizingCandidate,applySizingCandidate,sizingReceipt,sizingOptions} from "./workbench-batch-sizing.mjs";
import {canonicalWorkbenchJSON as canon} from "./workbench-report-schedule.mjs";
import {resolveFullResultEnvelope} from "./workbench-results-explorer.mjs";
const fmt=x=>typeof x==="number"?String(Number(x.toPrecision(7))):x??"—";
export function mountBatchSizing(host,{getModel,getRevision,getSections,getSelectedMembers=()=>[],onCommit,solveCandidate,cancel,canRun,onStatus=()=>{}}){
 const d=host.ownerDocument,el=(tag,t)=>{const n=d.createElement(tag);if(t!==undefined)n.textContent=t;return n;};
 const btn=(t,fn)=>{const b=el("button",t);b.type="button";b.onclick=fn;return b;};
 const field=(name,n)=>{const l=el("label",name);n.setAttribute("aria-label",name);l.append(n);return l;};
 const details=el("details"),status=el("p"),member=el("input"),target=el("input"),alternative=el("select"),output=el("div"),run=btn("Run batch sizing",()=>runStudy()),restore=btn("Use selected canvas members",()=>{member.value=getSelectedMembers().join(", ");reset();});
 status.setAttribute("role","status");member.placeholder="M1, M2…";target.type="number";target.min=".01";target.max="1";target.step=".01";target.value=".75";
 alternative.multiple=true;alternative.size=4;restore.className="secondary";
 details.append(el("summary","3D batch section sizing"),el("p","Explicit selected physical spans. Baseline + 1–3 exact catalogue alternatives, each with a full native model solve. Target is a comparison criterion, not a solver setting. Apply only after reviewing warnings."),field("Batch member IDs",member),restore,field("Batch target UR",target),field("Batch exact alternatives (select 1–3)",alternative),run,status,output);
 host.append(details);
 let plan=null,busy=false,stop=false,pending=false,source=null;
 function tell(s){status.textContent=s;onStatus(s);}
 function stale(){try{return !plan||getRevision()!==plan.revision||canon(getModel())!==plan.snapshot||canon(getSections())!==plan.sourceSnapshot;}catch{return true;}}
 function reset(){if(busy)return;plan=null;output.replaceChildren();}
 member.oninput=target.oninput=alternative.onchange=reset;
 function refresh(){if(busy)return;const previous=[...alternative.selectedOptions].map(o=>o.value);
   try{alternative.replaceChildren(...sizingOptions(getModel(),getSections()).map(r=>{const o=el("option",r.name+" · "+fmt(r.mass_kg_m)+" kg/m"+(r.elastic_reference_only?" · elastic only":""));o.value=r.name;o.selected=previous.includes(r.name);return o;}));}catch{}
   if(plan)draw();
 }
 details.ontoggle=()=>{if(details.open)refresh();};
 function draw(){
  output.replaceChildren();if(!plan)return;const old=stale();
  output.append(el("p",(old?"STALE · Apply disabled. ":"")+plan.spanIds.length+" span(s) · "+plan.memberIds.length+" segments · target UR "+plan.targetUr+" · no automatic application."));
  const table=el("table");table.className="wb-joint-geometry-grid";const head=table.createTHead().insertRow();for(const h of ["Apply","Variant / section","Screen","Selected UR","Project UR (reported)","Deflection mm / status","Equilibrium","Components","Steel kg"])head.append(el("th",h));
  const body=table.createTBody();
  for(const row of plan.rows){const tr=body.insertRow(),r=row.receipt;
   const apply=btn("Apply "+row.id,()=>{
    try{if(busy)throw Error("Study running.");const next=applySizingCandidate(plan,row.id,{model:getModel(),revision:getRevision(),sectionRows:getSections()});
      onCommit(next,"apply_batch_section_candidate");tell("Applied "+row.id+" in one undoable edit. Re-solve the current model; preview results not promoted.");draw();
    }catch(e){tell(e.message||String(e));}
   });apply.disabled=busy||old||row.baseline||row.status!=="SOLVED";tr.insertCell().append(apply);
   for(const v of [row.id+" · "+(row.alternative??"Current sections"),r?.status??row.status+(row.error?" · "+row.error:""),fmt(r?.selectedMaxUr)+(r?.targetScreen?" · "+r.targetScreen:""),fmt(r?.wholeModelMaxUr),fmt(r?.deflection?.max_mm)+" / "+fmt(r?.deflection?.status),r?r.equilibrium.status+" ("+r.equilibrium.combination_count+")":"—",fmt(r?.componentStatus),fmt(r?.knownMassKg)])tr.insertCell().textContent=v;
   if(row.warnings?.length||r?.holds?.length){const notes=body.insertRow().insertCell();notes.colSpan=9;notes.textContent=[...(row.warnings??[]),...(r?.holds??[])].join(" · ");}
  }
  const wrap=el("div");wrap.className="wb-study-scroll";wrap.append(table);output.append(wrap);
  if(busy)output.append(btn("Cancel batch sizing",()=>requestCancel()));
  else{const exportBtn=btn("Export batch sizing receipt JSON",()=>{const a=el("a");a.download=(old?"stale-":"")+"batch-sizing-receipt.json";a.href=URL.createObjectURL(new Blob([JSON.stringify(sizingReceipt(plan),null,2)],{type:"application/json"}));a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);});exportBtn.className="secondary";output.append(exportBtn);}
 }
 function requestCancel({terminate=true}={}){if(!busy)return;stop=true;if(pending&&terminate)cancel("Cancelled batch sizing");tell("Stopping batch sizing; completed rows retained.");}
 async function runStudy(){
  if(busy)return;
  try{
   if(!canRun())throw Error("Finish the other analysis or study first.");
   const model=getModel(),rev=getRevision();source=structuredClone(getSections());
   plan=planBatchSizing(model,{memberIds:member.value.split(",").map(s=>s.trim()).filter(Boolean),alternatives:[...alternative.selectedOptions].map(o=>o.value),sectionRows:source,targetUr:Number(target.value),revision:rev});
   busy=true;stop=false;run.disabled=member.disabled=target.disabled=alternative.disabled=restore.disabled=true;draw();
   for(const row of plan.rows){
    if(row.status==="HELD")continue;
    if(stop||stale()){row.status="NOT_RUN";continue;}
    row.status="RUNNING";tell("Solving "+row.id+" with current project settings…");draw();
    try{pending=true;const raw=await solveCandidate(row.model,p=>tell(row.id+" · "+p),()=>stop||stale());if(stop||stale()){row.status="NOT_RUN";continue;}
     const full=await resolveFullResultEnvelope(raw);if(stop||stale()){row.status="NOT_RUN";continue;}
     finishSizingCandidate(plan,row,source,full);
    }catch(e){row.status=stop?"NOT_RUN":"ERROR";row.error=e.message||String(e);}
    finally{pending=false;}draw();
   }tell(stop||stale()?"Batch sizing stopped or stale.":"Batch sizing ended: review each actual solve, including unqualified and failed screens.");
  }catch(e){tell(e.message||String(e));}
  finally{busy=false;pending=false;run.disabled=member.disabled=target.disabled=alternative.disabled=restore.disabled=false;draw();}
 }
 return {refresh,isRunning:()=>busy,cancel:requestCancel,markChanged(){if(busy)stop=true;if(plan)draw();}};
}
