// Large rich exports and verification can take seconds. Worker isolation keeps
// navigation, SVG canvas and the cancel/retry path responsive.
import {buildWorkbenchRichUxml,restoreWorkbenchRichUxml} from './workbench-exchange.mjs';
import {buildNativeDrawingExchange} from './workbench-native-drawing.mjs';
import {parseStructuralXml,writeStructuralXml} from './structural-xml.mjs';
import {buildSourceGA} from './structural-ga.mjs';
import {gzipUxml,gunzipUxml,readUxmlContainer,codecAvailable,sha256Bytes} from './uxml-transport.mjs';
import {buildCurrentHandover,buildSourceHandover,readHandoverAttachment} from './uxml-handover.mjs';
export async function runExchangeTask(request){
 if(request.kind==='restore'){
  const decoded=await readUxmlContainer(request.file??request.xml);
  const doc=parseStructuralXml(decoded.text),restored=await restoreWorkbenchRichUxml(doc);
  const bindings=decoded.manifest?.metadata?.scope==='CURRENT_WORKBENCH_INPUT_HANDOVER'?decoded.manifest.metadata:null;
  if(bindings&&(bindings.inputModelDigest!==doc.Header?.steelSectionsAnalysisExchange?.inputModelDigest||bindings.geometryDigest!==doc.Header?.steelSectionsAnalysisExchange?.geometryDigest))throw Error('Package manifest model binding differs from recovered UXML carrier');
  return {...restored,transport:decoded.format,packageManifest:decoded.manifest,verifiedEntries:decoded.verifiedEntries};
 }
 if(request.kind==='current-package')return buildCurrentHandover(request);
 if(request.kind==='source-package')return buildSourceHandover(request);
 if(request.kind==='read-attachment')return readHandoverAttachment(request.file,request.path);
 if(request.kind==='decode-container')return readUxmlContainer(request.file);
 if(request.kind==='gzip-source'){const bytes=await gzipUxml(request.xml);if(await sha256Bytes(await gunzipUxml(bytes))!==await sha256Bytes(request.xml))throw Error('Gzip byte verification failed');return {bytes};}
 if(request.kind!=='export')throw Error('Unknown structural exchange task');
 const {model,sections,bound}=request,data=await buildWorkbenchRichUxml(model,sections,bound,{studies:request.studies??[]}),xml=writeStructuralXml(data.document,{compactAttributes:true});
 const check=await restoreWorkbenchRichUxml(parseStructuralXml(xml));if(check.state!=='EXACT_INPUT_RESTORED'||check.historicalIntegrity?.state==='HISTORICAL_METADATA_INCONSISTENT')throw Error('Self-check failed: '+check.state+' '+(check.historicalIntegrity?.issues??[]).join('; '));
 const drawing=await buildNativeDrawingExchange(data.document,model.metadata?.uxml_exchange_source);
 // Dense GA is neither readable nor a complete production drawing; don't
 // withhold the engineering exchange because of a presentation budget.
 let ga=null,gaState='PRESENTATION_BUDGET_WITHHELD';
 if(data.receipt.physicalPieces<=500){try{ga=buildSourceGA(drawing.document??data.document).svg;gaState='DRAFT_WORKPOINT_GA'}catch(e){gaState='GA_HELD: '+e.message;}}
 let gzip=null,gzipState='NATIVE_CODEC_UNAVAILABLE';
 if(codecAvailable('gzip')){try{gzip=await gzipUxml(xml);if(await sha256Bytes(await gunzipUxml(gzip))!==await sha256Bytes(xml))throw Error('Gzip byte verification failed');gzipState='SHA256_VERIFIED';}catch(e){gzip=null;gzipState='HELD: '+e.message;}}
 return {xml,gzip,nativeXml:drawing.document?writeStructuralXml(drawing.document):null,ga,receipt:{...data.receipt,transportBytes:new TextEncoder().encode(xml).byteLength,attributeEncoding:"XML_SINGLE_QUOTED_JSON",gzipBytes:gzip?.byteLength??null,gzipState,nativeDrawingState:drawing.state,sourceMappingCount:drawing.mapping.length,gaState}};
}
if(typeof self!=='undefined'&&typeof WorkerGlobalScope!=='undefined'&&self instanceof WorkerGlobalScope){
 self.onmessage=async e=>{try{const value=await runExchangeTask(e.data),transfers=[];for(const k of ['bytes','gzip'])if(value?.[k] instanceof Uint8Array&&value[k].byteOffset===0&&value[k].byteLength===value[k].buffer.byteLength)transfers.push(value[k].buffer);self.postMessage({ok:true,value},transfers)}catch(err){self.postMessage({ok:false,error:err.message||String(err)})}};
}
