// Source-exact normalized power coefficients. No curve fitting to legacy cuts.
export const FORCE_FIELDS=[
 ["N_compression_kn","N (+ compression)","kN"],["Vy_kn","Section Vy","kN"],["Vz_kn","Section Vz","kN"],
 ["T_knm","T (local x)","kN·m"],["M_major_knm","Section major bending","kN·m"],["M_minor_knm","Section minor bending","kN·m"]
];
export const DISP_FIELDS=[["dx_mm","Local x translation","mm"],["dy_mm","Local y translation","mm"],["dz_mm","Local z translation","mm"]];
const finite=Number.isFinite;
export function polyValue(c,t){let v=0;for(let i=c.length-1;i>=0;i--)v=v*t+c[i];return v;}
const choose=(n,k)=>{let v=1;for(let i=1;i<=k;i++)v=v*(n-i+1)/i;return v;};
export function bernstein(c,n=c.length-1){
 return Array.from({length:n+1},(_,i)=>{let v=0;for(let j=0;j<=Math.min(i,c.length-1);j++)v+=c[j]*choose(i,j)/choose(n,j);return v;});
}
const near=(a,b)=>Math.abs(a-b)<=1e-9+1e-9*Math.max(Math.abs(a),Math.abs(b));
export function exactField(result,id,combo,family,index){
 const source=result?.member_diagram_fields;
 if(source?.schema!=="steel-sections/member-fields-v1")return {status:"NOT_REPORTED",reason:"No exact native polynomial field returned."};
 const names=family==="f"?FORCE_FIELDS:DISP_FIELDS,keys=family==="f"?source.components:source.displacements;
 if(!names[index]||!Array.isArray(keys)||keys.length!==names.length||keys.some((k,i)=>k!==names[i][0]))return {status:"NOT_EVALUATED",reason:"Field identity mismatch."};
 const row=Object.hasOwn(source.members??{},id)?source.members[id]?.[combo]:null;
 if(row?.status!=="CONTINUOUS_LINEAR")return {status:row?.status??"NOT_REPORTED",reason:row?.reason??(source.coverage?.policy==="SELECTED_ONLY_LARGE_MODEL"||source.coverage?.interval_budget_reached||source.coverage?.preview_selected_only?"Bounded native field recovery: select the exact member before solving; no field fabricated.":"No exact field for this named combination.")};
 const maxDegree=family==="f"?[2,2,2,0,3,3][index]:[3,5,5][index];
 let previous=0;const segments=[];
 for(const s of row.segments??[]){
  const c=s?.[family]?.[index];
  if(!finite(s?.x0_m)||!finite(s?.x1_m)||s.x1_m<=s.x0_m||!near(s.x0_m,previous)||!Array.isArray(c)||!c.length||c.length>maxDegree+1||!c.every(finite))return {status:"NOT_EVALUATED",reason:"Invalid or incomplete native polynomial interval."};
  segments.push({x0:s.x0_m,x1:s.x1_m,c:[...c]});previous=s.x1_m;
 }
 if(!segments.length)return {status:"NOT_EVALUATED",reason:"Native intervals absent."};
 const L=result.members?.[id]?.L_m??source.member_lengths?.[id];
 if(!finite(L)||!near(previous,L))return {status:"NOT_EVALUATED",reason:"Native interval coverage does not equal physical member length."};
 return {status:"CONTINUOUS_LINEAR",segments,L,label:names[index][1],unit:names[index][2],family,combo};
}
export function diagramGeometry(field){
 if(field.status!=="CONTINUOUS_LINEAR")return null;
 const bound=Math.max(0,...field.segments.flatMap(s=>bernstein(s.c).map(Math.abs))),scale=bound||1;
 const x=p=>38+360*p/field.L,y=v=>65-48*v/scale;
 const paths=[],jumps=[],edges=[];
 for(const s of field.segments){
  const b=s.c.length<=4?bernstein(s.c,3):null,d=s.x1-s.x0;
  let path=b?`M ${x(s.x0)} ${y(b[0])} C ${x(s.x0+d/3)} ${y(b[1])} ${x(s.x0+2*d/3)} ${y(b[2])} ${x(s.x1)} ${y(b[3])}`:
    Array.from({length:49},(_,i)=>`${i?"L":"M"} ${x(s.x0+d*i/48)} ${y(polyValue(s.c,i/48))}`).join(" ");
  const v0=polyValue(s.c,0),v1=polyValue(s.c,1);
  if(edges.length&&!near(edges.at(-1).value,v0))jumps.push({x:x(s.x0),y0:y(edges.at(-1).value),y1:y(v0),left:edges.at(-1).value,right:v0,station:s.x0});
  paths.push({d:path,degree:s.c.length-1,exactCubic:b!==null,x0:s.x0,x1:s.x1});
  edges.push({station:s.x0,value:v0,side:"right",x:x(s.x0),y:y(v0)},{station:s.x1,value:v1,side:"left",x:x(s.x1),y:y(v1)});
 }
 return {paths,jumps,edges,bound};
}

// Match only the actual reported governing named ratio and source-bound clause
// receipt. Equal numerical terms are possible; return all exact matches rather
// than guessing a governing mechanism. Unknown or stale mappings stay absent.
export function governingReceiptLinks(result,registry,memberId){
 const steel=result?.steel_design?.members?.[memberId],rs=registry?.receipts??[];
 const valid=r=>r.evaluation==="EVALUATED"&&finite(r.utilization);
 const member=finite(steel?.["Gov. UR"])&&typeof steel?.["Gov. Combo"]==="string"?rs.filter(r=>valid(r)&&r.entity_kind==="members"&&r.entity_id===memberId&&r.combo_id===steel["Gov. Combo"]&&near(r.utilization,steel["Gov. UR"])):[];
 const joints=[];
 for(const j of result?.component_design?.joint_connections?.checks??[]){
  if(j.member_id!==memberId||!["i","j"].includes(j.end))continue;
  const cases=Object.entries(j.cases??{}).filter(([,c])=>finite(c?.ur)&&["PASS","REVIEW","FAIL"].includes(c.status));
  const max=cases.length?Math.max(...cases.map(([,c])=>c.ur)):null;
  const matches=[];
  for(const [combo,c] of cases.filter(([,c])=>near(c.ur,max))){
   for(const r of rs){
    if(!valid(r)||r.entity_kind!=="member_end"||r.combo_id!==combo)continue;
    let pair;try{pair=JSON.parse(r.entity_id);}catch{continue;}
    if(!Array.isArray(pair)||pair.length!==2||pair[0]!==memberId||pair[1]!==j.end)continue;
    const source=c.clause_checks?.[r.check_id];
    if(finite(source?.ur)&&near(source.ur,r.utilization)&&near(c.ur,r.utilization))matches.push(r);
   }
  }
  joints.push({end:j.end,status:j.status,ur:max,matches});
 }
 return {member,joints};
}
