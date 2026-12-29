WASM_OUT_DIR ?= ../web/packages/solver-wasm/pkg
PYTHON_VENV  ?= ../.venv/bin/activate
FIXTURE_DIR  ?= tests/fixtures/pipe_support

.PHONY: check test-core build-cli build-wasm build-py verify-refs parity-gate

check:
	cargo fmt --all -- --check
	cargo clippy --all-targets -- -D warnings

test-core:
	cargo test --release

build-cli:
	cargo build --release -p ss-cli

build-wasm:
	wasm-pack build crates/ss-wasm \
		--target web \
		--release \
		--out-dir "$(abspath $(WASM_OUT_DIR))" \
		--out-name steelsections_wasm

build-py:
	bash -c 'source "$(PYTHON_VENV)" && maturin develop --release -m crates/ss-py/Cargo.toml'

verify-refs: build-cli
	./target/release/ss-cli verify-refs --report-out benchmarks/baselines/refs_report.json

parity-gate: build-cli build-py build-wasm
	bash -c 'source "$(PYTHON_VENV)" && python scripts/rust_parity_gate.py --mode full-parity --fixtures "$(FIXTURE_DIR)"'
