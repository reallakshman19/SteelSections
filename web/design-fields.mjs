// Structured editor for the same canonical design JSON used by the worker.
// No duplicate numerical defaults, no implicit project stiffness/resistances.
const fields=[
 ["Steel and welding",[],[
 ["code_basis","Design code basis",["BS5950_BS8110_LEGACY","EUROCODE_EN1993_EN1992","AISC360_ACI318_GULF"]],
 ["grade","Steel grade",["S275","S355"]],["weld_leg_mm","Weld leg (mm)"]]],
 ["Plate and anchors",["baseplate"],[
 ["plate_B_mm","Plate width B (mm)"],["plate_L_mm","Plate length L (mm)"],["plate_t_mm","Plate thickness (mm)"],
 ["bolt_dia","Anchor diameter",["M16","M20","M24","M30"]],["bolt_grade","Anchor grade",["4.6","8.8"]],["n_bolts","Anchor count",[4,6]],
 ["edge_dist_mm","Plate anchor edge (mm)"],["pedestal_edge_mm","Concrete anchor edge (mm)"],["embed_depth_mm","Effective embedment (mm)"],
 ["fcu_mpa","Concrete cube strength (MPa)"],["use_shear_lug","Use shear lug",true],["lug_width_mm","Lug width (mm)"],["lug_depth_mm","Lug depth (mm)"],["lug_thick_mm","Lug thickness (mm)"],
 ["lug_transfer_axis","Lug transfer axis (x or y)","text"],["lug_grout_gap_mm","Actual lug grout gap (mm)",null],["eta_hst3_concrete","HST3 (2023) cracked or uncracked","text"],["eta_gamma_concrete","Project ETA concrete factor",null],["concrete_contact_k_kn_m3","Concrete stiffness (kN/m³)",null],["anchor_axial_k_kn_m","Anchor stiffness (kN/m)",null]]],
 ["Eurocode baseplate — optional compression component only; no anchor/weld check",["baseplate","ec3_compression"],[
 ["basis_reference","Project design basis / National Annex and material reference","text"],
 ["fck_mpa","Concrete cylinder fck (MPa)",null],["plate_fy_mpa","Plate thickness-specific fy (MPa)",null],
 ["grout_fck_mpa","Grout characteristic strength (MPa)",null],["grout_thickness_mm","Grout thickness (mm)",null],
 ["alpha_cc","Concrete αcc",null],["gamma_c","Concrete γC",null],["gamma_m0","Plate γM0",null],
 ["sqrt_ac1_ac0","Verified bearing spread √(Ac1/Ac0)",null],
 ["column_perimeter_mm","Source-verified column perimeter (mm, optional)",null]]],
 ["Optional rectangular 2D plate (legacy BS screening only)",["baseplate","flexible_plate_2d"],[
 ["elastic_modulus_mpa","Plate E (MPa)",null],["poisson_ratio","Poisson ratio",null],
 ["patch_B_mm","Actual patch B (mm)",null],["patch_L_mm","Actual patch L (mm)",null],["divisions","Mesh divisions (3–24; 16–24 recommended)",null],
 ["washer_d_mm","Washer bearing Ø (mm; blank = auto ISO)",null],
 ["solver","Solver: blank retains dense",["","dense","sparse"]],["return_fields","Return mesh fields",true]]],
 ["Project anchor design resistances (legacy BS screening only)",["baseplate","project_anchor_resistance"],[
 ["reference","Design assessment / ETA reference","text"],["individual_tension_kn","Individual tension Rd (kN)",null],["individual_shear_kn","Individual shear Rd (kN)",null],["group_tension_kn","Group tension Rd (kN)",null],["group_shear_kn","Group shear Rd (kN)",null]]],
 ["Foundation",["footing"],[
 ["mode","Foundation type",["Isolated Pads","Combined Strip"]],["B_m","Pad/strip B (m)"],["L_m","Pad L / strip overhang (m)"],["h_m","Depth (m)"],
 ["q_allow_kpa","Allowable bearing (kPa)"],["fcu_mpa","Concrete cube strength (MPa)"],["fy_mpa","Rebar yield (MPa)"],["cover_mm","Cover (mm)"],
 ["pedestal_m","Pedestal width (m)"],["pedestal_h_m","Pedestal height (m)"],["overburden_m","Overburden (m)"],["soil_gamma_kn_m3","Soil unit weight (kN/m³)"],["mu_soil","Soil friction coefficient"],["gwt_depth_m","Depth to GWT (m)",null],
 ["soil_gamma_sat_kn_m3","Saturated soil unit weight",null],["uls_dead_factor","ULS dead factor",null],["uls_water_factor","ULS water factor",null],["top_bar_x_mm","Top X bar diameter",null],["top_bar_z_mm","Top Z bar diameter",null],["top_spacing_x_mm","Top X bar spacing",null],["top_spacing_z_mm","Top Z bar spacing",null],["bar_x_mm","Bottom X bar diameter (mm)",null],["bar_z_mm","Bottom Z bar diameter (mm)",null],["spacing_x_mm","X bar spacing (mm)",null],["spacing_z_mm","Z bar spacing (mm)",null]]]
];
const get=(obj,path)=>path.reduce((v,k)=>v?.[k],obj);
const BS = "BS5950_BS8110_LEGACY";
const EC = "EUROCODE_EN1993_EN1992";
// Existing checked formula paths, not catalogue credit. In particular an ETA
// table or a 10.9 / Grade 50 reference does not qualify a solver path.
const PATHS = {
 code_basis: new Set([BS,EC]),
 grade: new Set(["S275","S355"]),
 bolt_dia: new Set(["M16","M20","M24","M30"]),
 bolt_grade: new Set(["4.6","8.8"]),
};

export function catalogueChoices(key, fallback, data, {materials,anchors}) {
 const basis = data.code_basis ?? BS;
 const source = key==="code_basis" ? materials?.bases :
   key==="grade" ? materials?.bases[basis]?.steel_grades :
   key==="bolt_dia" ? anchors?.generic_metric_bolts?.diameters_mm :
   key==="bolt_grade" ? anchors?.generic_metric_bolts?.grades : null;
 const values = source ? Object.keys(source) : fallback;
 return values.map(value => {
   const qualifiedGrade = key === "grade" && basis === EC && value === "S235" && !!source?.S235;
   const supported = (!PATHS[key] || PATHS[key].has(value) || qualifiedGrade) &&
     (key!=="grade" || PATHS.code_basis.has(basis)) &&
     (key!=="code_basis" || !source || ["ACTIVE_WITHDRAWN_LEGACY","ACTIVE_SCREENING"].includes(source[value]?.status));
   let label = String(value);
   if(key==="code_basis" && source) label = source[value].label;
   if(!supported) label += " — reference only / unavailable for this check";
   return {value,label,supported};
 });
}

function updateChoices(input,key,type,data,catalogue,value) {
 const choices = catalogueChoices(key,type,data,catalogue);
 const retained = value == null ? "" : String(value);
 if(!choices.some(x => String(x.value)===retained)) choices.unshift({
   value:retained,label:retained ? `${retained} — retained model value (not selectable)` : "Not supplied",
   supported:false
 });
 const signature = JSON.stringify(choices);
 if(input.dataset.choices!==signature) {
   input.replaceChildren(...choices.map(({value,label,supported}) => {
     const option = new Option(label,value);
     option.disabled = !supported;
     return option;
   }));
   input.dataset.choices = signature;
 }
 input.value = retained;
}

function referenceLine(catalogue,data) {
 const basis = catalogue.materials?.bases[data.code_basis ?? BS];
 const grade = basis?.steel_grades?.[data.grade];
 const bolt = catalogue.anchors?.generic_metric_bolts;
 const diameter = bolt?.diameters_mm?.[data.baseplate?.bolt_dia];
 const lines = [];
 if(basis) {
   lines.push(`${basis.label} · ${basis.status} · catalogue E ${basis.default_E_mpa} MPa, ν ${basis.poisson_ratio} (not applied)`);
   if(grade?.source) lines.push(`Steel grade source: ${grade.source}`);
   if(basis.partial_factors) lines.push("Catalogue factors (not project values): "+
     Object.entries(basis.partial_factors).map(([k,v])=>`${k} ${v}`).join(", "));
 }
 if(diameter) lines.push(`Generic ${data.baseplate.bolt_dia}: Aₜ ${diameter.At_mm2} mm², reference washer Ø ${diameter.washer_d_default_mm} mm · ${bolt.source}`);
 const product = catalogue.anchors?.product_eta_tables;
 for(const eta of Object.values(product ?? {})) {
   const size = eta.sizes[data.baseplate?.bolt_dia];
   if(size) lines.push(`${eta.reference}: catalogue hₑf ${size.hef_min_mm}–${size.hef_max_mm} mm at fcu ${eta.concrete_cube_fcu_mpa} MPa; steel Nᵣₖ ${size.N_Rk_s_kn} kN, cracked/uncracked pullout ${size.N_Rk_p_cracked_kn}/${size.N_Rk_p_uncracked_kn} kN. ${eta.notes || ""} Reference only; not an installed anchor assessment.`);
 }
 return lines.length ? lines.join("\n") : "Reference catalogues not loaded. Entered design inputs are unchanged.";
}

export function attachDesignFields(root,textarea){
 const bindings=[], catalogue={};
 const reference=document.createElement("details");
 const heading=document.createElement("summary"), notes=document.createElement("p");
 heading.textContent="Catalogue provenance and reference values";
 notes.className="hint";
 notes.style.whiteSpace="pre-line";
 reference.append(heading,notes);
 root.append(reference);
 for(const [caption,path,items] of fields){
  const group=document.createElement("fieldset"),legend=document.createElement("legend"),grid=document.createElement("div");legend.textContent=caption;grid.className="design-grid";group.append(legend,grid);
  for(const [key,name,type] of items){
   const label=document.createElement("label");label.textContent=name;let input;
   if(Array.isArray(type)){input=document.createElement("select");for(const val of type)input.append(new Option(val,val));}
   else{input=document.createElement("input");input.type=type===true?"checkbox":type==="text"?"text":"number";if(type!==true&&type!=="text")input.step="any";}
   input.id="cfg-"+[...path,key].join("-");if(type===true)label.classList.add("check");if(type===null)input.placeholder="Not supplied";
   label.append(input);grid.append(label);bindings.push({input,path,key,type});
   input.addEventListener("input",()=>{
    let obj;
    try{obj=JSON.parse(textarea.value);}catch{textarea.reportValidity();return;}
    if(Array.isArray(type) && input.selectedOptions[0]?.disabled) return;
    const val=type===true?input.checked:Array.isArray(type)&&typeof type[0]==="string"||type==="text"?input.value:input.value===""?null:Number(input.value);
    let scope=obj;for(const p of path){if(!scope[p]||typeof scope[p]!=="object")scope[p]={};scope=scope[p];}
    if(val===null&&type===null)delete scope[key];else if(val===""&&(type==="text"||path.includes("flexible_plate_2d")))delete scope[key];else scope[key]=val;
    if(path.includes("project_anchor_resistance")&&Object.keys(scope).length===0)delete obj.baseplate.project_anchor_resistance;
    if(path.includes("flexible_plate_2d")&&Object.keys(scope).length===0)delete obj.baseplate.flexible_plate_2d;
   if(path.includes("ec3_compression")&&Object.keys(scope).length===0)delete obj.baseplate.ec3_compression;
    textarea.value=JSON.stringify(obj,null,2);textarea.dispatchEvent(new Event("input",{bubbles:true}));
   });
  }root.append(group);
 }
 function sync(){
  let data;
  try{data=JSON.parse(textarea.value);textarea.setCustomValidity("");}catch{textarea.setCustomValidity("Invalid design JSON");return;}
  notes.textContent=referenceLine(catalogue,data);
  for(const {input,path,key,type} of bindings){
   const value=get(data,[...path,key]);
   if(Array.isArray(type))updateChoices(input,key,type,data,catalogue,value??(key==="code_basis"?BS:""));
   else if(type===true)input.checked=Boolean(value);
   else if(input!==document.activeElement)input.value=value??"";
   const isEC=data.code_basis==="EUROCODE_EN1993_EN1992";
   const legacyOnly=path.includes("footing")||path.includes("project_anchor_resistance")||path.includes("flexible_plate_2d")||
     (path.length===1&&path[0]==="baseplate"&&!["plate_B_mm","plate_L_mm","plate_t_mm"].includes(key));
   input.disabled=(path.includes("ec3_compression")&&!isEC)||(legacyOnly&&isEC);
   if(path.includes("ec3_compression")||path.includes("project_anchor_resistance")||path.includes("flexible_plate_2d")||path.includes("footing")) {
     input.closest("fieldset").hidden=input.disabled;
   }
  }
 }
 sync.setCatalogue = parts => { Object.assign(catalogue,parts); sync(); };
 textarea.addEventListener("input",sync);sync();return sync;
}


// Presentation only: the canonical profile remains unchanged and unknown
// values are not silently interpreted as a supported check.
export function codeBasisDisplay(basis,workspace="workbench"){
 if(basis===BS)return "BS 5950 / BS 8110 · legacy screening";
 if(basis===EC)return "EN 1993 / EN 1992 · scoped screening";
 if(basis==="AISC360_ASCE7_ACI318")return workspace==="workbench"?"AISC 360-22 / ASCE 7-22 / ACI 318-19 · preview":"US profile · unavailable in Single Support";
 if(basis==="AISC360_ACI318_GULF")return "US/Gulf reference profile · not evaluated";
 return basis?String(basis)+" · unverified profile":"No code basis declared";
}
