// Exact local third-party runtime reference. Never mutates the engineering model.
// No CSV or proprietary tables shipped with the app.
export const INTERIM_SHA="4748bc7fa63fddcd9d2460515e49ed0a91a9ae7c18dfb025cf8cf98870f1d3d2";
export const HEADER=Object.freeze(["Type","EDI_Std_Nomenclature","AISC_Manual_Label","W","A","d","Ht","OD","bf","B","tw","tf","tnom","tdes","Ix","Iy","J","b","t","Sx","Sy","Zx","Zy","rx","ry","Cw","C","eo","rts","ho","Iw","Iz","tan(α)"]);
const FAMILIES=Object.freeze({W:289,M:16,S:28,HP:22,C:32,MC:40,L:137,WT:289,MT:14,ST:28,"2L":639,HSS:714,PIPE:51});
export const NOT_SUPPLIED=Object.freeze(["kdes","bf/2tf","h/tw","b/tdes","h/tdes","D/tdes","ro","H","WFD","WFW","official SI entries"]);
const units={
 W:[0.45359237/0.3048,"kg/m"],A:[25.4**2,"mm²"],
 ...Object.fromEntries(["d","Ht","OD","bf","B","tw","tf","tnom","tdes","b","t","rx","ry","eo","rts","ho"].map(k=>[k,[25.4,"mm"]])),
 ...Object.fromEntries(["Ix","Iy","J","Iw","Iz"].map(k=>[k,[25.4**4,"mm⁴"]])),
 ...Object.fromEntries(["Sx","Sy","Zx","Zy","C"].map(k=>[k,[25.4**3,"mm³"]])),
 Cw:[25.4**6,"mm⁶"],"tan(α)":[1,"1"]
};
export function parseCsv(text){
 const rows=[];let row=[],field="",quoted=false,closed=false;
 function push(){row.push(field);field="";closed=false;}
 function end(){push();rows.push(row);row=[];}
 for(let i=0;i<text.length;i++){
  const c=text[i];
  if(quoted){if(c==='"'){if(text[i+1]==='"'){field+='"';i++;}else{quoted=false;closed=true;}}else field+=c;continue;}
  if(c==='"'){if(field||closed)throw Error("Unexpected CSV quote");quoted=true;continue;}
  if(c===','){push();continue;}
  if(c==="\n"||c==="\r"){if(c==="\r"&&text[i+1]==="\n")i++;end();continue;}
  if(closed)throw Error("Unexpected character after CSV quote");
  field+=c;
 }
 if(quoted)throw Error("Unclosed CSV quote");
 if(field||closed||row.length)end();
 return rows;
}
export function parseInterimCsv(text){
 const data=parseCsv(text.replace(/^\uFEFF/,""));
 const head=data.shift();
 if(!head||head.length!==HEADER.length||HEADER.some((v,i)=>head[i]!==v))throw Error("CSV header differs from exact case-sensitive v16 derivative schema");
 const counts=Object.create(null),catalogue=new Map();
 for(const row of data){
  if(row.length!==HEADER.length)throw Error("CSV row width mismatch");
  const raw=Object.fromEntries(HEADER.map((k,i)=>[k,row[i]])),label=raw.AISC_Manual_Label;
  if(!Object.hasOwn(FAMILIES,raw.Type)||!label||!raw.EDI_Std_Nomenclature||catalogue.has(label))throw Error("Invalid family or duplicate/missing shape label");
  const values={};
  for(const key of HEADER.slice(3)){
   const v=raw[key];
   if(v===""){values[key]=null;continue;}
   if(!/^[+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[Ee][+-]?\d+)?$/.test(v))throw Error("Invalid source numeric field: "+key);
   const n=Number(v);
   if(!Number.isFinite(n)||n<=0)throw Error("Nonpositive or nonfinite source field: "+key);
   const [factor,unit]=units[key];
   values[key]={source_value:n,si_value:n*factor,si_unit:unit};
  }
  for(const k of ["W","A","Ix","Iy","Sx","Sy","Zx","Zy","rx","ry"]){if(values[k]===null)throw Error("Missing required reference field: "+k);}
  if(raw.Type==="2L"&&values.J!==null)throw Error("Unexpected double-angle J");
  if(raw.Type!=="2L"&&values.J===null)throw Error("Missing source J");
  counts[raw.Type]=(counts[raw.Type]??0)+1;
  catalogue.set(label,{label,family:raw.Type,edi:raw.EDI_Std_Nomenclature,properties:values,
   missing_fields:HEADER.slice(3).filter(k=>values[k]===null),unprovided_design_fields:[...NOT_SUPPLIED],
   eligibility:"INTERIM_REFERENCE_ONLY",material_grade:null});
 }
 if(catalogue.size!==2299||Object.entries(FAMILIES).some(([k,n])=>counts[k]!==n))throw Error("Unexpected catalogue coverage");
 return {catalogue,counts};
}
export async function loadInterimCsv(bytes){
 const array=bytes instanceof Uint8Array?bytes:new Uint8Array(bytes);
 if(array.byteLength!==270885)throw Error("Source byte length mismatch; only the reviewed derivative is accepted");
 const hash=Array.from(new Uint8Array(await crypto.subtle.digest("SHA-256",array)),v=>v.toString(16).padStart(2,"0")).join("");
 if(hash!==INTERIM_SHA)throw Error("Source checksum mismatch; new editions require separate review");
 return {...parseInterimCsv(new TextDecoder("utf-8",{fatal:true}).decode(array)),sha256:hash};
}
