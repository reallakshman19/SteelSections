// Load only same-origin, content-verified assets into the analysis worker.
async function verifiedAsset(asset) {
  if (!asset || typeof asset.url !== "string" || !/^[a-f0-9]{64}$/.test(asset.sha256)) {
    throw Error("Rust solver build is missing an asset digest.");
  }
  const url = new URL(asset.url, import.meta.url);
  if (url.origin !== self.location.origin) throw Error("Rust assets must be same-origin.");
  const response = await fetch(url);
  if (!response.ok) throw Error(`Rust solver asset unavailable (HTTP ${response.status}).`);
  const bytes = await response.arrayBuffer();
  const digest = new Uint8Array(await crypto.subtle.digest("SHA-256", bytes));
  const hex = Array.from(digest, byte => byte.toString(16).padStart(2, "0")).join("");
  if (hex !== asset.sha256) throw Error("Rust solver asset checksum mismatch.");
  return bytes;
}

export async function loadRustSolver(config) {
  if (!config) throw Error("This site build does not include the Rust solver. Select Python or use a Rust-enabled build.");
  const [source, wasm] = await Promise.all([verifiedAsset(config.module), verifiedAsset(config.wasm)]);
  const moduleUrl = URL.createObjectURL(new Blob([source], {type: "text/javascript"}));
  let binding;
  try {
    binding = await import(moduleUrl);
    await binding.default({module_or_path: wasm});
  } finally {
    URL.revokeObjectURL(moduleUrl);
  }
  const engine = new binding.WasmEngine();
  const encoder = new TextEncoder();
  const decoder = new TextDecoder("utf-8", {fatal: true});
  let revision = 0;
  const solveFrame = (payload) => {
    const receipt = engine.validate_and_compile(encoder.encode(payload), ++revision);
    if (receipt.has_blocking_error) {
      throw Error(`Rust compile held: ${JSON.stringify(receipt.diagnostics)}`);
    }
    const id = engine.begin_solve(receipt.compiled_id, {});
    while (true) {
      const step = engine.step_solve(id, 16);
      if (step && typeof step === "object" && "InProgress" in step) continue;
      if (step && typeof step === "object" && "Completed" in step) break;
      throw Error("Rust solve did not complete.");
    }
    return decoder.decode(engine.export_verified_bundle(id).bytes);
  };
  const solveSoil = (payload) => {
    if (typeof binding.solve_soil_json !== "function") throw Error("This Rust package does not support soil review.");
    return binding.solve_soil_json(payload);
  };
  return {solveFrame, solveSoil};
}
