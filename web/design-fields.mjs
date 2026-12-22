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
export function attachDesignFields(root,textarea){
 const bindings=[];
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
  for(const {input,path,key,type} of bindings){
   const value=get(data,[...path,key]);
   if(type===true)input.checked=Boolean(value);else if(input!==document.activeElement)input.value=value??(key==="code_basis"?"BS5950_BS8110_LEGACY":"");
   const isEC=data.code_basis==="EUROCODE_EN1993_EN1992";
   const legacyOnly=path.includes("footing")||path.includes("project_anchor_resistance")||path.includes("flexible_plate_2d")||
     (path.length===1&&path[0]==="baseplate"&&!["plate_B_mm","plate_L_mm","plate_t_mm"].includes(key));
   input.disabled=(path.includes("ec3_compression")&&!isEC)||(legacyOnly&&isEC);
   if(path.includes("ec3_compression")||path.includes("project_anchor_resistance")||path.includes("flexible_plate_2d")||path.includes("footing")) {
     input.closest("fieldset").hidden=input.disabled;
   }
  }
 }
 textarea.addEventListener("input",sync);sync();return sync;
}
