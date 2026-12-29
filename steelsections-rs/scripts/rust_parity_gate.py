from __future__ import annotations
import argparse, hashlib, json, subprocess, sys, time
from pathlib import Path

def run_cmd(args: list[str]) -> None:
    proc = subprocess.run(args, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(args)}")

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--workloads-dir", type=Path, required=True, help="Directory of standalone JSON payloads")
    ap.add_argument("--ss-cli", type=Path, default=Path("target/release/ss-cli"))
    ap.add_argument("--wasm-runner", type=Path, default=Path("web/scripts/run_wasm_worker_parity.mjs"))
    ap.add_argument("--out-dir", type=Path, default=Path("benchmarks/parity_runs"))
    args = ap.parse_args()
    payloads = sorted(args.workloads_dir.glob("*.json"))
    if not payloads:
        ap.error(f"No JSON workloads in {args.workloads_dir}")
    args.out_dir.mkdir(parents=True, exist_ok=True)

    summary = {"workloads": [], "overall_passed": True}
    run_cmd([str(args.ss_cli), "verify-refs", "--report-out", str(args.out_dir / "refs_report.json")])
    for payload_path in payloads:
        stem = payload_path.stem
        rs_json = args.out_dir / f"{stem}.rust_native.json"
        wasm_json = args.out_dir / f"{stem}.rust_wasm.json"
        diff_json = args.out_dir / f"{stem}.rust_vs_wasm.diff.json"
        t1 = time.perf_counter()
        run_cmd([str(args.ss_cli), "solve", "--input", str(payload_path), "--out", str(rs_json)])
        rs_ms = (time.perf_counter() - t1) * 1000.0
        t2 = time.perf_counter()
        run_cmd(["node", str(args.wasm_runner), str(payload_path), str(wasm_json)])
        wasm_ms = (time.perf_counter() - t2) * 1000.0
        run_cmd([str(args.ss_cli), "parity-diff", "--baseline", str(rs_json), "--candidate", str(wasm_json), "--profile", "wasm", "--report-out", str(diff_json)])
        d = json.loads(diff_json.read_text(encoding="utf-8"))
        summary["workloads"].append({
            "payload": payload_path.name,
            "payload_sha256": hashlib.sha256(payload_path.read_bytes()).hexdigest(),
            "rust_native_ms": round(rs_ms, 2), "rust_wasm_ms": round(wasm_ms, 2),
            "rust_vs_wasm_passed": bool(d.get("passed", False)),
        })
        if not d.get("passed", False):
            summary["overall_passed"] = False


    out_path = args.out_dir / "qualification_workloads.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if not summary["overall_passed"]:
        sys.exit(1)

if __name__ == "__main__":
    main()
