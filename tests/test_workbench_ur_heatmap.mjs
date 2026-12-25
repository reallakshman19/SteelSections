import {test} from "node:test";
import assert from "node:assert/strict";
import {urBand,validateURBands,urLegend,reportedURMetric,availableURMetrics,criticalURRows,urLabel} from "../web/workbench-ur-heatmap.mjs";
test("exact numerical cutoffs and invalid/missing values never become zero",()=>{
 const values=[0,.5,.50000001,.8,.80000001,.95,.95000001,1,1.00000001];
 assert.deepEqual(values.map(v=>urBand(v)),["blue","blue","teal","teal","yellow","yellow","orange","orange","red"]);
 for(const v of [null,undefined,NaN,Infinity,-.1,"0"])assert.equal(urBand(v),null);
 for(const b of [[.5,.5,.9,1],[.5,.8,.9,1.1],[-.5,.8,.9,1],[.5,.8,NaN,1]])assert.throws(()=>validateURBands(b));
 assert.deepEqual(validateURBands([.4,.7,.9,1]),[.4,.7,.9,1]);
 assert.equal(urLegend([.4,.7,.9,1])[1].label,"> 0.4 to 0.7");
});
const result={steel_design:{members:{
 a:{"Gov. UR":.38,"Gov. Combo":"U2","Shear UR":.11,Status:"PASS"},
 b:{"Gov. UR":.48,"Gov. Combo":"U3","Shear UR":0,Status:"REVIEW","Review warnings":"Review effective length"},
 c:{"Gov. UR":null,"Gov. Combo":"U1",Status:"FAIL",resistance_limit:{reason:"No residual bending"}},
 d:{"Gov. UR":.8,"Gov. UR is lower bound":true,"Gov. Combo":"U4",Status:"FAIL"},
 e:{"Gov. UR":.97,"Gov. Combo":"U5",Status:"PASS"},
 f:{"Gov. UR":null,Status:"NOT_EVALUATED"},
 g:{"Gov. UR":.7,Status:"PASS"},
}},members:{a:{gov_combo:"LEGACY_WRONG"}}};
test("reported concurrent governing term, zero and absent, actual status and limit precedence",()=>{
 const a=reportedURMetric(result,"a","Shear UR");
 assert.equal(a.source,"U2");assert.equal(a.value,.11);assert.equal(a.paintKey,"blue");assert.match(a.scope,/not independent maximum/);
 assert.equal(reportedURMetric(result,"b","Shear UR").value,0);assert.equal(reportedURMetric(result,"b","Shear UR").paintKey,"review");
 assert.equal(reportedURMetric(result,"a","Torsion UR").value,null);assert.equal(reportedURMetric(result,"a","Torsion UR").paintKey,"missing");
 assert.equal(reportedURMetric(result,"c").paintKey,"fail");assert.match(urLabel(reportedURMetric(result,"c")),/Not reported.*FAIL.*No residual bending/);
 assert.equal(reportedURMetric(result,"d").lowerBound,true);assert.match(urLabel(reportedURMetric(result,"d")),/≥ 0.8/);
 assert.equal(reportedURMetric(result,"g").paintKey,"review");
 assert.deepEqual(availableURMetrics(result).map(x=>x[0]),["Gov. UR","Shear UR"]);
});
test("critical review navigation prioritizes hard failure, fail, review, near-limit; unknown separate",()=>{
 const model={members:Object.keys(result.steel_design.members).map(id=>({id}))};
 assert.deepEqual(criticalURRows(model,result).map(r=>r.id),["c","d","b","e"]);
 assert.deepEqual(criticalURRows(model,null),[]);
});
import {urPaintLayers,validateURRange,urResultLink} from "../web/workbench-ur-heatmap.mjs";
test("numeric colors and status patterns remain separate, fixed visual range never hides failure",()=>{
 const review=reportedURMetric(result,"b","Shear UR");
 assert.deepEqual(urPaintLayers(review),["blue","review"]);
 assert.deepEqual(urPaintLayers(review,[.1,1]),["outside","review"]);
 assert.deepEqual(urPaintLayers(reportedURMetric(result,"c"),[.1,1]),["fail"]);
 assert.deepEqual(urPaintLayers(reportedURMetric(result,"f"),[.1,1]),["missing"]);
 assert.deepEqual(validateURRange("fixed",.1,1.2),[.1,1.2]);assert.equal(validateURRange("auto",NaN,NaN),null);
 assert.throws(()=>validateURRange("fixed",1,.5));assert.throws(()=>validateURRange("fixed",NaN,1));
 const link=urResultLink({id:"b"},review);
 assert.deepEqual(link.target,{kind:"members",id:"b",field:"result_ur",component:"Shear UR",caseId:"U3"});
 assert.equal(link.field.readOnly,true);
});
