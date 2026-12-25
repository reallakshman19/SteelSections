import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {basisFixture,CATALOG} from "./wind_ws02_fixtures.mjs";
import {recordEnvironmentalBasis} from "../../web/environmental-code-profile.mjs";
import {planProjectWind,applyProjectWind} from "../../web/environmental-wind.mjs";
import {planMassRegister,planProjectSeismic,applyProjectSeismic} from "../../web/environmental-seismic.mjs";
import {inspectExternalSource,planExternalTransfer,applyExternalTransfer,recordExternalPair} from "../../web/environmental-external-actions.mjs";
export const sourceText=readFileSync(new URL("./external-environmental-ws04.json",import.meta.url),"utf8");
export function sourceFixture(raw=sourceText){return inspectExternalSource(raw,createHash("sha256").update(raw).digest("hex"),"external-environmental-ws04.json");}
export function externalFixture({pair=true,attached=false,source=sourceFixture()}={}){
 const raw=basisFixture().base,old=raw.metadata.environmental_load_basis;
 const base=recordEnvironmentalBasis(raw,{...old,wind:{mode:"APPROVED_INPUT",value:1.25,unit:"kPa",load_level:"CHARACTERISTIC",source_ref:"Synthetic reviewed event"},seismic:{mode:"APPROVED_INPUT",value:2,unit:"m/s²",load_level:"CHARACTERISTIC",source_ref:"Synthetic reviewed static action"}},{confirmed:true});
 const wind=applyProjectWind(base,planProjectWind(base,{batchId:"DW",memberIds:["M0"],sectionRows:CATALOG,azimuthDeg:270,forceCoefficient:1.2,exposureMultiplier:1,shieldingMultiplier:1,panelCount:4,sideOnlyConfirmed:true,reviewNote:"Direct steel only"}),{confirmed:true});
 const mass=planMassRegister(wind,{steelIds:["M0"],sectionRows:CATALOG,pointMasses:attached?[{source_id:"ATT:P",category:"PIPE_DRY",source_ref:"Synthetic possible overlap",target_type:"member",target_id:"M0",station_ratio:.5,offset_xyz_m:[0,0,0],mass:5,unit:"kg"}]:[],operatingState:"Synthetic full load state A",reviewNote:"Reviewed steel mass",exclusionsReviewed:true});
 const direct=applyProjectSeismic(wind,planProjectSeismic(wind,{batchId:"DQ",register:mass,direction:"-Z",axisSource:"Reviewed signed synthetic event",panelCount:4,reviewNote:"Synthetic static only",confirmedStatic:true}),{confirmed:true});
 const args={source,batchId:"T",mappings:[{support_id:"S-1",target_type:"member",target_id:"M0",station_ratio:.5,offset_xyz_m:[.1,.2,.3],datum_ref:"Synthetic reviewed source and target datum"}],reviewNote:"Complete synthetic supported-system source; no direct steel",completeReviewed:true,datumReviewed:true};
 const plan=planExternalTransfer(direct,args);let model=applyExternalTransfer(direct,plan,{confirmed:true});
 const W="ENVR_T_W_TEST",Q="ENVR_T_Q_TEST",options={reviewNote:"Same synthetic event, disjoint physical mass/area",ownershipReviewed:true,concurrencyReviewed:true};
 if(pair){model=recordExternalPair(model,{...options,externalCase:W,directCase:"ENVW_DW"},{confirmed:true});model=recordExternalPair(model,{...options,externalCase:Q,directCase:"ENVS_DQ"},{confirmed:true});}
 model.load_combinations={ULS:{U_W:{[W]:1,ENVW_DW:1},U_Q:{[Q]:1,ENVS_DQ:1}},SLS:{S_W:{[W]:1,ENVW_DW:1},S_Q:{[Q]:1,ENVS_DQ:1}}};
 return {model,direct,plan,args,options,W,Q};
}
if(process.argv[1]?.endsWith("external-environmental-ws04.mjs"))console.log(JSON.stringify(externalFixture()));
