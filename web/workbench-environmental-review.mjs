import {environmentalScenarios,stageReviewedEnvironmentalFactors} from "./environmental-combination-review.mjs";
import {environmentalResultReview} from "./environmental-results-review.mjs";
const el=(t,s)=>{const x=document.createElement(t);if(s!=null)x.textContent=s;return x;};
const b=(s,k)=>{const x=el("button",s);x.type="button";x.className="secondary";if(k)x.dataset.envreview=k;return x;};
function field(parent,label,k,{options=null,value=""}={}){const w=el("label",label+" "),i=el(options?"select":"input");i.setAttribute("aria-label",label);i.dataset.envreview=k;if(options)i.replaceChildren(new Option("Choose explicitly",""),...options.map(o=>new Option(o[1],o[0])));else i.type="text";i.value=value;w.append(i);parent.append(w);return i;}
const f=n=>typeof n==="number"&&Number.isFinite(n)?n.toPrecision(6):"—";
const tuple=v=>Array.isArray(v)?v.map(f).join(" / "):"—";
export function renderEnvironmentalFactorStaging(host,{model,getExistingRows,getSteelWeight,onStage,onDiscard}){
 host.replaceChildren();let scenarios;
 try{scenarios=environmentalScenarios(model);}catch(e){host.append(el("p","HOLD: "+e.message));return;}
 if(!scenarios.length){host.append(el("p","No reviewed environmental actions; generate or import a reviewed case first."));return;}
 const list=el("div"),picks=[];
 for(const s of scenarios){const l=el("label"),i=el("input");i.type="checkbox";i.setAttribute("aria-label","Review scenario "+s.id);i.dataset.envreview="scenario";l.append(i,document.createTextNode(" "+s.scope+" · "+(s.external_case??"")+(s.external_case&&s.direct_case?" + ":"")+(s.direct_case??"")+" · "+s.load_level+" · "+s.direction+" · "+s.event));list.append(l);picks.push({s,i});}
 const pairs=b("Select reviewed concurrent pairs","select-pairs"),separate=b("Select standalone cases","select-separate"),clear=b("Clear selection","clear");
 pairs.onclick=()=>picks.forEach(p=>p.i.checked=p.s.scope==="REVIEWED_DISJOINT_CONCURRENT_PAIR");
 separate.onclick=()=>picks.forEach(p=>p.i.checked=p.s.scope!=="REVIEWED_DISJOINT_CONCURRENT_PAIR");clear.onclick=()=>picks.forEach(p=>p.i.checked=false);
 const fields=el("div");fields.className="wb-entity-fields";const map={};
 for(const g of ["ULS","SLS"]){map[g]={direct:field(fields,g+" reviewed direct steel factor",g+"-direct"),external:field(fields,g+" reviewed external absolute factor",g+"-external"),steel_D:field(fields,g+" reviewed steel D factor (if enabled)",g+"-D")};}
 const note=field(fields,"Project factor authority / reason","factor-ref");
 const label=el("label"),confirm=el("input");confirm.type="checkbox";confirm.dataset.envreview="confirm";confirm.setAttribute("aria-label","Confirm reviewed environmental project factors");label.append(confirm,document.createTextNode(" I reviewed explicit project factors, concurrent source ownership and case load levels; no code-prescribed factors assumed."));
 const stage=b("Preview / stage reviewed environmental combinations","stage"),discard=b("Discard pending factor review (keep editable rows as manual)","discard"),status=el("p");status.dataset.envreview="stage-status";status.setAttribute("role","status");
 host.append(el("p","Choose actual source-bound directional scenarios or reviewed pairs. Service and strength stage only their eligible group at unity; characteristic/project-defined require explicit factors for both groups. Steel self-weight D is added once only when enabled and explicitly factored. No code automatic factors."),list,pairs,separate,clear,fields,label,stage,discard,status);
 stage.onclick=()=>{try{
  if(getSteelWeight()!==(model.metadata?.include_self_weight!==false))throw Error("Apply the explicit steel self-weight setting before staging. No silent changes.");
  const groupFactors=Object.fromEntries(Object.entries(map).map(([g,values])=>[g,Object.fromEntries(Object.entries(values).map(([k,i])=>[k,i.value]))]));
  const plan=stageReviewedEnvironmentalFactors(model,{scenarioIds:picks.filter(p=>p.i.checked).map(p=>p.s.id),groupFactors,includeSteelWeight:getSteelWeight(),reviewNote:note.value,confirmed:confirm.checked,existingRows:getExistingRows()});
  onStage(plan);status.textContent=plan.rows.length+" factor rows staged, "+plan.receipt.scenarios.length+" scenario(s). No model changes until Apply project settings.";
 }catch(e){status.textContent="HOLD: "+e.message;}};
 discard.onclick=()=>{onDiscard();status.textContent="Pending review discarded; existing editable rows remain manual, not code-qualified.";};
}
export function renderEnvironmentalResultReview(host,{model,result,selectedId,selectedKind,onConnection}){
 host.replaceChildren();if(!result?.result?.environmental_assessment&&!result?.environmental_assessment){host.append(el("p","No current environmental result; solve the current model."));return;}
 const controls=el("div");controls.className="wb-entity-fields";
 const refLabel=field(controls,"Moment reference label","ref-label",{value:"Global origin (not inferred foundation base)"}),rx=field(controls,"Moment reference X (m)","ref-x",{value:"0"}),ry=field(controls,"Moment reference Y (m)","ref-y",{value:"0"}),rz=field(controls,"Moment reference Z (m)","ref-z",{value:"0"});
 const opts=(model.joint_ports??[]).map(p=>[p.id,p.id+" · Y="+p.xyz_m[1]+"m"]),base=field(controls,"Relative drift base port","base",{options:opts}),top=field(controls,"Relative drift top port","top",{options:opts});
 const mem=field(controls,"Connection demand member","member",{options:(model.members??[]).map(m=>[m.id,m.id]),value:selectedKind==="members"?selectedId??"":""}),end=field(controls,"Connection end","end",{options:[["i","i-end"],["j","j-end"]]});
 const apply=b("Review signed concurrent results","result-review"),save=b("Download environmental review JSON","result-export"),body=el("div");body.dataset.envreview="result-body";let current=null;
 function numeric(i){if(!i.value.trim()||!Number.isFinite(Number(i.value)))throw Error("Moment reference coordinates must be explicit finite numbers.");return Number(i.value);}
 function render(){body.replaceChildren();try{
  current=environmentalResultReview(model,result,{reference_xyz_m:[numeric(rx),numeric(ry),numeric(rz)],reference_label:refLabel.value,relativePorts:base.value||top.value?{base:base.value,top:top.value}:null,memberId:mem.value,end:end.value});
  body.append(el("p",current.status+(current.reason?": "+current.reason:" · project-input screening; code drift and seismic detailing NOT_EVALUATED.")));
  if(!current.results.length)return;
  const gov=el("div");for(const [k,v] of Object.entries(current.governing??{}))gov.append(el("p",k+" · "+v.combination+" · "+f(v.value)+" (full signed concurrent vector retained)"));body.append(gov);
  const table=el("table");table.className="wb-joint-geometry-grid";
  const h=table.createTHead().insertRow();for(const name of ["Group / combination","Signed global F (kN) X/Y/Z","Signed M (kN·m) X/Y/Z","Base shear (kN)","Overturning (kN·m)","Factor review","Relative drift / connection"])h.append(el("th",name));
  const rows=table.createTBody();
  for(const r of current.results){const tr=rows.insertRow();
   for(const v of [r.group+" · "+r.name,tuple(r.force_kN),tuple(r.moment_about_reference_kNm),f(r.horizontal_base_shear_kN),f(r.overturning_about_reference_kNm),r.factor_review?.status??r.status])tr.insertCell().textContent=v;
   const cell=tr.insertCell();if(r.reason)cell.append(el("p","HOLD: "+r.reason));
   if(r.max_joint_horizontal_translation?.horizontal_m!==undefined)cell.append(el("p","Max joint horizontal translation "+f(r.max_joint_horizontal_translation.horizontal_m*1000)+" mm · "+r.max_joint_horizontal_translation.port_id+" (not storey drift)"));
   if(r.relative_horizontal_drift)cell.append(el("p","Selected-port relative drift: "+(r.relative_horizontal_drift.horizontal_ratio===undefined?r.relative_horizontal_drift.status:f(r.relative_horizontal_drift.horizontal_ratio))));
   if(r.connection_demand?.local_member_on_joint){
    cell.append(el("p","Local member-on-joint [Fx,Fy,Fz,Mx,My,Mz]: "+tuple(r.connection_demand.local_member_on_joint)),el("p",r.member_utilization?.value!==undefined?"Existing governing resistance screening UR "+f(r.member_utilization.value):"No corresponding utilization claim."));
    const open=b("Open governing connection context");open.onclick=()=>onConnection?.(r.connection_demand.member_id,r.connection_demand.end,r.name);cell.append(open);
   }
  }
  body.append(table);
 }catch(e){current=null;body.append(el("p","HOLD: "+e.message));}}
 apply.onclick=render;save.onclick=()=>{if(!current)return;const url=URL.createObjectURL(new Blob([JSON.stringify(current,null,2)],{type:"application/json"})),a=el("a");a.href=url;a.download="SteelSections-environmental-concurrent-review.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
 host.append(el("p","Signed reactions are summed within each actual solved combination. Moments are transported to the declared reference; horizontal shear and overturning are resultants, not componentwise maxima. Select exact ports for relative drift and a member end for concurrent connection demand."),controls,apply,save,body);render();
}
