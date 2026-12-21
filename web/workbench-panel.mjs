import { createSpatialView } from "./workbench-spatial.mjs";

export function attachWorkbenchPanel(host,{getTemplate,start,call}){
 const q=id=>host.querySelector(`[data-wb="${id}"]`);
 host.innerHTML=`<h3>3D structural workbench (XYZ)</h3>
 <p>Load or convert a canonical model. Orbit by dragging; shift-drag to pan; zoom with wheel. Linework is analytical, not a detailed fabrication model.</p>
 <div class="wb-tools"><button type="button" data-wb="convert">Convert current template</button>
 <label>Open model <input data-wb="file" type="file" accept=".json,application/json"></label>
 <button type="button" data-wb="render">Update view</button>
 <button type="button" data-wb="solve">Solve workbench</button>
 <button type="button" data-wb="save">Export JSON</button></div>
 <div class="wb-tools"><label>View <select data-wb="view"><option>iso</option><option>front</option><option>back</option><option>left</option><option>right</option><option>top</option><option>bottom</option></select></label>
 <button data-wb="fit" type="button">Fit</button><button data-wb="plus" type="button">Zoom +</button><button data-wb="minus" type="button">Zoom −</button></div>
 <div data-wb="canvas"></div><p data-wb="selection"></p>
 <p data-wb="status" role="status">No workbench model loaded.</p>
 <details><summary>Editable canonical model JSON</summary><textarea data-wb="json" rows="14" aria-label="Workbench model JSON"></textarea></details>
 <details><summary>Analysis results and coverage</summary><pre data-wb="result"></pre></details>`;
 const view=createSpatialView(q("canvas"),id=>{q("selection").textContent=id?`Selected entity: ${id}`:"Select an analytical member or component.";});
 const state=message=>q("status").textContent=message;
 const read=()=>{const raw=JSON.parse(q("json").value);const m=raw.model??raw;if(m.schema!=="steel-sections/workbench-v2")throw Error("Expected workbench-v2 model JSON");return m;};
 let rev=0;
 const load=m=>{rev++;q("json").value=JSON.stringify(m,null,2);view.setModel(read());q("result").textContent="";state("Draft model loaded; solve separately.");};
 const run=fn=>async()=>{try{await fn();}catch(e){state(String(e.message||e));}};
 q("json").oninput=()=>{rev++;q("result").textContent="";state("Model edited; update view and re-solve.");};
 q("render").onclick=run(()=>{view.setModel(read());state("Draft view updated.");});
 q("convert").onclick=run(async()=>{const snapshot=getTemplate();const token=++rev;state("Converting template…");await start();const m=await call("design",{payload:{...snapshot,command:"convert_to_workbench_v2"}});if(token===rev)load(m);});
 q("file").onchange=run(async()=>{const f=q("file").files[0];if(f)load(JSON.parse(await f.text()));});
 q("solve").onclick=run(async()=>{const m=read(),token=++rev;q("result").textContent="";state("Analysing…");await start();const result=await call("design",{payload:{command:m.members?.length?"workbench_solve":"workbench_component_screen",workbench:m}});if(token!==rev)return;q("result").textContent=JSON.stringify(result,null,2);state("Analysis returned. Review equilibrium, stability, and component coverage; not a design approval.");});
 q("save").onclick=run(()=>{const blob=new Blob([JSON.stringify(read(),null,2)],{type:"application/json"});const href=URL.createObjectURL(blob);const a=document.createElement("a");a.href=href;a.download="workbench-v2.json";a.click();setTimeout(()=>URL.revokeObjectURL(href),2000);});
 q("view").onchange=()=>view.view(q("view").value);
 q("fit").onclick=()=>view.fit();
 q("plus").onclick=()=>view.zoom(1.25);
 q("minus").onclick=()=>view.zoom(.8);
}
