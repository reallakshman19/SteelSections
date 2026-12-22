import {test} from "node:test";
import {deepEqual,equal,match} from "node:assert/strict";
import {svgSupportPlan} from "../web/svg-structure.mjs";

const p = {node:"N_BASE",plate_B_mm:675};
const base = {input:{support_type:"Goalpost",width_m:4.25},design:{
  baseplate:{plate_B_mm:420,plate_L_mm:550,plate_t_mm:22,bolt_dia:"M24",n_bolts:6,bolt_grade:"8.8",edge_dist_mm:55},
  footing:{mode:"Isolated Pads",B_m:1.8,L_m:2.6,h_m:.56},
}};
test("support plan uses applied source rather than inferred or older solved values",()=>{
  const before=JSON.stringify(base);
  const out=svgSupportPlan(base,p,"plate");
  deepEqual([out.B,out.L,out.t,out.count,out.bolt,out.edge],[420,550,22,6,"M24",55]);
  match(out.source,/Applied baseplate/);
  match(out.source,/not inferred/);
  equal(JSON.stringify(base),before);
  const unsupplied={...base,design:{baseplate:{plate_B_mm:420}}};
  match(svgSupportPlan(unsupplied,p,"plate").error,/Plate length/);
});
test("footing dimensions use native combined-strip span and overhang, without invalid coverage",()=>{
  const isolated=svgSupportPlan(base,p,"footing");
  deepEqual([isolated.B,isolated.L,isolated.t,isolated.span],[1.8,2.6,.56,null]);
  const strip={...base,design:{footing:{mode:"Combined Strip",B_m:2.1,L_m:.43,h_m:.72}}};
  const out=svgSupportPlan(strip,p,"footing");
  equal(out.span,4.25);
  equal(out.overhang,.43);
  equal(out.L,4.25+2*.43);
  match(out.source,/leg spacing/);
  for(const support_type of ["T-Post","Cantilever","Inverted Goalpost","L-Type"]){
    const invalid={...strip,input:{...base.input,support_type}};
    match(svgSupportPlan(invalid,p,"footing").error,/footing/i);
  }
  match(svgSupportPlan({...base,design:{footing:{mode:"Isolated Pads",B_m:0,L_m:2,h_m:.5}}},p,"footing").error,/width/);
});
