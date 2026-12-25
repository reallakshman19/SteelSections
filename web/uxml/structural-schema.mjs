// Bounded validator for exactly the keywords used by the pinned author-supplied
// structural v2.1 schema. Unknown schema keywords fail closed during review.
// Semantic graph/engineering issues are handled separately.
const supported=new Set(['$schema','$id','$defs','$ref','title','description','default','format','type','enum','const','properties','required','items','minimum','exclusiveMinimum','minItems','maxItems','additionalProperties']);
const obj=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const valueType=(x,t)=>t==='null'?x===null:t==='object'?obj(x):t==='array'?Array.isArray(x):t==='number'?typeof x==='number'&&Number.isFinite(x):t==='integer'?Number.isInteger(x):typeof x===t;
const eq=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
export function validatePinnedV21(schema,data){
 const issues=[],push=(path,msg)=>{if(issues.length<2000)issues.push({severity:'ERROR',code:'SCHEMA',entityId:path,message:msg})};
 function lint(s,depth=0){if(!obj(s)||depth>128)throw Error('Unsupported schema declaration');for(const k of Object.keys(s))if(!supported.has(k))throw Error('Unsupported schema keyword '+k);
  for(const k of ['properties','$defs'])for(const v of Object.values(s[k]??{}))lint(v,depth+1);
  if(s.items)lint(s.items,depth+1);
  if(obj(s.additionalProperties))lint(s.additionalProperties,depth+1);
 }
 lint(schema);
 function visit(s,x,path,depth=0){
  if(depth>128){push(path,'Schema traversal limit exceeded');return;}
  if(s.$ref){const m=/^#\/\$defs\/([^/]+)$/.exec(s.$ref);if(!m||!Object.hasOwn(schema.$defs??{},m[1]))throw Error('Unsupported source schema reference '+s.$ref);visit(schema.$defs[m[1]],x,path,depth+1);}
  if(s.type&&!(Array.isArray(s.type)?s.type:[s.type]).some(t=>valueType(x,t))){push(path,'Expected '+JSON.stringify(s.type));return;}
  if(Object.hasOwn(s,'const')&&!eq(s.const,x))push(path,'Value differs from required constant');
  if(s.enum&&!s.enum.some(t=>eq(t,x)))push(path,'Value not in allowed enum');
  if(typeof x==='number'){if(s.minimum!==undefined&&x<s.minimum)push(path,'Value below minimum '+s.minimum);if(s.exclusiveMinimum!==undefined&&x<=s.exclusiveMinimum)push(path,'Value must exceed '+s.exclusiveMinimum);}
  if(Array.isArray(x)){
   if(s.minItems!==undefined&&x.length<s.minItems)push(path,'Too few records');
   if(s.maxItems!==undefined&&x.length>s.maxItems)push(path,'Too many records');
   if(s.items)x.forEach((v,i)=>visit(s.items,v,path+'/'+i,depth+1));
  }
  if(obj(x)){
   for(const k of s.required??[])if(!Object.hasOwn(x,k))push(path+'/'+k,'Required property missing');
   for(const [k,v] of Object.entries(x)){
    if(Object.hasOwn(s.properties??{},k))visit(s.properties[k],v,path+'/'+k,depth+1);
    else if(s.additionalProperties===false)push(path+'/'+k,'Additional property not permitted');
    else if(obj(s.additionalProperties))visit(s.additionalProperties,v,path+'/'+k,depth+1);
   }
  }
  // JSON Schema date-time is an annotation in this edition unless a caller
  // separately requests format assertion. The v2.1 source uses format date-time
  // only; preserve the supplied token rather than silently localizing it.
 }
 visit(schema,data,'');
 return {valid:issues.length===0,issues,scope:'Pinned v2.1 shape only, not engineering qualification'};
}
let pending;
export async function loadV21Schema(){
 if(!pending)pending=fetch(new URL('./schema/uxml-topology-v2.1.schema.json',import.meta.url)).then(r=>{if(!r.ok)throw Error('Cannot load pinned v2.1 schema');return r.json()}).catch(e=>{pending=null;throw e});
 return pending;
}
