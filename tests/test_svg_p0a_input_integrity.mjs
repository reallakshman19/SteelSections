import { test } from "node:test";
import { deepEqual, equal, match, throws } from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { buildPreviewSceneFromState, patchSvgPipeLoad, readSvgPipeSchedule } from "../web/svg-structure.mjs";

const cases = ["T-Post", "Cantilever", "Goalpost", "Inverted Goalpost", "L-Type"];
const components = ["fy_vertical_kn", "fz_friction_kn", "fx_lateral_kn", "fy_hydrotest_kn", "fx_seismic_kn"];
const values = [35, -10, -8, 50, -13];
const load = row => components.map(k => row[k]);
const base = (typ, extras={}) => ({
  support_type:typ, width_m:2, height_m:2.5, post_section:"UC 152x152x30", beam_section:"UB 203x133x25",
  brace_section:"EA 75x75x8", use_knee_brace:true, brace_offset_m:0.92, load_offset_ratio:0,
  ...Object.fromEntries(components.map((k, i) => [k, values[i]])), ...extras,
});
const view = input => buildPreviewSceneFromState({input});
const pyCode = [
  "import json,sys",
  "from dataclasses import asdict",
  "from core.frame_topology import SupportInput, PipeLoad, build_frame_topology",
  "def entry(raw):",
  "    if raw.get('pipe_loads') is not None: raw['pipe_loads']=[PipeLoad(**r) for r in raw['pipe_loads']]",
  "    top=build_frame_topology(SupportInput(**raw)); nd=top['nodes']",
  "    return {'pipes': [{**asdict(row),'x':nd[node][0],'y':nd[node][1]} for node,row in top['applied_loads']],",
  "        'braces': [(m, *nd[d['ni']][:2], *nd[d['nj']][:2]) for m,d in top['members'].items() if d['role']=='brace']}",
  "print(json.dumps([entry(x) for x in json.load(sys.stdin)]))",
].join("\n");

for (const typ of cases) for (const eccentric of (typ === "T-Post" ? [false,true] : [false])) {
  test(typ + (eccentric ? " eccentric" : "") + ": model topology and all five signed loads match native", () => {
    const input = base(typ,{tpost_eccentric:eccentric});
    const before = JSON.stringify(input);
    const rows = readSvgPipeSchedule(input);
    const selected = rows.length - 1;
    equal(patchSvgPipeLoad(input,selected,rows[selected]), null);
    equal(JSON.stringify(input),before);
    const single = rows.length === 1;
    if (typ === "T-Post") {
      deepEqual(rows.map(r=>r.label), single ? ["Pipe_R"] : ["Pipe_L","Pipe_R"]);
      deepEqual(rows.map(load),single ? [values] : [values.map(v=>v/2),values.map(v=>v/2)]);
    } else {
      equal(rows[0].offset_ratio,0);
      deepEqual(load(rows[0]),values);
    }
    const right = patchSvgPipeLoad(input, selected, {eccentricity_y_m:0.12,eccentricity_z_m:-0.21,offset_ratio:0});
    const edited = {...input,...right};
    deepEqual(right.pipe_loads.map(load), rows.map(load));
    equal(right.pipe_loads[selected].offset_ratio,0);
    if (!single) {
      equal(right.pipe_loads[0].eccentricity_y_m,0);
      equal(right.pipe_loads[0].eccentricity_z_m,0);
    }
    const native = spawnSync(process.env.PYTHON || "python", ["-c",pyCode],
      { input: JSON.stringify([input, edited]), encoding:"utf8", env:{...process.env,PYTHONDONTWRITEBYTECODE:"1"} });
    equal(native.status,0,native.stderr);
    const expected = JSON.parse(native.stdout);
    for (const [i, snapshot] of [input, edited].entries()) {
      const act = view(snapshot);
      equal(act.validation_error,undefined);
      deepEqual(act.pipe_loads.map(({index,...row})=>row),expected[i].pipes);
      deepEqual(act.members.filter(m=>m.role==="brace").map(m=>[m.name,m.xi,m.yi,m.xj,m.yj]),expected[i].braces);
    }
    equal(JSON.stringify(input),before);
  });
}

test("explicit rows retain untouched records and signed components including per-target eccentricity", () => {
  const source = base("Goalpost");
  const original = patchSvgPipeLoad(base("T-Post"),0,{eccentricity_z_m:-.25}).pipe_loads;
  const input = {...source,pipe_loads:original};
  const result = patchSvgPipeLoad(input,1,{fy_vertical_kn:-8,offset_ratio:0,eccentricity_y_m:.37});
  equal(result.pipe_loads[0], original[0]);
  deepEqual(result.pipe_loads[1], {...original[1],fy_vertical_kn:-8,offset_ratio:0,eccentricity_y_m:.37});
  equal(original[1].fy_vertical_kn,17.5);
  equal(original[1].offset_ratio,1);
  throws(()=>patchSvgPipeLoad(input,1,{offset_ratio:""}), /between 0 and 1/);
  throws(()=>patchSvgPipeLoad(input,1,{fx_seismic_kn:null}), /must be finite/);
  throws(()=>patchSvgPipeLoad(input,-1,{}), /no longer/);
});

test("scalar-only updates remain scalar, side split or T-Post end move explicitly materializes", () => {
  deepEqual(patchSvgPipeLoad(base("L-Type"),0,{fx_seismic_kn:0,offset_ratio:.25}), {
    fx_seismic_kn:0,load_offset_ratio:.25,
  });
  deepEqual(patchSvgPipeLoad(base("T-Post",{tpost_eccentric:true}),0,{fy_vertical_kn:37}), {fy_vertical_kn:37});
  equal(patchSvgPipeLoad(base("T-Post",{tpost_eccentric:true}),0,{offset_ratio:0}).pipe_loads[0].fy_vertical_kn,35);
  const left = patchSvgPipeLoad(base("T-Post"),0,{fx_lateral_kn:-3,eccentricity_y_m:-.12});
  equal(left.pipe_loads[0].fx_lateral_kn,-3);
  equal(left.pipe_loads[1].fx_lateral_kn,-4);
  equal(left.pipe_loads[1].eccentricity_y_m,0);
});

test("invalid dimensions, invalid braces, malformed/empty schedules, unknown types and missing values do not show geometry", () => {
  for (const [obj,reason] of [
    [{height_m:0},/Height/], [{width_m:null},/Width/], [{height_m:Infinity},/Height/],
    [{width_m:-2},/Width/], [{load_offset_ratio:null},/ratio/], [{load_offset_ratio:1.2},/ratio/],
    [{brace_offset_m:1},/Brace/], [{brace_offset_m:0},/Brace/], [{brace_offset_m:-.1},/Brace/],
    [{pipe_loads:[]},/schedule/], [{pipe_loads:{invalidJSON:true}},/schedule/], [{pipe_loads:[{label:"P"}]},/offset/],
    [{pipe_loads:[{offset_ratio:0,fy_vertical_kn:10}]},/requires a label/],
    [{pipe_loads:[{label:"P",offset_ratio:"0",fy_vertical_kn:10}]},/must be numeric/],
    [{pipe_loads:[{label:"P",offset_ratio:0,fy_vertical_kn:10,weight:5}]},/unknown field/],
    [{fy_hydrotest_kn:null},/hydrotest/], [{support_type:"fake"},/typology/], [{beam_section:""},/section/],
  ]) {
    const scene = view(base("Goalpost",obj));
    match(scene.validation_error,reason);
    equal(scene.members.length,0);
  }
  match(buildPreviewSceneFromState({input:base("Goalpost"),preview_errors:["Malformed design JSON."]}).validation_error,/Malformed design JSON/);
  const tiny = view(base("L-Type",{width_m:.1,height_m:.12,brace_offset_m:.08}));
  equal(tiny.validation_error,undefined);
  equal(tiny.members.find(m=>m.role==="brace").xj,.08);
});
