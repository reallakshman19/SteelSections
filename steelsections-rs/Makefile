WASM_OUT_DIR ?= web/packages/solver-wasm/pkg
PYTHON ?= python3
STAAD_ZIP ?=

.PHONY: check test-core build-cli build-wasm build-py verify-refs parity-gate

check:
	cargo fmt --all -- --check
	cargo clippy --locked --all-targets -- -D warnings

test-core:
	cargo test --locked --release

build-cli:
	cargo build --locked --release -p ss-cli

build-wasm:
	wasm-pack build crates/ss-wasm \
		--target web \
		--release \
		--out-dir "$(abspath $(WASM_OUT_DIR))" \
		--out-name steelsections_wasm -- --locked

build-py:
	maturin develop --locked --release -m crates/ss-py/Cargo.toml

verify-refs: build-cli
	./target/release/ss-cli verify-refs --report-out benchmark_results/refs_report.json

parity-gate: build-cli build-wasm
	@test -n "$(STAAD_ZIP)" || { echo 'Set STAAD_ZIP to the local Pipe Support archive'; exit 2; }
	PYO3_PYTHON="$(PYTHON)" cargo build --locked --release -p ss-py --features extension-module
	SS_WASM_PKG_DIR="$(abspath $(WASM_OUT_DIR))" $(PYTHON) scripts/benchmark_staad_suite.py --zip "$(STAAD_ZIP)" --skip-steelsections --require-python-parity
