import {plateView} from "./plate-view.mjs";
import {attachDesignFields} from "./design-fields.mjs";
const $=id=>document.getElementById(id), form=$("model");
const initialSettings={elastic_modulus_mpa:205000,poisson_ratio:.3,gravity_m_s2:9.81,seismic_z_ratio:.3,hydrotest_basis:"total",cantilever_deflection_ratio:150,portal_deflection_ratio:200,combinations_json:"",restraint_lengths_json:"",ltb_profiles_json:"",section_rotation_json:"",portal_joint_json:""};
const initialDesign={grade:"S275",weld_leg_mm:8,baseplate:{plate_B_mm:350,plate_L_mm:350,plate_t_mm:25,bolt_dia:"M20",bolt_grade:"8.8",n_bolts:4,edge_dist_mm:45,fcu_mpa:35,embed_depth_mm:300,pedestal_edge_mm:95,use_shear_lug:false,lug_width_mm:150,lug_depth_mm:100,lug_thick_mm:20},footing:{mode:"Isolated Pads",B_m:1.8,L_m:1.8,h_m:.45,q_allow_kpa:150,fcu_mpa:35,fy_mpa:460,cover_mm:50,pedestal_m:.45,pedestal_h_m:.5,overburden_m:.3,soil_gamma_kn_m3:18,mu_soil:.45,gwt_depth_m:null}};
const pretty=x=>JSON.stringify(x,null,2);
$("settings").value=pretty(initialSettings);$("design").value=pretty(initialDesign);
const syncDesign=attachDesignFields($("design-fields"),$("design"));
$("opt").value=pretty({post_families:["UC","SHS","CHS"],beam_families:["UB","SHS","RHS","PFC"],target_ur:.85,use_exact_m_factors:true});
let worker, ready, seq=0, revision=0, pending=new Map(), last, lastModel, lastRevision, recommendation;
const numberKeys=["height_m","width_m","brace_offset_m","fy_vertical_kn","fz_friction_kn","fx_lateral_kn","fy_hydrotest_kn","fx_seismic_kn","load_offset_ratio"];
const boolKeys=["include_self_weight","rotate_post_90","use_knee_brace","tpost_eccentric"];
function model(){
 const data=Object.fromEntries(new FormData(form)),tag=data.tag;delete data.tag;
 for(const k of numberKeys){if(data[k]===""||!Number.isFinite(Number(data[k])))throw Error("Invalid "+k); data[k]=Number(data[k]);}
 for(const k of boolKeys)data[k]=form.elements[k].checked;
 data.analysis=JSON.parse($("settings").value);
 data.pipe_loads=$("pipes").value.trim()?JSON.parse($("pipes").value):null;
 if(data.pipe_loads!==null&&(!Array.isArray(data.pipe_loads)||!data.pipe_loads.length))throw Error("Explicit multi-pipe schedule is empty or malformed");
 return {command:"design",tag,input:data,design:JSON.parse($("design").value),report:true};
}
function invalidate(){revision++; recommendation=undefined;$("apply").disabled=true;$("status").textContent="Model changed — rerun (exports are previous run)";if(last){$("notice").textContent="Previous calculation shown — not for current edited model. Saved design SHA256: "+(last.design_sha256??"unavailable");} }
document.querySelectorAll("form input,form select,textarea").forEach(x=>x.addEventListener("input",invalidate));
function call(kind,payload){return new Promise((resolve,reject)=>{const id=++seq;pending.set(id,{resolve,reject});worker.postMessage({id,kind,...payload});});}
async function start(){
 if(ready)return ready;
 const config=await (await fetch(new URL("runtime-config.json",import.meta.url))).json();
 worker=new Worker(new URL("analysis-worker.mjs",import.meta.url),{type:"module"});
 worker.onmessage=({data})=>{const p=pending.get(data.id);if(!p)return;pending.delete(data.id);data.kind==="error"?p.reject(Error(data.message)):p.resolve(data.answer??data);};
 worker.onerror=e=>{for(const p of pending.values())p.reject(Error(e.message));pending.clear();ready=undefined;};
 $("engine").textContent="Loading real PyNite…";
 const url=x=>new URL(x,import.meta.url).href;
 ready=call("init",{pyodideModule:url(config.pyodideModule),indexURL:url(config.indexURL),sourceBaseURL:url(config.sourceBaseURL),wheelURLs:config.wheelURLs.map(url)}).then(()=>{$("engine").textContent="PyNite ready";}).catch(e=>{ready=undefined;throw e;});
 return ready;
}
async function catalog(){
 await start();const rows=await call("design",{payload:{command:"catalog"}});
 for(const [key,preferred] of [["post_section","UC 152x152x30"],["beam_section","UB 203x133x25"],["brace_section","EA 75x75x8"]]){
  const select=form.elements[key]; const old=select.value;select.replaceChildren(...rows.map(r=>new Option(r.name,r.name)));
  select.value=old||preferred;
 }
}
function text(tag,value){const el=document.createElement(tag);el.textContent=String(value);return el;}
function table(title,rows,columns){
 const root=document.createElement("section");root.append(text("h3",title));const wrap=document.createElement("div");wrap.className="tablewrap";const t=document.createElement("table");
 const header=document.createElement("tr");for(const k of columns)header.append(text("th",k)); t.append(header);
 for(const row of rows){const tr=document.createElement("tr");for(const k of columns){const v=row[k];tr.append(text("td",typeof v==="number"?Number(v.toPrecision(7)):v??"—"));}t.append(tr);}wrap.append(t);root.append(wrap);return root;
}
function draw(members){
 const c=$("diagram"),ctx=c.getContext("2d");ctx.clearRect(0,0,c.width,c.height);
 const xs=members.flatMap(m=>[m.xi,m.xj]),ys=members.flatMap(m=>[m.yi,m.yj]);const minX=Math.min(...xs),minY=Math.min(...ys);
 const scale=Math.min((c.width-90)/Math.max(.01,Math.max(...xs)-minX),(c.height-80)/Math.max(.01,Math.max(...ys)-minY));
 const pt=(x,y)=>[45+(x-minX)*scale,c.height-40-(y-minY)*scale];
 ctx.font="12px system-ui";for(const m of members){const a=pt(m.xi,m.yi),b=pt(m.xj,m.yj);ctx.strokeStyle=m.role==="brace"?"#15938b":"#153e62";ctx.lineWidth=4;ctx.beginPath();ctx.moveTo(...a);ctx.lineTo(...b);ctx.stroke(); ctx.fillStyle="#243d51";ctx.fillText(m.name,(a[0]+b[0])/2+5,(a[1]+b[1])/2-6);}
}
function render(r){
 last=r;lastRevision=revision;$("status").textContent=r.status+(r.checks_complete===false?" — incomplete checks":"");$("notice").textContent=[...r.warnings,"Preliminary calculation — review all unqualified checks before design use."].join(" | ");
 const res=r.analysis.result;const metrics=[["Steel UR",Math.max(...r.steel.map(x=>x["Gov. UR"]))],["Weld UR",r.weld["Weld UR"]],["Anchor UR",r.baseplate["Gov. UR"]??"N/A"],["Deflection mm",res.max_defl_mm],["Max SLS rotation (rad)",res.max_sls_rotation_rad],["Elastic critical factor",res.elastic_stability.alpha_cr??"No positive mode"],["Weight kg",r.weight_kg],["Soil kPa",r.footing?.["Worst SLS bearing (kPa)"]??r.footing?.["q_max (kPa)"]??"N/A"]];
 $("metrics").replaceChildren(...metrics.map(([k,v])=>{const d=document.createElement("div");d.className="metric";d.append(text("small",k),text("strong",typeof v==="number"?v.toFixed(3):v));return d;}));
 draw(res.geom_members);
 const peak=res.deflection_peak; if(peak) $("notice").textContent += ` | Peak: ${peak.member??peak.node??"node"} ${peak.station_m==null?"":peak.station_m.toFixed(3)+" m"}, ${peak.combo}; limit ${res.defl_limit_mm.toFixed(3)} mm`;
 const reactions=Object.entries(res.reactions).flatMap(([Node,p])=>Object.entries(p.ULS_combos).map(([Combo,v])=>({Node,Combo,...v})));
 $("tables").replaceChildren(table("Member resistance",r.steel,["Member","Section","Gov. Combo","Gov. UR","Status","Review warnings"]),table("Signed ULS support reactions",reactions,["Node","Combo","Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm"]));
 const plate=plateView(r.baseplate["2D flexible plate contact screen"]);if(plate) $("tables").append(plate);
 if(r.legacy_reference?.checks)$("tables").append(table("Historical workbook reference (not BS design)",r.legacy_reference.checks,["quantity","cell","value","limit","status"]));
 $("detail").textContent=pretty({weld:r.weld,baseplate:r.baseplate,footing:r.footing,settings:res.analysis_settings,deflection_peak:res.deflection_peak,design_sha256:r.design_sha256,catalogue_sha256:r.catalogue_sha256,incomplete_checks:r.incomplete_checks,elastic_stability:res.elastic_stability,coupled_member_ltb:res.coupled_member_ltb,legacy_reference:r.legacy_reference});
 $("export").disabled=false;$("report").disabled=!r.report_html;
}
function download(name,content,type="application/json"){const a=document.createElement("a");a.href=URL.createObjectURL(new Blob([content],{type}));a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000);}
function err(e){$("status").textContent="ERROR";$("notice").textContent=String(e.message??e);}
$("run").onclick=async()=>{try{const m=model(),rev=revision;$("status").textContent="Calculating…";await start();const r=await call("design",{payload:m});if(rev!==revision)return;lastModel=m;render(r);}catch(e){if(e.message!=="Cancelled by user")err(e);}};
$("cancel").onclick=()=>{revision++;worker?.terminate();for(const p of pending.values())p.reject(Error("Cancelled by user"));pending.clear();ready=undefined;$("engine").textContent="Engine stopped";$("status").textContent="Cancelled";};
$("save").onclick=()=>{try{download("steel-model.json",pretty(model()));}catch(e){err(e);}};
$("open").onchange=async()=>{try{const m=JSON.parse(await $("open").files[0].text());for(const [k,v] of Object.entries({...m.input,tag:m.tag})){const el=form.elements[k];if(el){if(el.type==="checkbox")el.checked=v;else el.value=v;}}$("settings").value=pretty(m.input.analysis);$("pipes").value=m.input.pipe_loads?pretty(m.input.pipe_loads):"";$("design").value=pretty(m.design);syncDesign();invalidate();}catch(e){err(e);}};
$("export").onclick=()=>download(lastRevision===revision?"steel-results.json":"steel-results-previous.json",pretty({model:lastModel,result:last,is_previous:lastRevision!==revision}));
$("report").onclick=()=>download(lastRevision===revision?"steel-calculation.html":"steel-calculation-previous.html",last.report_html,"text/html");
$("optimize").onclick=async()=>{try{const m=model(),rev=revision;$("status").textContent="Searching actual model combinations…";await start();const r=await call("design",{payload:{...m,command:"optimize",optimize:JSON.parse($("opt").value)}});if(rev!==revision)return;recommendation=r;$("detail").textContent=pretty(r);$("apply").disabled=!r.found;$("status").textContent=r.found?"Recommendation — REVIEW":"No feasible screening result";}catch(e){err(e);}};
$("apply").onclick=()=>{if(!recommendation?.found)return;form.elements.post_section.value=recommendation.post_section;form.elements.beam_section.value=recommendation.beam_section;invalidate();};
$("batch").onclick=async()=>{try{const f=$("batchfile").files[0],raw=await f.text();const payload=f.name.toLowerCase().endsWith(".csv")?{command:"batch",csv:raw,template:model()}:{command:"batch",projects:JSON.parse(raw)};await start();$("status").textContent="Batch running…";const rows=await call("design",{payload});$("tables").replaceChildren(table("Batch",rows,["tag","status","steel_ur","weld_ur","baseplate_ur","deflection_mm","message"]));$("status").textContent="Batch complete";$("detail").textContent=pretty(rows);}catch(e){err(e);}};
catalog().catch(err);
