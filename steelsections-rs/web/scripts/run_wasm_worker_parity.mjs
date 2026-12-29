import { readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { performance } from 'node:perf_hooks';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const pkgDir = process.env.SS_WASM_PKG_DIR
  ? path.resolve(process.env.SS_WASM_PKG_DIR)
  : path.resolve(__dirname, '../packages/solver-wasm/pkg');

const [, , inputPathArg, outputPathArg, optsJsonArg] = process.argv;
if (!inputPathArg || !outputPathArg) {
  console.error('Usage: node run_wasm_worker_parity.mjs <payload.json> <out.json> [optsJson]');
  process.exit(2);
}

const tBoot0 = performance.now();
const wasmJsUrl = pathToFileURL(path.join(pkgDir, 'steelsections_wasm.js')).href;
const wasmBytes = await readFile(path.join(pkgDir, 'steelsections_wasm_bg.wasm'));
const { default: init, WasmEngine } = await import(wasmJsUrl);

await init({ module_or_path: wasmBytes });
const wasmInitMs = performance.now() - tBoot0;

const payloadBytes = new Uint8Array(await readFile(path.resolve(inputPathArg)));
const solveOpts = optsJsonArg ? JSON.parse(optsJsonArg) : {};

const engine = new WasmEngine();
const tCompile0 = performance.now();
const compileReceipt = engine.validate_and_compile(payloadBytes, 1);
const compileMs = performance.now() - tCompile0;

if (compileReceipt.has_blocking_error) {
  await writeFile(path.resolve(outputPathArg), JSON.stringify({ engine: 'rust-wasm', compile_receipt: compileReceipt, status: 'compile_blocked' }, null, 2), 'utf8');
  process.exit(0);
}

const tSolve0 = performance.now();
const sessionId = engine.begin_solve(compileReceipt.compiled_id, solveOpts);
let summary = null;
let ticks = 0;
while (true) {
  ticks += 1;
  const step = engine.step_solve(sessionId, 16);
  if (step && typeof step === 'object' && 'InProgress' in step) continue;
  if (step && typeof step === 'object' && 'Completed' in step) { summary = step.Completed; break; }
  throw new Error(`Unexpected step_solve status: ${JSON.stringify(step)}`);
}
const solveToSummaryMs = performance.now() - tSolve0;

const tExport0 = performance.now();
const bundle = engine.export_verified_bundle(sessionId);
const exportWallMs = performance.now() - tExport0;

const exportedJson = JSON.parse(new TextDecoder('utf-8').decode(bundle.bytes));
exportedJson._wasm_parity_telemetry = {
  wasm_init_ms: +wasmInitMs.toFixed(3),
  compile_ms: +compileMs.toFixed(3),
  solve_to_summary_ms: +solveToSummaryMs.toFixed(3),
  step_ticks: ticks,
  export_wall_ms: +exportWallMs.toFixed(3),
  export_encode_ms: bundle.encode_ms,
  export_bytes: bundle.byte_len,
  export_blake3_hex: bundle.blake3_hex,
  summary_receipt: summary,
};
await writeFile(path.resolve(outputPathArg), JSON.stringify(exportedJson, null, 2), 'utf8');
