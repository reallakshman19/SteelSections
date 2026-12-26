// Single native joint planner shared by the individual editor and reviewed group.
// Capacity and solver evaluation remain in the original engineering worker.
import {parsePlateOutline,validateEffectiveGeometry} from "./workbench-connection-detail.mjs";
const usTypes=["us_longitudinal_fillet","us_single_bearing_bolt","us_eccentric_bearing_group","us_eccentric_fillet_group"];
export const usJointType=type=>usTypes.includes(type);
export const geometryType=type=>["us_longitudinal_fillet","us_eccentric_fillet_group"].includes(type)?"weld":["us_single_bearing_bolt","us_eccentric_bearing_group"].includes(type)?"bolt":type;
export const jointParams=(type,code)=>type==="us_eccentric_bearing_group"?[["diameter_mm","Bolt diameter mm (19.05 only)"],["ply1_t","Ply 1 thickness mm"],["ply1_fu","Ply 1 Fu MPa"],["ply2_t","Ply 2 thickness mm"],["ply2_fu","Ply 2 Fu MPa"],["ply2_umin","Ply 2 u min mm"],["ply2_umax","Ply 2 u max mm"],["ply2_vmin","Ply 2 v min mm"],["ply2_vmax","Ply 2 v max mm"]]:type==="us_eccentric_fillet_group"?[["leg_mm","Fillet leg mm"],["plate_thickness_mm","Thinnest plate mm"],["edge_plate_mm","Welded edge plate mm"],["electrode_mpa","Electrode FEXX MPa"]]:type==="us_longitudinal_fillet"?[["leg_mm","Fillet leg mm"],["plate_thickness_mm","Thinnest plate mm"],["edge_plate_mm","Welded edge plate mm"],["plate_fu_mpa","Common connected plate Fu MPa"],["electrode_mpa","Electrode FEXX MPa"]]:
    type==="us_single_bearing_bolt"?[["diameter_mm","Bolt nominal diameter mm (3/4 in = 19.05)"]]:type==="bolt"?[["shear_capacity_kn","Bolt shear resistance kN"],["tension_capacity_kn","Bolt tension resistance kN"]]:
    type==="weld"?[["throat_mm","Effective throat mm"],...(code==="EUROCODE_EN1993_EN1992"?[["fu_mpa","Weaker part fu MPa"],["beta_w","Beta w"],["gamma_m2","Gamma M2"]]:[["allowable_mpa","Project weld stress MPa"]])]:[];
const parse=(s,n)=>{
  const a=(typeof s==="string"?s.split(","):s);
  if(!Array.isArray(a)||a.length!==n||a.some(v=>v==null||typeof v==="boolean"||typeof v==="string"&&!v.trim()||!Number.isFinite(Number(v))))throw Error("Enter "+n+" finite comma-separated numbers per row.");
  return a.map(Number);
};
/** Read-only until the caller commits the returned model. Catalog context is
 * reobtained using the existing sourced section digest and incident members. */
export async function planJointConnection(model,input,{loadBearingCatalog,bearingContext,isCurrent=()=>true}={}){
  const {memberId,end,type,plane,reference,offset,geometry,outlineValues,plateReference,parameters,bearing,confirmed,requiresConfirmation=true}=input;
  if(!isCurrent())throw Error("Model changed while preparing connection context.");
  const matches=model.members.filter(m=>m.id===memberId);
  if(matches.length!==1||!["i","j"].includes(end))throw Error("Select a valid member.");
  const m=matches[0],port=end==="i"?m.ni_port:m.nj_port;
  if(model.supports.some(s=>s.port_id===port)||model.members.filter(v=>v.ni_port===port||v.nj_port===port).length<2)
    throw Error("Select a non-baseplate internal joint.");
  const ref=typeof reference==="string"?reference.trim():"";
  if(!["weld","bolt",...usTypes].includes(type)||!["x","y","z"].includes(plane)||!ref)throw Error("Specify type, plane and resistance reference.");
  if(usJointType(type)!==(model.code_basis==="AISC360_ASCE7_ACI318"))throw Error("Select a connection check matching the current code profile.");
  const prior=(model.design_opts?.joint_connection_checks??[]).find(s=>s?.member_id===m.id&&s?.end===end);
  if((requiresConfirmation||prior?.reconfirm_required)&&!confirmed)throw Error("Review and confirm the actual effective geometry and face datum before applying.");
  const off=parse(offset,3),outline=parsePlateOutline(outlineValues,plateReference),gt=geometryType(type);
  const rawRows=typeof geometry==="string"?geometry.trim().split(/\r?\n/):geometry;
  if(!Array.isArray(rawRows))throw Error("Enter actual effective geometry rows.");
  const rows=validateEffectiveGeometry(rawRows.map(v=>parse(v,gt==="weld"?4:2)),gt,outline);
  const axis=[m.xj_m-m.xi_m,m.yj_m-m.yi_m,m.zj_m-m.zi_m],len=Math.hypot(...axis);
  if(!len||!Number.isFinite(len))throw Error("Invalid member axis.");
  const spec={member_id:m.id,end,port_id:port,section:m.section,axis_xyz:axis.map(v=>v/len),rotation_deg:Number(m.rotation_deg||0),
    rotated_90:Boolean(m.rotated_90),code_basis:model.code_basis,type,plane,reference:ref,offset_nuv_mm:off};
  spec[gt==="weld"?"segments_uv_mm":"bolts_uv_mm"]=rows;
  if(outline){spec.detail_plate_bounds_uv_mm=outline.bounds;spec.detail_plate_reference=outline.reference;}
  for(const [key] of jointParams(type,model.code_basis)){
    const raw=parameters?.[key],v=Number(raw),present=raw!==undefined&&raw!==null&&typeof raw!=="boolean"&&!(typeof raw==="string"&&!raw.trim());
    if(/^ply2_[uv](min|max)$/.test(key)){
      if(!present||!Number.isFinite(v))throw Error("Explicit finite signed plate boundary coordinates required.");
    }else if(!present||!Number.isFinite(v)||v<=0)throw Error("All declared resistance values must be positive.");
    spec[key]=v;
  }
  const context=async(message)=>{
    if(typeof loadBearingCatalog!=="function"||typeof bearingContext!=="function")throw Error(message);
    await loadBearingCatalog();
    if(!isCurrent())throw Error("Model changed while checking the catalogue; review and apply again.");
    const ctx=bearingContext(model,port);
    if(!ctx?.sections_sha256)throw Error(message);
    return ctx;
  };
  if(usJointType(type)){
    if(!confirmed)throw Error("Confirm the declared force path, actual coordinates, material and detailing basis.");
    if(type==="us_eccentric_bearing_group"||type==="us_eccentric_fillet_group"){
      if(!outline)throw Error("Enter an actual physical plate rectangle and drawing reference.");
      spec.sole_planar_path=true;spec.dimensional_basis="US_CUSTOMARY";
      if(type==="us_eccentric_bearing_group"){
        Object.assign(spec,{group:"120",threads:"N",shear_planes:1,hole_type:"STANDARD",firm_contact:true,service_deformation_considered:true,
          plate_plies:[{reference:outline.reference,bounds_uv_mm:outline.bounds,thickness_mm:spec.ply1_t,fu_mpa:spec.ply1_fu},{reference:ref,bounds_uv_mm:[spec.ply2_umin,spec.ply2_umax,spec.ply2_vmin,spec.ply2_vmax],thickness_mm:spec.ply2_t,fu_mpa:spec.ply2_fu}]});
        for(const k of Object.keys(spec))if(/^ply[12]_/.test(k))delete spec[k];
      }
    }else{spec.sole_concentric_path=true;
      if(type==="us_longitudinal_fillet")spec.dimensional_basis="US_CUSTOMARY";
      else Object.assign(spec,{group:"120",threads:"N",shear_planes:1});}
    spec.connection_context=await context("Connection context unavailable.");
  }
  if(type==="bolt"&&String(bearing??"").trim()){
    spec.bearing_parts=String(bearing).trim().split(/\r?\n/).map(row=>{
      const [name,...vals]=row.split(",").map(x=>x.trim());
      if(!name||vals.length!==4||vals.some(x=>x!==""&&(!Number.isFinite(Number(x))||Number(x)<=0)))throw Error("Bearing row needs part name and four signed capacity fields (positive or blank).");
      return {name,...Object.fromEntries(["u_pos","u_neg","v_pos","v_neg"].map((k,i)=>[k,vals[i]===""?null:Number(vals[i])]))};
    });
    if(new Set(spec.bearing_parts.map(x=>x.name)).size!==spec.bearing_parts.length)throw Error("Bearing part names must be distinct.");
    spec.bearing_context=await context("Connected-part bearing context unavailable; review the joint port.");
  }
  if(prior?.reconfirm_required&&!spec.connection_context)spec.connection_context=await context("Connection context unavailable.");
  if(!isCurrent())throw Error("Model changed during connection review.");
  const copy=structuredClone(model);copy.design_opts||={};
  copy.design_opts.joint_connection_checks=[...(Array.isArray(copy.design_opts.joint_connection_checks)?copy.design_opts.joint_connection_checks:[]).filter(s=>s?.member_id!==m.id||s?.end!==end),spec];
  return {model:copy,spec,prior};
}
