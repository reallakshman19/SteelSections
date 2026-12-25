import {readFileSync} from 'node:fs';
import {createEmptyWorkbench} from '../../web/workbench-store.mjs';
import {parseSectionCatalogue} from '../../web/db-catalog.mjs';
import {ENVIRONMENTAL_CONTRACT,ENVIRONMENTAL_REGISTRY_REVISION,recordEnvironmentalBasis} from '../../web/environmental-code-profile.mjs';
import {planProjectWind,applyProjectWind} from '../../web/environmental-wind.mjs';
export const CATALOG=parseSectionCatalogue(readFileSync(new URL('../../data/bs_sections_catalog.csv',import.meta.url),'utf8'));
export function basisFixture(split=false,azimuth=0,section="CHS 168.3x6.3",rotation=0,rot90=false,level="CHARACTERISTIC",memberExposureOverrides={},codeBasis=null){
 const model=createEmptyWorkbench("SYNTHETIC-WIND-WS02");model.metadata.include_self_weight=false;
 const ys=split?[0,1.5,3]:[0,3];
 model.joint_ports=ys.map((y,i)=>({id:"N"+i,xyz_m:[0,y,0],connection_kind:"rigid",releases_6dof:[false,false,false,false,false,false],eccentric_offset_xyz_m:[0,0,0]}));
 model.members=ys.slice(1).map((y,i)=>({id:"M"+i,ni_port:"N"+i,nj_port:"N"+(i+1),xi_m:0,yi_m:ys[i],zi_m:0,xj_m:0,yj_m:y,zj_m:0,section,role:"column",physical_span_id:"WIND_COL",rotation_deg:rotation,rotated_90:rot90,releases_i:[false,false,false,false,false,false],releases_j:[false,false,false,false,false,false],pinned:false,is_cantilever:true}));
 model.supports=[{id:"S0",port_id:"N0",xyz_m:[0,0,0],orientation:"floor_post",restraint_6dof:[true,true,true,true,true,true]}];model.load_combinations={ULS:{U0:{D:1}},SLS:{S0:{D:1}}};
 if(codeBasis){model.code_basis=codeBasis;model.grade="ASTM A992";model.design_opts={us_code_basis:{aisc:"360-22",asce:"7-22",aci:"318-19",method:"LRFD",jurisdiction:"Synthetic analytical test only",combination_reference:"Explicit reviewed pressure level and separate D action"}};model.interface_loads=[{id:"TEST-D",label:"Synthetic gravity",target_type:"port",target_id:"N"+(ys.length-1),xyz_m:[0,3,0],action_reference:"target",eccentricity_xyz_m:[0,0,0],interface_kind:"anchor",actions_by_case:{D:{FY:-5}}}];model.load_combinations={ULS:{U0:{D:1.2}},SLS:{S0:{D:1}}};}
 const selected=recordEnvironmentalBasis(model,{schema:ENVIRONMENTAL_CONTRACT,registry_revision:ENVIRONMENTAL_REGISTRY_REVISION,profile_id:"PROJECT_INPUT",edition:"Synthetic R1",jurisdiction:"Synthetic",authority_ref:"Analytical test inputs",amendments:"Not applicable",structure_class:"SELF_FOUNDED_RACK",project_id:model.project_id,resistance_basis:model.code_basis,wind:{mode:"APPROVED_INPUT",value:1.25,unit:"kPa",load_level:level,source_ref:"Synthetic test q"},seismic:{mode:"NOT_IN_SCOPE",value:null,unit:null,load_level:null,source_ref:null},review:{confirmed:true,note:"Synthetic analytical witness"}},{confirmed:true});
 const plan=planProjectWind(selected,{batchId:"TEST",memberIds:selected.members.map(m=>m.id),sectionRows:CATALOG,azimuthDeg:azimuth,forceCoefficient:1.2,exposureMultiplier:1,shieldingMultiplier:1,panelCount:4,memberExposureOverrides,openEnvelopeReviewed:true,sideOnlyConfirmed:true,reviewNote:"Synthetic side load, no engineering design"});
 const next=applyProjectWind(selected,plan,{confirmed:true});
 if(level!=="SERVICE")next.load_combinations.ULS={U_WIND:{...(codeBasis?{D:1.2}:{}),ENVW_TEST:1}};
 if(level!=="STRENGTH")next.load_combinations.SLS={S_WIND:{...(codeBasis?{D:1}:{}),ENVW_TEST:1}};
 return {model:next,base:selected,plan,tip:"N"+(ys.length-1)};
}
if(process.argv[1]?.endsWith("wind_ws02_fixtures.mjs"))console.log(JSON.stringify([basisFixture(false,0),basisFixture(true,0),basisFixture(false,180),basisFixture(false,0,"RHS 200x100x8",90),basisFixture(true,0,"CHS 168.3x6.3",0,false,"CHARACTERISTIC",{M1:{multiplier:2,source_ref:"Synthetic approved upper zone"}})]));
