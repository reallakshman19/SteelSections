import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import path from 'node:path';
import { pathToFileURL } from 'node:url';

const packageUrl = process.env.SS_WASM_PKG_DIR
  ? pathToFileURL(path.resolve(process.env.SS_WASM_PKG_DIR) + path.sep)
  : new URL('../packages/solver-wasm/pkg/', import.meta.url);
const { default: init, WasmEngine } = await import(new URL('steelsections_wasm.js', packageUrl));
await init({ module_or_path: await readFile(new URL('steelsections_wasm_bg.wasm', packageUrl)) });

const payload = {
  schema: 'workbench-v2',
  joints: [
    { id: 1, x: 0, y: 0, z: 0 },
    { id: 2, x: 1, y: 0, z: 0 },
  ],
  materials: [{ id: 1, name: 'S275', e_kpa: 2e8, fy_kpa: 275000 }],
  sections: [{ id: 1, designation: 'Beam', ax_m2: 0.01, ix_m4: 1e-4, iy_m4: 1e-4, iz_m4: 1e-4 }],
  members: [{ id: 1, node_i: 1, node_j: 2, material_id: 1, section_id: 1 }],
  supports: [{ joint_id: 1, fixed: Array(6).fill(true) }],
  primary_loads: [{ id: 'live', joint_loads: [{ joint_id: 2, wrench: [0, -1, 0, 0, 0, 0] }] }],
};

const engine = new WasmEngine();
try {
  const input = new TextEncoder().encode(JSON.stringify(payload));
  const compile = engine.validate_and_compile(input, 1);
  assert.equal(compile.has_blocking_error, false);
  assert.throws(() => engine.begin_solve(compile.compiled_id, { n_stations_per_segment: 'many' }));

  const session = engine.begin_solve(compile.compiled_id, {});
  assert.ok(engine.step_solve(session, 16).InProgress);
  assert.ok(engine.step_solve(session, 16).Completed);

  assert.ok(engine.query_member_stations(session, new Uint32Array(), undefined, 14).station_x_m.length);
  assert.throws(() => engine.query_member_stations(session, new Uint32Array(), 'live', 14));
  assert.throws(
    () => engine.run_code_checks(session, { uls_case_ids: ['typo'] }),
    (error) => String(error).includes("Unknown result case 'typo'"),
  );
  assert.throws(() => engine.run_code_checks(session, { code_basis: 'Unsupported' }));
  assert.equal(engine.run_code_checks(session, undefined).uls_case_count, 1);
} finally {
  engine.free();
}
console.log('WASM input contract passed.');
