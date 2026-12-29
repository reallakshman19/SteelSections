from __future__ import annotations
import argparse, hashlib, importlib.metadata, json, os, platform, statistics, subprocess, sys
from pathlib import Path
from typing import Any
from steelsections.telemetry.stage_profiler import profile_run

BASELINE_COMMIT = "fa3fe557114d"
AUTHORIZED_FIXTURES = {
    "steam_mf": {"std": "PS_Habur Steam MF_Rev02.std", "anl": "PS_Habur Steam MF_Rev02.anl", "disposition": "solved_reference"},
    "sleepers": {"std": "Sleeper/SL_Habur RMS_Rev01.std", "anl": "Sleeper/SL_Habur RMS_Rev01.ANL", "disposition": "solved_reference"},
    "rms": {"std": "PS_Habur RMS_Rev02_input Rev03.std", "anl": "PS_Habur RMS_Rev02_input Rev03.anl", "disposition": "workbench_editable"},
    "cooler": {"std": "PS_Habur Cooler Support_Rev03.std", "anl": "PS_Habur Cooler Support_Rev03.anl", "disposition": "workbench_editable"},
    "qsp_r8": {"std": "Pipe Support of  QSP - R8_for R5 stress input.STD", "anl": None, "disposition": "input_only"},
}

def _cmd(args: list[str]) -> str:
    try: return subprocess.check_output(args, text=True, stderr=subprocess.DEVNULL).strip()
    except Exception: return "unavailable"

def _ver(pkg: str) -> str:
    try: return importlib.metadata.version(pkg)
    except importlib.metadata.PackageNotFoundError: return "not-installed"

def hash_file(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    out: dict[str, Any] = {"path": str(path), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
    try:
        import blake3
        out["blake3"] = blake3.blake3(data).hexdigest()
    except ImportError:
        pass
    return out

def collect_runtime_manifest(fixture_dir: Path, runtime_manifest_path: Path | None) -> dict[str, Any]:
    fixture_hashes = {}
    for key, meta in AUTHORIZED_FIXTURES.items():
        std_p = fixture_dir / meta["std"]
        anl_p = (fixture_dir / meta["anl"]) if meta["anl"] else None
        fixture_hashes[key] = {
            "disposition": meta["disposition"],
            "std": hash_file(std_p) if std_p.exists() else {"missing": str(std_p)},
            "anl": (hash_file(anl_p) if anl_p.exists() else {"missing": str(anl_p)}) if anl_p else None,
        }
    return {
        "baseline_commit": BASELINE_COMMIT,
        "checkout_commit": _cmd(["git", "rev-parse", "HEAD"]),
        "working_tree_dirty": bool(_cmd(["git", "status", "--porcelain"])),
        "diff_vs_baseline_stat": _cmd(["git", "diff", "--stat", f"{BASELINE_COMMIT}..HEAD"]),
        "hardware": {"platform": platform.platform(), "machine": platform.machine(), "cpu_count": os.cpu_count()},
        "toolchains": {
            "python": sys.version.split()[0], "numpy": _ver("numpy"), "scipy": _ver("scipy"),
            "pynitefea": _ver("PyNiteFEA"), "rustc": _cmd(["rustc", "--version"]),
            "wasm_pack": _cmd(["wasm-pack", "--version"]), "maturin": _cmd(["maturin", "--version"]),
        },
        "browser_runtime_manifest": json.loads(runtime_manifest_path.read_text(encoding="utf-8")) if runtime_manifest_path and runtime_manifest_path.exists() else None,
        "authorized_fixtures": fixture_hashes,
    }

def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--fixtures", type=Path, required=True)
    ap.add_argument("--runtime-manifest", type=Path, default=None)
    ap.add_argument("--out-dir", type=Path, default=Path("benchmarks/baselines"))
    args = ap.parse_args()
    args.out_dir.mkdir(parents=True, exist_ok=True)
    manifest = collect_runtime_manifest(args.fixtures, args.runtime_manifest)
    out_file = args.out_dir / "stage0_manifest.json"
    out_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote Stage 0 runtime & fixture manifest to {out_file}")

if __name__ == "__main__":
    main()
