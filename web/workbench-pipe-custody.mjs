// Fail closed for source-linked actions; user-authored loads are independent.
const AXES=['FX','FY','FZ','MX','MY','MZ'];
const ABSOLUTE=new Set(['SUS','SUS2','OPE1','OPE2','HYD']);
const ROTATIONS={'zup-x':[[0,1],[2,1],[1,-1]],'zup-z':[[1,1],[2,1],[0,1]],'zup-negx':[[0,-1],[2,1],[1,1]],'zup-negz':[[1,-1],[2,1],[0,-1]]};
const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const vec=(x,n)=>Array.isArray(x)&&x.length===n&&x.every(Number.isFinite);
const equal=(a,b)=>a===b||(Array.isArray(a)&&Array.isArray(b)&&a.length===b.length&&a.every((x,i)=>equal(x,b[i])))||(obj(a)&&obj(b)&&Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&equal(a[k],b[k])));
const close=(a,b,n)=>vec(a,n)&&vec(b,n)&&a.every((x,i)=>Math.abs(x-b[i])<=1e-12*Math.max(Math.abs(x),Math.abs(b[i])));
export const isPipeSourceLoad=l=>typeof l?.id==='string'&&(l.id.startsWith('PCD-')||Object.keys(l?.actions_by_case??{}).some(c=>c.startsWith('PCD_')));
const fields=['id','target_type','target_id','xyz_m','station_ratio','interface_kind','friction_mu','action_reference','eccentricity_xyz_m','actions_by_case'];
export function pipeCustodyIssues(model){
  const issues=[],err=(id,detail)=>issues.push({id,detail:'Pipe source custody '+id+': '+detail});
  const history=model?.metadata?.pipe_reaction_imports??[];
  if(!Array.isArray(history)){err('history','invalid receipt history');return issues;}
  const byId=new Map();
  for(const record of history){
    if(!obj(record)||record.schema!=='pcd-review-v1'||!obj(record.source)||!Array.isArray(record.rows)||!Array.isArray(record.loadSnapshots)){err('history','invalid receipt structure');continue;}
    const s=record.source;
    if(typeof s.sha256!=='string'||typeof s.fingerprint!=='string'||!/^[a-f0-9]{64}$/.test(s.sha256)||!/^[a-f0-9]{8}$/.test(s.fingerprint)||s.exportFreshness!=='DONE'||!Object.hasOwn(ROTATIONS,record.axes)){err('history','invalid source SHA-256, freshness, fingerprint or axis mapping');continue;}
    const rows=new Map(),ids=new Set();
    for(const r of record.rows){
      if(!obj(r)||typeof r.loadId!=='string'){err('history','invalid source case row');continue;}
      if(!rows.has(r.loadId))rows.set(r.loadId,[]);rows.get(r.loadId).push(r);
    }
    for(const snap of record.loadSnapshots){
      if(!obj(snap)||typeof snap.id!=='string'||ids.has(snap.id)){err('history','invalid or duplicate source snapshot');continue;}
      ids.add(snap.id);if(!byId.has(snap.id))byId.set(snap.id,[]);byId.get(snap.id).push({s,axes:record.axes,snap,rows:rows.get(snap.id)??[]});
    }
    if(ids.size!==rows.size||[...ids].some(id=>!rows.has(id)))err('history','snapshot/row identity mismatch');
  }
  const scenario=model?.metadata?.pipe_hypothetical_scenario;
  const hypothetical=(model?.interface_loads??[]).filter(l=>String(l?.id??'').startsWith('HYP-PCD-')||Object.keys(l?.actions_by_case??{}).some(c=>c.startsWith('HYP_PCD_')));
  if(scenario!=null||hypothetical.length){
    if(!obj(scenario)||scenario.schema!=='pcd-hypothetical-v1'||typeof scenario.reason!=='string'||!scenario.reason.trim()||!Array.isArray(scenario.original_receipts)||!scenario.original_receipts.length||!Array.isArray(scenario.original_loads)||!scenario.original_loads.length||typeof model.project_id!=='string'||!model.project_id.endsWith('-HYPOTHETICAL'))err('project','hypothetical actions require a separate named study and original source custody/reason');
    if((model.interface_loads??[]).some(isPipeSourceLoad)||history.length)err('project','do not mix actual source actions with the hypothetical scenario');
    const cases=new Set(hypothetical.flatMap(l=>Object.keys(l?.actions_by_case??{}).filter(c=>c.startsWith('HYP_PCD_'))));
    if(hypothetical.length){
      if(!model.load_combinations?.ULS||!model.load_combinations?.SLS||[...['ULS','SLS']].some(g=>{
        const used=new Set();for(const factors of Object.values(model.load_combinations?.[g]??{})){
          const active=[...cases].filter(c=>Number.isFinite(factors[c])&&factors[c]!==0);if(active.length>1||active.some(c=>factors[c]<=0))return true;active.forEach(c=>used.add(c));
        }return used.size!==cases.size;
      }))err('project','hypothetical absolute cases require separate explicit positive ULS/SLS combinations');
    }
  }
  const digests=new Set(),seen=new Set(),srcCases=new Map(),targetCases=new Map();
  for(const l of model?.interface_loads??[]){
    if(!isPipeSourceLoad(l)&&!byId.has(l?.id))continue;
    const matches=byId.get(l.id)??[];
    if(matches.length!==1){err(l.id,'exactly one original reviewed receipt required; copied/unreviewed source actions cannot be solved');continue;}
    const {s,axes,snap,rows}=matches[0];digests.add(s.sha256);
    if(fields.some(k=>!equal(l[k]??null,snap[k]??null)))err(l.id,'current analytical action or target differs from reviewed source snapshot; remove/re-import with reviewed mapping');
    if(!rows.length||l.target_type!=='member'){err(l.id,'missing source case rows or unsupported target');continue;}
    const target=model.members?.find(m=>m.id===l.target_id);
    if(!target||!Number.isFinite(l.station_ratio)||!vec(l.xyz_m,3)||Math.hypot(...['x','y','z'].map((a,i)=>l.xyz_m[i]-(target[a+'i_m']+(target[a+'j_m']-target[a+'i_m'])*l.station_ratio)))>1e-6)err(l.id,'reviewed target station no longer matches member geometry');
    const cases=new Set(),nodes=new Set();
    for(const r of rows){
      const {node,sourceCase:sc,targetCase:tc}=r;
      if(typeof node!=='string'||!node||!ABSOLUTE.has(sc)||typeof tc!=='string'||!tc.startsWith('PCD_')){err(l.id,'invalid source node or absolute case identity');continue;}
      nodes.add(node);const key=JSON.stringify([s.sha256,node,sc]);
      if(seen.has(key)||cases.has(tc))err(l.id,'duplicate active source node/case or target case');
      seen.add(key);cases.add(tc);
      if((srcCases.has(sc)&&srcCases.get(sc)!==tc)||(targetCases.has(tc)&&targetCases.get(tc)!==sc))err(l.id,'inconsistent source/target case map');
      srcCases.set(sc,tc);targetCases.set(tc,sc);
      if(r.fingerprint!==s.fingerprint||r.sourceStatus!=='CALCULATED'||r.sourceBasis!==sc)err(l.id,'invalid source case status or fingerprint');
      const raw=r.rawSupportOnPipe_N_Nmm,o=r.offset_mm;
      if(!vec(raw,6)||!vec(o,3)){err(l.id,'incomplete original six actions or offset');continue;}
      const rot=ROTATIONS[axes],f=rot.map(([i,k])=>-raw[i]*k/1000),m=rot.map(([i,k])=>-raw[3+i]*k/1e6),converted=[...f,...m],row=l.actions_by_case?.[tc]??{};
      if(Object.keys(row).length!==6||!close(AXES.map(k=>row[k]),converted,6)||!close(r.loadOnSteel_kN_kNm,converted,6)||[...rot,...rot].some(([i],j)=>converted[j]===0&&raw[i+(j>=3?3:0)]!==0))err(l.id,'signed source vector does not reconcile with active action');
      const offset=o.map(x=>x/1000),[x,y,z]=offset,[fx,fy,fz]=f;
      if(!['target','interface'].includes(r.reference)||(r.reference==='target'&&offset.some(Boolean))||r.reference!==l.action_reference||!equal(offset,l.eccentricity_xyz_m)||r.targetMember!==l.target_id||!equal(r.targetXYZ_m,l.xyz_m))err(l.id,'source datum, mapped member, offset or XYZ no longer reconciles');
      const atTarget=r.reference==='interface'?[m[0]+y*fz-z*fy,m[1]+z*fx-x*fz,m[2]+x*fy-y*fx]:m;
      if(!close(r.targetMoment_kNm,atTarget,3))err(l.id,'reviewed target moment is inconsistent with r × F');
    }
    if(nodes.size!==1||cases.size!==Object.keys(l?.actions_by_case??{}).length||Object.keys(l?.actions_by_case??{}).some(c=>!cases.has(c)))err(l.id,'receipt must cover one exact source node and every live case');
  }
  if(digests.size>1)err('project','multiple active source file digests; remove superseded actions and re-import one reviewed original');
  return issues;
}
// Do not mutate original custody history in an ordinary project edit. Opening a
// separate saved project is a separate operation and still checked at solve.
export function assertPipeCustodyEdit(before,after,reason){
  const old=before?.metadata?.pipe_reaction_imports??[],next=after?.metadata?.pipe_reaction_imports??[];
  if(['new_blank_model','support_template_load'].includes(reason))return;
  if(Array.isArray(old)&&old.length&&(!Array.isArray(next)||!equal(old,next.slice(0,old.length))))throw Error('Original pipe source receipts are immutable; restore the project or remove the linked load, not its receipt.');
  if(before?.metadata?.pipe_hypothetical_scenario&&!equal(before.metadata.pipe_hypothetical_scenario,after?.metadata?.pipe_hypothetical_scenario))throw Error("Original hypothetical scenario custody is immutable.");
  if(reason!=='import_pipe_reactions'&&Array.isArray(next)&&Array.isArray(old)&&next.length!==old.length)throw Error('Add source receipts only through reviewed PipeComponentData import.');
  // An invalid imported draft can still be repaired; no new defect is allowed.
  const prior=new Set(pipeCustodyIssues(before).map(x=>x.detail));
  const issue=pipeCustodyIssues(after).find(x=>!prior.has(x.detail));
  if(issue)throw Error(issue.detail);
}

// Export a separate study project, never mix a derived action with actual
// source cases or silently copy a source receipt. The loaded study is visibly
// hypothetical; editing it does not make its actions source-verified.
export function createPipeHypotheticalScenario(model,{reason,confirmed}={}){
  if(confirmed!==true||typeof reason!=='string'||!reason.trim()||reason.trim().length>500)throw Error('Explicit hypothetical scenario confirmation and reason (1–500 characters) required.');
  const issues=pipeCustodyIssues(model);if(issues.length)throw Error(issues[0].detail);
  const actual=(model.interface_loads??[]).filter(isPipeSourceLoad);
  if(!actual.length||!model.load_combinations?.ULS||!model.load_combinations?.SLS||model.metadata?.pipe_hypothetical_scenario)throw Error('A reconciled source project with reviewed explicit separate ULS/SLS cases is required.');
  const next=structuredClone(model),rename=c=>c.startsWith('PCD_')?'HYP_'+c:c;
  if((next.interface_loads??[]).some(l=>String(l?.id??'').startsWith('HYP-PCD-')||Object.keys(l?.actions_by_case??{}).some(c=>c.startsWith('HYP_PCD_'))))throw Error('Existing hypothetical study actions cannot be mixed.');
  next.project_id=(model.project_id||'Workbench')+'-HYPOTHETICAL';
  next.interface_loads=next.interface_loads.map(l=>isPipeSourceLoad(l)?{...l,id:'HYP-'+l.id,label:'HYPOTHETICAL · '+l.label,actions_by_case:Object.fromEntries(Object.entries(l.actions_by_case).map(([c,v])=>[rename(c),v]))}:l);
  next.load_combinations=Object.fromEntries(Object.entries(next.load_combinations).map(([g,combos])=>[g,Object.fromEntries(Object.entries(combos).map(([c,f])=>[c,Object.fromEntries(Object.entries(f).map(([k,v])=>[rename(k),v]))]))]));
  next.metadata={...next.metadata,pipe_hypothetical_scenario:{schema:'pcd-hypothetical-v1',reason:reason.trim(),source_project:model.project_id,original_receipts:structuredClone(model.metadata.pipe_reaction_imports),original_loads:structuredClone(actual),basis:'Hypothetical manually editable engineering study; NOT original verified source actions.'}};
  delete next.metadata.pipe_reaction_imports;
  return next;
}
