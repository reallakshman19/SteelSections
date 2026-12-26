// Stored physical resistance declarations are not silently re-used after
// changes to their connected section/material/port context.
function context(model,port){
  const p=(model.joint_ports??[]).find(x=>x.id===port);
  if(!p)return null;
  const names=new Map((model.custom_sections??[]).map(x=>[x.name,x]));
  const members=(model.members??[]).filter(m=>m.ni_port===port||m.nj_port===port).map(m=>({
    id:m.id,i:m.ni_port,j:m.nj_port,section:m.section,custom:names.get(m.section)??null,
    binding:model.metadata?.published_section_bindings?.[m.section]??null,
    roll:m.rotation_deg??0,rotated90:!!m.rotated_90,
    chord:["x","y","z"].map(k=>m[k+"j_m"]-m[k+"i_m"])
  })).sort((a,b)=>a.id.localeCompare(b.id));
  return {code:model.code_basis,grade:model.grade,port,kind:p.connection_kind,offset:p.eccentric_offset_xyz_m??[0,0,0],spec:p.spec??"",support:(model.supports??[]).some(s=>s.port_id===port),members};
}
function equal(a,b){
  if(typeof a==="number"&&typeof b==="number")return Number.isFinite(a)&&Number.isFinite(b)&&Math.abs(a-b)<=1e-8;
  if(a===b)return true;
  if(!a||!b||typeof a!=="object"||typeof b!=="object"||Array.isArray(a)!==Array.isArray(b))return false;
  return Object.keys(a).length===Object.keys(b).length&&Object.keys(a).every(k=>Object.hasOwn(b,k)&&equal(a[k],b[k]));
}
export function staleConnections(before,after){
 const defs=before.design_opts?.joint_connection_checks??[];
 if(!Array.isArray(defs)||!defs.length)return [];
 return defs.filter(s=>s&&!(s.reconfirm_required===true)&&!equal(context(before,s.port_id),context(after,s.port_id))).map(s=>[s.member_id,s.end]);
}
export const RECONFIRM_REASON="Connected sections, geometry, joint datum, code or grade changed. Reconfirm actual physical resistance inputs.";
export function markStaleConnections(before,after,reason,reviewedConnectionEnds=[]){
 if(reason==="joint_connection")return 0; // editor requires explicit reconfirmation before writing a replacement.
 const keys=staleConnections(before,after);
 // Only the exact explicitly reviewed replacement(s) from the native batch
 // planner may clear a prior flag, and only while their context is unchanged.
 // Untouched stale connections and any changed geometry/grade stay stale.
 const reviewed=s=>reason==="reviewed_native_batch"&&Array.isArray(reviewedConnectionEnds)&&
   reviewedConnectionEnds.some(v=>Array.isArray(v)&&v[0]===s.member_id&&v[1]===s.end)&&
   s.reconfirm_required!==true&&!!s.connection_context?.sections_sha256&&
   equal(context(before,s.port_id),context(after,s.port_id));
 const previous=before.design_opts?.joint_connection_checks;
 if(Array.isArray(previous))for(const s of previous)if(s?.reconfirm_required===true)keys.push([s.member_id,s.end]);
 if(!keys.length)return 0;
 let count=0;
 if(Array.isArray(after.design_opts?.joint_connection_checks))for(const s of after.design_opts.joint_connection_checks){
   if(s&&keys.some(([m,e])=>s.member_id===m&&s.end===e)&&!reviewed(s)){
     s.reconfirm_required=true;
     s.reconfirm_reason=RECONFIRM_REASON;
     count++;
   }
 }
 return count;
}
