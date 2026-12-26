import {modelRecordDigest} from "./workbench-source-record-core.mjs";
import {scanSourceLibrary,reviewLibraryRevisions,makeSourceLibrary,readSourceLibrary,planLibraryImport,commitLibraryImport} from "./workbench-source-library.mjs";

// No file read, model hashing, storage scan, or list construction on selection.
export function mountPortableSourceLibrary(parent,{model,feature,target,isCurrent}){
  const doc=parent.ownerDocument,make=(tag,text)=>{const e=doc.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
  const box=make("details");box.dataset.sourceLibrary="true";box.style.minWidth="0";box.style.overflowWrap="anywhere";
  const status=make("div");status.setAttribute("role","status");status.dataset.sourceLibraryStatus="true";
  const saved=make("div"),review=make("div");
  saved.dataset.sourceLibrarySaved="true";review.dataset.sourceLibraryReview="true";
  const actions=make("div");actions.className="wb-tools";
  const file=make("input");file.type="file";file.accept=".json,application/json";file.setAttribute("aria-label","Choose source library JSON");file.style.maxWidth="100%";
  const replace=make("input");replace.type="checkbox";const replaceLabel=make("label","Replace existing exact-target schedules");replaceLabel.prepend(replace);
  let queue=Promise.resolve(),reviewed=null,plan=null,reviewedReplace=false;
  function check(){if(!isCurrent()||!box.isConnected)throw Error("Source editor changed; reopen it.");}
  const say=text=>status.textContent=text;
  const warn=e=>say("REVIEW · "+(e.message||String(e)));
  function button(label,fn){
    const b=make("button",label);b.type="button";b.className="secondary";
    b.onclick=()=>run(fn);return b;
  }
  function run(fn){
    // Preserve deliberate actions when a storage scan is already in flight.
    queue=queue.then(async()=>{try{check();await fn();}catch(e){warn(e);}});return queue;
  }
  function renderRows(host,rows,title,details){
    host.replaceChildren(make("strong",title));
    if(!rows.length){host.append(make("p","No schedules."));return;}
    const list=make("ol");list.style.paddingInlineStart="1.25em";
    for(const {record,revision,modelSha256,disposition} of rows){
      const li=make("li"),entry=make("details");
      const text=record.feature+" · "+record.target+" · "+record.source+" · "+revision.toUpperCase()+(disposition?" · "+disposition:"");
      entry.append(make("summary",text),make("div","Source SHA-256: "+record.source_sha256),
        make("div","Recorded model revision: "+(record.model_revision??"Not recorded")+", SHA-256: "+record.model_sha256),
        make("div","Current model revision: "+(model.revision??"Not recorded")+", SHA-256: "+modelSha256),
        make("div","Saved "+record.saved_at+" · Draft only"));
      if(record.feature===feature&&record.target===target)entry.dataset.activeSourceTarget="true";
      if(details)entry.open=true;
      li.append(entry);list.append(li);
    }
    host.append(list);
  }
  async function refresh(){
    const scanned=await scanSourceLibrary(localStorage,model),rows=await reviewLibraryRevisions(scanned.records,model,scanned.modelSha256);check();
    renderRows(saved,rows,"Saved in "+scanned.project+" · "+rows.length+" schedule"+(rows.length===1?"":"s"),false);
    if(scanned.rejected.length){
      const rejected=make("div","Unreadable schedules (not exported): "+scanned.rejected.map(x=>x.feature+" / "+x.target+" — "+x.error).join("; "));
      saved.append(rejected);
    }
    return scanned;
  }
  function clearReview(){reviewed=null;plan=null;reviewedReplace=false;review.replaceChildren();apply.disabled=true;}
  function displayPlan(){
    reviewedReplace=replace.checked;plan=planLibraryImport(localStorage,model,reviewed,{replaceExact:reviewedReplace});
    renderRows(review,plan,"Reviewed file · "+plan.length+" schedule"+(plan.length===1?"":"s"),false);
    apply.disabled=plan.length===0;
    const stale=plan.filter(x=>x.revision==="stale").length;
    say("Review complete · "+stale+" from different model snapshots. "+plan.filter(x=>x.disposition==="keep local").length+" local conflicts retained. Import stores draft schedules only; original forms remain untouched.");
  }
  const apply=button("Import reviewed schedules",async()=>{
    if(!reviewed||!plan)throw Error("Review a source library file first.");
    const digest=await modelRecordDigest(model);check();
    if(!reviewed||!plan)throw Error("Source library review changed; review the file again.");
    if(replace.checked!==reviewedReplace){displayPlan();return;}
    if(reviewed.some(x=>x.modelSha256!==digest))throw Error("Model changed since library review. Review the file again.");
    const count=commitLibraryImport(localStorage,plan);
    clearReview();file.value="";replace.checked=false;
    await refresh();say("Imported "+count.added+" · replaced "+count.replaced+" · retained "+count.retained+". Draft library only; no source fields or model changed. Load the exact target schedule in its editor.");
  });
  apply.disabled=true;
  async function reviewFile(){
    clearReview();
    const selected=file.files?.[0];if(!selected)throw Error("Choose a source library JSON file.");
    const rows=await readSourceLibrary(await selected.text(),model);check();
    if(file.files?.[0]!==selected)throw Error("Source library file changed during review; review the new file.");
    reviewed=rows;displayPlan();
  }
  file.addEventListener("change",()=>{clearReview();if(file.files?.length)void run(reviewFile);});
  replace.addEventListener("change",()=>{if(reviewed)void run(()=>displayPlan());});
  actions.append(button("Export project source library",async()=>{
    const scanned=await refresh(),bundle=await makeSourceLibrary(model,scanned.records);check();
    const url=URL.createObjectURL(new Blob([JSON.stringify(bundle,null,2)],{type:"application/json"}));
    const link=make("a");link.href=url;link.download="source-library-"+scanned.project.replace(/[^a-zA-Z0-9._-]+/g,"_")+".json";
    doc.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
    say("Exported "+bundle.records.length+" draft schedule(s) · Library SHA-256: "+bundle.library_sha256+(scanned.rejected.length?" · "+scanned.rejected.length+" unreadable schedule(s) excluded.":""));
  }),button("Refresh saved schedules",refresh));
  const imports=make("div");imports.className="wb-tools";imports.append(file,button("Review selected library",reviewFile),replaceLabel,apply);
  box.append(make("summary","Portable project source library"),
    make("p","Export only saved drafts. Imported schedules stay draft-only; load and populate the exact target separately. SHA-256 checks content integrity, not engineering approval."),
    actions,saved,imports,review,status);
  box.addEventListener("toggle",()=>{if(box.open)void run(refresh);});
  parent.append(box);
  return {refresh:()=>{if(box.open)void run(refresh);}};
}
