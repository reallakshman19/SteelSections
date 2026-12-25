// R20 source-bound ordinary RC detailing, independent of FE strength/deformation.
const BASIS="ACI_318M_19_ORDINARY_CAST_IN_PLACE_DETAILING";
const EXPOSURES=["CAST_AGAINST_PERMANENT_GROUND","WEATHER_OR_GROUND_CONTACT","NOT_WEATHER_OR_GROUND"];
const TYPES=["ONE_WAY_STRUCTURAL_X","ONE_WAY_STRUCTURAL_Y","TWO_WAY_SOLID_STRUCTURAL","UNREVIEWED"];
const ZONES=["left","right","base"],AXES=["x","y"],FACES=["positive","negative"];
const SNAPSHOT_FIELDS=["nu","E_factor","base_down_kpa","support_mode","soil_k_kn_m3","horizontal_restraint","mesh_longitudinal","mesh_transverse","mesh_height","source","rc_combined"];
export function trenchDetailBasisSnapshot(geometry,shell){return {geometry:structuredClone(geometry),shell:Object.fromEntries(SNAPSHOT_FIELDS.map(k=>[k,structuredClone(shell[k]??null)]))};}
export const DETAILING_RC_BENCHMARK=Object.freeze({
 design_basis:"ACI_318M_19_TC_DIRECTIONAL_PM",material_basis:"NORMAL_WEIGHT_GRADE420_DEFORMED",fc_mpa:35,fy_mpa:420,Es_mpa:200000,
 reference:"Synthetic ASTM nominal Grade420 four-layer detailing witness; no actual product or project claim.",
 reinforcement:{x:{positive:{dia_mm:19.1,spacing_mm:300,centroid_depth_mm:50},negative:{dia_mm:15.9,spacing_mm:300,centroid_depth_mm:60}},y:{positive:{dia_mm:15.9,spacing_mm:300,centroid_depth_mm:80},negative:{dia_mm:12.7,spacing_mm:300,centroid_depth_mm:90}}}
});
export function detailBenchmark(geometry,shell,service=false){
 return {basis:BASIS,confirmed_ordinary_scope:true,confirmed_astm_nominal_layers:true,reference:"Synthetic explicit ordinary cast-in-place nonprestressed nonseismic design classification, source geometry and exposure; not actual project data.",
  basis_snapshot:trenchDetailBasisSnapshot(geometry,shell),aggregate_mm:20,base_type:service?"ONE_WAY_STRUCTURAL_X":"TWO_WAY_SOLID_STRUCTURAL",base_tension_faces:{x:["positive","negative"],y:["positive","negative"]},
  confirmed_shallow_foundation_depth:!service,
  exposures:{left:{positive:"WEATHER_OR_GROUND_CONTACT",negative:"NOT_WEATHER_OR_GROUND"},right:{positive:"NOT_WEATHER_OR_GROUND",negative:"WEATHER_OR_GROUND_CONTACT"},base:{positive:"WEATHER_OR_GROUND_CONTACT",negative:"CAST_AGAINST_PERMANENT_GROUND"}},
  wall_inplane:Object.fromEntries(["left","right"].map(z=>[z,{confirmed_full_wall_envelope:true,max_abs_Vu_kn:5,least_Pu_compression_kn:1,reference:"Independent synthetic whole-wall factored in-plane envelope, not shell Q or Nxy."}])),
  development:{region:"base",axis:"x",face:"positive",confirmed_straight_continuous_tension_path:true,reference:"Synthetic explicitly selected midregion critical tension section, unbundled continuous straight bar (not field detail).",available_minus_mm:350,available_plus_mm:1000,side_clear_cover_mm:60,fresh_concrete_below_mm:250,coating:"UNCOATED_OR_ZINC"},
  service:service?{axis:"x",face:"positive",case_name:geometry.case_name,confirmed_one_way_service_tension_face:true,fs_mpa:280,reference:"Synthetic independently declared service steel stress, no shell stress derivation or crack width claim."}:null};
}
export function mountTrenchDetailing(host,{getGeometry,getShell,onChange=()=>{}}){
 const d=host.ownerDocument,el=(t,v)=>{const n=d.createElement(t);if(v!==undefined)n.textContent=String(v);return n;};
 const box=el("details"),form=el("div"),note=el("p");box.dataset.trenchRcDetailing="true";form.className="wb-entity-fields";
 const enabled=el("input");enabled.type="checkbox";enabled.setAttribute("aria-label","Enable source-bound RC detailing review");const lab=el("label","Enable explicit bounded ACI detailing review");lab.append(enabled);
 box.append(el("summary","Optional ACI reinforcement detailing / service spacing"),lab,el("p","Uses exact current shell geometry and four P-M layers. Explicit member type, ASTM nominal bar sizes, exposure, independent wall envelope and selected critical straight bar. No inferred crack width, complete development, construction or full code approval."),form,note);host.append(box);
 let snapshot=null;const C={},exp={},walls={},dev={},svc={};
 function changed(){snapshot=null;note.textContent="Detailing source is unbound; confirm and bind current exact inputs before solving.";onChange();}
 function field(parent,group,k,label,choices=null,type="number"){
  const w=el("label",label),n=el(choices?"select":"input");if(choices)n.append(new Option("Select explicitly",""),...choices.map(v=>new Option(v,v)));else{n.type=type;if(type==="number")n.step="any";}
  n.setAttribute("aria-label",label);w.append(n);parent.append(w);group[k]=n;n.addEventListener("input",changed);return n;
 }
 field(form,C,"confirmed_ordinary_scope","Detail ordinary cast-in-place nonprestressed nonseismic scope",null,"checkbox");
 field(form,C,"confirmed_astm_nominal_layers","Detail ASTM nominal Grade 420 layer basis confirmed",null,"checkbox");
 field(form,C,"reference","Detail member, geometry and exposure reference",null,"text");field(form,C,"aggregate_mm","Detail maximum nominal aggregate size (mm)");
 field(form,C,"base_type","Detail base structural class",TYPES);field(form,C,"base_x","Detail base x tension faces",["positive","negative","both"]);field(form,C,"base_y","Detail base y tension faces",["positive","negative","both"]);
 field(form,C,"confirmed_shallow_foundation_depth","Detail independent shallow foundation bottom-depth scope",null,"checkbox");
 for(const z of ZONES){form.append(el("strong",z+" face exposure"));exp[z]={};for(const f of FACES)field(form,exp[z],f,`Detail ${z} ${f} face exposure`,EXPOSURES);}
 for(const z of ["left","right"]){const block=el("div");block.className="wb-entity-fields";form.append(el("strong",z+" wall independent factored in-plane envelope (not shell result)"),block);walls[z]={};
  field(block,walls[z],"confirmed_full_wall_envelope",`Detail ${z} whole-wall envelope confirmed`,null,"checkbox");field(block,walls[z],"max_abs_Vu_kn",`Detail ${z} maximum in-plane factored Vu (kN)`);field(block,walls[z],"least_Pu_compression_kn",`Detail ${z} least compression-positive factored Pu (kN)`);field(block,walls[z],"reference",`Detail ${z} envelope reference`,null,"text");}
 const dbox=el("details"),dform=el("div"),sbox=el("details"),sform=el("div");dform.className=sform.className="wb-entity-fields";dbox.append(el("summary","Selected full-yield straight tension development"),dform);sbox.append(el("summary","Selected one-way unfactored service steel spacing"),sform);box.append(dbox,sbox);
 field(dform,dev,"enabled","Enable selected straight development screen",null,"checkbox");field(dform,dev,"region","Development region",ZONES);field(dform,dev,"axis","Development direction",AXES);field(dform,dev,"face","Development face",FACES);field(dform,dev,"confirmed_straight_continuous_tension_path","Development continuous straight unbundled tension path confirmed",null,"checkbox");field(dform,dev,"reference","Development critical section and bar path reference",null,"text");field(dform,dev,"available_minus_mm","Development continuous length minus (mm)");field(dform,dev,"available_plus_mm","Development continuous length plus (mm)");field(dform,dev,"side_clear_cover_mm","Development minimum clear side cover (mm)");field(dform,dev,"fresh_concrete_below_mm","Development fresh concrete below horizontal bar (mm; blank for vertical)");field(dform,dev,"coating","Development coating",["UNCOATED_OR_ZINC","EPOXY_OR_DUAL"]);
 field(sform,svc,"enabled","Enable selected one-way service spacing screen",null,"checkbox");field(sform,svc,"axis","Service base direction",AXES);field(sform,svc,"face","Service tension face",FACES);field(sform,svc,"case_name","Service exact named case",null,"text");field(sform,svc,"confirmed_one_way_service_tension_face","Service one-way tensile face and independent steel stress confirmed",null,"checkbox");field(sform,svc,"fs_mpa","Service independently assessed fs (MPa)");field(sform,svc,"reference","Service unfactored steel stress reference",null,"text");
 const bind=el("button","Bind current detailing source");bind.type="button";box.append(bind);bind.onclick=()=>{if(!enabled.checked){note.textContent="Enable detailing first.";return;}snapshot=trenchDetailBasisSnapshot(getGeometry(),getShell());note.textContent="Bound current geometry, source and four-layer shell input; review declarations, then solve.";onChange();};enabled.addEventListener("input",changed);
 const value=n=>n.type==="checkbox"?n.checked:n.type==="number"?(n.value.trim()===""?null:n.valueAsNumber):n.value;
 const readGroup=g=>Object.fromEntries(Object.entries(g).map(([k,n])=>[k,value(n)]));
 function apply(g,o){for(const [k,n] of Object.entries(g)){if(n.type==="checkbox")n.checked=!!o?.[k];else n.value=o?.[k]==null?"":String(o[k]);}}
 const selected=v=>v==="both"?["positive","negative"]:FACES.includes(v)?[v]:[];
 const choice=v=>Array.isArray(v)&&v.length===2?"both":v?.[0]??"";
 function optional(g){if(!g.enabled.checked)return null;const o=readGroup(g);delete o.enabled;return o;}
 return {read(){if(!enabled.checked)return null;const c=readGroup(C),faces={x:selected(c.base_x),y:selected(c.base_y)};delete c.base_x;delete c.base_y;
   return {basis:BASIS,...c,base_tension_faces:faces,basis_snapshot:snapshot,exposures:Object.fromEntries(ZONES.map(z=>[z,readGroup(exp[z])])),wall_inplane:Object.fromEntries(["left","right"].map(z=>[z,readGroup(walls[z])])),development:optional(dev),service:optional(svc)};},
  set(o){enabled.checked=!!o;box.open=!!o;snapshot=o?.basis_snapshot?structuredClone(o.basis_snapshot):null;apply(C,{...o,base_x:choice(o?.base_tension_faces?.x),base_y:choice(o?.base_tension_faces?.y)});for(const z of ZONES)apply(exp[z],o?.exposures?.[z]);for(const z of ["left","right"])apply(walls[z],o?.wall_inplane?.[z]);apply(dev,{...o?.development,enabled:!!o?.development});apply(svc,{...o?.service,enabled:!!o?.service});dbox.open=!!o?.development;sbox.open=!!o?.service;note.textContent=snapshot?"Loaded explicit source-bound detailing declaration; any changed geometry or inputs require review and rebind.":"Unbound: explicitly bind before solving.";}};
}
const fmt=x=>Number.isFinite(x)?Number(x.toPrecision(7)).toString():"—";
function checkRows(o,prefix=[],out=[]){if(!o||typeof o!=="object")return out;if(typeof o.status==="string"){out.push([prefix.join(" / "),o]);return out;}for(const [k,v] of Object.entries(o))if(!["actual_layers","scope","section_thickness_mm"].includes(k))checkRows(v,[...prefix,k],out);return out;}
export function appendTrenchDetailingResults(host,r){
 if(!r)return;const d=host.ownerDocument,el=(t,v)=>{const n=d.createElement(t);if(v!==undefined)n.textContent=String(v);return n;};
 const block=el("div");block.dataset.trenchDetailingResult="true";block.append(el("h4","ACI source-bound RC detailing review"),el("strong",r.status),el("p",r.reason??`${r.counts?.reviewed??0} reviewed / ${r.counts?.failed??0} failed / ${r.counts?.held??0} held checks; no full design claim.`),el("p",`${r.source?.edition??""} physical PDF pages ${r.source?.pdf_pages?.join(", ")??""}; ${r.source?.errata_status??""}. Exact shell input SHA: ${r.source_input_sha256??"—"}`));host.append(block);
 if(r.regions){const table=el("table");table.className="wb-joint-geometry-grid";const th=table.createTHead().insertRow();for(const k of ["Source check","Actual","Limit","Clause / status"])th.append(el("th",k));const body=table.createTBody();
  for(const [name,row] of [...checkRows(r.regions),...checkRows(r.development,["Selected straight development"]),...checkRows(r.service_spacing,["Selected service spacing"])]){const tr=body.insertRow();for(const t of [name,fmt(row.actual)+(row.unit?" "+row.unit:""),fmt(row.limit)+(row.unit?" "+row.unit:""),`${row.clause??"Unreviewed"} · ${row.status}${row.reason?" · "+row.reason:""}`])tr.insertCell().textContent=t;}
  const wrap=el("div");wrap.className="wb-study-scroll";wrap.append(table);block.append(wrap);
  const details=el("details");details.append(el("summary","Exact source input and governing calculation details"));for(const [z,v] of Object.entries(r.regions)){details.append(el("h5",z));if(v.independent_inplane_envelope)details.append(el("p",JSON.stringify(v.independent_inplane_envelope)));for(const [name,row] of checkRows(v))if(row.steps&&Object.keys(row.steps).length)details.append(el("p",`${name}: ${JSON.stringify(row.steps)}`));}if(r.development?.steps)details.append(el("p",`Development: ${JSON.stringify(r.development.steps)}`));if(r.service_spacing?.steps)details.append(el("p",`Service spacing: ${JSON.stringify(r.service_spacing.steps)}`));block.append(details);
 }
 const holds=el("details");holds.append(el("summary","Remaining unqualified detailing and service scope"));for(const x of r.holds??[])holds.append(el("p",x));block.append(holds);
}
