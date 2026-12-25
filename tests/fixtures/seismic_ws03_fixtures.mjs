import {basisFixture,CATALOG} from "./wind_ws02_fixtures.mjs";
import {recordEnvironmentalBasis} from "../../web/environmental-code-profile.mjs";
import {planMassRegister,planProjectSeismic,applyProjectSeismic} from "../../web/environmental-seismic.mjs";
export function seismicFixture({split=false,direction="+X",points=[],steel=true,unit="g",value=.2,level="CHARACTERISTIC"}={}){
 const base=basisFixture(split).base,old=base.metadata.environmental_load_basis;
 const model=recordEnvironmentalBasis(base,{...old,wind:{mode:"NOT_IN_SCOPE",value:null,unit:null,load_level:null,source_ref:null},seismic:{mode:"APPROVED_INPUT",value,unit,load_level:level,source_ref:"Synthetic static acceleration only"}},{confirmed:true});
 const register=planMassRegister(model,{steelIds:steel?model.members.map(m=>m.id):[],sectionRows:CATALOG,pointMasses:points,operatingState:"Synthetic operating",reviewNote:"Explicit test mass census and exclusions",exclusionsReviewed:true});
 const plan=planProjectSeismic(model,{batchId:"Q",register,direction,axisSource:"Synthetic signed "+direction+" inertial action",panelCount:4,reviewNote:"Synthetic linear witness",confirmedStatic:true});
 const next=applyProjectSeismic(model,plan,{confirmed:true});
 if(level!=="SERVICE")next.load_combinations.ULS={U_Q:{ENVS_Q:1}};
 if(level!=="STRENGTH")next.load_combinations.SLS={S_Q:{ENVS_Q:1}};
 return {model:next,base:model,plan,register,tip:"N"+(model.joint_ports.length-1)};
}
export const POINT={source_id:"ATT:P-101",category:"EQUIPMENT",source_ref:"Synthetic 200 kg pump",target_type:"member",target_id:"M0",station_ratio:.5,offset_xyz_m:[0,0,.25],mass:.2,unit:"t"};
if(process.argv[1]?.endsWith("seismic_ws03_fixtures.mjs"))console.log(JSON.stringify([seismicFixture(),seismicFixture({split:true}),seismicFixture({direction:"-X"}),seismicFixture({steel:false,points:[POINT]}),seismicFixture({direction:"+Y"}),seismicFixture({direction:"+Z",unit:"m/s²",value:2})]));
