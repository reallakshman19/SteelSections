// Attribute-only UXML topology container. No general-purpose XML or external entities.
// Decode JSON records exactly once. A bounded transport limit is not a solver limit.
export const V1='uxml-topology-v1',V21='uxml-topology-v2.1';
const V1_ORDER=['Header','Units','Adapter','Sources','Mappings','Pipelines','Components','Anchors','Ports','Segments','Supports','TopologyHints','RayEvidence','LossContract','Diagnostics'];
const V21_ORDER=['Header','Units','Adapter','GridSystem','SectionCatalog','Pipelines','Components','Anchors','Ports','Segments','Nodes','ConnectionTemplates','Connections','Supports','DrawingContract','HoldLedger','MtoSnapshot','LossContract'];
const OBJECTS=new Set(['Header','Units','Adapter','GridSystem','DrawingContract','MtoSnapshot']);
export const UXML_LIMITS=Object.freeze({maxBytes:64*1024*1024,maxRecords:500000});
const OPTIONAL_V21=new Set(['MtoSnapshot','LossContract']);
const record=x=>x!==null&&typeof x==='object'&&!Array.isArray(x);
const fail=m=>{throw new Error('UXML: '+m)};
const XML_CHARS=/[\u0000-\u0008\u000b\u000c\u000e-\u001f\ufffe\uffff]/u;
const validCode=n=>n===9||n===10||n===13||(n>=0x20&&n<=0xd7ff)||(n>=0xe000&&n<=0xfffd)||(n>=0x10000&&n<=0x10ffff);
const entities={amp:'&',lt:'<',gt:'>',quot:'"',apos:"'"};
function decodeXml(value){
  if(XML_CHARS.test(value)||value.includes('<'))fail('illegal XML character in attribute');
  return value.replace(/&(?:#x[0-9a-fA-F]+|#[0-9]+|[A-Za-z]+);|&/g,s=>{
    const k=s.slice(1,-1);
    if(Object.hasOwn(entities,k))return entities[k];
    if(/^#x[0-9a-f]+$/i.test(k)||/^#[0-9]+$/.test(k)){
      const n=k[1]==='x'?Number.parseInt(k.slice(2),16):Number.parseInt(k.slice(1),10);
      if(validCode(n))return String.fromCodePoint(n);
    }
    fail('unknown or illegal entity');
  });
}
const escapeXml=value=>String(value).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&apos;'})[c]);
function attrs(src){
  const out=Object.create(null);
  const a=/\s+([A-Za-z_][\w:.-]*)\s*=\s*(?:"([^"]*)"|'([^']*)')/y;
  let p=0;
  while(p<src.length){
    if(!src.slice(p).trim())break;
    a.lastIndex=p;const m=a.exec(src);if(!m)fail('malformed attribute');
    if(Object.hasOwn(out,m[1]))fail('duplicate attribute '+m[1]);
    out[m[1]]=decodeXml(m[2]??m[3]);p=a.lastIndex;
  }
  return out;
}
// JSON.parse alone accepts repeated keys and overflow-to-Infinity. Reject
// ambiguous engineering records before values are used. The scanner only
// follows JSON's lexical boundaries; JSON.parse checks the grammar first.
export function checkJsonKeys(text){
  const token=/"(?:[^"\\]|\\.)*"|[{}\[\],:]|true|false|null|-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?/gy;
  const stack=[];let p=0,count=0;
  while(p<text.length){
    while(p<text.length&&/\s/.test(text[p]))p++;
    if(p===text.length)break;
    token.lastIndex=p;const m=token.exec(text);if(!m)fail('invalid JSON token');
    p=token.lastIndex;const s=m[0],top=stack.at(-1);
    if(s==='{'||s==='['){if(stack.length>=128)fail('JSON nesting exceeds transport limit');stack.push({kind:s,seen:new Set(),key:s==='{'})}
    else if(s==='}'||s===']')stack.pop();
    else if(s===','){if(top?.kind==='{')top.key=true;}
    else if(s.startsWith('"')&&top?.kind==='{'&&top.key){
      const key=JSON.parse(s);if(top.seen.has(key))fail('duplicate JSON property '+key);top.seen.add(key);top.key=false;
    }else if(/^-?[0-9]/.test(s)&&!Number.isFinite(Number(s)))fail('nonfinite JSON number');
    if(++count>10000000)fail('JSON token budget exceeded');
  }
}
function jsonData(a){
  if(Object.keys(a).length!==1||!Object.hasOwn(a,'data'))fail('expected exactly one data attribute');
  let v;try{v=JSON.parse(a.data)}catch{fail('invalid JSON record')}
  checkJsonKeys(a.data);
  if(!record(v))fail('JSON record must be an object');
  return v;
}
const MTO_KEYS=['grossSteelKg','rolledSteelKg','plateSteelKg','structuralBolts','declaredLinearWeldM'];
export function validateConsumerHistoricalExtension(name,value){
 if(name==='MtoSnapshot'){
  if(!record(value)||Object.keys(value).sort().join('|')!==[...MTO_KEYS].sort().join('|')||MTO_KEYS.some(k=>typeof value[k]!=='number'||!Number.isFinite(value[k])||value[k]<0)||(value.structuralBolts!==Math.trunc(value.structuralBolts)))fail('invalid typed historical MtoSnapshot (no current steel quantity authority)');
 }else if(name==='LossContract'){
  if(!Array.isArray(value)||value.some(v=>!record(v)||Object.keys(v).some(k=>!['kind','severity','message','id','ids'].includes(k))||!['kind','severity','message'].every(k=>typeof v[k]==='string'&&v[k].trim())||!['WARNING','HOLD','ERROR','INFO'].includes(v.severity)||(Object.hasOwn(v,'id')&&typeof v.id!=='string')||(Object.hasOwn(v,'ids')&&(!Array.isArray(v.ids)||v.ids.some(id=>typeof id!=='string')))))fail('invalid typed historical consumer LossContract');
 }else fail('unsupported consumer extension');
 return value;
}
function orderFor(version){if(version===V1)return V1_ORDER;if(version===V21)return V21_ORDER;fail('unsupported schemaVersion '+version)}
function profileOK(v,p){return v===V1?p==='UXML-TOPOLOGY-FULL':p==='UXML-STRUCTURAL-CAD-FULL'||p==='UXML-TOPOLOGY-FULL'}
export function parseStructuralXml(text,{maxBytes=UXML_LIMITS.maxBytes,maxRecords=UXML_LIMITS.maxRecords}={}){
  if(typeof text!=='string')fail('XML text required');
  if(text.length>maxBytes||new TextEncoder().encode(text).byteLength>maxBytes)fail('transport budget exceeded; use a bounded package');
  if(/<!\s*(?:DOCTYPE|ENTITY)/i.test(text)||XML_CHARS.test(text))fail('DTD/entities or illegal XML characters are not accepted');
  let root=null,section=null,ended=false,last=-1,n=0,position=0,declared=false;
  const seen=new Set(),doc=Object.create(null);
  // A repeated-alternation regex over multi-megabyte JSON attributes
  // exhausts the JS regexp stack. Scan exactly one XML tag in O(n), with
  // quote tracking, while preserving the attribute-only grammar below.
  function scanTag(start){
    if(text[start]!=='<')fail('malformed or unsupported markup');
    let quote=null;
    for(let i=start+1;i<text.length;i++){
      const ch=text[i];if(quote){if(ch===quote)quote=null;continue;}
      if(ch==='"'||ch==="'"){quote=ch;continue;}
      if(ch==='<')fail('malformed or unsupported markup');
      if(ch==='>')return i+1;
    }
    fail('unterminated XML tag');
  }
  text=text.replace(/^\uFEFF/,'');
  while(position<text.length){
    while(position<text.length&&/\s/u.test(text[position]))position++;
    if(position===text.length)break;
    if(ended)fail('content after UXML root');
    if(text.startsWith('<?xml',position)&&!root&&!declared){
      const end=text.indexOf('?>',position);if(end<0)fail('incomplete declaration');declared=true;position=end+2;continue;
    }
    if(text.startsWith('<!--',position)){
      const end=text.indexOf('-->',position+4);if(end<0||text.slice(position+4,end).includes('--'))fail('invalid comment');
      position=end+3;continue;
    }
    const end=scanTag(position),head=/^<(\/?)([A-Za-z_][\w:.-]*)/u.exec(text.slice(position,end));if(!head)fail('malformed or unsupported markup');
    const body=text.slice(position+head[0].length,end-1);position=end;
    const close=!!head[1],name=head[2],self=!close&&/\/\s*$/u.test(body);
    const tail=self?body.replace(/\/\s*$/u,''):body;
    if(close){
      if(tail.trim())fail('closing tag has attributes');
      if(section===name){section=null;continue;}
      if(name==='UXML'&&!section&&root){ended=true;continue;}
      fail('unexpected closing tag '+name);
    }
    const a=attrs(tail);
    if(!root){
      if(name!=='UXML'||self)fail('UXML root required');
      if(Object.keys(a).length!==2)fail('root requires schemaVersion and profile');
      const order=orderFor(a.schemaVersion);if(!profileOK(a.schemaVersion,a.profile))fail('unsupported profile '+a.profile);
      root=order;doc.schemaVersion=a.schemaVersion;doc.profile=a.profile;continue;
    }
    if(section){
      if(name!=='Item'||!self)fail('only self-closing Item records in '+section);
      if(++n>maxRecords)fail('record budget exceeded');doc[section].push(jsonData(a));continue;
    }
    const i=root.indexOf(name);
    if(i<0||seen.has(name))fail('unknown or duplicate section '+name);
    if(i<last)fail('section order invalid at '+name);last=i;seen.add(name);
    if(OBJECTS.has(name)){if(!self)fail('object section must be self-closing');doc[name]=jsonData(a);}
    else {if(Object.keys(a).length)fail('collection attributes not supported');doc[name]=[];if(!self)section=name;}
  }
  if(!root||!ended||section)fail('incomplete UXML document');
  for(const name of root){
    if(!seen.has(name)){
      if(doc.schemaVersion===V21&&OPTIONAL_V21.has(name))continue;
      if(doc.schemaVersion===V21||['Header','Units','Adapter','Pipelines','Components','Anchors','Ports','Segments'].includes(name))fail('missing section '+name);
      doc[name]=[];
    }
  }
  if(doc.schemaVersion===V21)for(const k of OPTIONAL_V21)if(Object.hasOwn(doc,k))validateConsumerHistoricalExtension(k,doc[k]);
  return doc;
}
export function writeStructuralXml(doc,{compactAttributes=false}={}){
  if(!record(doc))fail('document object required');const order=orderFor(doc.schemaVersion);if(!profileOK(doc.schemaVersion,doc.profile))fail('unsupported profile');
  if(Object.keys(doc).some(k=>!['schemaVersion','profile',...order].includes(k)))fail('unknown root field; use versioned extension carrier');
  const stringify=v=>JSON.stringify(v,(_k,q)=>{if(typeof q==='number'&&!Number.isFinite(q))fail('nonfinite value');if(q===undefined)fail('undefined value');return q});
  const quote=compactAttributes?"'":'"';
  const data=v=>{if(!record(v))fail('JSON record must be an object');const raw=stringify(v);return compactAttributes?raw.replace(/[&<>'\u0000-\u0008\u000b\u000c\u000e-\u001f]/g,c=>{if(XML_CHARS.test(c))fail('illegal XML character');return ({'&':'&amp;','<':'&lt;','>':'&gt;',"'":'&apos;'})[c]}):escapeXml(raw);};
  let lines=[`<UXML schemaVersion="${doc.schemaVersion}" profile="${doc.profile}">`];
  for(const k of order){
    if(doc.schemaVersion===V21&&OPTIONAL_V21.has(k)){if(!Object.hasOwn(doc,k))continue;validateConsumerHistoricalExtension(k,doc[k]);}
    if(OBJECTS.has(k))lines.push(`  <${k} data=${quote}${data(doc[k])}${quote}/>`);
    else{if(!Array.isArray(doc[k]))fail('missing collection '+k);lines.push(`  <${k}>`);for(const v of doc[k])lines.push(`    <Item data=${quote}${data(v)}${quote}/>`);lines.push(`  </${k}>`);}
  }
  lines.push('</UXML>');return lines.join('\n');
}
export const sectionOrder=version=>[...orderFor(version)];
