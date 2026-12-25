// One consumer-side reader for the versioned native engineering status.
// Older exported results are normalized conservatively; never invent a
// physical FAIL from a missing check or a PASS from an old boolean + gap.
const known=x=>typeof x==="number"&&Number.isFinite(x);
const valid=["PASS","FAIL","REVIEW","NOT_EVALUATED","ERROR"];
const normalize=x=>valid.includes(x)?x:"NOT_EVALUATED";
export function aggregateEngineeringStatus(statuses){
  const s=statuses.map(normalize);
  if(!s.length)return "NOT_EVALUATED";
  for(const v of ["FAIL","ERROR","NOT_EVALUATED","REVIEW"])if(s.includes(v))return v;
  return "PASS";
}
export function deflectionReceipt(r){
  const native=r?.engineering_status?.schema==="steel-sections/engineering-status/v1"?r.engineering_status.deflection:null;
  const incomplete=!!r?.deflection_peak?.coverage||native?.coverage_complete===false;
  const measured=known(r?.max_defl_mm)?r.max_defl_mm:null,limit=known(r?.defl_limit_mm)?r.defl_limit_mm:null;
  if(native){
    const status=normalize(native.status);
    // Guard impossible affirmative flags even on a malformed historical export.
    return {...native,status:status==="PASS"&&incomplete?"REVIEW":status};
  }
  const observed=measured!==null&&limit!==null&&limit>0?measured>limit:null;
  let status=valid.includes(r?.deflection_status)?r.deflection_status:
    r?.defl_ok===false||observed===true?"FAIL":incomplete?"REVIEW":r?.defl_ok===true?"PASS":"NOT_EVALUATED";
  if(observed===true)status="FAIL";
  else if(status==="PASS"&&incomplete)status="REVIEW";
  return {status,coverage_complete:!incomplete&&["PASS","FAIL"].includes(status),
    max_mm:measured,limit_mm:limit,coverage:r?.deflection_peak?.coverage??(status==="NOT_EVALUATED"?"NOT_EVALUATED":"LEGACY_REPORTED"),
    observed_exceeds_limit:observed,basis:r?.deflection_peak?.basis,reason:incomplete?"Continuous displacement-field coverage is incomplete.":status==="NOT_EVALUATED"?"Deflection check not reported.":"Legacy reported screening status."};
}
export function equilibriumReceipt(r){
  const native=r?.engineering_status?.schema==="steel-sections/engineering-status/v1"?r.engineering_status.equilibrium:null;
  const raw=r?.equilibrium_by_combo??{},by={};
  const combinations=[...new Set([...Object.keys(raw),...Object.keys(native?.by_combo??{}),...Object.keys(r?.combination_factors?.ULS??{}),...Object.keys(r?.combination_factors?.SLS??{})])];
  for(const name of combinations){
    const p=raw[name]??{},c=native?.by_combo?.[name]??{};
    const status=normalize(c.status??p.status),force_status=normalize(c.force_status??p.force_status??status),moment_status=normalize(c.moment_status??p.moment_status??status);
    by[name]={status:aggregateEngineeringStatus([status,force_status,moment_status]),force_status,moment_status};
  }
  const rows=Object.values(by),counts=Object.fromEntries(valid.map(s=>[s,rows.filter(x=>x.status===s).length]));
  function maximum(key,domain){
    const v=Object.keys(by).filter(k=>["PASS","FAIL"].includes(by[k][domain])&&known(raw[k]?.[key])).map(k=>raw[k][key]);
    return v.length?Math.max(...v):null;
  }
  const status=aggregateEngineeringStatus(rows.map(x=>x.status));
  return {status,by_combo:by,counts,combination_count:rows.length,coverage_complete:rows.length>0&&rows.every(x=>["PASS","FAIL"].includes(x.force_status)&&["PASS","FAIL"].includes(x.moment_status)),
    max_evaluated_force_norm_kn:maximum("force_norm_kn","force_status"),max_evaluated_moment_norm_knm:maximum("moment_norm_knm","moment_status")};
}
export function equilibriumStatusText(r){
  const e=equilibriumReceipt(r),c=e.counts;
  return e.combination_count?e.status+" ("+c.PASS+"/"+e.combination_count+" PASS; "+c.FAIL+" FAIL; "+(c.NOT_EVALUATED+c.REVIEW+c.ERROR)+" incomplete)":"NOT_EVALUATED (no named physical checks reported)";
}
