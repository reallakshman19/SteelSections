"""Assemble a local static Pages artifact using exact supplied runtime/wheel assets.
Packs deterministic core/data into a content-addressed ZIP for WASM hydration.
No deployment or network calls. Usage: python scripts/build_pages.py --runtime PATH --wheels PATH --out PATH
"""
import argparse, hashlib, json, re, shutil, zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_DETERMINISTIC_ZIP_TIME = (2026, 1, 1, 0, 0, 0)


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def bundle_source_paths(root: Path) -> list[str]:
    """One deterministic source inventory for ZIP and raw-checkout hydration."""
    return [p.relative_to(root).as_posix() for folder in ("core","data")
            for p in sorted((root/folder).rglob("*"), key=lambda path: path.relative_to(root).as_posix()) if p.is_file()
            and "__pycache__" not in p.parts and p.suffix!=".pyc"]


def sync_worker_source_paths(root: Path, *, write: bool = False) -> None:
    """Generate/check the raw preview's literal paths from the ZIP inventory.

    Explicit raw checkout works without a server or generated manifest; the
    committed literal is generated, and a stale literal fails before packaging.
    """
    worker=root/"web/analysis-worker.mjs"
    text=worker.read_text(encoding="utf-8")
    match=re.search(r"const sourcePaths = \[.*?\];", text, re.S)
    if not match:raise ValueError("Raw solver worker sourcePaths declaration missing")
    generated="const sourcePaths = "+json.dumps(bundle_source_paths(root),indent=2)+";"
    if match.group(0)==generated:return
    if not write:raise ValueError("Stale raw solver source inventory; run python scripts/build_pages.py --sync-worker-source-paths")
    worker.write_text(text[:match.start()]+generated+text[match.end():],encoding="utf-8")


def build_steel_bundle(root: Path, out_zip: Path) -> int:
    """Create a deterministic zip archive of core/ and data/ for Pyodide unpackArchive."""
    paths=bundle_source_paths(root)
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for rel in paths:
            info = zipfile.ZipInfo(rel, date_time=_DETERMINISTIC_ZIP_TIME)
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o644 << 16
            zf.writestr(info, (root/rel).read_bytes())
    return len(paths)


def verify_benchmark_source_hashes(root: Path) -> int:
    """Do not normalize or repin immutable public fixtures to force a pass."""
    data = root / "data"
    checks = []
    for c in json.loads((data / "bentley_benchmarks_r01.json").read_bytes())["cases"]:
        checks.append((c["public_model"], c["model_sha256"]))
    for c in json.loads((data / "industrial_benchmarks_r01.json").read_bytes())["cases"]:
        checks.extend(((c["source"], c["source_sha256"]), (c["model_path"], c["model_sha256"])))
    for rel, expected in checks:
        actual = sha(data / rel)
        if actual != expected:
            raise ValueError(f"Pinned benchmark checksum mismatch: {rel}; restore exact checkout bytes (see .gitattributes)")
    return len(checks)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sync-worker-source-paths",action="store_true",help="Regenerate raw checkout worker inventory from canonical solver bundle inputs")
    for a in ("runtime", "wheels", "out"):
        parser.add_argument("--" + a, type=Path)
    args = parser.parse_args()
    if args.sync_worker_source_paths:
        sync_worker_source_paths(ROOT,write=True)
        return
    if any(getattr(args,a) is None for a in ("runtime","wheels","out")):parser.error("--runtime, --wheels and --out are required for a build")
    sync_worker_source_paths(ROOT)
    print(f"Verified {verify_benchmark_source_hashes(ROOT)} pinned benchmark source/model byte identities")
    manifest = json.loads((ROOT / "web/runtime-manifest.json").read_text(encoding="utf-8"))
    if sha(args.runtime / "pyodide-lock.json") != manifest["lock_sha256"]:
        raise ValueError("Pyodide lock hash mismatch")
    for row in manifest["wheel_packages"]:
        if sha(args.wheels / row["filename"]) != row["sha256"]:
            raise ValueError("Wheel hash mismatch")
    if args.out.exists() and any(args.out.iterdir()):
        raise ValueError("Output directory must be empty")
    args.out.mkdir(parents=True, exist_ok=True)
    for name in ("web", "core", "data"):
        shutil.copytree(ROOT / name, args.out / name, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
    # Only runtime files, not browser executables or development caches.
    shutil.copytree(args.runtime, args.out / "runtime", ignore=shutil.ignore_patterns("*.map", "*.d.ts", "README.md", "console*.html"))
    (args.out / "wheels").mkdir()
    for row in manifest["wheel_packages"]:
        shutil.copy2(args.wheels / row["filename"], args.out / "wheels" / row["filename"])
    bundle_base = manifest.get("bundle_filename", "steel-bundle.zip")
    if not re.fullmatch(r"[a-zA-Z0-9_-]+\.zip", bundle_base):
        raise ValueError("Invalid static solver bundle basename")
    temporary_bundle = args.out / ".solver-building"
    bundled_count = build_steel_bundle(args.out, temporary_bundle)
    digest = sha(temporary_bundle)
    bundle_name = f"{Path(bundle_base).stem}-{digest}.zip"
    temporary_bundle.rename(args.out / bundle_name)
    config_path = args.out / "web/runtime-config.json"
    config = json.loads(config_path.read_text(encoding="utf-8"))
    # Resolve from /web/, including deployments under a GitHub Pages project path.
    config["bundleURL"] = "../" + bundle_name
    config_path.write_text(json.dumps(config, indent=2) + "\n", encoding="utf-8")
    (args.out / "index.html").write_text(
        '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=web/index.html"><a href="web/index.html">Open StructFrame Studio</a>',
        encoding="utf-8",
    )
    (args.out / ".nojekyll").touch()
    rows = {p.relative_to(args.out).as_posix(): sha(p) for p in sorted(args.out.rglob("*")) if p.is_file()}
    (args.out / "build-manifest.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"Static files: {len(rows)}; bundled modules/data: {bundled_count}; no deployment")


if __name__ == "__main__":
    main()
