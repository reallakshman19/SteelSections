import {externalFixture} from "./external-environmental-ws04.mjs";
import {stageReviewedEnvironmentalFactors,appendCombinationReview,environmentalScenarios} from "../../web/environmental-combination-review.mjs";
export function reviewFixture(){
 const ext=externalFixture(),m=ext.model,scenarios=environmentalScenarios(m).filter(c=>c.scope==="REVIEWED_DISJOINT_CONCURRENT_PAIR"),args={scenarioIds:scenarios.map(s=>s.id),groupFactors:{ULS:{direct:1,external:1},SLS:{direct:1,external:1}},includeSteelWeight:false,reviewNote:"Synthetic project-reviewed explicit unity factors, not prescribed code factors.",confirmed:true,existingRows:[]};
 const plan=stageReviewedEnvironmentalFactors(m,args),next=structuredClone(m),combos={ULS:{},SLS:{}};
 for(const r of plan.rows){(combos[r.group][r.name]??={})[r.caseName]=r.factor;}
 next.load_combinations=combos;return {model:appendCombinationReview(next,plan.receipt,{confirmed:true}),plan,args,scenarios,original:m};
}
if(process.argv[1]?.endsWith("environmental-review-ws05.mjs"))console.log(JSON.stringify(reviewFixture()));
