import test from "node:test";
import assert from "node:assert/strict";
import {evaluateSupportCriterion as run,describeSupportApplicability,sanitizeSupportApplicabilitySnapshot,evaluateSupportApplicability} from "../web/support-applicability.mjs";

const plate={plate_width_mm:100,plate_length_mm:160,hole_diameter_mm:20,hole_x_mm:25,hole_y_mm:-65};
test("signed rectangular hole offset gives the real free-edge ligament; no implied minimum",()=>{
 const r=run("plate_ligament",plate);
 assert.equal(r.status,"CALCULATED");
 assert.deepEqual(r.edge_ligaments_mm,{"−x":65,"+x":15,"−y":5,"+y":135});
 assert.deepEqual(r.controlling_edges,["−y"]);
 assert.equal(r.value_mm,5);
});
test("criterion comparison requires an explicit reference and retains the signed margin",()=>{
 assert.equal(run("plate_ligament",{...plate,minimum_mm:5}).status,"CALCULATED");
 assert.equal(run("plate_ligament",{...plate,minimum_mm:5,source:"Project drawing note 2"}).status,"MEETS_ENTERED_MINIMUM");
 const fail=run("plate_ligament",{...plate,minimum_mm:6,source:"Project drawing note 2"});
 assert.equal(fail.status,"BELOW_ENTERED_MINIMUM");assert.equal(fail.margin_mm,-1);
 assert.equal(run("plate_ligament",{...plate,minimum_mm:-1,source:"test"}).status,"INVALID");
});
test("missing, malformed, explicit zero and physical conflict remain distinct",()=>{
 assert.equal(run("plate_ligament",{...plate,hole_x_mm:""}).status,"NOT_EVALUATED");
 assert.equal(run("plate_ligament",{...plate,hole_x_mm:"0"}).status,"INVALID");
 assert.equal(run("plate_ligament",{...plate,hole_x_mm:0}).status,"CALCULATED");
 assert.equal(run("plate_ligament",{...plate,hole_y_mm:-71}).status,"GEOMETRIC_CONFLICT");
 assert.equal(run("clearance",{available_mm:50,occupied_mm:51}).status,"GEOMETRIC_CONFLICT");
 assert.equal(run("clearance",{available_mm:50,occupied_mm:50}).value_mm,0);
 assert.equal(run("clearance",{available_mm:50,occupied_mm:45,minimum_mm:6,source:"example"}).margin_mm,-1);
 assert.equal(run("other",{}).status,"NOT_EVALUATED");
});
test("applicability is contextual but does not claim host/brace/connection capacity",()=>{
 assert.deepEqual(describeSupportApplicability(null),[]);
 const notes=describeSupportApplicability({id:"DEMO",hosts:[{orientation:"overhead_hanger"},{orientation:"overhead_hanger"}],members:[{role:"brace"},{cantilever:true}]});
 assert.equal(notes.length,4);
 assert.match(notes[0],/Overhead host/);
 assert.match(notes[1],/no restraint credit/);
 assert.match(notes[3],/not evaluated/);
});

test("actual declared dimension follows the quick shape and supports min or max only with supplied source",()=>{
 const context={shape:{parameters:[{id:"H_mm"},{id:"L_mm"}]},dimensions:{H_mm:2400,L_mm:3000,O_mm:700}};
 const criterion={dimension:"H_mm",direction:"maximum",limit_mm:2200,source:"Project sketch note"};
 const r=run("shape_dimension",criterion,context);
 assert.equal(r.status,"ABOVE_ENTERED_MAXIMUM");assert.equal(r.margin_mm,-200);
 assert.equal(run("shape_dimension",{...criterion,direction:"minimum"},context).status,"MEETS_ENTERED_LIMIT");
 assert.equal(run("shape_dimension",{...criterion,source:""},context).status,"CALCULATED");
 assert.equal(run("shape_dimension",{...criterion,dimension:"O_mm"},context).status,"NOT_EVALUATED");
 assert.equal(run("shape_dimension",criterion,{...context,dimensions:{H_mm:2000}}).status,"MEETS_ENTERED_LIMIT");
});
test("recipe optional inputs round-trip, sanitizing unknown keys and never permitting hidden calculation data",()=>{
 const raw={shape_dimension:{dimension:"L_mm",direction:"maximum",limit_mm:0,source:"  detail 1  ",actual_mm:400},
 clearance:{available_mm:20,occupied_mm:0,minimum_mm:null,source:" "},local_details:{weld_throat_mm:4,weld_length_mm:20,plate_thickness_mm:8,not_a_field:42},plate_ligament:{plate_width_mm:"100",hole_x_mm:NaN}};
 assert.deepEqual(sanitizeSupportApplicabilitySnapshot(raw),{shape_dimension:{dimension:"L_mm",direction:"maximum",limit_mm:0,source:"detail 1"},clearance:{available_mm:20,occupied_mm:0},local_details:{weld_throat_mm:4,weld_length_mm:20,plate_thickness_mm:8}});
 assert.equal(run("local_details",raw.local_details).status,"NOT_EVALUATED");
 assert.equal(run("local_details",{plate_thickness_mm:0}).status,"INVALID");
});

test("candidate comparison reruns actual dimensions separately from optional local geometry and guidance",()=>{
 const shape={id:"D",hosts:[{orientation:"floor_post"}],members:[],parameters:[{id:"H_mm"}]};
 const recipe={shape_dimension:{dimension:"H_mm",direction:"maximum",limit_mm:2000,source:"Design note"},clearance:{available_mm:50,occupied_mm:45}};
 const small=evaluateSupportApplicability(shape,{H_mm:1800},recipe);
 const tall=evaluateSupportApplicability(shape,{H_mm:2400},recipe);
 assert.equal(small.checks.shape_dimension.status,"MEETS_ENTERED_LIMIT");
 assert.equal(tall.checks.shape_dimension.status,"ABOVE_ENTERED_MAXIMUM");
 assert.equal(tall.checks.clearance.value_mm,5);
 assert.equal(tall.checks.clearance.basis,"entered local geometry");
 assert.equal(tall.contextNotes.length,2);
});
