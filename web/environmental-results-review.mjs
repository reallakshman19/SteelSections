// WS05 exact concurrent support resultants and selected connection demands.
// No componentwise envelope combined into a fictitious reaction, no code rule.
import {environmentalScenarios,combinationReviewForCase} from "./environmental-combination-review.mjs";
const finite=n=>typeof n==="number"&&Number.isFinite(n),vec=(a,n)=>Array.isArray(a)&&a.length===n&&a.every(finite),text=s=>typeof s==="string"&&Boolean(s.trim());
const add=(a,b)=>a.map((v,i)=>v+b[i]),sub=(a,b)=>a.map((v,i)=>v-b[i]),mul=(a,k)=>a.map(v=>v*k),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
const canon=x=>Array.isArray(x)?x.map(canon):x&&typeof x==="object"?Object.fromEntries(Object.keys(x).sort().map(k=>[k,canon(x[k])])):Object.is(x,-0)?0:x;
const eq=(a,b)=>JSON.stringify(canon(a))===JSON.stringify(canon(b));
const fail=m=>{throw Error(m);},req=(ok,m)=>{if(!ok)fail(m);};
const AX=["Fx_kn","Fy_kn","Fz_kn","Mx_knm","My_knm","Mz_knm"];
const body=r=>r?.result??r;
export function environmentalResultReview(model,payload,{reference_xyz_m=[0,0,0],reference_label="Global origin (not inferred foundation base)",relativePorts=null,memberId=null,end=null}={}){
 try{
  const r=body(payload);req(r&&r.environmental_assessment,"No current environmental result; solve the current model first.");
  req(vec(reference_xyz_m,3)&&text(reference_label),"Explicit moment reference required.");
  req(model.load_combinations&&eq(model.load_combinations,r.combination_factors),"Solved combination factors differ from current model; results stale.");
  const scenarios=environmentalScenarios(model),caseIds=new Set(scenarios.flatMap(s=>[s.direct_case,s.external_case].filter(Boolean)));
  const supports=r.support_nodes;req(Array.isArray(supports)&&supports.length&&new Set(supports).size===supports.length&&eq([...supports].sort(),Object.keys(r.reactions??{}).sort()),"Exact solver support list/reaction coverage unavailable.");
  const results=[],ports=Object.fromEntries((model.joint_ports??[]).map(p=>[p.id,p]));
  for(const group of ["ULS","SLS"])for(const [name,factors] of Object.entries(r.combination_factors[group]??{})){
   const active=Object.keys(factors).filter(k=>caseIds.has(k)&&finite(factors[k])&&factors[k]!==0);if(!active.length)continue;
   const row={group,name,concurrent_factors:structuredClone(factors),environmental_cases:active,scenario_ids:scenarios.filter(s=>[s.direct_case,s.external_case].filter(Boolean).length===active.length&&[s.direct_case,s.external_case].filter(Boolean).every(k=>active.includes(k))).map(s=>s.id),factor_review:combinationReviewForCase(model,group,name),status:"SCREENING_ONLY"};
   const nativeReview=r.environmental_factor_reviews?.[group+"|"+name];
   if(nativeReview&&(nativeReview.status!==row.factor_review.status||nativeReview.status!=="REVIEWED_PROJECT_FACTORS"))row.factor_review={status:"HOLD_STALE_OR_UNREVIEWED",reason:nativeReview.reason??"Native and browser review disagree."};
   try{
    req(r.equilibrium_by_combo?.[name]?.status==="PASS","Exact case equilibrium not PASS.");
    let F=[0,0,0],M=[0,0,0];const reactions=[];
    for(const id of supports){
     const xyz=r.node_coords?.[id],v=r.reactions?.[id]?.[group+"_combos"]?.[name];
     req(vec(xyz,3)&&v&&AX.every(k=>finite(v[k])),"Missing signed support reaction or coordinate: "+id);
     const f=AX.slice(0,3).map(k=>v[k]),m=AX.slice(3).map(k=>v[k]);F=add(F,f);M=add(M,add(m,cross(sub(xyz,reference_xyz_m),f)));
     reactions.push({support_id:id,xyz_m:xyz,force_kN:f,moment_at_support_kNm:m});
    }
    req(vec(F,3)&&vec(M,3),"Nonfinite support resultant.");
    row.support_reactions=reactions;row.force_kN=F;row.moment_about_reference_kNm=M;row.horizontal_base_shear_kN=Math.hypot(F[0],F[2]);row.overturning_about_reference_kNm=Math.hypot(M[0],M[2]);row.vertical_reaction_kN=F[1];row.torsion_about_Y_kNm=M[1];row.equilibrium=r.equilibrium_by_combo[name];
    const disps=r.node_displacements_all?.[name]??{},valid=(model.joint_ports??[]).filter(p=>vec(disps[p.id],6)),missing=(model.joint_ports??[]).filter(p=>!vec(disps[p.id],6)).map(p=>p.id);
    if(valid.length&&!missing.length){const largest=valid.map(p=>({port_id:p.id,horizontal_m:Math.hypot(disps[p.id][0],disps[p.id][2]),translation_m:disps[p.id].slice(0,3)})).sort((a,b)=>b.horizontal_m-a.horizontal_m)[0];row.max_joint_horizontal_translation={...largest,scope:"GLOBAL_TRANSLATION_NOT_INTERSTOREY_DRIFT",port_count:valid.length};}
    else row.max_joint_horizontal_translation={status:"NOT_EVALUATED_INCOMPLETE_PORT_COVERAGE",missing_port_ids:missing};
    if(relativePorts){const a=ports[relativePorts.base],b=ports[relativePorts.top],da=disps[a?.id],db=disps[b?.id];
     if(a&&b&&a.id!==b.id&&vec(a.xyz_m,3)&&vec(b.xyz_m,3)&&vec(da,6)&&vec(db,6)&&b.xyz_m[1]>a.xyz_m[1]){
      const height=b.xyz_m[1]-a.xyz_m[1],d=sub(db.slice(0,3),da.slice(0,3));row.relative_horizontal_drift={base_port:a.id,top_port:b.id,height_m:height,delta_xyz_m:d,horizontal_ratio:Math.hypot(d[0],d[2])/height,scope:"USER_SELECTED_PORT_PAIR_NOT_CODE_DRIFT_CHECK"};
     }else row.relative_horizontal_drift={status:"NOT_EVALUATED_PORT_PAIR_OR_VERTICAL_HEIGHT"};
    }
    if(memberId&&["i","j"].includes(end)){
     const m=model.members.find(q=>q.id===memberId),arr=r.member_local_end_actions?.[name]?.[memberId];
     if(m&&vec(arr,12)&&text(r.member_end_action_basis)&&r.member_end_action_basis.includes("member-on-node sign opposite")){
      const local=arr.slice(end==="i"?0:6,end==="i"?6:12);row.connection_demand={member_id:memberId,end,port_id:end==="i"?m.ni_port:m.nj_port,combination:name,local_node_on_member:local,local_member_on_joint:mul(local,-1),basis:r.member_end_action_basis,scope:"SIGNED_CONCURRENT_CONNECTION_DEMAND_NOT_CONNECTION_CAPACITY"};
      const design=r.steel_design?.members?.[memberId],ur=design?.["Gov. UR"];
      row.member_utilization=group==="ULS"&&design?.["Gov. Combo"]===name&&r.steel_design.code_basis===model.code_basis&&finite(ur)?{value:ur,status:design.Status??"REVIEW",scope:"EXISTING_RESISTANCE_SCREENING_ONLY_GOVERNING_CASE",lower_bound:design["Gov. UR is lower bound"]===true}:{status:"NOT_EVALUATED_FOR_THIS_COMBINATION"};
     }else row.connection_demand={status:"NOT_EVALUATED_MISSING_EXACT_END_ACTION"};
    }
   }catch(e){row.status="HOLD_INCOMPLETE_RESULT";row.reason=e.message;}
   results.push(row);
  }
  req(results.length,"No environmental combinations present in actual solved model.");
  const valid=results.filter(r=>r.status==="SCREENING_ONLY"),governing={};
  for(const group of ["ULS","SLS"])for(const key of ["horizontal_base_shear_kN","overturning_about_reference_kNm"]){
   const g=valid.filter(v=>v.group===group&&finite(v[key])).sort((a,b)=>b[key]-a[key])[0];
   if(g)governing[group+"_"+key]={combination:g.name,value:g[key],group,full_concurrent_force_kN:g.force_kN,full_concurrent_moment_kNm:g.moment_about_reference_kNm};
  }
  return {status:results.some(r=>r.status!=="SCREENING_ONLY")?"HOLD_INCOMPLETE_RESULT_COVERAGE":"PROJECT_INPUT_CONCURRENT_RESULT_REVIEW_ONLY",reference_xyz_m:[...reference_xyz_m],reference_label,results,governing,seismic_detailing_status:"NOT_EVALUATED",qualification:"NO_CODE_LOAD_COMBINATION_DRIFT_OR_SEISMIC_DETAILING_QUALIFICATION"};
 }catch(e){return {status:"HOLD",reason:e.message,results:[]};}
}
