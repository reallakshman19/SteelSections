// Versioned, byte-preserving intake for the existing native schedule planner.
// Portable field rows declare their actual engineering units explicitly.
// Reading/importing prepares native JSON only: it never stages or applies edits.
import {parseNativeBatch,parseUniqueJSON} from "./workbench-reviewed-native-plan.mjs";
import {matKeys,topKeys,starterKeys,sleeperFaces} from "./workbench-site-detail.mjs";

export const PORTABLE_NATIVE_SCHEMA="workbench-native-batch-portable/1";
export const PORTABLE_NATIVE_FORMATS=Object.freeze(["csv","tsv","json"]);
const CSV_HEADER=["schema","project","source","operation","family","target_json","field","unit","value_json"];
const fail=m=>{throw Error(m);};
const plain=x=>x!==null&&typeof x==="object"&&!Array.isArray(x);
const exact=(x,keys,label)=>{if(!plain(x)||Object.keys(x).sort().join(",")!==[...keys].sort().join(","))fail(label+" requires exactly: "+keys.join(", "));};
const requiredText=(x,label)=>{if(typeof x!=="string"||!x.trim()||x!==x.trim())fail("Explicit "+label+" is required.");return x;};
const ptr=path=>"/"+path.map(k=>k.replace(/~/g,"~0").replace(/\//g,"~1")).join("/");
function pathOf(field){
  if(typeof field!=="string"||!field.startsWith("/"))fail("Use an explicit JSON Pointer field path.");
  const path=field.slice(1).split("/").map(part=>{
    if(!part||/~(?![01])/g.test(part))fail("Invalid source field path "+field+".");
    return part.replace(/~1/g,"/").replace(/~0/g,"~");
  });
  if(ptr(path)!==field)fail("Noncanonical source field path "+field+".");
  return path;
}
const stubUnits={host_member_id:"id",load_id:"id",station_mm:"mm",face_mode:"enum",axis:"enum",major_axis:"enum",height_mm:"mm",section:"id",force_mode:"enum",exclude_self_weight:"boolean",base_xyz_mm:"mm",force_xyz_mm:"mm"};
const jointUnits={member_id:"id",end:"enum",type:"enum",plane:"enum",reference:"text",offset_nuv_mm:"mm",geometry_uv_mm:"mm",plate_bounds_uv_mm:"mm",plate_reference:"text",bearing_rows:"part;kN;kN;kN;kN"};
// The native planner checks which resistance keys apply to the selected code/type.
const parameterUnits={throat_mm:"mm",allowable_mpa:"MPa",fu_mpa:"MPa",beta_w:"1",gamma_m2:"1",shear_capacity_kn:"kN",tension_capacity_kn:"kN",
  diameter_mm:"mm",ply1_t:"mm",ply1_fu:"MPa",ply2_t:"mm",ply2_fu:"MPa",ply2_umin:"mm",ply2_umax:"mm",ply2_vmin:"mm",ply2_vmax:"mm",
  leg_mm:"mm",plate_thickness_mm:"mm",edge_plate_mm:"mm",plate_fu_mpa:"MPa",electrode_mpa:"MPa"};
const groupKeys={bottom:matKeys,top:topKeys,starter:starterKeys};
export function nativePortableUnit(family,field){
  const path=Array.isArray(field)?field:pathOf(field),[a,b,c]=path;
  let unit;
  if(family==="physical-stub"){
    if(path.length===1&&Object.hasOwn(stubUnits,a))unit=stubUnits[a];
    if(path.length===3&&a==="actions_by_case"&&requiredText(b,"case name")&&["FX","FY","FZ","MX","MY","MZ"].includes(c))unit=c[0]==="F"?"kN":"kN·m";
  }else if(family==="joint-connection"){
    if(path.length===1&&Object.hasOwn(jointUnits,a))unit=jointUnits[a];
    if(path.length===2&&a==="parameters"&&Object.hasOwn(parameterUnits,b))unit=parameterUnits[b];
  }else if(family==="foundation-reinforcement"){
    if(path.length===1&&a==="target_id")unit="id";
    if(path.length===3&&a==="groups"&&Object.hasOwn(groupKeys,b)&&groupKeys[b].includes(c))unit=c==="count"?"count":"mm";
  }else if(family==="sleeper-reinforcement"){
    if(path.length===1&&a==="target_id")unit="id";
    if(path.length===3&&a==="faces"&&sleeperFaces.includes(b)&&["bar_mm","count","cover_mm"].includes(c))unit=c==="count"?"count":"mm";
  }
  if(!unit)fail("Unknown portable field "+family+" "+ptr(path)+". Use the native JSON editor for unsupported features.");
  return unit;
}
function exactTarget(op){
  const target=op.family==="physical-stub"?[op.host_member_id,op.load_id]:
    op.family==="joint-connection"?[op.member_id,op.end]:
    ["foundation-reinforcement","sleeper-reinforcement"].includes(op.family)?[op.target_id]:null;
  if(!target)fail("Unsupported portable native family "+op.family+".");
  return target.map(x=>requiredText(x,"exact target component"));
}
// Exact finite native number semantics, including a supplied signed zero.
function jsonExact(value){
  if(Object.is(value,-0))return "-0";
  if(Array.isArray(value))return "["+value.map(jsonExact).join(",")+"]";
  if(plain(value))return "{"+Object.entries(value).map(([k,v])=>JSON.stringify(k)+":"+jsonExact(v)).join(",")+"}";
  return JSON.stringify(value);
}
const same=(a,b)=>jsonExact(a)===jsonExact(b);
function validValue(value){
  if(Array.isArray(value)){value.forEach(validValue);return;}
  if(value===null||typeof value==="string"||typeof value==="boolean"||Number.isFinite(value))return;
  fail("Values must be explicit JSON scalars or ordered arrays, finite where numeric.");
}
// Parse duplicate keys with the native parser, additionally avoid a nonzero
// source lexeme silently collapsing to 0 (or Infinity) in JS Number conversion.
function sourceJSON(raw,label){
  let value;try{value=parseUniqueJSON(raw);}catch(e){fail(label+" · "+(e.message||e));}
  const tokens=raw.match(/"(?:[^"\\]|\\.)*"|-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/g)??[];
  for(const token of tokens)if(token[0]!=='"'){
    const n=Number(token);
    if(!Number.isFinite(n)||(n===0&&/[1-9]/.test(token.split(/[eE]/)[0])))fail(label+" contains an out-of-range numeric source value.");
    if(Number.isInteger(n)&&!Number.isSafeInteger(n))fail(label+" contains an integer outside safe native precision.");
  }
  return value;
}
function flatten(op,operation){
  const rows=[],family=requiredText(op.family,"operation family"),target=exactTarget(op);
  const walk=(value,path)=>{
    if(plain(value)){
      const entries=Object.entries(value);
      if(!entries.length)fail("Empty object is not an explicit portable field: "+ptr(path)+".");
      for(const [k,v] of entries)walk(v,[...path,k]);
    }else{
      validValue(value);rows.push({operation,family,target,field:ptr(path),unit:nativePortableUnit(family,path),value});
    }
  };
  for(const [k,v] of Object.entries(op))if(k!=="family")walk(v,[k]);
  return rows;
}
function put(object,path,value){
  let node=object;
  for(const key of path.slice(0,-1)){
    if(!Object.hasOwn(node,key))node[key]=Object.create(null);
    if(!plain(node[key]))fail("Conflicting portable field paths at "+ptr(path)+".");
    node=node[key];
  }
  const leaf=path.at(-1);
  if(Object.hasOwn(node,leaf))fail("Duplicate or conflicting portable field "+ptr(path)+".");
  node[leaf]=value;
}
function reconstruct({schema,project,source,rows},model){
  if(schema!==PORTABLE_NATIVE_SCHEMA)fail("Unsupported portable source schema/version.");
  if(requiredText(project,"project ID")!==model.project_id)fail("Portable source does not match this exact project.");
  requiredText(source,"source document or schedule reference");
  if(!Array.isArray(rows)||!rows.length)fail("Supply explicit portable operation rows.");
  const operations=[];let current=null,index=0,target;
  const checkTarget=()=>{if(current&&!same(exactTarget(current),target))fail("Declared target does not match operation "+index+" exact native identifiers.");};
  for(const row of rows){
    exact(row,["operation","family","target","field","unit","value"],"Portable row");
    if(!Number.isSafeInteger(row.operation)||row.operation<1||![index,index+1].includes(row.operation))fail("Portable operation numbers must be contiguous, in source order, starting at 1.");
    if(!Array.isArray(row.target)||row.target.some(v=>typeof v!=="string"||!v.trim()))fail("Declare an exact target JSON tuple.");
    if(row.operation!==index){
      checkTarget();index=row.operation;target=row.target;current=Object.assign(Object.create(null),{family:requiredText(row.family,"operation family")});operations.push(current);
    }
    if(row.family!==current.family||!same(row.target,target))fail("Conflicting family/target identity within operation "+index+".");
    const path=pathOf(row.field);
    if(row.unit!==nativePortableUnit(row.family,path))fail("Unit mismatch for "+row.field+"; no implicit conversion or inferred units.");
    validValue(row.value);put(current,path,row.value);
  }
  checkTarget();
  const raw=jsonExact({project,source,operations});
  return {raw,schedule:parseNativeBatch(raw,model)};
}
// RFC 4180-style quoted cells (also for TSV). Preserve embedded delimiters,
// quotes and line breaks; reject ambiguous whitespace after closing quotes.
export function parsePortableTable(text,delimiter){
  const rows=[];let row=[],cell="",state="start",ended=false;
  const endCell=()=>{row.push(cell);cell="";state="start";};
  const endRow=()=>{endCell();rows.push(row);row=[];ended=true;};
  for(let i=0;i<text.length;i++){
    const ch=text[i];
    if(state==="quoted"){
      if(ch==='"'){if(text[i+1]==='"'){cell+='"';i++;}else state="after";}
      else cell+=ch;
      ended=false;continue;
    }
    if(ch===delimiter){endCell();ended=false;continue;}
    if(ch==="\n"||ch==="\r"){
      if(ch==="\r"&&text[i+1]!=="\n")fail("Invalid lone carriage return outside a quoted cell.");
      if(ch==="\r")i++;
      endRow();continue;
    }
    if(state==="after")fail("Unexpected characters after a closing quote.");
    if(ch==='"'){
      if(state!=="start")fail("Unexpected quote in an unquoted source cell.");
      state="quoted";
    }else{cell+=ch;state="unquoted";}
    ended=false;
  }
  if(state==="quoted")fail("Unterminated quoted source cell.");
  if(!ended||row.length||cell||state!=="start")endRow();
  return rows;
}
function readTable(text,delimiter){
  const table=parsePortableTable(text,delimiter);
  if(!same(table[0],CSV_HEADER))fail("Portable table header must match exactly: "+CSV_HEADER.join(delimiter));
  if(table.length<2)fail("Supply at least one explicit portable data row.");
  let schema,project,source;
  const rows=table.slice(1).map((cells,i)=>{
    if(cells.length!==CSV_HEADER.length)fail("Portable data row "+(i+2)+" has the wrong column count.");
    const [s,p,ref,operation,family,target_json,field,unit,value_json]=cells;
    if(i===0){schema=s;project=p;source=ref;}
    if(s!==schema||p!==project||ref!==source)fail("Mixed schema, project or source identity in portable rows.");
    if(!/^[1-9]\d*$/.test(operation))fail("Explicit integer operation number is required.");
    return {operation:Number(operation),family,target:sourceJSON(target_json,"Target JSON"),field,unit,value:sourceJSON(value_json,"Value JSON for "+field)};
  });
  return {schema,project,source,rows};
}
const tableText=(bundle,delimiter)=>{
  const cell=v=>{const s=String(v);return s.includes(delimiter)||/["\r\n]/.test(s)?'"'+s.replace(/"/g,'""')+'"':s;};
  return [CSV_HEADER,...bundle.rows.map(r=>[bundle.schema,bundle.project,bundle.source,r.operation,r.family,jsonExact(r.target),r.field,r.unit,jsonExact(r.value)])].map(row=>row.map(cell).join(delimiter)).join("\r\n")+"\r\n";
};
const bytesOf=value=>{
  if(value instanceof ArrayBuffer)return new Uint8Array(value.slice(0));
  if(ArrayBuffer.isView(value))return new Uint8Array(value.buffer.slice(value.byteOffset,value.byteOffset+value.byteLength));
  fail("Supply actual portable UTF-8 bytes.");
};
export async function nativePortableDigest(bytes){
  if(!globalThis.crypto?.subtle)fail("SHA-256 is unavailable in this browser; use the original source editor.");
  return Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",bytes)),b=>b.toString(16).padStart(2,"0")).join("");
}
export async function readNativeBatchPortable(inputBytes,format,model){
  if(!PORTABLE_NATIVE_FORMATS.includes(format))fail("Choose explicit CSV, TSV or versioned JSON format.");
  const bytes=bytesOf(inputBytes);let text;
  try{text=new TextDecoder("utf-8",{fatal:true}).decode(bytes);}catch{fail("Not valid UTF-8 portable source bytes.");}
  const bundle=format==="json"?sourceJSON(text,"Portable JSON"):readTable(text,format==="csv"?",":"\t");
  exact(bundle,["schema","project","source","rows"],"Portable source");
  const result=reconstruct(bundle,model);
  return {...result,format,bytes,source_sha256:await nativePortableDigest(bytes)};
}
export async function writeNativeBatchPortable(raw,format,model){
  if(!PORTABLE_NATIVE_FORMATS.includes(format))fail("Choose explicit CSV, TSV or versioned JSON format.");
  // Protect native source from overflow/underflow during a cross-format export.
  sourceJSON(raw,"Native source JSON");
  const {project,source,operations}=parseNativeBatch(raw,model);
  const bundle={schema:PORTABLE_NATIVE_SCHEMA,project,source,rows:operations.flatMap((op,i)=>flatten(op,i+1))};
  const text=format==="json"?'{\n  "schema":'+jsonExact(bundle.schema)+',\n  "project":'+jsonExact(bundle.project)+',\n  "source":'+jsonExact(bundle.source)+',\n  "rows":[\n    '+bundle.rows.map(jsonExact).join(",\n    ")+'\n  ]\n}\n':tableText(bundle,format==="csv"?",":"\t");
  const bytes=new TextEncoder().encode(text);
  return {format,bytes,source_sha256:await nativePortableDigest(bytes)};
}
export function encodeNativePortableArtifact(receipt){
  const bytes=bytesOf(receipt.bytes);let binary="";
  for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));
  return {format:receipt.format,bytes_base64:btoa(binary),source_sha256:receipt.source_sha256};
}
export async function readNativePortableArtifact(artifact,model){
  exact(artifact,["format","bytes_base64","source_sha256"],"Stored portable artifact");
  let decoded;
  try{decoded=atob(artifact.bytes_base64);if(btoa(decoded)!==artifact.bytes_base64)fail("Noncanonical Base64.");}
  catch{fail("Portable artifact Base64 is invalid.");}
  const bytes=Uint8Array.from(decoded,c=>c.charCodeAt(0));
  if(await nativePortableDigest(bytes)!==artifact.source_sha256)fail("Portable original bytes fail their source SHA-256.");
  return readNativeBatchPortable(bytes,artifact.format,model);
}
