from __future__ import annotations
import argparse, hashlib, json, subprocess, sys, time
from pathlib import Path
from typing import Any

STAAD_LIMITS = {
    "mean_reaction_err_pct": 10.0,
    "mean_disp_err_pct": 10.0,
    "mean_ec3_util_err_pct": 10.0,
    "critical_disp_err_pct": 10.0,
    "max_critical_ec3_underprediction_pct": 10.0,
    "false_passes_allowed": 0,
}

def run_cmd(args: list[str]) -> None:
    proc = subprocess.run(args, text=True)
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(args)}")

def check_staad_acceptance(benchmark_json: dict[str, Any]) -> tuple[bool, list[str]]:
    failures: list[str] = []
    for model_key, stats in benchmark_json.get("models", {}).items():
        if stats.get("disposition") == "input_only":
            continue
        for metric, limit in STAAD_LIMITS.items():
            if metric == "false_passes_allowed":
                fp = len(stats.get("false_passes", []))
                if fp > limit:
                    failures.append(f"{model_key}: {fp} false passes ({stats['false_passes']})")
            else:
                val = float(stats.get(metric, 0.0))
                if val > limit:
                    failures.append(f"{model_key}: {metric}={val:.2f}% > {limit:.1f}%")
        if model_key in ("rms", "cooler"):
            if stats.get("cases_solved") != 64 or stats.get("native_matches") != 62:
                failures.append(f"{model_key}: expected 64/62 cases, got {stats.get('cases_solved')}/{stats.get('native_matches')}")
    return (len(failures) == 0, failures)

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["baseline-only", "full-parity"], default="baseline-only")
    ap.add_argument("--fixtures", type=Path, required=True)
    ap.add_argument("--workloads-dir", type=Path, default=Path("tests/fixtures/workloads"))
    ap.add_argument("--ss-cli", type=Path, default=Path("target/release/ss-cli"))
    ap.add_argument("--wasm-runner", type=Path, default=Path("web/scripts/run_wasm_worker_parity.mjs"))
    ap.add_argument("--out-dir", type=Path, default=Path("benchmarks/parity_runs"))
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)

    summary: dict[str, Any] = {"mode": args.mode, "three_way": [], "overall_passed": True}
    if args.mode == "full-parity":
        run_cmd([str(args.ss_cli), "verify-refs", "--report-out", str(args.out_dir / "refs_report.json")])
        for payload_path in sorted(args.workloads_dir.glob("*.json")):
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
            summary["three_way"].append({
                "payload": payload_path.name,
                "payload_sha256": hashlib.sha256(payload_path.read_bytes()).hexdigest(),
                "rust_native_ms": round(rs_ms, 2), "rust_wasm_ms": round(wasm_ms, 2),
                "rust_vs_wasm_passed": bool(d.get("passed", False)),
            })
            if not d.get("passed", False):
                summary["overall_passed"] = False

    out_path = args.out_dir / f"qualification_{args.mode}.json"
    out_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary, indent=2))
    if not summary["overall_passed"]:
        sys.exit(1)

if __name__ == "__main__":
    main()
