// Large rich exports and verification can take seconds. Worker isolation keeps
// navigation, SVG canvas and the cancel/retry path responsive.
import {buildWorkbenchRichUxml,restoreWorkbenchRichUxml} from './workbench-exchange.mjs';
import {buildNativeDrawingExchange} from './workbench-native-drawing.mjs';
import {parseStructuralXml,writeStructuralXml} from './structural-xml.mjs';
import {buildSourceGA} from './structural-ga.mjs';
export async function runExchangeTask(request){
 if(request.kind==='restore')return restoreWorkbenchRichUxml(parseStructuralXml(request.xml));
 if(request.kind!=='export')throw Error('Unknown structural exchange task');
 const {model,sections,bound}=request,data=await buildWorkbenchRichUxml(model,sections,bound),xml=writeStructuralXml(data.document,{compactAttributes:true});
 const check=await restoreWorkbenchRichUxml(parseStructuralXml(xml));if(check.state!=='EXACT_INPUT_RESTORED')throw Error('Self-check failed: '+check.state);
 const drawing=await buildNativeDrawingExchange(data.document,model.metadata?.uxml_exchange_source);
 // Dense GA is neither readable nor a complete production drawing; don't
 // withhold the engineering exchange because of a presentation budget.
 let ga=null,gaState='PRESENTATION_BUDGET_WITHHELD';
 if(data.receipt.physicalPieces<=500){try{ga=buildSourceGA(drawing.document??data.document).svg;gaState='DRAFT_WORKPOINT_GA'}catch(e){gaState='GA_HELD: '+e.message;}}
 return {xml,nativeXml:drawing.document?writeStructuralXml(drawing.document):null,ga,receipt:{...data.receipt,transportBytes:new TextEncoder().encode(xml).byteLength,attributeEncoding:"XML_SINGLE_QUOTED_JSON",nativeDrawingState:drawing.state,sourceMappingCount:drawing.mapping.length,gaState}};
}
if(typeof self!=='undefined'&&typeof WorkerGlobalScope!=='undefined'&&self instanceof WorkerGlobalScope){
 self.onmessage=async e=>{try{self.postMessage({ok:true,value:await runExchangeTask(e.data)})}catch(err){self.postMessage({ok:false,error:err.message||String(err)})}};
}
