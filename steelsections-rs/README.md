# SteelSections Rust + WASM Structural Solver (`steelsections-rs`)

Unzip all 3 parts into the same parent directory so they merge into `steelsections-rs/`:

```bash
unzip -o steelsections-rs-part1-core.zip
unzip -o steelsections-rs-part2-adapters-runtime.zip
unzip -o steelsections-rs-part3-checks-soil-scripts.zip
cd steelsections-rs
```

## Quick Verification (WSL2 Ubuntu)

```bash
# 1. Run closed-form mechanics & design-code unit witnesses
cargo test --release

# 2. Run CLI closed-form verification report
cargo run --release -p ss-cli -- verify-refs --report-out benchmarks/baselines/refs_report.json

# 3. Build static browser WASM package (+simd128, no SharedArrayBuffer required)
make build-wasm

# 4. Build native PyO3/NumPy parity extension into your active Python venv
make build-py
```
