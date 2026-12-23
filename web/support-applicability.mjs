import {evaluateLocalStrip,validStripForceKey} from "./support-local-strip.mjs";
// Context and optional local geometry screens. Never supplies solver inputs or resistance.
const missing=v=>v==null||(typeof v==="string"&&v.trim()==="");
const finite=v=>typeof v==="number"&&Number.isFinite(v);
const result=(status,message,extra={})=>({status,message,...extra});
const signed=n=>Object.is(n,-0)?0:n;
function minimum(value,inputs,quantity,extra={}){
 const known={...extra,value_mm:signed(value),quantity};
 if(missing(inputs.minimum_mm)||missing(inputs.source))return result("CALCULATED","Geometry only. Enter an applicable minimum and its source to compare.",known);
 if(!finite(inputs.minimum_mm)||inputs.minimum_mm<0||typeof inputs.source!=="string"||inputs.source.trim().length>240)return result("INVALID","Minimum must be a nonnegative number with a source of at most 240 characters.",known);
 const basis={...known,minimum_mm:inputs.minimum_mm,source:inputs.source.trim(),margin_mm:signed(value-inputs.minimum_mm)};
 return value>=inputs.minimum_mm?result("MEETS_ENTERED_MINIMUM","Meets the entered geometric minimum only.",basis):result("BELOW_ENTERED_MINIMUM","Below the entered geometric minimum.",basis);
}
const DIMENSIONS=new Set(["H_mm","L_mm","O_mm","S_mm"]);
export function evaluateSupportCriterion(kind,inputs={},context={}){
 if(kind==="plate_strip")return evaluateLocalStrip(inputs,context);
 if(kind==="shape_dimension"){
  const key=inputs.dimension;
  if(!DIMENSIONS.has(key)||!context.shape?.parameters?.some(p=>p.id===key))return result("NOT_EVALUATED","Choose a dimension used by this shape.");
  const value=context.dimensions?.[key];
  if(!finite(value)||value<=0)return result("NOT_EVALUATED","Enter the actual dimension in the quick-shape form.");
  const quantity=key.split("_")[0];
  if(missing(inputs.limit_mm)||missing(inputs.source)||missing(inputs.direction))return result("CALCULATED","Actual shape dimension only. Select minimum or maximum and enter the limit and its source to compare.",{quantity,value_mm:value});
  if(!finite(inputs.limit_mm)||inputs.limit_mm<0||!["minimum","maximum"].includes(inputs.direction)||typeof inputs.source!=="string"||inputs.source.trim().length>240)return result("INVALID","Enter a nonnegative limit, direction, and source of at most 240 characters.",{quantity,value_mm:value});
  const lower=inputs.direction==="minimum",margin=signed(lower?value-inputs.limit_mm:inputs.limit_mm-value);
  const extra={quantity,value_mm:value,limit_mm:inputs.limit_mm,direction:inputs.direction,source:inputs.source.trim(),margin_mm:margin};
  if(margin>=0)return result("MEETS_ENTERED_LIMIT","Meets the entered dimensional limit only.",extra);
  return result(lower?"BELOW_ENTERED_MINIMUM":"ABOVE_ENTERED_MAXIMUM",lower?"Below the entered dimensional minimum.":"Above the entered dimensional maximum.",extra);
 }
 if(kind==="local_details"){
  const values=[inputs.weld_throat_mm,inputs.weld_length_mm,inputs.plate_thickness_mm].filter(v=>!missing(v));
  if(values.some(v=>!finite(v)||v<=0))return result("INVALID","Entered weld and plate dimensions must be positive.");
  return result("NOT_EVALUATED",values.length?"Details recorded only; weld and plate resistance are not evaluated.":"Optional records only; no weld or plate resistance calculation.");
 }
 if(kind==="clearance"){
  const {available_mm,occupied_mm}=inputs;
  if([available_mm,occupied_mm].some(missing))return result("NOT_EVALUATED","Enter the available opening and the occupied envelope measured along the same line.");
  if(!finite(available_mm)||available_mm<=0||!finite(occupied_mm)||occupied_mm<0)return result("INVALID","Opening must be positive and occupied envelope nonnegative.");
  const value=available_mm-occupied_mm;
  if(value<0)return result("GEOMETRIC_CONFLICT","The entered occupied envelope exceeds the opening.",{value_mm:value,quantity:"Residual clearance"});
  return minimum(value,inputs,"Residual clearance");
 }
 if(kind==="plate_ligament"){
  const {plate_width_mm:B,plate_length_mm:L,hole_diameter_mm:D,hole_x_mm:x,hole_y_mm:y}=inputs;
  if([B,L,D,x,y].some(missing))return result("NOT_EVALUATED","Enter the plate, hole and signed centre offsets to calculate the smallest ligament.");
  if(![B,L,D,x,y].every(finite)||B<=0||L<=0||D<=0)return result("INVALID","Plate dimensions and hole diameter must be positive; centre offsets may be signed.");
  const r=D/2;
  const edge_ligaments_mm={"−x":B/2+x-r,"+x":B/2-x-r,"−y":L/2+y-r,"+y":L/2-y-r};
  const entries=Object.entries(edge_ligaments_mm);
  if(!entries.every(([,v])=>Number.isFinite(v)))return result("INVALID","Dimensions exceed the supported numeric range.");
  const value=Math.min(...entries.map(([,v])=>v));
  const extra={edge_ligaments_mm,controlling_edges:entries.filter(([,v])=>v===value).map(([id])=>id)};
  if(value<0)return result("GEOMETRIC_CONFLICT","The circular hole crosses a rectangular plate edge.",{...extra,value_mm:value,quantity:"Minimum free-edge ligament"});
  return minimum(value,inputs,"Minimum free-edge ligament",extra);
 }
 return result("NOT_EVALUATED","No implemented local geometry screen for this detail.");
}
const HOST={floor_post:"Floor host: verify actual bearing, anchors and supporting concrete/steel.",wall_bracket:"Wall host: verify actual bracket connection, wall and supporting substrate.",overhead_hanger:"Overhead host: verify actual suspension, attachment and load path."};
export function describeSupportApplicability(shape){
 if(!shape?.id||!Array.isArray(shape.hosts)||!Array.isArray(shape.members))return [];
 const rows=[...new Set(shape.hosts.map(h=>h.orientation))].map(o=>HOST[o]||"Host detail not evaluated.");
 if(shape.members.some(m=>m.role==="brace"))rows.push("Brace present: verify its connection and effective restraint; geometry gives no restraint credit.");
 if(shape.members.some(m=>m.cantilever))rows.push("Cantilever or overhang present: verify its actual local connection and service clearance.");
 rows.push("Local welds, bolt/anchor resistance, plate contact, prying, bearing and host capacity are not evaluated here. Optional one-way strip stress is separate.");
 return rows;
}
const FIELDS={
 shape_dimension:[["dimension","Quick-shape dimension"],["direction","Criterion direction"],["limit_mm","Project-specific limit"],["source","Source and criterion reference"]],
 local_details:[["weld_throat_mm","Actual weld throat"],["weld_length_mm","Actual weld length"],["plate_thickness_mm","Actual plate thickness"]],
 clearance:[["available_mm","Available opening"],["occupied_mm","Occupied envelope"]],
 plate_strip:[["thickness_role","Thickness from exact section role (optional)"],["thickness_property","Section thickness property"],["strip_thickness_mm","Manual actual strip thickness"],["force_ref","Force from actual case/load component (optional)"],["strip_force_kn","Manual signed strip-normal force"],["strip_width_mm","Effective strip width"],["strip_lever_mm","Load lever from support face"],["strip_allowable_mpa","Applicable allowable bending stress"],["source","Source and criterion reference"]],
 plate_ligament:[["plate_width_mm","Plate width along x"],["plate_length_mm","Plate length along y"],["hole_diameter_mm","Hole diameter"],["hole_x_mm","Hole centre x from plate centre"],["hole_y_mm","Hole centre y from plate centre"]],
};
const TITLES={shape_dimension:"Quick-shape dimensional limit",local_details:"Weld and plate details (record only)",clearance:"Clearance fit",plate_ligament:"Circular hole in rectangular plate",plate_strip:"Local flange / plate strip bending"};
const STATUS={ABOVE_ENTERED_MAXIMUM:"Above entered maximum",MEETS_ENTERED_LIMIT:"Meets entered limit",NOT_EVALUATED:"Not evaluated",CALCULATED:"Calculated only",INVALID:"Invalid inputs",MEETS_ENTERED_MINIMUM:"Meets entered minimum",BELOW_ENTERED_MINIMUM:"Below entered minimum",GEOMETRIC_CONFLICT:"Geometric conflict"};
const pairs=kind=>FIELDS[kind].concat(["clearance","plate_ligament"].includes(kind)?[["minimum_mm","Project-specific minimum for this exact metric"],["source","Source and criterion reference"]]:[]);
const choices={dimension:DIMENSIONS,direction:new Set(["minimum","maximum"]),thickness_role:new Set(["post","beam","brace"]),thickness_property:new Set(["t","T"]),force_ref:{has:validStripForceKey}};
export function sanitizeSupportApplicabilitySnapshot(raw){
 const out={};
 for(const kind of Object.keys(FIELDS)){
  const item=raw&&Object.hasOwn(raw,kind)?raw[kind]:null;
  if(!item||typeof item!=="object"||Array.isArray(item))continue;
  const fields={};
  for(const [id] of pairs(kind)){
   if(!Object.hasOwn(item,id))continue;
   const v=item[id];
   if(id==="source"){
    if(typeof v==="string"&&v.trim())fields[id]=v.trim().slice(0,240);
   }else if(choices[id]){
    if(choices[id].has(v))fields[id]=v;
   }else if(finite(v)){fields[id]=signed(v);}
  }
  if(Object.keys(fields).length)out[kind]=fields;
 }
 return out;
}
export function evaluateSupportApplicability(shape,params,snapshot,mappedContext={}){
 const input=sanitizeSupportApplicabilitySnapshot(snapshot);
 return {
  contextNotes:describeSupportApplicability(shape),
  checks:Object.fromEntries(Object.keys(FIELDS).map(kind=>[kind,{
   basis:kind==="shape_dimension"?"quick-shape centreline input":kind==="local_details"?"entered record only":kind==="plate_strip"?"explicit one-way elastic strip; no contact or prying":"entered local geometry",
   ...evaluateSupportCriterion(kind,input[kind],{...mappedContext,shape,dimensions:params}),
  }])),
 };
}
export function mountSupportApplicability(host){
 const doc=host.ownerDocument,make=(tag,text)=>{const n=doc.createElement(tag);if(text)n.textContent=text;return n;};
 const box=make("details"),summary=make("summary","Applicability & local checks (optional)"),context=make("ul");
 box.append(summary,make("p","Optional local geometry and one-way elastic strip stress. No load, section resistance or solver settings change. Entries are never required to create a support."),context);
 const controllers=new Map();
 let shapeId,activeShape,dimensions={},mappedContext={};
 const addOptions=(input,entries)=>{
  input.replaceChildren();
  for(const [v,label] of [["","Select…"],...entries]){
   const option=make("option",label);option.value=v;input.append(option);
  }
 };
 for(const kind of Object.keys(FIELDS)){
  const area=make("details"),heading=make("summary",TITLES[kind]),fields=new Map(),out=make("p");
  out.setAttribute("role","status");
  area.append(heading);
  if(kind==="plate_ligament"||kind==="clearance")area.append(make("p",kind==="plate_ligament"?"Centre offsets are signed in plate axes. This is a clear ligament, not hole-centre edge distance or code resistance.":"Use the same direction, datum and envelope basis for both measurements."));
  if(kind==="plate_strip")area.append(make("p","Choose actual strip thickness and signed transverse force from a section role/raw load case, or enter explicit physical values. This does not adopt FE reactions or load combinations. Effective width and lever are actual inputs, never inferred. Only one-way elastic stress is checked."));
  const values=()=>Object.fromEntries([...fields].map(([id,input])=>[id,(id==="source"||choices[id])?input.value:input.validity.badInput?NaN:input.value===""?null:input.valueAsNumber]));
  const refresh=()=>{
   if(kind==="plate_strip"){
    fields.get("strip_thickness_mm").disabled=Boolean(fields.get("thickness_role").value);
    fields.get("thickness_property").disabled=!fields.get("thickness_role").value;
    fields.get("strip_force_kn").disabled=Boolean(fields.get("force_ref").value);
   }
   const r=evaluateSupportCriterion(kind,values(),{...mappedContext,shape:activeShape,dimensions});
   out.textContent=STATUS[r.status]+": "+r.message+(r.value_mm===undefined?"":" "+r.quantity+": "+Number(r.value_mm.toPrecision(8))+" mm.")+(r.stress_mpa===undefined?"":" Stress: "+Number(r.stress_mpa.toPrecision(7))+" MPa; thickness "+Number(r.thickness_mm.toPrecision(7))+" mm ("+r.thickness_basis+"); force "+Number(r.force_kn.toPrecision(7))+" kN ("+r.force_basis+")."+(r.ur===undefined?"":" UR "+Number(r.ur.toPrecision(7))+"."))+(r.controlling_edges?" Controlling edges: "+r.controlling_edges.join(", ")+".":"");
  };
  for(const [id,label] of pairs(kind)){
   const fieldLabel=label+(id==="source"||choices[id]?"":id==="strip_force_kn"?" (kN)":id==="strip_allowable_mpa"?" (MPa)":" (mm)");
   const wrap=make("label",fieldLabel);
   const input=make(choices[id]?"select":"input");
   input.setAttribute("aria-label",fieldLabel);
   if(choices[id]){
    addOptions(input,id==="direction"?[["minimum","Minimum"],["maximum","Maximum"]]:id==="thickness_property"?[["T","Flange thickness T"],["t","Web / wall thickness t"]]:[]);
   }else if(id==="source"){
    input.type="text";input.maxLength=240;
   }else{
    input.type="number";input.step="any";
   }
   input.autocomplete="off";
   input.addEventListener("input",refresh);
   wrap.append(input);area.append(wrap);fields.set(id,input);
  }
  area.append(out);box.append(area);refresh();
  controllers.set(kind,{fields,values,refresh});
 }
 host.replaceChildren(box);
 const restore=raw=>{
  const snapshot=sanitizeSupportApplicabilitySnapshot(raw);
  for(const [kind,{fields,refresh}] of controllers){
   for(const [id,input] of fields){
    const value=snapshot[kind]?.[id]??"";
    if(value&&["thickness_role","force_ref"].includes(id)&&!Array.from(input.options).some(x=>x.value===value))input.append(new Option("Saved mapping (unavailable)",value));
    input.value=value;
   }
   refresh();
  }
 };
 return {
  setShape(shape,actualDimensions={},mapped={}){
   activeShape=shape;dimensions=actualDimensions??{};mappedContext=mapped??{};
   const strip=controllers.get("plate_strip"),role=strip.fields.get("thickness_role"),force=strip.fields.get("force_ref");
   const rolePrior=role.value,forcePrior=force.value;
   addOptions(role,(shape?.sectionRoles??[]).map(x=>[x.id,x.label+(mappedContext.sectionByRole?.[x.id]?.name?" · "+mappedContext.sectionByRole[x.id].name:" · unavailable")]));
   addOptions(force,(mappedContext.forceOptions??[]).map(x=>[x.key,x.label]));
   // Retain unresolved saved identities, rather than silently falling back to manual values.
   if(rolePrior&&!Array.from(role.options).some(x=>x.value===rolePrior))role.append(new Option(rolePrior+" (unavailable)",rolePrior));
   if(forcePrior&&!Array.from(force.options).some(x=>x.value===forcePrior))force.append(new Option("Saved component (unavailable)",forcePrior));
   role.value=rolePrior;force.value=forcePrior;
   if(shapeId!==shape?.id){
    shapeId=shape?.id;
    const field=controllers.get("shape_dimension").fields.get("dimension");
    addOptions(field,(shape?.parameters??[]).filter(p=>DIMENSIONS.has(p.id)).map(p=>[p.id,p.label]));
    restore({});
   }
   context.replaceChildren(...describeSupportApplicability(shape).map(line=>make("li",line)));
   for(const {refresh} of controllers.values())refresh();
  },
  getSnapshot(){return sanitizeSupportApplicabilitySnapshot(Object.fromEntries([...controllers].map(([kind,c])=>[kind,c.values()])));},
  restore,
 };
}
