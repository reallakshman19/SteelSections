import {PORTABLE_NATIVE_FORMATS,PORTABLE_NATIVE_SCHEMA,readNativeBatchPortable,writeNativeBatchPortable,encodeNativePortableArtifact,readNativePortableArtifact} from "./workbench-native-batch-portable.mjs";

// Adapter controls are additive. The original native textarea, stage preview,
// confirmation and Apply remain authoritative and available for legacy JSON.
export function mountNativeBatchPortable(parent,{getModel,input,onImport,onImportAttempt=()=>{},canExport,onStatus=()=>{}}){
  const doc=parent.ownerDocument,make=(tag,text)=>{const e=doc.createElement(tag);if(text!==undefined)e.textContent=text;return e;};
  const box=make("details");box.dataset.nativePortable="true";box.style.overflowWrap="anywhere";
  const format=make("select");format.setAttribute("aria-label","Portable native schedule format");
  const placeholder=make("option","Choose CSV, TSV or JSON");placeholder.value="";format.append(placeholder);
  for(const value of PORTABLE_NATIVE_FORMATS){const o=make("option",value.toUpperCase());o.value=value;format.append(o);}
  const file=make("input");file.type="file";file.accept=".csv,.tsv,.json,text/csv,text/tab-separated-values,application/json";file.setAttribute("aria-label","Choose portable native schedule");file.style.maxWidth="100%";
  const status=make("output");status.dataset.nativePortableStatus="";status.setAttribute("aria-live","polite");status.style.display="block";
  let receipt=null,working=false;
  const say=text=>{status.textContent=text;};
  const warn=e=>{const text="REVIEW · "+(e.message||String(e));say(text);onStatus(text);};
  function selectedFormat(){if(!PORTABLE_NATIVE_FORMATS.includes(format.value))throw Error("Choose an explicit portable input/output format.");return format.value;}
  function attached(){return !!receipt&&input.value===receipt.raw&&getModel().project_id===receipt.schedule.project;}
  function detach(){
    if(receipt)say("Original portable source detached after editing/replacing the native JSON. Review the changed source; it no longer carries the original byte receipt.");
    receipt=null;original.disabled=true;
  }
  function showReceipt(value){
    receipt=value;original.disabled=false;
    say("Imported portable "+value.format.toUpperCase()+" · SHA-256: "+value.source_sha256+" · Draft only; review native batch before Apply.");
  }
  input.addEventListener("input",detach);
  function button(label,action){
    const b=make("button",label);b.type="button";b.className="secondary";
    b.onclick=async()=>{if(working)return;working=true;try{if(!box.isConnected)throw Error("Native batch editor changed; reopen it.");await action();}
      catch(e){warn(e);}finally{working=false;}};
    return b;
  }
  function download(bytes,kind,name){
    const type=kind==="json"?"application/json":kind==="csv"?"text/csv":"text/tab-separated-values";
    const url=URL.createObjectURL(new Blob([bytes],{type})),a=make("a");a.href=url;a.download=name+"."+kind;
    doc.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),1000);
  }
  const importButton=button("Import portable schedule",async()=>{
    onImportAttempt();say("Reading portable source bytes…");
    const kind=selectedFormat(),selected=file.files?.[0],model=getModel(),previous=input.value;
    if(!selected)throw Error("Choose the source file before importing.");
    const parsed=await readNativeBatchPortable(await selected.arrayBuffer(),kind,model);
    if(!box.isConnected||getModel()!==model||input.value!==previous||file.files?.[0]!==selected||format.value!==kind)
      throw Error("Model, file, format or native draft changed during import. Review the current source again.");
    // Explicit import replaces native draft text only. Existing domain review
    // will resolve and validate every real target, field and engineering value.
    await onImport(parsed);
    if(input.value!==parsed.raw)throw Error("Native draft did not retain the exact decoded source.");
    showReceipt(parsed);
  });
  const original=button("Download original portable source",()=>{
    if(!attached())throw Error("The current draft no longer matches the original portable source.");
    download(receipt.bytes,receipt.format,"original-native-source");
  });
  original.disabled=true;
  const exportButton=button("Export reviewed portable schedule",async()=>{
    if(!canExport())throw Error("Review the exact native schedule before exporting a portable representation.");
    const kind=selectedFormat(),model=getModel(),raw=input.value;
    say("Preparing reviewed portable "+kind.toUpperCase()+"…");
    const result=await writeNativeBatchPortable(raw,kind,model);
    if(!box.isConnected||getModel()!==model||input.value!==raw||format.value!==kind||!canExport())
      throw Error("Model or native review changed during export.");
    download(result.bytes,result.format,"reviewed-native-portable");
    say("Exported reviewed "+kind.toUpperCase()+" · SHA-256: "+result.source_sha256+" · Portable representation, not original source bytes.");
  });
  const tools=make("div");tools.className="wb-tools";tools.append(format,file,importButton,original,exportButton);
  const help=make("details"),guide=make("p","Version "+PORTABLE_NATIVE_SCHEMA+". CSV and TSV use the same exact header: schema, project, source, operation, family, target_json, field, unit, value_json. JSON contains schema/project/source and typed rows (operation, family, target, field, unit, value). Operation numbers start at 1, in source order. Field paths are JSON Pointers; target tuples identify the exact host/load, member/end or reinforcement owner. Values retain explicit null/zero (including signed zero), ordered geometry arrays and native finite IEEE-754 number semantics. Unsafe integers, overflow and nonzero underflow are refused. CSV/TSV JSON cells must use standard double-quote escaping. Export a reviewed schedule as the editable template; no units, IDs or values are inferred.");
  help.append(make("summary","Portable field schema and formatting"),guide);
  box.append(make("summary","Portable native schedule files"),tools,help,status);parent.append(box);
  return {
    artifact:()=>attached()?encodeNativePortableArtifact(receipt):null,
    hadArtifact:()=>!!receipt,
    detach,
    restore:async artifact=>{
      if(!artifact){receipt=null;original.disabled=true;say("");return;}
      const model=getModel(),raw=input.value;
      try{
        const parsed=await readNativePortableArtifact(artifact,model);
        if(!box.isConnected||getModel()!==model||input.value!==raw||parsed.raw!==raw)throw Error("Stored portable original does not match this exact native draft.");
        format.value=parsed.format;showReceipt(parsed);
      }catch(e){detach();warn(e);throw e;}
    }
  };
}
