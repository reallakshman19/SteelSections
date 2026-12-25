// Lossless UXML transports. No archive paths are written to a filesystem.
// The native XML format remains authoritative; compression never changes it.
import {UXML_LIMITS,checkJsonKeys} from './structural-xml.mjs';
export const TRANSPORT_LIMITS=Object.freeze({xmlBytes:UXML_LIMITS.maxBytes,archiveBytes:128*1024*1024,expandedBytes:192*1024*1024,entryBytes:64*1024*1024,manifestBytes:1024*1024,entries:1024});
const utf8=new TextEncoder(),decode=new TextDecoder('utf-8',{fatal:true});
const fail=m=>{throw Error('UXML transport: '+m)};
const validLimit=n=>Number.isSafeInteger(n)&&n>=0;
export const asBytes=x=>typeof x==='string'?utf8.encode(x):x instanceof Uint8Array?x:x instanceof ArrayBuffer?new Uint8Array(x):fail('expected text or bytes');
export const sha256Bytes=async bytes=>Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',asBytes(bytes))),v=>v.toString(16).padStart(2,'0')).join('');
const concat=(arrays,size=arrays.reduce((n,b)=>n+b.byteLength,0))=>{let result=new Uint8Array(size),offset=0;for(const b of arrays){result.set(b,offset);offset+=b.byteLength}return result};
export function codecAvailable(format='gzip'){try{new CompressionStream(format);new DecompressionStream(format);return true}catch{return false}}
async function boundedStream(stream,limit){
 if(!validLimit(limit))fail('invalid expanded-byte limit');
 const reader=stream.getReader(),chunks=[];let total=0,finished=false;
 try{for(;;){const {done,value}=await reader.read();if(done){finished=true;break}total+=value.byteLength;if(total>limit)fail('expanded-byte budget exceeded');chunks.push(value);}return concat(chunks,total);}
 finally{if(!finished){try{await reader.cancel()}catch{}}reader.releaseLock()}
}
async function transform(bytes,format,compress,limit){
 if(!codecAvailable(format))fail(format+' is unavailable in this browser; use plain UXML or stored ZIP');
 try{return await boundedStream(new Blob([bytes]).stream().pipeThrough(compress?new CompressionStream(format):new DecompressionStream(format)),limit)}
 catch(e){if(String(e.message).startsWith('UXML transport:'))throw e;fail((compress?'compression':'decompression')+' failed: invalid or unsupported '+format+' stream')}
}
export async function gzipUxml(input,{maxBytes=TRANSPORT_LIMITS.xmlBytes}={}){
 const raw=asBytes(input);if(!validLimit(maxBytes)||raw.byteLength>maxBytes)fail('XML byte budget exceeded');
 return transform(raw,'gzip',true,maxBytes+1024*1024);
}
export async function gunzipUxml(input,{maxBytes=TRANSPORT_LIMITS.xmlBytes}={}){
 const raw=asBytes(input);if(!validLimit(maxBytes)||raw.byteLength>TRANSPORT_LIMITS.archiveBytes)fail('compressed byte budget exceeded');
 if(raw.length<3||raw[0]!==0x1f||raw[1]!==0x8b||raw[2]!==8)fail('invalid gzip signature');
 return transform(raw,'gzip',false,maxBytes);
}
const bounds=(value,maximum,label)=>{if(!Number.isSafeInteger(value)||value<0||value>maximum)fail(label+' budget exceeded')};
async function readInput(input,maxBytes=TRANSPORT_LIMITS.archiveBytes){
 if(input instanceof Blob){bounds(input.size,maxBytes,'file');return new Uint8Array(await input.arrayBuffer())}
 const bytes=asBytes(input);bounds(bytes.byteLength,maxBytes,'file');return bytes;
}
const zipSign={local:0x04034b50,central:0x02014b50,end:0x06054b50};
const flags=0x800; // UTF-8 names; writer emits no ZIP64, descriptors, encryption or extras.
const safePath=p=>typeof p==='string'&&p.length<=160&&p.split('/').length<=8&&p.split('/').every(s=>s!=='.'&&s!=='..'&&/^[A-Za-z0-9][A-Za-z0-9._-]*$/.test(s));
const crcTable=Uint32Array.from({length:256},(_,i)=>{let x=i;for(let b=0;b<8;b++)x=(x&1)?(0xedb88320^(x>>>1)):(x>>>1);return x>>>0});
export function crc32(input){let c=0xffffffff;for(const b of asBytes(input))c=crcTable[(c^b)&255]^(c>>>8);return (c^0xffffffff)>>>0}
const view=a=>new DataView(a.buffer,a.byteOffset,a.byteLength);
function putHeader(size,fields){const a=new Uint8Array(size),v=view(a);for(const [offset,n,width] of fields)width===2?v.setUint16(offset,n,true):v.setUint32(offset,n,true);return a}
const roles=new Set(['model','analysis','drawing','mto','receipt']);
const media=new Set(['application/xml','application/json','text/csv','image/svg+xml']);
const stringSafe=(s,max=400)=>typeof s==='string'&&s.length>0&&s.length<=max&&!/[\u0000-\u001f]/u.test(s);
const digestOK=s=>typeof s==='string'&&/^[0-9a-f]{64}$/.test(s);
function checkEntryMeta(entry){if(!safePath(entry.path)||entry.path==='manifest.json'||!roles.has(entry.role)||!media.has(entry.mediaType)||!stringSafe(entry.label))fail('invalid/unsafe package entry metadata')}
export async function buildUxmlZip(entries,metadata={},limits=TRANSPORT_LIMITS){
 if(!Array.isArray(entries)||!entries.length||entries.length+1>limits.entries)fail('entry count budget exceeded');
 const names=new Set(),prepared=[],manifestEntries=[];let expanded=0;
 for(const entry of entries){
  checkEntryMeta(entry);if(names.has(entry.path.toLowerCase()))fail('duplicate archive entry');names.add(entry.path.toLowerCase());const bytes=asBytes(entry.bytes);
  bounds(bytes.length,limits.entryBytes,'entry');expanded+=bytes.length;bounds(expanded,limits.expandedBytes,'total expanded');
  const sha256=await sha256Bytes(bytes);manifestEntries.push({path:entry.path,role:entry.role,mediaType:entry.mediaType,label:entry.label,bytes:bytes.length,sha256});prepared.push({path:entry.path,bytes});
 }
 const models=manifestEntries.filter(e=>e.role==='model');if(models.length!==1||models[0].path!=='model.uxml'||models[0].mediaType!=='application/xml')fail('exactly one model.uxml is required');
 bounds(models[0].bytes,limits.xmlBytes,'XML');
 const manifest={format:'steel-sections/uxmlz-v1',model:'model.uxml',metadata,entries:manifestEntries};
 const manifestBytes=utf8.encode(JSON.stringify(manifest,null,2));bounds(manifestBytes.length,limits.manifestBytes,'manifest');bounds(expanded+manifestBytes.length,limits.expandedBytes,'total expanded');
 const chunks=[],central=[];let offset=0;
 for(const entry of [{path:'manifest.json',bytes:manifestBytes},...prepared]){
  const name=utf8.encode(entry.path),raw=entry.bytes,crc=crc32(raw);let payload=raw,method=0;
  if(codecAvailable('deflate-raw')&&raw.length){const compressed=await transform(raw,'deflate-raw',true,raw.length+1024*1024);if(compressed.length<raw.length){payload=compressed;method=8}}
  const h=putHeader(30,[[0,zipSign.local,4],[4,20,2],[6,flags,2],[8,method,2],[12,33,2],[14,crc,4],[18,payload.length,4],[22,raw.length,4],[26,name.length,2]]);
  const c=putHeader(46,[[0,zipSign.central,4],[4,20,2],[6,20,2],[8,flags,2],[10,method,2],[14,33,2],[16,crc,4],[20,payload.length,4],[24,raw.length,4],[28,name.length,2],[42,offset,4]]);
  chunks.push(h,name,payload);central.push(c,name);offset+=h.length+name.length+payload.length;bounds(offset,limits.archiveBytes,'archive');
 }
 const centralSize=central.reduce((n,b)=>n+b.length,0),count=prepared.length+1;
 const end=putHeader(22,[[0,zipSign.end,4],[8,count,2],[10,count,2],[12,centralSize,4],[16,offset,4]]);
 bounds(offset+centralSize+end.length,limits.archiveBytes,'archive');
 return {bytes:concat([...chunks,...central,end]),manifest};
}
function parseZipDirectory(bytes,limits){
 bounds(bytes.length,limits.archiveBytes,'archive');if(bytes.length<22)fail('truncated ZIP');
 const v=view(bytes),u16=p=>v.getUint16(p,true),u32=p=>v.getUint32(p,true);
 const end=bytes.length-22;if(u32(end)!==zipSign.end||u16(end+20)!==0||u16(end+4)!==0||u16(end+6)!==0)fail('unsupported ZIP layout; use UXMLZ v1 package');
 const count=u16(end+10),n=u16(end+8),centralSize=u32(end+12),centralOffset=u32(end+16);
 if(count!==n||count<2||count>limits.entries||centralOffset+centralSize!==end)fail('invalid ZIP directory bounds/count');
 let p=centralOffset,expanded=0;const directory=new Map(),names=new Set(),intervals=[];
 for(let i=0;i<count;i++){
  if(p+46>end||u32(p)!==zipSign.central)fail('invalid central directory record');
  const f=u16(p+8),method=u16(p+10),crc=u32(p+16),compressed=u32(p+20),raw=u32(p+24),nl=u16(p+28),extra=u16(p+30),comment=u16(p+32),disk=u16(p+34),local=u32(p+42);
  if((f!==flags&&f!==0)||![0,8].includes(method)||extra||comment||disk||!nl||nl>160||p+46+nl>end)fail('unsupported ZIP flags/method/name');
  let path;try{path=decode.decode(bytes.subarray(p+46,p+46+nl))}catch{fail('invalid ZIP entry name encoding')}
  if(!safePath(path)||names.has(path.toLowerCase()))fail('unsafe or duplicate ZIP entry path');names.add(path.toLowerCase());
  bounds(raw,path==='manifest.json'?limits.manifestBytes:limits.entryBytes,'entry expanded');expanded+=raw;bounds(expanded,limits.expandedBytes,'total expanded');if(method===0&&compressed!==raw)fail('stored entry size mismatch');
  if(local+30>centralOffset||u32(local)!==zipSign.local||u16(local+6)!==f||u16(local+8)!==method||u32(local+14)!==crc||u32(local+18)!==compressed||u32(local+22)!==raw||u16(local+26)!==nl||u16(local+28)!==0)fail('local and central ZIP headers disagree');
  const dataOffset=local+30+nl,endOffset=dataOffset+compressed;
  if(endOffset>centralOffset||dataOffset>centralOffset)fail('entry exceeds local data region');
  const localPath=decode.decode(bytes.subarray(local+30,dataOffset));if(localPath!==path)fail('local entry name differs');
  directory.set(path,{path,method,crc,raw,compressed,dataOffset});intervals.push([local,endOffset]);p+=46+nl;
 }
 if(p!==end)fail('unparsed ZIP directory data');
 intervals.sort((a,b)=>a[0]-b[0]);let prev=0;for(const [a,b] of intervals){if(a!==prev||b<a)fail('overlapping or hidden ZIP local data');prev=b;}if(prev!==centralOffset)fail('hidden or trailing ZIP data');
 return directory;
}
async function decodeZipEntry(bytes,entry,limit){
 if(!entry)fail('requested package entry missing');bounds(entry.raw,limit,'entry expanded');
 const payload=bytes.subarray(entry.dataOffset,entry.dataOffset+entry.compressed);
 const raw=entry.method===0?payload:await transform(payload,'deflate-raw',false,Math.min(limit,entry.raw));
 if(raw.length!==entry.raw||crc32(raw)!==entry.crc)fail('ZIP CRC or size mismatch: '+entry.path);
 return raw;
}
export async function openUxmlZip(input,limits=TRANSPORT_LIMITS){
 const bytes=await readInput(input,limits.archiveBytes),dir=parseZipDirectory(bytes,limits);
 const raw=await decodeZipEntry(bytes,dir.get('manifest.json'),limits.manifestBytes);let manifest;
 try{const text=decode.decode(raw);manifest=JSON.parse(text);checkJsonKeys(text)}catch{fail('invalid or ambiguous manifest JSON')}
 if(manifest?.format!=='steel-sections/uxmlz-v1'||manifest.model!=='model.uxml'||!Array.isArray(manifest.entries)||manifest.entries.length!==dir.size-1||manifest.entries.length>limits.entries)fail('invalid package manifest');
 const listed=new Map();
 for(const e of manifest.entries){checkEntryMeta(e);if(listed.has(e.path)||!digestOK(e.sha256)||!Number.isSafeInteger(e.bytes)||e.bytes<0||dir.get(e.path)?.raw!==e.bytes)fail('manifest entry mismatch');listed.set(e.path,e);}
 const models=[...listed.values()].filter(e=>e.role==='model');
 if(models.length!==1||models[0].path!==manifest.model||models[0].mediaType!=='application/xml')fail('manifest model declaration mismatch');
 bounds(models[0].bytes,limits.xmlBytes,'XML');
 if(manifest.metadata?.modelSha256!=null&&manifest.metadata.modelSha256!==models[0].sha256)fail('manifest model SHA-256 declaration mismatch');
 const checked=new Set();
 async function readEntry(path){
  const e=listed.get(path);if(!e)fail('entry not listed in manifest');
  const data=await decodeZipEntry(bytes,dir.get(path),path===manifest.model?limits.xmlBytes:limits.entryBytes);
  if(await sha256Bytes(data)!==e.sha256)fail('entry SHA-256 mismatch: '+path);
  checked.add(path);return data;
 }
 return {manifest,checked,readEntry};
}
export async function readUxmlContainer(input,limits=TRANSPORT_LIMITS){
 if(typeof input==='string'){const data=utf8.encode(input);bounds(data.length,limits.xmlBytes,'XML');return {text:input,format:'PLAIN',manifest:null,verifiedEntries:[]};}
 const bytes=await readInput(input,limits.archiveBytes);
 if(bytes[0]===0x1f&&bytes[1]===0x8b){const raw=await gunzipUxml(bytes,{maxBytes:limits.xmlBytes});return {text:decode.decode(raw),format:'GZIP',manifest:null,verifiedEntries:[]};}
 if(bytes[0]===0x50&&bytes[1]===0x4b){const pkg=await openUxmlZip(bytes,limits),raw=await pkg.readEntry(pkg.manifest.model);return {text:decode.decode(raw),format:'UXMLZ',manifest:pkg.manifest,verifiedEntries:[...pkg.checked]};}
 bounds(bytes.length,limits.xmlBytes,'XML');return {text:decode.decode(bytes),format:'PLAIN',manifest:null,verifiedEntries:[]};
}
