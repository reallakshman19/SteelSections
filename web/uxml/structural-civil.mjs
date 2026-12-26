import {buildCivilQuantities} from "./structural-quantity.mjs";
import {loadCoverageNotice} from "../workbench-result-metrics.mjs";
import {matchingWorkbenchResult} from '../workbench-report-schedule.mjs';
import {baseplateHost,baseplateAxes} from '../workbench-connection-detail.mjs';
import {workbenchMToStoredMm} from './structural-contract.mjs';
const finite=Number.isFinite,positive=x=>finite(x)&&x>0;
const keys=['Fx_kn','Fy_kn','Fz_kn','Mx_knm','My_knm','Mz_knm'];
const clean=x=>x===0?0:x;
const f=x=>finite(x)?Number(x.toFixed(5)):'—';
const text=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'})[c]);
const copy=x=>structuredClone(x);
// Bind only to the exact solved canonical snapshot, not arbitrary imported
// historical results. Never build a vector from independent envelope extrema.
export function buildCivilHandover(model,bound=null){
 const result=matchingWorkbenchResult(model,bound),body=result?.result;
 const supports=[],cases=[],holds=[];
 const coupledHold=!!Object.keys(body?.coupled_sleeper_studies??{}).length;
 if(coupledHold)holds.push({reason:"Rigid support reference only; separately exported coupled study has no code qualification."});
 for(const s of model.supports??[]){
  const p=(model.joint_ports??[]).filter(x=>x.id===s.port_id),pad=(model.foundations??[]).find(x=>x.id===s.foundation_id),bp=s.baseplate??{},host=baseplateHost(model,s);
  const at=Array.isArray(s.xyz_m)&&s.xyz_m.length===3&&s.xyz_m.every(finite)?s.xyz_m:null;
  const positionOK=at&&p.length===1&&p[0].xyz_m?.length===3&&Math.hypot(...at.map((v,i)=>v-p[0].xyz_m[i]))<=1e-6;
  let footprint=null;
  if(positionOK&&s.orientation==='floor_post'&&positive(bp.plate_B_mm)&&positive(bp.plate_L_mm)&&host){
   try{
    const ax=baseplateAxes(s.orientation,host.rotated_90===true,host.rotation_deg??0);
    footprint=[[-1,-1],[1,-1],[1,1],[-1,1]].map(([u,v])=>workbenchMToStoredMm(at.map((w,i)=>w+u*bp.plate_B_mm/2000*ax.x[i]+v*bp.plate_L_mm/2000*ax.y[i]))).map(p=>p.slice(0,2));
   }catch{}
  }
  const entries=body?.component_design?.connections??{};
  const sourceRow=body?.reactions?.[s.port_id];
  supports.push({supportId:s.id,portId:s.port_id,positionM:at,positionStoredMm:positionOK?workbenchMToStoredMm(at):null,
   restraint6dof:Array.isArray(s.restraint_6dof)?copy(s.restraint_6dof):null,orientation:s.orientation??null,hostMemberId:host?.id??null,baseplate:{B_mm:bp.plate_B_mm??null,L_mm:bp.plate_L_mm??null,t_mm:bp.plate_t_mm??null,boltCount:bp.n_bolts??null,boltDia:bp.bolt_dia??null,boltGrade:bp.bolt_grade??null,edge_mm:bp.edge_dist_mm??null,embedment_mm:bp.embed_depth_mm??null,detailRef:bp.detail_reference??null},footprintStoredMm:footprint,
   foundationId:s.foundation_id??null,sleeperId:s.sleeper_id??null,pad:pad?{B_m:pad.B_m,L_m:pad.L_m,h_m:pad.h_m,center_xz_m:copy(pad.center_xz_m),pedestal_m:pad.pedestal_m,pedestal_h_m:pad.pedestal_h_m}:null,baseDesignStatus:entries[s.id]?.status??'NOT_EVALUATED',foundationDesignStatus:body?.component_design?.foundations?.[s.foundation_id]?.status??'NOT_EVALUATED',loadState:!body?'NOT_RUN_OR_STALE':sourceRow?'REPORTED':'NOT_EVALUATED'});
  if(!positionOK)holds.push({supportId:s.id,reason:'Support coordinate/port identity missing or ambiguous'});
  if(!footprint)holds.push({supportId:s.id,reason:'Explicit floor-baseplate dimensions and host orientation required for plan'});
  if(!body){holds.push({supportId:s.id,reason:'Exact current solved snapshot unavailable; no current civil reaction values'});continue;}
  if(!sourceRow||sourceRow.action_basis!=='support_on_structure'){holds.push({supportId:s.id,reason:'Reaction record absent or action basis not declared'});continue;}
  for(const group of ['ULS','SLS']){
    const combos=sourceRow[group+'_combos']??{},declared=body.combination_factors?.[group]??{};
    const names=new Set([...Object.keys(declared),...Object.keys(combos)]);
    for(const id of names){
      const vector=keys.map(k=>combos[id]?.[k]);
      if(!vector.every(finite)){holds.push({supportId:s.id,caseId:id,reason:'Complete concurrent six-component reaction unavailable'});continue;}
      const eq=body.equilibrium_by_combo?.[id]?.status??'NOT_EVALUATED',frame=body.frame_analysis_status??'NOT_EVALUATED',loadBasisStatus=body.load_case_coverage?.design_basis_status??'NOT_REPORTED',loadHold=!!loadCoverageNotice(body.load_case_coverage),frameHold=eq!=='PASS'||!positionOK||!['PASS','REVIEW'].includes(frame);
      const reuseDisposition=frameHold?'DIAGNOSTIC_ONLY_FRAME_OR_EQUILIBRIUM_NOT_PASS':loadHold?'DIAGNOSTIC_ONLY_LOAD_BASIS_UNQUALIFIED':coupledHold?'DIAGNOSTIC_ONLY_RIGID_REFERENCE_COUPLED_STUDY':'REVIEW_ONLY_NOT_DESIGN_APPROVAL';
      cases.push({supportId:s.id,portId:s.port_id,group,comboId:id,factors:declared[id]??null,positionM:at,
        supportOnStructure:Object.fromEntries(keys.map((k,i)=>[k,clean(vector[i])])),
        structureOnSupport:Object.fromEntries(keys.map((k,i)=>[k,clean(-vector[i])])),
        basis:'Same named solved combination; global Y-up; datum at support port; action reversal only, no transport to footing underside',
        equilibriumStatus:eq,status:frameHold||loadHold||coupledHold?'REVIEW_DIAGNOSTIC':'REPORTED_CONCURRENT',frameAnalysisStatus:frame,loadBasisStatus,reuseDisposition,method:body.analysis_method??'NOT_REPORTED',inputSha256:result.input_sha256});
    }
  }
 }
 return {schema:'steel-sections/civil-handover-v1',projectId:model.project_id,status:result?'SOURCE_BOUND_FRAME_ACTIONS_NOT_DESIGN_APPROVAL':'GEOMETRY_ONLY_NOT_RUN_OR_STALE',resultInputSha256:result?.input_sha256??null,resultBasis:coupledHold?'RIGID_REFERENCE_ONLY_COUPLED_STUDY':'ORDINARY_FRAME_RESULT',axisBasis:'Workbench global +Y up; force kN, moment kN·m, support origins m. Plan storage +Z up mm.',supports,cases,holds,quantityRegister:buildCivilQuantities(model),warning:'Current support-on-structure reactions and equal opposite structure-on-support actions are at the exact support datum. Do not treat envelope extremes as concurrent or transport to footing plane without explicit offset.'};
}
const csv=v=>{let s=String(v??'');if(typeof v==='string'&&/^[\s\u0000-\u001f]*[=+\-@]/u.test(s))s="'"+s;return '"'+s.replaceAll('"','""')+'"';};
export function civilHandoverCSV(report){
 const rows=[['support','port','group','named combination','datum X m','datum Y m','datum Z m','action direction','Fx kN','Fy kN','Fz kN','Mx kNm','My kNm','Mz kNm','equilibrium','record coverage','solver method','input sha256','frame analysis status','load basis status','reuse disposition']];
 for(const c of report.cases)rows.push([c.supportId,c.portId,c.group,c.comboId,...(c.positionM??[null,null,null]),'structure_on_support',...keys.map(k=>c.structureOnSupport[k]),c.equilibriumStatus,c.status,c.method,c.inputSha256,c.frameAnalysisStatus,c.loadBasisStatus,c.reuseDisposition]);
 for(const s of report.supports.filter(s=>!report.cases.some(c=>c.supportId===s.supportId)))rows.push([s.supportId,s.portId,null,null,...(s.positionM??[null,null,null]),'NOT_EVALUATED',...Array(6).fill(null),null,s.loadState,null,null,null,null,'DIAGNOSTIC_ONLY_NO_CURRENT_SOURCE']);
 return rows.map(r=>r.map(csv).join(',')).join('\r\n');
}
export function civilSupportPlanSVG(report){
 const solids=(report.quantityRegister?.concrete??[]).flatMap(q=>{
  const rectangle=(c,w,h)=>[[c[0]-w/2,c[1]-h/2],[c[0]+w/2,c[1]-h/2],[c[0]+w/2,c[1]+h/2],[c[0]-w/2,c[1]+h/2]].map(p=>[1000*p[0],-1000*p[1]]);
  if(q.kind==='PAD'&&q.centerXZ_m)return [{id:q.id,kind:q.kind,points:rectangle(q.centerXZ_m,q.dimensionsM[0],q.dimensionsM[1])}];
  if(q.kind==='PEDESTALS')return (q.centresXZ_m??[]).map((p,i)=>({id:q.supportIds[i],kind:q.kind,points:rectangle(p,q.dimensionsM[0],q.dimensionsM[1])}));
  if(q.kind==='RC_SLEEPER'){
   const a=q.p1XYZ_m,b=q.p2XYZ_m,L=Math.hypot(b[0]-a[0],b[2]-a[2]);if(L<=1e-8||Math.abs(a[1]-b[1])>1e-6)return [];
   const nx=-(b[2]-a[2])/L*q.dimensionsM[1]/2,nz=(b[0]-a[0])/L*q.dimensionsM[1]/2;
   return [{id:q.id,kind:q.kind,points:[[a[0]+nx,a[2]+nz],[b[0]+nx,b[2]+nz],[b[0]-nx,b[2]-nz],[a[0]-nx,a[2]-nz]].map(p=>[1000*p[0],-1000*p[1]])}];
  }return [];
 });
 const all=report.supports.flatMap(s=>{let a=s.positionStoredMm?[s.positionStoredMm.slice(0,2)]:[];if(s.footprintStoredMm)a.push(...s.footprintStoredMm);if(s.pad&&positive(s.pad.B_m)&&positive(s.pad.L_m)&&s.pad.center_xz_m?.length===2&&s.pad.center_xz_m.every(finite)){let [x,z]=s.pad.center_xz_m;a.push([1000*(x-s.pad.B_m/2),-1000*(z-s.pad.L_m/2)],[1000*(x+s.pad.B_m/2),-1000*(z+s.pad.L_m/2)]);}return a});all.push(...solids.flatMap(s=>s.points));
 const xs=all.map(p=>p[0]),ys=all.map(p=>p[1]),xmin=xs.length?Math.min(...xs):0,xmax=xs.length?Math.max(...xs):0,ymin=ys.length?Math.min(...ys):0,ymax=ys.length?Math.max(...ys):0;
 const scale=Math.max((xmax-xmin)/330,(ymax-ymin)/210,.5),P=p=>[25+(p[0]-xmin)/scale,30+(ymax-p[1])/scale];
 const parts=[`<svg xmlns="http://www.w3.org/2000/svg" width="420mm" height="297mm" viewBox="0 0 420 297"><style>text{font-family:Arial,sans-serif;fill:#193249;font-size:3px}.head{font-size:5px;font-weight:bold}.warn{fill:#a64917;font-weight:bold}.pad{fill:#f0eeee;stroke:#64778a;stroke-width:.45}.plate{fill:#d8eef9;stroke:#125a83;stroke-width:.5}.sleeper{fill:#e4eddc;stroke:#5e8552;stroke-width:.5}.pedestal{fill:#f6e6d5;stroke:#825f32;stroke-width:.4}.point{fill:#193249}</style><rect x="2" y="2" width="416" height="293" fill="white" stroke="#35495c" stroke-width=".5"/>`,
 `<text x="9" y="11" class="head">${text(report.projectId)} — CIVIL SUPPORT PLAN</text><text x="411" y="11" text-anchor="end" class="warn">DRAFT / NO FOUNDATION APPROVAL</text><text x="9" y="17">${text(report.status)} • projected plan scale 1:${f(scale)} • datum at support port</text>`];
 const seen=new Set();
 for(const s of solids){const a=P(s.points[0]);parts.push('<polygon data-civil-solid="'+text(s.id)+'" points="'+s.points.map(p=>P(p).map(f).join(',')).join(' ')+'" class="'+(s.kind==='RC_SLEEPER'?'sleeper':s.kind==='PEDESTALS'?'pedestal':'pad')+'"/>','<text x="'+f(a[0]+2)+'" y="'+f(a[1]+4)+'">'+text(s.id)+'</text>');if(s.kind==='PAD')seen.add(s.id);}

 for(const s of report.supports){
  if(s.pad&&s.foundationId&&!seen.has(s.foundationId)&&positive(s.pad.B_m)&&positive(s.pad.L_m)&&s.pad.center_xz_m?.length===2&&s.pad.center_xz_m.every(finite)){
   seen.add(s.foundationId);const [x,z]=s.pad.center_xz_m,a=P([1000*(x-s.pad.B_m/2),-1000*(z-s.pad.L_m/2)]);
   parts.push(`<rect x="${f(a[0])}" y="${f(a[1])}" width="${f(s.pad.B_m*1000/scale)}" height="${f(s.pad.L_m*1000/scale)}" class="pad"/><text x="${f(a[0]+2)}" y="${f(a[1]+4)}">${text(s.foundationId)}</text>`);
  }
  if(s.footprintStoredMm)parts.push(`<polygon points="${s.footprintStoredMm.map(p=>P(p).map(f).join(',')).join(' ')}" class="plate"/>`);
  if(s.positionStoredMm){const [x,y]=P(s.positionStoredMm.slice(0,2));parts.push(`<circle cx="${f(x)}" cy="${f(y)}" r="1" class="point"/><text x="${f(x+3)}" y="${f(y-2)}">${text(s.supportId)}</text>`);}
 }
 parts.push(`<text x="9" y="264" class="warn">${report.supports.length} support records; ${report.cases.length} concurrent case vectors; ${report.holds.length} explicit geometry/result holds.</text><text x="9" y="271">Explicit pad, pedestal, sleeper and plate footprints where present; saved trench is separate. No inferred anchor positions, geotechnical or footing design.</text><text x="9" y="278">Download civil load data for same-case signed six actions at original support datum, not envelope-derived forces.</text></svg>`);
 return parts.join('');
}
