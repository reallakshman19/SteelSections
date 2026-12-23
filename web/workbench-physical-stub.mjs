/** Exact first-order root load condensation for one independent free-ended stub.
 * No finite element, spring, MPC, artificial stiffness, mass or restraint is added.
 */
import { globalInterfaceLoad } from "./workbench-attachment.mjs";

export const PHYSICAL_STUB_BASIS="First-order equivalent loads only. The offset arm is idealised rigid and massless. Local values are raw-case elastic bending/axial components relative to the base, not absolute motion or a weld, face or stability check. Stub self-weight, shear/warping deflection, dynamics and second-order behaviour are excluded.";
const AXES={"+X":[1,0,0],"-X":[-1,0,0],"+Y":[0,1,0],"-Y":[0,-1,0],"+Z":[0,0,1],"-Z":[0,0,-1]};
const ACTIONS=["FX","FY","FZ","MX","MY","MZ"];
const BASIS="free_stub_first_order_condensation_v1";
const dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0);
const cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const add=(a,b)=>a.map((x,i)=>x+b[i]);
const sub=(a,b)=>a.map((x,i)=>x-b[i]);
const times=(s,a)=>a.map(x=>s*x);
const mmToM=a=>times(.001,a);
const fin3=a=>Array.isArray(a)&&a.length===3&&a.every(Number.isFinite);
const pos=x=>Number.isFinite(x)&&x>0;
const xyz=(m,e)=>["x","y","z"].map(axis=>m[axis+e+"_m"]);
const tol=1e-6;

export function previewPhysicalStub(model,opts) {
  if(model?.schema!=="steel-sections/workbench-v2")throw Error("Expected workbench-v2 model");
  const {hostId,stationMm,faceMode,facePointMm,axis,majorAxis,heightMm,section,sections,loadId,actionsByCase,
    tipPointMm,selfWeightMode}=opts??{};
  if(selfWeightMode!=="excluded")throw Error("Confirm that stub self-weight is excluded; any separate prescribed loads must be entered explicitly");
  if(!Object.hasOwn(AXES,axis)||!Object.hasOwn(AXES,majorAxis))throw Error("Choose explicit signed stub and major bending axes");
  const u=AXES[axis],v=AXES[majorAxis],w=cross(u,v);
  if(dot(u,v)!==0)throw Error("Major bending axis must be perpendicular to the stub centreline");
  if(!Number.isFinite(heightMm)||heightMm<20)throw Error("Enter physical base-to-tip height of at least 20 mm");
  const L=heightMm/1000;
  if(!Array.isArray(sections))throw Error("Load the exact section catalogue first");
  const rows=sections.filter(r=>r.name===section);
  if(rows.length!==1)throw Error("Choose one exact catalogue section, including its mass designation");
  const sec=rows[0];
  if(sec.elastic_reference_only)throw Error("Elastic-reference section permits frame analysis only; use an explicitly qualified stub section.");
  if(model.custom_sections?.some(r=>r?.name===section)||sec.custom||sec.case_custom)throw Error("A model-embedded or custom stub section is outside the sourced physical stub screening.");
  if(!["UC","UB","EA","RHS","SHS","CHS"].includes(sec.section_type)||
      !["A","Ixx","Iyy","Zxx","Zyy","mass_kg_m"].every(k=>pos(sec[k]))||
      !String(sec.source??"").trim())throw Error("Local screening requires a source-bound principal section catalogue record");
  if(sec.section_type==="EA"&&!String(sec.source).toLowerCase().includes("principal axes"))
    throw Error("EA screening requires source confirmation of its principal-axis properties");
  if(typeof loadId!=="string"||!loadId.trim()||loadId.trim()!==loadId)throw Error("Provide an explicit unique load ID");
  if(model.interface_loads.some(l=>l.id===loadId)||Object.hasOwn(model.metadata?.physical_stubs??{},loadId))
    throw Error("Load ID already exists; no replacement or duplicate is permitted");
  if(!actionsByCase||typeof actionsByCase!=="object"||Array.isArray(actionsByCase)||!Object.keys(actionsByCase).length)
    throw Error("Enter signed raw actions for at least one load case");
  if(Object.entries(actionsByCase).some(([key,a])=>!key.trim()||!a||typeof a!=="object"||
      Array.isArray(a)||!Object.keys(a).length||Object.entries(a).some(([key,x])=>!ACTIONS.includes(key)||!Number.isFinite(x))))
    throw Error("Raw case data requires finite signed global Fx, Fy, Fz, Mx, My and Mz");
  const hosts=model.members.filter(m=>m.id===hostId);
  if(hosts.length!==1)throw Error("Choose one analytical host member");
  const host=hosts[0],a=xyz(host,"i"),b=xyz(host,"j"),chord=sub(b,a),span=Math.hypot(...chord);
  if(sections.some(r=>r?.name===host.section&&r.elastic_reference_only))throw Error("Elastic-reference host local face not qualified; use the centreline load workflow.");
  if(model.custom_sections?.some(r=>r?.name===host.section))throw Error("A model-embedded host section cannot establish a sourced physical face datum.");
  if(!fin3(a)||!fin3(b)||!Number.isFinite(span)||span<=tol)throw Error("Host geometry is invalid");
  for(const [p,coords] of [[host.ni_port,a],[host.nj_port,b]]){
    const ends=model.joint_ports.filter(port=>port.id===p);
    if(ends.length!==1||!fin3(ends[0].xyz_m)||Math.hypot(...sub(coords,ends[0].xyz_m))>tol)
      throw Error("Host endpoints must match declared analytical ports");
  }
  if(host.pinned)throw Error("Pin-ended host idealisation is outside physical stub screening");
  if(!Number.isFinite(stationMm)||stationMm/1000<=tol||span-stationMm/1000<=tol)
    throw Error("Select an explicit interior station, measured in mm from the host i-end");
  const ratio=(stationMm/1000)/span, root=add(a,times(ratio,chord));
  const h=sections.filter(r=>r.name===host.section);
  let base, face_source;
  if(faceMode==="top_flange_center"){
    if(h.length!==1||!["UC","UB"].includes(h[0].section_type)||!pos(h[0].D)||!h[0].source||
        Math.abs(chord[1])>tol||host.rotated_90||!Number.isFinite(host.rotation_deg??0)||
        Math.abs((host.rotation_deg??0)%180)>1e-8||axis!=="+Y")
      throw Error("Automatic top flange datum needs a horizontal unrotated UC/UB and an upward stub; use explicitly measured face coordinates instead");
    base=add(root,[0,h[0].D/2,0]);
    face_source={mode:faceMode,section:host.section,depth_m:h[0].D,source:h[0].source,source_line:h[0].source_line??""};
  } else if(faceMode==="explicit"&&fin3(facePointMm)){
    base=mmToM(facePointMm);
    const offset=sub(base,root);
    if(h.length!==1||!pos(h[0].D)||!pos(h[0].B)||Math.abs(dot(offset,chord)/span)>tol||
        Math.hypot(...offset)>Math.hypot(h[0].D,h[0].B)/2+tol)
      throw Error("Measured base must be in the selected host cross-section plane, within the host section envelope");
    face_source={mode:faceMode,description:"Explicit physical base location, not inferred from section shape"};
  } else throw Error("Choose a verified top-flange datum or enter three measured global face coordinates in mm");
  const tip=add(base,times(L,u));
  const apply=tipPointMm===undefined?tip:fin3(tipPointMm)?mmToM(tipPointMm):null;
  if(fin3(apply)&&tipPointMm!==undefined){
    const lever=sub(apply,tip);
    if(!pos(sec.D)||!pos(sec.B)||Math.abs(dot(lever,u))>tol||Math.hypot(...lever)>Math.hypot(sec.D,sec.B)/2+tol)
      throw Error("Physical force point must be in the stub end cross-section plane, within its section envelope");
  }
  const E=model.analysis?.elastic_modulus_mpa*1000;
  if(!pos(E)||!fin3(base)||!fin3(tip)||!fin3(apply))throw Error("Finite geometric points and explicit model elastic modulus are required");
  const load=globalInterfaceLoad(model,{id:loadId,label:"Physical stub · "+section,target_type:"member",target_id:hostId,
    xyz_m:root,station_ratio:ratio,interface_kind:"shoe",actions_by_case:actionsByCase},times(1000,apply));
  const byCase=Object.fromEntries(Object.entries(actionsByCase).map(([caseName,actions])=>{
    const f=ACTIONS.slice(0,3).map(k=>actions[k]??0);
    const m=ACTIONS.slice(3).map(k=>actions[k]??0);
    const tipMoment=add(m,cross(sub(apply,tip),f));
    const baseMoment=add(m,cross(sub(apply,base),f));
    const hostMoment=add(m,cross(load.eccentricity_xyz_m,f));
    const fu=dot(f,u),fv=dot(f,v),fw=dot(f,w),mv=dot(tipMoment,v),mw=dot(tipMoment,w);
    const du=fu*L/(E*sec.A);
    const dv=fv*L**3/(3*E*sec.Iyy)+mw*L**2/(2*E*sec.Iyy);
    const dw=fw*L**3/(3*E*sec.Ixx)-mv*L**2/(2*E*sec.Ixx);
    const stresses=[fu/sec.A/1000,Math.abs(dot(baseMoment,v))/sec.Zxx/1000,Math.abs(dot(baseMoment,w))/sec.Zyy/1000];
    const displacement=times(1000,add(add(times(du,u),times(dv,v)),times(dw,w)));
    if(![...hostMoment,...baseMoment,...stresses,...displacement].every(Number.isFinite))
      throw Error("Physical stub result is outside finite calculation limits");
    return [caseName,{force_global_kn:f,host_moment_global_knm:hostMoment,base_moment_global_knm:baseMoment,
      relative_tip_axial_bending_mm:displacement,nominal_stress_components_mpa:stresses,
      nominal_normal_stress_envelope_mpa:stresses.reduce((s,x)=>s+Math.abs(x),0),torsional_demand_knm:dot(baseMoment,u)}];
  }));
  const receipt={basis:BASIS,scope:PHYSICAL_STUB_BASIS,load_id:loadId,host_id:hostId,host_station_mm:stationMm,
    host_section:host.section,host_rotation_deg:host.rotation_deg??0,host_rotated_90:host.rotated_90===true,
    host_i_m:a,host_j_m:b,host_xyz_m:root,base_xyz_m:base,tip_xyz_m:tip,force_xyz_m:apply,face_source,
    axial_axis_global:u,major_axis_global:v,minor_axis_global:w,
    height_mm:heightMm,stub_section:section,section_source:sec.source,section_source_line:sec.source_line??"",
    section_properties:{A:sec.A,Ixx:sec.Ixx,Iyy:sec.Iyy,Zxx:sec.Zxx,Zyy:sec.Zyy,mass_kg_m:sec.mass_kg_m},
    E_mpa:E/1000,self_weight_mode:selfWeightMode,raw_actions_by_case:structuredClone(actionsByCase),
    by_case:byCase,connection_status:"NOT_EVALUATED",coupled_stability_status:"NOT_EVALUATED"};
  return {load,receipt};
}
export function applyPhysicalStub(model,opts) {
  if((model.metadata?.analysis_method??"linear")!=="linear")
    throw Error("Physical stub equivalent loads are first-order only; keep the independent existing analysis or explicitly select a linear model");
  const out=previewPhysicalStub(model,opts);
  const draft=structuredClone(model);
  draft.interface_loads.push(out.load);
  draft.metadata={...draft.metadata,physical_stubs:{...draft.metadata?.physical_stubs,[out.load.id]:out.receipt}};
  return {...out,model:draft};
}

/** Explicitly remove the receipt and its equivalent load together; original FE entities stay intact. */
export function removePhysicalStub(model,loadId) {
  if(!Object.hasOwn(model.metadata?.physical_stubs??{},loadId))throw Error("No physical stub receipt for this load");
  const draft=structuredClone(model);
  delete draft.metadata.physical_stubs[loadId];
  if(!Object.keys(draft.metadata.physical_stubs).length)delete draft.metadata.physical_stubs;
  draft.interface_loads=draft.interface_loads.filter(x=>x.id!==loadId);
  return draft;
}
