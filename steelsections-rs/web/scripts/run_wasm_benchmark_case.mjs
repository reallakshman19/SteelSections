import { mkdir, readFile, writeFile } from 'node:fs/promises';
import path from 'node:path';
import { performance } from 'node:perf_hooks';
import { fileURLToPath, pathToFileURL } from 'node:url';

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const pkgDir = process.env.SS_WASM_PKG_DIR
  ? path.resolve(process.env.SS_WASM_PKG_DIR)
  : path.resolve(__dirname, '../packages/solver-wasm/pkg');

const args = process.argv.slice(2);
let tasks = [];
let summaryOut = null;

if (args[0] === '--batch' && args[1]) {
  const cfg = JSON.parse(await readFile(path.resolve(args[1]), 'utf8'));
  tasks = cfg.tasks ?? [];
  summaryOut = cfg.summary_out ?? null;
} else if (args.length >= 3) {
  tasks = [{ tag: 'single', input: args[0], solve_out: args[1], checks_out: args[2] }];
} else {
  console.error(
    'Usage: node run_wasm_benchmark_case.mjs <input> <solveOut> <checksOut> | --batch <manifest.json>',
  );
  process.exit(2);
}

const tBoot0 = performance.now();
const wasmJsUrl = pathToFileURL(path.join(pkgDir, 'steelsections_wasm.js')).href;
const wasmBytes = await readFile(path.join(pkgDir, 'steelsections_wasm_bg.wasm'));
const { default: init, WasmEngine } = await import(wasmJsUrl);
await init({ module_or_path: wasmBytes });
const wasmInitMs = performance.now() - tBoot0;

const telemetry = {};

for (let idx = 0; idx < tasks.length; idx += 1) {
  const item = tasks[idx];
  const engine = new WasmEngine();
  const payloadBytes = new Uint8Array(await readFile(path.resolve(item.input)));

  let compileReceipt;
  let compileMs;
  const tCompile0 = performance.now();
  try {
    compileReceipt = engine.validate_and_compile(payloadBytes, idx + 1);
    compileMs = performance.now() - tCompile0;
  } catch (err) {
    telemetry[item.tag] = {
      status: 'decode_error',
      error: String(err),
      wasm_init_ms: +wasmInitMs.toFixed(3),
    };
    continue;
  }

  if (compileReceipt.has_blocking_error) {
    telemetry[item.tag] = {
      status: 'compile_blocked',
      diagnostics: compileReceipt.diagnostics,
      wasm_init_ms: +wasmInitMs.toFixed(3),
      compile_ms: +compileMs.toFixed(3),
    };
    continue;
  }

  const tSolve0 = performance.now();
  const sid = engine.begin_solve(compileReceipt.compiled_id, {});
  let summary = null;
  let ticks = 0;
  while (true) {
    ticks += 1;
    const step = engine.step_solve(sid, 16);
    if (step && typeof step === 'object' && 'InProgress' in step) continue;
    if (step && typeof step === 'object' && 'Completed' in step) {
      summary = step.Completed;
      break;
    }
    throw new Error(`Unexpected step_solve status for ${item.tag}: ${JSON.stringify(step)}`);
  }
  const solveMs = performance.now() - tSolve0;

  const tChk0 = performance.now();
  const ec3Default = engine.run_code_checks(sid, {});
  const checksMs = performance.now() - tChk0;

  const tExp0 = performance.now();
  const bundle = engine.export_verified_bundle(sid);
  const exportMs = performance.now() - tExp0;

  await mkdir(path.dirname(path.resolve(item.solve_out)), { recursive: true });
  await mkdir(path.dirname(path.resolve(item.checks_out)), { recursive: true });

  await writeFile(path.resolve(item.solve_out), bundle.bytes);
  await writeFile(
    path.resolve(item.checks_out),
    JSON.stringify({ ec3_default: ec3Default, summary }, null, 2),
    'utf8',
  );

  telemetry[item.tag] = {
    status: 'ok',
    wasm_init_ms: +wasmInitMs.toFixed(3),
    compile_ms: +compileMs.toFixed(3),
    solve_ms: +solveMs.toFixed(3),
    checks_ms: +checksMs.toFixed(3),
    export_ms: +exportMs.toFixed(3),
    ticks,
    export_bytes: bundle.byte_len,
    blake3_hex: bundle.blake3_hex,
    max_equilibrium_residual: summary.max_equilibrium_residual,
    ec3_max_utilization: ec3Default.max_utilization,
    ec3_governing_member_id: ec3Default.governing_member_id,
    ec3_governing_case_id: ec3Default.governing_case_id,
    ec3_hold_count: ec3Default.hold_count,
    ec3_fail_count: ec3Default.fail_count,
  };
  console.log(
    `[WASM ${item.tag}] compile=${compileMs.toFixed(1)}ms solve=${solveMs.toFixed(1)}ms chk=${checksMs.toFixed(1)}ms util=${ec3Default.max_utilization.toFixed(4)} holds=${ec3Default.hold_count}`,
  );
}

if (summaryOut) {
  await mkdir(path.dirname(path.resolve(summaryOut)), { recursive: true });
  await writeFile(path.resolve(summaryOut), JSON.stringify(telemetry, null, 2), 'utf8');
}
