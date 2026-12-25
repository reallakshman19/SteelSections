// Local-only import of a pinned, externally supplied CSV. No live request for
// the dataset, no substitute shapes, no BS or AISC resistance entitlement.
export const AISC_PREFIX="AISC-V16 | ";
export const AISC_SOURCE="AISC v16.0; structural-shapes pinned extract (elastic reference only)";
export const isAiscReference=n=>typeof n==="string"&&n.startsWith(AISC_PREFIX);
const IN=.0254, LB_FT=.45359237/.3048;
const encode=s=>new TextEncoder().encode(s);
const sha=async b=>Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",b)),x=>x.toString(16).padStart(2,"0")).join("");
export async function readAiscBenchmarkCSV(bytes,manifest){
  if(!(bytes instanceof ArrayBuffer)||bytes.byteLength>1e6||await sha(bytes)!==manifest.source_csv_sha256)
    throw Error("AISC CSV hash mismatch; use the pinned structural-shapes extract.");
  const lines=new TextDecoder("utf-8",{fatal:true}).decode(bytes).trimEnd().split(/\r?\n/);
  const header=lines.shift().split(",");
  const idx=manifest.source_fields.map(k=>header.indexOf(k));
  if(idx.some(i=>i<0))throw Error("Missing AISC source columns.");
  const rows=[];
  for(const line of lines){
    // Only W rows selected from the exact digest-pinned ASCII extract. Its
    // W records contain no quoting or embedded separators.
    if(!line.startsWith("W,"))continue;
    const parts=line.split(","),values=idx.map(i=>parts[i]);
    const [type,edi,n]=values;
    if(!Object.hasOwn(manifest.row_sha256,n))continue;
    const digest=await sha(encode(JSON.stringify(values)));
    if(type!=="W"||edi!==n||digest!==manifest.row_sha256[n]||rows.some(r=>r.nominal_designation===n))
      throw Error("AISC source row mismatch or duplicate.");
    const v=Object.fromEntries(manifest.source_fields.slice(3).map((k,i)=>[k,Number(values[i+3])]));
    if(!Object.values(v).every(x=>Number.isFinite(x)&&x>0))throw Error("Missing/nonpositive AISC source value.");
    rows.push({name:AISC_PREFIX+n,section_type:"UB",nominal_designation:n,
      source:AISC_SOURCE,source_line:"AISC v16.0 | "+n+" | "+digest,
      source_csv_sha256:manifest.source_csv_sha256,source_row_sha256:digest,source_values:values,
      source_edition:"AISC Shapes Database v16.0",product_standard:"AISC W (geometry only)",elastic_reference_only:true,
      mass_kg_m:v.W*LB_FT,D:v.d*IN,B:v.bf*IN,t:v.tw*IN,T:v.tf*IN,A:v.A*IN**2,
      Ixx:v.Ix*IN**4,Iyy:v.Iy*IN**4,J:v.J*IN**4,Zxx:v.Sx*IN**3,Zyy:v.Sy*IN**3,
      Sxx:v.Zx*IN**3,Syy:v.Zy*IN**3,rxx:v.rx*IN,ryy:v.ry*IN,Cw_m6:v.Cw*IN**6,
      rts_m:v.rts*IN,ho_m:v.ho*IN,u:null,x:null});
  }
  if(rows.length!==Object.keys(manifest.row_sha256).length)throw Error("Incomplete pinned W-profile coverage.");
  return rows.sort((a,b)=>a.name.localeCompare(b.name));
}
export function mergeAiscProjectSections(model,records){
  const prior=model.custom_sections??[], byName=new Map(prior.map(r=>[r.name,r]));
  const next=structuredClone(model);
  next.custom_sections=structuredClone(prior);
  for(const row of records){
    const old=byName.get(row.name);
    if(old){
      const sort=o=>JSON.stringify(o,(_,v)=>v&&typeof v==="object"&&!Array.isArray(v)?Object.fromEntries(Object.keys(v).sort().map(k=>[k,v[k]])):v);
      if(sort(old)!==sort(row))throw Error("Conflicting embedded AISC source identity: "+row.name);
    }else next.custom_sections.push(structuredClone(row));
  }
  return next;
}
