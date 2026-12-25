import fs from "node:fs";
import {parseSectionCatalogue} from "../../web/db-catalog.mjs";
import {planBatchSizing,finishSizingCandidate,sizingReceipt} from "../../web/workbench-batch-sizing.mjs";
const dir=process.argv[2],mode=process.argv[3]||"plan";
const cat=parseSectionCatalogue(fs.readFileSync(new URL("../../data/bs_sections_catalog.csv",import.meta.url),"utf8"));
for(const [name,ids,alternatives] of [
 ["T1_2Tier_Rack_BS5950",["RACK1_S2__BEAM_T1","RACK1_S2__BEAM_T2"],["UB 254x146x37","UB 254x146x43"]],
 ["T3_Equipment_Combined_Footing_Plate2D_EC3",["BX_S","BX_N"],["UB 254x146x37","UB 305x165x40"]]
]){
 const model=JSON.parse(fs.readFileSync(new URL("../../data/examples/"+name+".json",import.meta.url)));
 const plan=planBatchSizing(model,{memberIds:ids,alternatives,sectionRows:cat,targetUr:.75,revision:1});
 for(const [i,row] of plan.rows.entries()){
  if(!row.model)throw Error(row.error);
  const path=dir+"/"+name+"-"+i;
  if(mode==="plan")fs.writeFileSync(path+"-model.json",JSON.stringify(row.model,null,2));
  else{row.status="RUNNING";finishSizingCandidate(plan,row,cat,JSON.parse(fs.readFileSync(path+"-result.json")));}
 }
 if(mode!=="plan")fs.writeFileSync(dir+"/"+name+"-receipt.json",JSON.stringify(sizingReceipt(plan),null,2));
}
