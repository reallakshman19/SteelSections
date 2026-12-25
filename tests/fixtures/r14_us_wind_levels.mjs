import {basisFixture} from "./wind_ws02_fixtures.mjs";
const code="AISC360_ASCE7_ACI318";
console.log(JSON.stringify(["STRENGTH","SERVICE","CHARACTERISTIC"].map(level=>({level,...basisFixture(false,0,"CHS 168.3x6.3",0,false,level,{},code)}))));
