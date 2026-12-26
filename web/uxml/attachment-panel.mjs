// Read-only package attachment selector. A package import only verifies its
// model; every optional file is reopened and checked before download.
const el=(d,t,s)=>{const x=d.createElement(t);if(s!==undefined)x.textContent=s;return x};
export function mountPackageAttachments(host,{task,download,prefix='uxmlPackage'}){
 const d=host.ownerDocument,summary=el(d,'p'),select=el(d,'select'),button=el(d,'button','Download verified attachment'),label=el(d,'label','Historical package attachment '),status=el(d,'p');
 for(const [e,k] of [[summary,'summary'],[select,'select'],[button,'download'],[status,'status']])e.dataset[prefix]=k;
 button.type='button';button.className='secondary';status.setAttribute('role','status');label.append(select);host.replaceChildren(summary,label,button,status);host.hidden=true;
 let file=null,manifest=null,epoch=0;
 function clear(){++epoch;file=manifest=null;host.hidden=true;select.replaceChildren();status.textContent='';button.disabled=true;}
 function setPackage(f,m,verified=[]){
  clear();if(!f||!m)return;file=f;manifest=m;host.hidden=false;
  const entries=m.entries.filter(e=>e.path!==m.model);summary.textContent=entries.length+' optional attachment(s) in UXMLZ. Model verified; other files checked only on demand. All imported analysis is historical.'+(Array.isArray(m.metadata?.withheldEntries)&&m.metadata.withheldEntries.length?' '+m.metadata.withheldEntries.length+' optional entries withheld at export.':'');
  for(const e of entries){const o=el(d,'option',e.label+' · '+(e.bytes/1024).toFixed(1)+' KB');o.value=e.path;select.append(o)}
  button.disabled=!entries.length;status.textContent='Model verification: '+(verified.includes(m.model)?'SHA-256 verified':'not checked');
 }
 button.onclick=async()=>{const token=epoch,path=select.value,f=file;if(!f||!path||button.disabled)return;button.disabled=true;status.textContent='Verifying selected attachment…';try{const r=await task({kind:'read-attachment',file:f,path});if(token!==epoch)return;download(r.item.path.split('/').at(-1),r.bytes,'application/octet-stream');status.textContent='SHA-256 verified. '+(r.semanticVerification==='MODEL_INDEX_SEMANTIC_SHA256_VERIFIED'?'Model-index semantic digest verified. ':'')+'Downloaded historical attachment: '+r.item.label;}catch(e){if(token===epoch)status.textContent='Attachment held: '+e.message;}finally{if(token===epoch)button.disabled=false;}};
 return {clear,setPackage};
}
export function runOneExchangeTask(request){
 return new Promise((resolve,reject)=>{const w=new Worker(new URL('./workbench-exchange-worker.mjs',import.meta.url),{type:'module'});w.onmessage=e=>{w.terminate();e.data.ok?resolve(e.data.value):reject(Error(e.data.error))};w.onerror=e=>{w.terminate();reject(Error(e.message||'Exchange worker failed'))};try{w.postMessage(request)}catch(e){w.terminate();reject(e)}});
}
