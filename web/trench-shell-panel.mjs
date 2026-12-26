import {trenchQuantity,civilQuantityCSV} from "./uxml/structural-quantity.mjs";
import {STABILITY_SCHEMA,mountTrenchStability,stabilityRows} from "./foundation-stability-panel.mjs";
import {trenchBasisSnapshot,mountTrenchResistance,resistanceRows} from "./foundation-resistance-panel.mjs";
import {COMBINED_RC_BENCHMARK,WALL_SHEAR_BENCHMARK,mountTrenchCombinedRCInput,appendTrenchCombinedRCResults,mountTrenchRCWitnessPanel} from "./trench-rc-combined-panel.mjs";
import {DETAILING_RC_BENCHMARK,detailBenchmark,mountTrenchDetailing,appendTrenchDetailingResults} from "./trench-rc-detailing-panel.mjs";
// Opt-in actual worker shell study, separate from analytical review and frame.
// Benchmarks are explicit synthetic hand controls, never project soil defaults.
const clone=structuredClone;
const canonical=v=>JSON.stringify(v,(_,x)=>x&&typeof x==="object"&&!Array.isArray(x)?Object.fromEntries(Object.keys(x).sort().map(k=>[k,x[k]])):x);
const baseGeometry=Object.freeze({length_m:2,clear_width_m:1.2,wall_height_m:2,left_thickness_m:.25,right_thickness_m:.25,base_thickness_m:.3,concrete_E_mpa:30000,EI_factor:1,left_top_kpa:0,left_bottom_kpa:30,right_top_kpa:0,right_bottom_kpa:20,load_level:"STRENGTH",case_name:"SYNTHETIC-FIXED-SHELL",source:"Synthetic hand beam/plate control; explicit linear wall pressure, no project loads or code approval."});
const baseShell=Object.freeze({nu:0,E_factor:1,base_down_kpa:0,support_mode:"FIXED_JUNCTION_LINES",soil_k_kn_m3:null,horizontal_restraint:"",mesh_longitudinal:4,mesh_transverse:4,mesh_height:8,source:"Synthetic fully fixed wall/base junction lines; gross elastic shell stiffness explicitly entered; no gravity included."});
const rc=Object.freeze({design_basis:"DECLARED_FACTORS",fc_mpa:30,fy_mpa:500,Es_mpa:200000,epsilon_cu:.003,alpha:.85,beta:.85,phi:.9,cover_mm:40,bar_dia_mm:16,spacing_mm:150,reference:"Synthetic declared rectangular stress-block values and symmetric bars; not an adopted code or project design."});
const foundationServiceGeometry={...baseGeometry,right_bottom_kpa:0,load_level:"SERVICE",case_name:"SYNTHETIC-R16-SERVICE-FOUNDATION",source:"Synthetic explicitly concurrent service wall/base pressure, not project geotech input."};
const foundationStrengthGeometry={...foundationServiceGeometry,load_level:"STRENGTH",case_name:"SYNTHETIC-R16-STRENGTH-FOUNDATION",source:"Synthetic explicitly concurrent strength wall/base pressure and combined ACI directional witness."};
const foundationShell={...baseShell,nu:.2,base_down_kpa:35,support_mode:"WINKLER_COMPRESSION_ONLY",soil_k_kn_m3:20000,horizontal_restraint:"THREE_DOF_REFERENCE_ANCHORS",mesh_height:6,mesh_transverse:6,source:"Synthetic vertical Winkler foundation and idealized horizontal anchor reference; no project soil properties."};
function foundationControl(geometry,level){
 const service=level==="SLS",resistance_level=service?"ALLOWABLE_SERVICE":"FACTORED_STRENGTH";
 return {confirmed:true,basis_snapshot:trenchBasisSnapshot(geometry,foundationShell),level,case_name:geometry.case_name,
  source:"Synthetic independent project resistance comparison only; not a geotechnical report",vertical_basis_confirmed:true,
  bearing:{pressure_basis:"GROSS",resistance_level,capacity_kpa:service?45:85,removed_overburden_kpa:null,source:"Synthetic explicit ground-pressure limit for comparison, not a project resistance"},
  settlement:service?{limit_mm:3,source:"Synthetic explicit service settlement target"}:null,
  sliding:{resistance_level,mu:.4,factor:service?1.5:.7,source:"Synthetic independently declared friction and factor, no passive or cohesion",ground_plane_path_confirmed:true,action_basis:"SHELL_REFERENCE_ANCHOR_REPLACEMENT_REVIEW"}};
}
const stabilityGeometry={...foundationServiceGeometry,case_name:"SYNTHETIC-R19-STABILITY",source:"Synthetic same-case uplift and overturning, not project data."};
const stabilityDeclaration={schema:STABILITY_SCHEMA,confirmed:true,basis_snapshot:trenchBasisSnapshot(stabilityGeometry,foundationShell),level:"SLS",case_name:stabilityGeometry.case_name,source:"Synthetic independent stability contact/friction criterion only",action_reference:"Actual native shell named case and model plane",vertical_basis_confirmed:true,horizontal_path_confirmed:true,mu:.4,factor:1.5,resistance_level:"ALLOWABLE_SERVICE",action_basis:"SHELL_HORIZONTAL_ANCHOR_REPLACEMENT_ONLY",minimum_contact_fraction:.1,contact_limit_reference:"Synthetic tributary contact criterion only"};
const detailingGeometry={...foundationStrengthGeometry,case_name:"SYNTHETIC-R20-DETAILING-STRENGTH"};
const detailServiceGeometry={...foundationServiceGeometry,case_name:"SYNTHETIC-R20-DETAILING-SERVICE"};
const detailingShell={...foundationShell,rc_combined:DETAILING_RC_BENCHMARK};
export const TRENCH_SHELL_BENCHMARKS=Object.freeze({
 stability:{label:"R19 contact stability / friction wrench (synthetic uplift)",geometry:stabilityGeometry,shell:{...foundationShell,foundation_stability:stabilityDeclaration}},

 detailing:{label:"R20 source-bound RC detailing (synthetic strength)",geometry:detailingGeometry,shell:{...detailingShell,rc_detailing:detailBenchmark(detailingGeometry,detailingShell)}},
 detailing_service:{label:"R20 one-way service steel spacing (synthetic)",geometry:detailServiceGeometry,shell:{...detailingShell,rc_detailing:detailBenchmark(detailServiceGeometry,detailingShell,true)}},
 foundation_service:{label:"R16 service bearing / settlement / sliding",geometry:foundationServiceGeometry,shell:{...foundationShell,foundation_resistance:foundationControl(foundationServiceGeometry,"SLS")}},
 foundation_combined:{label:"R16 combined ACI P-M / strength soil review",geometry:foundationStrengthGeometry,shell:{...foundationShell,rc_combined:COMBINED_RC_BENCHMARK,foundation_resistance:foundationControl(foundationStrengthGeometry,"ULS")}},
 fixed:{label:"Fixed-junction triangular hand control",geometry:baseGeometry,shell:baseShell},
 uniform:{label:"Uniform compression-only Winkler hand control",geometry:{...baseGeometry,left_bottom_kpa:0,right_bottom_kpa:0,load_level:"SERVICE",case_name:"SYNTHETIC-UNIFORM-WINKLER",source:"Synthetic uniform downward slab pressure, no wall pressure, self-weight not added."},shell:{...baseShell,nu:.2,base_down_kpa:60,support_mode:"WINKLER_COMPRESSION_ONLY",soil_k_kn_m3:20000,horizontal_restraint:"THREE_DOF_REFERENCE_ANCHORS",mesh_height:4,source:"Synthetic q/k uniform contact control; explicit vertical Winkler modulus and hard in-plane reference restraints."}},
 uplift:{label:"Asymmetric U-trench contact + flexure diagnostic",geometry:{...baseGeometry,right_bottom_kpa:0,case_name:"SYNTHETIC-ASYMMETRIC-STRENGTH",source:"Synthetic explicit strength-level pressure: left triangular 30-0 kPa, right zero; no project soil load derivation."},shell:{...baseShell,nu:.2,base_down_kpa:35,support_mode:"WINKLER_COMPRESSION_ONLY",soil_k_kn_m3:20000,horizontal_restraint:"THREE_DOF_REFERENCE_ANCHORS",mesh_height:6,mesh_transverse:6,source:"Synthetic coupled compression-only contact; 35 kPa downward, explicit k=20000, hard in-plane reference anchors.",rc_design:rc}},
 aci:{label:"ACI 318M-19 tension-controlled strip (synthetic shell)",geometry:{...baseGeometry,right_bottom_kpa:0,case_name:"SYNTHETIC-ACI-SECTION",source:"Synthetic factored wall pressures; no project combination claim."},shell:{...baseShell,nu:.2,base_down_kpa:35,support_mode:"WINKLER_COMPRESSION_ONLY",soil_k_kn_m3:20000,horizontal_restraint:"THREE_DOF_REFERENCE_ANCHORS",mesh_height:6,mesh_transverse:6,source:"Synthetic compression-only contact, declared downward pressure and explicit restraints.",rc_design:{design_basis:"ACI_318M_19_TC_SECTION",material_basis:"NORMAL_WEIGHT_GRADE420_DEFORMED",fc_mpa:35,fy_mpa:420,Es_mpa:200000,epsilon_cu:null,alpha:null,beta:null,phi:null,cover_mm:40,bar_dia_mm:16,spacing_mm:150,reference:"Synthetic Grade 420 bar section control; ACI 318M-19 section basis only, no project code compliance."}}}
,
 combined:{label:"ACI directional axial + flexure (synthetic asymmetric shell)",geometry:{...baseGeometry,right_bottom_kpa:0,case_name:"SYNTHETIC-ACI-DIRECTIONAL-PM",source:"Explicit synthetic strength pressure, no code combination or project claim."},shell:{...baseShell,nu:.2,base_down_kpa:35,support_mode:"WINKLER_COMPRESSION_ONLY",soil_k_kn_m3:20000,horizontal_restraint:"THREE_DOF_REFERENCE_ANCHORS",mesh_height:6,mesh_transverse:6,source:"Synthetic explicit shell/contact/reference anchor example.",rc_combined:COMBINED_RC_BENCHMARK}},
 wall_shear:{label:"ACI selected one-way wall shear (actual synthetic shell)",geometry:{...baseGeometry,right_bottom_kpa:0,case_name:"SYNTHETIC-ACI-WALL-SHEAR",source:"Explicit synthetic strength pressure, no project combination claim."},shell:{...baseShell,nu:.2,base_down_kpa:35,support_mode:"WINKLER_COMPRESSION_ONLY",soil_k_kn_m3:20000,horizontal_restraint:"THREE_DOF_REFERENCE_ANCHORS",mesh_height:6,mesh_transverse:6,source:"Synthetic explicit shell/contact/reference anchors.",rc_combined:{...COMBINED_RC_BENCHMARK,wall_shear:WALL_SHEAR_BENCHMARK}}}
});
const f=(x,n=4)=>Number.isFinite(x)?Number(x.toFixed(n)).toString():"—";
const esc=x=>String(x??"").replace(/[&<>"']/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&apos;"}[c]));
export function trenchShellSVG(result){
 const g=result.inputs.geometry,nodes=result.nodes,byId=new Map(nodes.map(n=>[n.id,n])),L=g.length_m;
 const z=nodes.reduce((a,n)=>Math.abs(n.xyz_m[2]-L/2)<Math.abs(a-L/2)?n.xyz_m[2]:a,nodes[0].xyz_m[2]);
 const section=nodes.filter(n=>Math.abs(n.xyz_m[2]-z)<1e-8);
 const xMin=Math.min(...section.map(n=>n.xyz_m[0])),xMax=Math.max(...section.map(n=>n.xyz_m[0])),H=g.wall_height_m+g.base_thickness_m/2;
 const scale=Math.min(180/(xMax-xMin),180/H),maxU=Math.max(...section.map(n=>Math.hypot(n.displacement_m[0],n.displacement_m[1])),1e-12);
 const mag=Math.min(1000,Math.max(1,Math.min(xMax-xMin,H)*.12/maxU)),xy=(n,deformed)=>[30+(n.xyz_m[0]-xMin+(deformed?mag*n.displacement_m[0]:0))*scale,228-(n.xyz_m[1]+(deformed?mag*n.displacement_m[1]:0))*scale];
 const lines=new Map();
 for(const e of result.elements){
  const ids=e.nodes.filter(id=>Math.abs(byId.get(id).xyz_m[2]-z)<1e-8);
  if(ids.length===2){ids.sort();lines.set(ids.join("|"),ids.map(id=>byId.get(id)));}
 }
 const out=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 420 297" width="420mm" height="297mm"><style>text{font:4px Arial;fill:#183950}.title{font-size:7px;font-weight:bold}.ref{stroke:#9baab8;stroke-width:.8}.def{stroke:#2368a0;stroke-width:1.2}.contact{fill:#238052}.lift{fill:#c44e34}.dim{font-size:3.5px}.warn{fill:#a83e20;font-weight:bold}</style><rect x="1" y="1" width="418" height="295" fill="white" stroke="#9baab8"/>',
  '<text x="9" y="12" class="title">U-TRENCH NATIVE SHELL • REVIEW ONLY</text><text x="9" y="20">Actual nodal cross section near Z='+f(z)+' m | gray undeformed, blue displaced ×'+f(mag,1)+' (visual only)</text>'];
 for(const [a,b] of lines.values())for(const [def,cls] of [[false,"ref"],[true,"def"]]){const [ax,ay]=xy(a,def),[bx,by]=xy(b,def);out.push('<line class="'+cls+'" x1="'+f(ax)+'" y1="'+f(ay)+'" x2="'+f(bx)+'" y2="'+f(by)+'"/>');}
 const contacts=result.soil_contact.filter(c=>Math.abs(byId.get(c.node).xyz_m[2]-z)<1e-8);
 for(const c of contacts){const [x,y]=xy(byId.get(c.node),false);out.push('<circle cx="'+f(x)+'" cy="'+f(y+3)+'" r="2" class="'+(c.active?"contact":"lift")+'"/>');}
 out.push('<text x="236" y="39" class="title">Named action scope</text><text x="236" y="49">Case '+esc(g.case_name)+'</text><text x="236" y="58">Load level '+esc(g.load_level)+'</text><text x="236" y="67">Mesh '+result.mesh.nodes+' nodes / '+result.mesh.quads+' quads</text><text x="236" y="76">Equilibrium: '+esc(result.equilibrium.status)+'</text><text x="236" y="85">L/R tip inward '+f(result.response.left.tip_center_inward_m*1000)+' / '+f(result.response.right.tip_center_inward_m*1000)+' mm</text><text x="236" y="94">Max settlement '+f(result.response.max_vertical_settlement_m*1000)+' mm</text><text x="236" y="104">Contact nodes '+result.supports.contact_nodes+' | lifted '+result.supports.lifted_nodes+'</text><text x="236" y="113">Max soil pressure '+f(result.supports.max_pressure_kpa)+' kPa</text><text x="236" y="122">Green: active soil, red: lifted (discrete)</text>');
 let y=140;
 for(const [key,r] of Object.entries(result.response.regions)){const c=r.combined_rc;out.push('<text x="236" y="'+y+'">'+key+(c?" - directional P-M ratio ":" - flexure-only UR ")+f(c?c.max_individual_PM_ratio:r.max_individual_flexure_ur)+'</text>','<text x="236" y="'+(y+9)+'">'+esc(c?c.status:r.rc_status)+'</text>');y+=23;}
 out.push('<text x="9" y="268" class="warn">DRAFT — not construction, soil bearing, sliding, full reinforced-concrete or code approval.</text><text x="9" y="279">Signed element samples, contact data, source parameters and limitations in JSON receipt.</text></svg>');return out.join("");
}

export function mountTrenchShellPanel(host,{getGeometry,setGeometry,getModel,onCommit,onStatus,solve,canRun=()=>true}){
 const d=host.ownerDocument,el=(t,v)=>{const n=d.createElement(t);if(v!==undefined)n.textContent=String(v);return n;},box=el("details"),form=el("div"),rf=el("details"),rcForm=el("div"),status=el("p"),output=el("div");
 box.dataset.trenchShell="true";box.append(el("summary","RC U-trench: coupled shell + contact review (opt-in)"),el("p","Uses the current analytical geometry and signed wall pressures above. Actual shared-node plate/shell FEA on fixed junction lines or explicit compression-only vertical springs; no steel-frame coupling. Run only after entering shell-specific inputs."));host.replaceChildren(box);form.className=rcForm.className="wb-entity-fields";status.setAttribute("role","status");
 const controls={},rcControls={};
 function field(parent,target,k,label,{type="number",choices}={}){const w=el("label",label),n=el(choices?"select":"input");if(choices){n.append(new Option("Select explicitly",""),...choices.map(v=>new Option(v,v)));}else{n.type=type;if(type==="number")n.step="any";}n.setAttribute("aria-label",label);w.append(n);parent.append(w);target[k]=n;}
 for(const [k,l] of Object.entries({nu:"Shell Poisson ratio",E_factor:"Shell effective E factor (all terms)",base_down_kpa:"Base downward pressure (kPa)",soil_k_kn_m3:"Soil k (kN/m³)",mesh_longitudinal:"Longitudinal mesh divisions",mesh_transverse:"Base clear-span mesh divisions",mesh_height:"Wall height mesh divisions"}))field(form,controls,k,l);
 field(form,controls,"support_mode","Shell base support",{choices:["FIXED_JUNCTION_LINES","WINKLER_COMPRESSION_ONLY"]});
 field(form,controls,"horizontal_restraint","Soil horizontal restraint idealization",{choices:["THREE_DOF_REFERENCE_ANCHORS"]});
 field(form,controls,"source","Shell stiffness, support, gravity/load source",{type:"text"});
 const benchmark=el("select");benchmark.setAttribute("aria-label","Trench shell benchmark");for(const [k,b] of Object.entries(TRENCH_SHELL_BENCHMARKS))benchmark.append(new Option(b.label,k));benchmark.value="fixed";
 const actions=el("div"),exports=el("div");actions.className=exports.className="wb-tools";const btn=(label,fn,parent=actions)=>{const b=el("button",label);b.type="button";b.onclick=fn;parent.append(b);return b;};
 const enabled=el("input");enabled.type="checkbox";enabled.setAttribute("aria-label","Enable declared RC flexure-only screen");const opt=el("label","Enable declared RC flexure-only screen");opt.append(enabled);
 field(rcForm,rcControls,"design_basis","RC flexure design basis",{choices:["DECLARED_FACTORS","ACI_318M_19_TC_SECTION"]});
 field(rcForm,rcControls,"material_basis","ACI reinforcement/concrete basis",{choices:["NORMAL_WEIGHT_GRADE420_DEFORMED"]});
 for(const [k,l] of Object.entries({fc_mpa:"RC concrete stress f_c (MPa)",fy_mpa:"RC reinforcement yield f_y (MPa)",Es_mpa:"RC reinforcement E_s (MPa)",epsilon_cu:"RC ultimate concrete strain",alpha:"RC rectangular block alpha",beta:"RC rectangular block beta",phi:"RC declared strength factor",cover_mm:"RC clear cover (mm)",bar_dia_mm:"RC bar diameter (mm)",spacing_mm:"RC bar spacing (mm)"}))field(rcForm,rcControls,k,l);
 field(rcForm,rcControls,"reference","RC reinforcement, strength-block and factor reference",{type:"text"});
 rf.append(el("summary","Optional declared symmetric reinforcement / flexure screen"),opt,el("p","Both directions and both faces use the same declared bars; conservative inner-layer depth. Strength-level action only. No twisting, membrane interaction, shear, crack, minimum steel, detailing or code approval."),rcForm);
 const img=el("img");img.alt="Native trench shell actual nodal deformation and discrete soil contact";img.style.cssText="width:100%;max-height:420px;object-fit:contain;background:white";img.hidden=true;
 const setup=el("details");setup.open=true;setup.append(el("summary","Shell inputs & optional design"),form,rf);const pm=mountTrenchCombinedRCInput(setup,{onChange:()=>inputChanged()});const rd=mountTrenchDetailing(setup,{getGeometry,getShell:()=>({...readFields(controls),rc_combined:pm.read()}),onChange:()=>inputChanged()});const fr=mountTrenchResistance(setup,{getGeometry,getShell:()=>readFields(controls),onChange:()=>inputChanged()});const fs=mountTrenchStability(setup,{getGeometry,getShell:()=>readFields(controls),onChange:()=>inputChanged()});box.append(benchmark,setup,actions,status,output,exports,img);let witnessModel=null;const witnessPanel=mountTrenchRCWitnessPanel(box,{run:async progress=>{if(!canRun()||busy)throw Error("Finish the current analysis first.");witnessModel=getModel();return await solve({}, {}, progress,"trench_rc_review_witness");}});
 let epoch=0,pending=null,busy=false,url=null,savedStamp=null;
 function tell(s){status.textContent=s;onStatus?.(s);}
 const apply=(fields,values)=>{for(const [k,n] of Object.entries(fields))n.value=values?.[k]==null?"":String(values[k]);};
 const readFields=fields=>Object.fromEntries(Object.entries(fields).map(([k,n])=>[k,n.type==="number"?(n.value.trim()===""?null:n.valueAsNumber):n.value]));
 const read=()=>{const combined=pm.read(),foundation=fr.read(),stability=fs.read(),detailing=rd.read();return {...readFields(controls),rc_design:enabled.checked?readFields(rcControls):null,...(combined?{rc_combined:combined}:{}),...(foundation?{foundation_resistance:foundation}:{}),...(stability?{foundation_stability:stability}:{}),...(detailing?{rc_detailing:detailing}:{})};};
 function syncDesignBasis(){const aci=rcControls.design_basis.value==="ACI_318M_19_TC_SECTION";for(const k of ["epsilon_cu","alpha","beta","phi"]){rcControls[k].disabled=aci;if(aci)rcControls[k].value="";}rcControls.material_basis.disabled=!aci;}
 function stamp(){return canonical({geometry:getGeometry(),shell:read(),model:getModel()});}
 function clear(message){epoch++;pending=null;save.disabled=json.disabled=svg.disabled=mto.disabled=true;exports.hidden=true;output.replaceChildren();img.hidden=true;if(url)URL.revokeObjectURL(url);url=null;if(message)status.textContent=message;}
 function inputChanged(){syncDesignBasis();clear("Inputs changed; solve again.");}
 for(const n of [...Object.values(controls),...Object.values(rcControls),enabled])n.addEventListener("input",inputChanged);
 const load=btn("Load shell benchmark",()=>{clear();const b=TRENCH_SHELL_BENCHMARKS[benchmark.value];setGeometry(clone(b.geometry));apply(controls,b.shell);enabled.checked=!!b.shell.rc_design;apply(rcControls,b.shell.rc_design);pm.apply(b.shell.rc_combined);rd.set(b.shell.rc_detailing);fr.set(b.shell.foundation_resistance);fs.set(b.shell.foundation_stability);syncDesignBasis();setup.open=true;rf.open=enabled.checked;tell("Explicit synthetic shell benchmark loaded; solve separately. Not project data.");});
 const restore=btn("Restore saved shell inputs",()=>{const prior=getModel().metadata?.trench_shell_review;if(!prior)return;clear();setGeometry(clone(prior.geometry));apply(controls,prior.shell);enabled.checked=!!prior.shell.rc_design;apply(rcControls,prior.shell.rc_design);pm.apply(prior.shell.rc_combined);rd.set(prior.shell.rc_detailing);fr.set(prior.shell.foundation_resistance);fs.set(prior.shell.foundation_stability);syncDesignBasis();setup.open=true;rf.open=enabled.checked;tell("Saved shell inputs restored; solve separately.");});
 const run=btn("Solve current trench shell",async()=>{
  if(busy)return;
  try{
   if(!canRun())throw Error("Finish other analysis or export first.");
   clear();const token=epoch,geometry=clone(getGeometry()),shell=clone(read()),identity=stamp();busy=true;run.disabled=load.disabled=restore.disabled=true;tell("Solving actual native quadrilateral shell…");
   const result=await solve(geometry,shell,p=>{if(token===epoch)status.textContent=String(p);});
   if(token!==epoch||identity!==stamp()){tell("Model or inputs changed during shell solve; prior result discarded.");return;}
   if(result?.schema!=="steel-sections/trench-shell/v1"||result.equilibrium?.status!=="PASS"||canonical(result.inputs)!==canonical({geometry,shell}))throw Error("Incomplete or mismatched native shell receipt.");
   pending={result,identity};setup.open=false;tell(result.status);
   output.append(el("p",`${result.mesh.nodes} nodes / ${result.mesh.quads} shell quads · signed equilibrium ${result.equilibrium.status} · case ${result.load_basis.named_case} (${result.load_basis.level})`),
    el("p",`Inward wall tips L ${f(result.response.left.tip_center_inward_m*1000)} / R ${f(result.response.right.tip_center_inward_m*1000)} mm · maximum settlement ${f(result.response.max_vertical_settlement_m*1000)} mm`),
    el("p",`Contact: ${result.supports.contact_status} · active ${result.supports.contact_nodes} / lifted ${result.supports.lifted_nodes} nodes · max ${f(result.supports.max_pressure_kpa)} kPa`));
   const table=el("table");table.className="wb-joint-geometry-grid";const h=table.createTHead().insertRow();for(const t of ["Region","Signed Mx / My / Mxy kNm/m","Flexure-only UR","Scope"])h.append(el("th",t));
   const body=table.createTBody();for(const [key,r] of Object.entries(result.response.regions)){const row=body.insertRow();for(const v of [key,r.governing_moment_sample.moments_knm_per_m.map(x=>f(x)).join(" / "),f(r.max_individual_flexure_ur),r.rc_status+" / "+(r.rc_capacity?.design_basis??"")])row.insertCell().textContent=v;}
   const wrap=el("div");wrap.className="wb-study-scroll";wrap.append(table);output.append(wrap);
   const codeRows=Object.entries(result.response.regions).filter(([,r])=>r.rc_capacity?.design_basis==="ACI_318M_19_TC_SECTION");
   if(codeRows.length){const code=el("details");code.append(el("summary","ACI 318M-19 section calculation and clauses (not whole-trench compliance)"));for(const [zone,r] of codeRows){const c=r.rc_capacity;code.append(el("h5",zone),el("p",c.status+" | "+c.clauses.join("; ")),el("p",`As ${f(c.As_mm2_per_m)} mm²/m, d ${f(c.effective_depth_mm)} mm, a ${f(c.block_depth_mm)} mm, c ${f(c.neutral_axis_mm)} mm`),el("p",`β1 ${f(c.stress_block.beta)}, α ${f(c.stress_block.alpha)}, εt ${f(c.tension_strain,6)} vs limit ${f(c.tension_controlled_limit,6)}, φ ${f(c.phi)}, φMn ${f(c.M_screen_knm_per_m)} kNm/m`),el("p",`Source: ${c.code_edition} PDF pages ${c.source_pdf_pages.join(", ")}; ${c.scope}`));}output.append(code);}
   appendTrenchCombinedRCResults(output,result.response.regions);appendTrenchDetailingResults(output,result.rc_detailing);resistanceRows(output,result.foundation_resistance);stabilityRows(output,result.foundation_stability);
   const holds=el("details");holds.append(el("summary","Scope and limitations (read before use)"));for(const h of result.holds)holds.append(el("p",h));output.append(holds);
   url=URL.createObjectURL(new Blob([trenchShellSVG(result)],{type:"image/svg+xml"}));img.src=url;img.hidden=false;save.disabled=json.disabled=svg.disabled=mto.disabled=false;exports.hidden=false;output.scrollIntoView({block:"nearest"});
  }catch(e){const short=String(e.message||e).trim().split(/\r?\n/).at(-1).replace(/^(?:ValueError|RuntimeError):\s*/,"");tell(short);}
  finally{busy=false;run.disabled=load.disabled=false;restore.disabled=!getModel().metadata?.trench_shell_review;}
 });
 function checked(){if(!pending||stamp()!==pending.identity)throw Error("Model or inputs changed; solve again.");return pending.result;}
 function download(name,value,type){const a=el("a"),u=URL.createObjectURL(new Blob([value],{type}));a.href=u;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(u),1000);}
 const save=btn("Save shell input snapshot",()=>{try{const r=checked(),next=clone(getModel());next.metadata={...next.metadata,trench_shell_review:clone(r.inputs)};onCommit(next,"trench_shell_inputs");tell("Shell input snapshot saved. No steel frame mechanics or analytical review changed.");}catch(e){tell(e.message||String(e));}},exports);
 const json=btn("Download shell receipt JSON",()=>{try{download("trench-shell-DRAFT.json",JSON.stringify(checked(),null,2),"application/json");}catch(e){tell(e.message||String(e));}},exports);
 const mto=btn("Download trench quantity CSV",()=>{try{const r=checked(),q=trenchQuantity(r.inputs);if(!q)throw Error("Complete current physical geometry is required");download("trench-quantity-DRAFT.csv",civilQuantityCSV({concrete:[],rebar:[],holds:[],trench:q}),"text/csv");}catch(e){tell(e.message||String(e));}},exports);
 const svg=btn("Download shell deformation SVG",()=>{try{download("trench-shell-section-DRAFT.svg",trenchShellSVG(checked()),"image/svg+xml");}catch(e){tell(e.message||String(e));}},exports);
 clear();
 function refresh(){const s=getModel().metadata?.trench_shell_review;restore.disabled=busy||!s;const next=canonical(s??null);if(next!==savedStamp){savedStamp=next;if(s)status.textContent="Saved shell input snapshot available. Restore explicitly to populate shared geometry.";}if(pending&&stamp()!==pending.identity)clear("Model changed; solve again.");}
 refresh();return {refresh,invalidate:inputChanged,isRunning:()=>busy,getExchangeStudy(){try{const receipt=checked();return {receipt,options:receipt.inputs};}catch{return null;}},getBenchmarkStudy(){const receipt=witnessPanel?.getReceipt();return receipt&&witnessModel===getModel()?{receipt,options:receipt.inputs}:null;}};
}
