// WS02 preflight: project-reviewed side-only wind resultants. A composite
// two-point Gauss representation feeds existing member point-action paths.
// It preserves global force/moment and linear consistent nodal actions for a
// uniform line force; local shear diagrams are discrete, not continuous UDL.
// No code coefficients or pressure derived from wind speed.
import {externalPairPermits} from "./environmental-external-actions.mjs";
import {environmentalBasisState,ENVIRONMENTAL_META_KEY} from "./environmental-code-profile.mjs";
import {jointMemberAxes} from "./workbench-joint-editor.mjs";
export const WIND_RECEIPT_KEY="environmental_wind_receipts";
export const WIND_RECEIPT_SCHEMA="steel-sections/project-wind-side-action/v1";
const fail=m=>{throw Error(m);};
const finite=n=>typeof n==="number"&&Number.isFinite(n);
const vec=v=>Array.isArray(v)&&v.length===3&&v.every(finite);
const sub=(a,b)=>a.map((x,i)=>x-b[i]),scale=(a,k)=>a.map(x=>x*k),add=(a,b)=>a.map((x,i)=>x+b[i]),dot=(a,b)=>a.reduce((s,x,i)=>s+x*b[i],0),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const nz=x=>Object.is(x,-0)?0:x;
const norm=v=>Math.hypot(...v);
const canonical=x=>Array.isArray(x)?x.map(canonical):x&&typeof x==="object"?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canonical(x[k])])):nz(x);
const equal=(a,b)=>JSON.stringify(canonical(a))===JSON.stringify(canonical(b));
const isText=x=>typeof x==="string"&&x.trim().length>0;
const positive=(n,label)=>{if(!finite(n)||n<=0)fail(label+" must be an explicit positive finite number.");return n;};
const nonnegative=(n,label)=>{if(!finite(n)||n<0)fail(label+" must be an explicit non-negative finite number.");return n;};
const mid=(a,b)=>scale(add(a,b),.5);
const endpoints=m=>[[m.xi_m,m.yi_m,m.zi_m],[m.xj_m,m.yj_m,m.zj_m]];
export function windMemberSnapshot(member){
 const [a,b]=endpoints(member);
 if(!vec(a)||!vec(b)||!isText(member.id)||!isText(member.section)||!finite(member.rotation_deg)||typeof member.rotated_90!=="boolean")fail("Exact member geometry, section and rotation required.");
 return {id:member.id,ni_port:member.ni_port,nj_port:member.nj_port,section:member.section,role:member.role,physical_span_id:member.physical_span_id??null,a,b,rotation_deg:member.rotation_deg,rotated_90:member.rotated_90};
}
/** Actual side projection, not aerodynamic coefficient or end-face loading. */
export function projectWindMember(member,section,direction,{openEnvelopeReviewed=false}={}){
 const snapshot=windMemberSnapshot(member),[a,b]=[snapshot.a,snapshot.b];
 if(!vec(direction)||Math.abs(norm(direction)-1)>1e-10||Math.abs(direction[1])>1e-12)fail("Explicit horizontal unit wind direction required (Y is vertical).");
 if(!section||section.name!==member.section||!isText(section.source)||!isText(section.section_type))fail("Exact source-bound section dimensions required.");
 const axes=jointMemberAxes(member),L=norm(sub(b,a));if(!axes||!(L>0))fail("Member axes not established.");
 const side=cross(axes.x,direction),sin=norm(side);let width=0,method;
 const family=section.section_type,D=positive(section.D,"section D (m)");
 if(family==="CHS"){method="CIRCULAR_OUTER_SIDE";width=D;}
 else{
  const B=positive(section.B,"section B (m)");
  if(["SHS","RHS"].includes(family))method="RECTANGULAR_OUTER_SIDE";
  else if(["UB","UC"].includes(family)&&openEnvelopeReviewed===true)method="REVIEWED_BOUNDING_ENVELOPE_SIDE";
  else fail("Open or nonstandard section requires explicit projected-envelope review; no inferred drag.");
  const [dy,dz]=member.rotated_90?[B,D]:[D,B];
  if(sin>1e-12){const n=scale(side,1/sin);width=dy*Math.abs(dot(n,axes.y))+dz*Math.abs(dot(n,axes.z));}
 }
 const projectedArea=sin<=1e-12?0:L*sin*width;
 if(!finite(projectedArea)||projectedArea<0)fail("Projected side area is not representable.");
 return {snapshot,section:{name:section.name,section_type:family,D:section.D,B:finite(section.B)?section.B:null,source:section.source},direction:[...direction],length_m:L,side_sine:sin,projected_width_m:width,projected_area_m2:projectedArea,method,end_face_excluded:true};
}
export function uniformLineActionStations(panelCount){
 if(!Number.isInteger(panelCount)||panelCount<1||panelCount>8)fail("Choose 1–8 Gauss panels explicitly (2–16 point actions per member).");
 const rows=[];for(let i=0;i<panelCount;i++)for(const q of [-1/Math.sqrt(3),1/Math.sqrt(3)])
  rows.push({station_ratio:(i+0.5+q/2)/panelCount,weight:1/(2*panelCount)});
 return rows;
}
export function planProjectWind(model,{batchId,memberIds,sectionRows,azimuthDeg,forceCoefficient,exposureMultiplier,shieldingMultiplier,panelCount,memberExposureOverrides={},openEnvelopeReviewed=false,sideOnlyConfirmed=false,reviewNote}){
 const state=environmentalBasisState(model),basis=model.metadata?.[ENVIRONMENTAL_META_KEY];
 if((model.metadata?.analysis_method??"linear")!=="linear")fail("P2 wind point-action witness is linear only.");
 if(state.status!=="RECORDED_PROJECT_INPUT_ONLY"||basis.wind.mode!=="APPROVED_INPUT")fail("HOLD: reviewed project-input wind basis required; no unqualified code calculation.");
 if(sideOnlyConfirmed!==true||!isText(reviewNote))fail("Explicit side-only approximation and source review required.");
 if(!/^[A-Za-z0-9_]{1,32}$/.test(batchId??""))fail("Enter a unique batch identifier (letters, digits, underscore; max 32).");
 if(!Array.isArray(memberIds)||!memberIds.length||new Set(memberIds).size!==memberIds.length||!memberIds.every(isText))fail("Choose distinct actual steel members.");
 if(!finite(azimuthDeg)||azimuthDeg<0||azimuthDeg>=360)fail("Choose an explicit azimuth 0–<360° (+X toward +Z).");
 positive(forceCoefficient,"Reviewed force coefficient");nonnegative(exposureMultiplier,"Reviewed exposure multiplier");
 nonnegative(shieldingMultiplier,"Reviewed shielding multiplier");if(shieldingMultiplier>1)fail("Shielding multiplier must be within [0,1].");
 if(!memberExposureOverrides||typeof memberExposureOverrides!=="object"||Array.isArray(memberExposureOverrides))fail("Member pressure-zone overrides must be named records.");
 for(const [id,row] of Object.entries(memberExposureOverrides)){if(!memberIds.includes(id)||!row||!isText(row.source_ref))fail("Pressure-zone override requires chosen member and explicit source.");nonnegative(row.multiplier,"Reviewed member exposure multiplier");}
 const pressure= basis.wind.unit==="Pa"?basis.wind.value/1000:basis.wind.value;
 nonnegative(pressure,"Approved pressure");if(pressure===0&&basis.wind.value!==0)fail("Pressure conversion underflow.");
 const rad=azimuthDeg*Math.PI/180;const direction=[Math.cos(rad),0,Math.sin(rad)].map(v=>Math.abs(v)<1e-15?0:v);
 const quad=uniformLineActionStations(panelCount),caseName="ENVW_"+batchId;
 if((model.metadata?.environmental_wind_removals??[]).some(r=>r.batch_id===batchId)||(model.metadata?.[WIND_RECEIPT_KEY]??[]).some(r=>r.batch_id===batchId)||(model.interface_loads??[]).some(l=>Object.hasOwn(l.actions_by_case??{},caseName)))fail("Duplicate batch/case; do not silently supersede or duplicate loads.");
 const rows=[],members=[];let F=[0,0,0],M=[0,0,0];
 for(const [idx,id] of memberIds.entries()){
  const m=model.members.filter(x=>x.id===id);if(m.length!==1||m[0].role==="sleeper")fail("Missing/ambiguous or unsupported steel member: "+id);
  const exact=sectionRows.filter(x=>x.name===m[0].section);
  if(exact.length!==1)fail("Missing/ambiguous catalogue section: "+m[0].section);
  const projection=projectWindMember(m[0],exact[0],direction,{openEnvelopeReviewed});
  const appliedExposure=memberExposureOverrides[id]?.multiplier??exposureMultiplier;
  const scalar=pressure*forceCoefficient*appliedExposure*shieldingMultiplier*projection.projected_area_m2;
  if(!finite(scalar)||scalar===0&&pressure>0&&appliedExposure>0&&shieldingMultiplier>0&&projection.projected_area_m2>0)fail("Wind magnitude unrepresentable.");
  const force=scale(direction,scalar).map(nz),moment=cross(mid(projection.snapshot.a,projection.snapshot.b),force);
  const rowIds=[];for(const [j,q] of quad.entries()){
    const xyz=add(projection.snapshot.a,scale(sub(projection.snapshot.b,projection.snapshot.a),q.station_ratio));
    const f=scale(force,q.weight).map(nz),loadId="ENVW_"+batchId+"_"+(idx+1)+"_"+(j+1);
    if(model.interface_loads?.some(l=>l.id===loadId))fail("Load ID collision. No overwrite.");
    rows.push({id:loadId,label:"Wind "+batchId+" · p"+(j+1),target_type:"member",target_id:id,xyz_m:xyz,station_ratio:q.station_ratio,interface_kind:"environmental",friction_mu:null,eccentricity_xyz_m:[0,0,0],action_reference:"target",actions_by_case:{[caseName]:{FX:f[0],FY:f[1],FZ:f[2],MX:0,MY:0,MZ:0}}});
    rowIds.push(loadId);
  }
  members.push({...projection,applied_exposure_multiplier:appliedExposure,exposure_source:memberExposureOverrides[id]?.source_ref??"Batch reviewed multiplier",total_force_kN:force,total_moment_origin_kNm:moment,load_ids:rowIds});
  F=add(F,force);M=add(M,moment);
 }
 return {schema:WIND_RECEIPT_SCHEMA,batch_id:batchId,case_name:caseName,basis_snapshot:structuredClone(basis),inputs:{azimuth_deg:azimuthDeg,pressure_kPa:pressure,force_coefficient:forceCoefficient,exposure_multiplier:exposureMultiplier,shielding_multiplier:shieldingMultiplier,panel_count:panelCount,member_exposure_overrides:structuredClone(memberExposureOverrides),open_envelope_reviewed:openEnvelopeReviewed,side_only_confirmed:true,review_note:reviewNote.trim()},members,generated_rows:rows,total_force_kN:F,total_moment_origin_kNm:M,analysis_scope:"PROJECT_INPUT_COMPOSITE_GAUSS_POINT_REPRESENTATION",qualification:"NOT_CODE_QUALIFIED"};
}
export function applyProjectWind(model,plan,{confirmed=false}={}){
 if(confirmed!==true)fail("Explicit review required.");
 const args=plan.inputs,sections=[...new Map(plan.members.map(m=>[m.section.name,m.section])).values()];
 const now=planProjectWind(model,{batchId:plan.batch_id,memberIds:plan.members.map(m=>m.snapshot.id),sectionRows:sections,azimuthDeg:args.azimuth_deg,forceCoefficient:args.force_coefficient,exposureMultiplier:args.exposure_multiplier,shieldingMultiplier:args.shielding_multiplier,panelCount:args.panel_count,memberExposureOverrides:args.member_exposure_overrides,openEnvelopeReviewed:args.open_envelope_reviewed,sideOnlyConfirmed:args.side_only_confirmed,reviewNote:args.review_note});
 if(!equal(plan,now))fail("Wind preview changed or no longer matches current geometry/basis.");
 const next=structuredClone(model);next.interface_loads=[...(next.interface_loads??[]),...structuredClone(plan.generated_rows)];next.metadata={...next.metadata,[WIND_RECEIPT_KEY]:[...(next.metadata?.[WIND_RECEIPT_KEY]??[]),structuredClone(plan)]};return next;
}

// Source custody: code generation never silently adds to an existing case.
// A draft may need explicit combinations, but any loss/edit/duplicate of a
// reviewed active source row or its geometry remains a HOLD.
export function environmentalWindIssues(model,{requireCombinations=false}={}){
 const receipts=model?.metadata?.[WIND_RECEIPT_KEY]??[],loads=model?.interface_loads??[];
 const active=loads.filter(l=>l?.interface_kind==="environmental"||String(l?.id??"").startsWith("ENVW_")||Object.keys(l?.actions_by_case??{}).some(k=>k.startsWith("ENVW_")));
 if(Array.isArray(receipts)&&!receipts.length&&!active.length)return [];
 const issues=[];
 const report=(detail)=>issues.push({path:"environmental_wind",detail:"Environmental wind HOLD: "+detail});
 try{
  if(!Array.isArray(receipts)||!receipts.length)fail("missing reviewed receipt ledger");
  const byId=new Map(loads.map(l=>[l.id,l])),covered=new Set(),cases=new Map();
  if(byId.size!==loads.length)fail("ambiguous load IDs");
  for(const r of receipts){
   if(r?.schema!==WIND_RECEIPT_SCHEMA||cases.has(r?.case_name)||!Array.isArray(r?.generated_rows)||!Array.isArray(r?.members))fail("invalid/duplicate receipt");
   for(const row of r.generated_rows){if(covered.has(row.id)||!equal(byId.get(row.id),row))fail("missing, duplicated or edited reviewed action "+row.id);covered.add(row.id);}
   const remove=new Set(r.generated_rows.map(x=>x.id));
   const clean={...model,interface_loads:loads.filter(x=>!remove.has(x.id)),metadata:{...model.metadata,[WIND_RECEIPT_KEY]:receipts.filter(x=>x!==r)}};
   const a=r.inputs,sections=[...new Map(r.members.map(m=>[m.section.name,m.section])).values()];
   const regenerated=planProjectWind(clean,{batchId:r.batch_id,memberIds:r.members.map(m=>m.snapshot.id),sectionRows:sections,azimuthDeg:a.azimuth_deg,forceCoefficient:a.force_coefficient,exposureMultiplier:a.exposure_multiplier,shieldingMultiplier:a.shielding_multiplier,panelCount:a.panel_count,memberExposureOverrides:a.member_exposure_overrides,openEnvelopeReviewed:a.open_envelope_reviewed,sideOnlyConfirmed:a.side_only_confirmed,reviewNote:a.review_note});
   if(!equal(r,regenerated))fail("reviewed wind basis, geometry or physical resultant changed");
   cases.set(r.case_name,r.basis_snapshot.wind.load_level);
  }
  if(active.length!==covered.size||active.some(l=>!covered.has(l.id)))fail("unreviewed or copied environmental action");
  if(requireCombinations){
   const combos=model.load_combinations;if(!combos?.ULS||!combos?.SLS||!Object.keys(combos.ULS).length||!Object.keys(combos.SLS).length)fail("review explicit ULS/SLS combinations; no generated case may be omitted");
   const coverage=new Map([...cases].map(([c])=>[c,new Set()]));
   for(const group of ["ULS","SLS"])for(const factors of Object.values(combos[group])){
    const selected=[...cases.keys()].filter(c=>finite(factors[c])&&factors[c]!==0);
    if(selected.length>1)fail("different wind directions must not be summed");
    if(selected.length){const c=selected[0],level=cases.get(c);if(factors[c]<=0)fail("wind direction is already signed; use a positive reviewed factor");
     if(Object.entries(factors).some(([k,v])=>k.startsWith("PCD_")&&finite(v)&&v!==0))fail("pipe reaction plus direct wind requires separate reviewed transfer gate");
     if(Object.entries(factors).some(([k,v])=>k.startsWith("ENVR_")&&finite(v)&&v!==0&&!externalPairPermits(model,k,c,factors)))fail("external support actions plus direct steel wind require reviewed exact pairing");
     if(level==="SERVICE"&&group!=="SLS")fail("service pressure must not be applied as ULS without approved conversion");
     if(level==="STRENGTH"&&(group!=="ULS"||factors[c]!==1))fail("strength pressure requires unity ULS factor, not SLS");
     coverage.get(c).add(group);
    }
   }
   for(const [c,level] of cases){const needed=level==="SERVICE"?["SLS"]:level==="STRENGTH"?["ULS"]:["ULS","SLS"];if(needed.some(g=>!coverage.get(c).has(g)))fail("generated wind case omitted from reviewed combinations: "+c);}
  }
 }catch(e){report(e.message||String(e));}
 return issues;
}
export function assertEnvironmentalWindEdit(before,after,reason){
 if(["new_blank_model","support_template_load"].includes(reason))return;
 const old=before?.metadata?.[WIND_RECEIPT_KEY]??[],next=after?.metadata?.[WIND_RECEIPT_KEY]??[];
 const oldRetired=before?.metadata?.environmental_wind_removals??[],nextRetired=after?.metadata?.environmental_wind_removals??[];
 if(reason!=="environmental_wind_remove"&&!equal(oldRetired,nextRetired))fail("Retired wind receipt history is immutable.");
 if(reason!=="environmental_wind_apply"&&reason!=="environmental_wind_remove"&&!equal(old,next))fail("Change wind receipts only through reviewed environmental generation/removal.");
 const prior=new Set(environmentalWindIssues(before).map(x=>x.detail)),issue=environmentalWindIssues(after).find(x=>!prior.has(x.detail));
 if(issue)fail(issue.detail);
}
export function removeProjectWind(model,batchId,{confirmed=false,reason}={}){
 if(confirmed!==true||!isText(reason))fail("Explicit reviewed batch removal and reason required.");
 const receipts=model.metadata?.[WIND_RECEIPT_KEY]??[],r=receipts.find(x=>x.batch_id===batchId);
 if(!r)fail("No such generated batch.");
 if(Object.values(model.load_combinations??{}).some(group=>Object.values(group??{}).some(f=>Object.hasOwn(f,r.case_name))))fail("Remove its referenced combination factor(s) before removing the generated batch.");
 const ids=new Set(r.generated_rows.map(x=>x.id));
 const next=structuredClone(model);next.interface_loads=next.interface_loads.filter(l=>!ids.has(l.id));next.metadata={...next.metadata,[WIND_RECEIPT_KEY]:next.metadata[WIND_RECEIPT_KEY].filter(x=>x.batch_id!==batchId),environmental_wind_removals:[...(next.metadata?.environmental_wind_removals??[]),{batch_id:batchId,removed_load_ids:[...ids],reason:reason.trim(),retired_receipt:structuredClone(r)}]};return next;
}
