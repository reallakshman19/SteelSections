import test from "node:test";
import assert from "node:assert/strict";
import {parseSignedLoadTuple} from "../web/workbench-load-editor.mjs";
test("nine signed values preserve explicit 0 and signed offsets; no blank or inferred units",()=>{
 const expected=["100","200","300","10","-20","30","-1","2","0"];
 assert.deepEqual(parseSignedLoadTuple("100,200,300,10,-20,30,-1,2,0",9,"tuple"),expected);
 assert.deepEqual(parseSignedLoadTuple(expected.join("\t"),9,"tuple"),expected);
 assert.deepEqual(parseSignedLoadTuple(expected.join(" "),9,"tuple"),expected);
 for(const raw of ["100,200,300,10,-20,30,-1,2","100,,300,10,-20,30,-1,2,0","100,200,300,10,true,30,-1,2,0","100,200,300,10,-20,30,-1,2,Infinity","100,200,300,10,-20,30,-1,2,1e-900"])assert.throws(()=>parseSignedLoadTuple(raw,9,"tuple"));
 assert.deepEqual(parseSignedLoadTuple("-1.5,0,+2.25",3,"offset"),["-1.5","0","2.25"]);
});
