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


# Immutable source catalogue snapshots. Promote a revised source only through a
# separately reviewed manifest/digest change; never repair bytes in the build.
CATALOGUE_PINNED_SOURCES = {
    "bs_sections_catalog.csv": "5cdeb1a857595e6b04668a2a555412851ecb677189fe37111a7ddf340b2b7e18",
    "materials_catalog.json": "f63f40849de7f8fd85dfa29d5d5305cf2d22f32905c75d28892c77906b4523a2",
    "materials_ec3_s235.json": "a9c492dffcad07c31017b2e470586314f9323906614a7cf46bf63f7a70afeeec",
    "anchors_eta_catalog.json": "17fd2c1756be51631c9cfa0846965a7070f59c1e87c04bf31b489c602b5bed47",
    "published_supplement_r01.json": "7a3a97fac2078080d7d0fd007b7827c469b7e30b8cc78fa34b48b0911ff79605",
    "published_supplement_r02.json": "e1d91999b3bc637bff665b56f11d29e79edbc4e8a9b03f0f2dd99f84b23ec6a2",
    "published_us_reference_r01.json": "01363d8ae5a937aa803eaed88758c331c0a36ecffd8386e3973d7e34aac9d753",
    "generic_support_shapes_r01.json": "ed170bcc4eaa258a5a52872ff114bdd40e0d5f86a745845c91ccc9f0be42bde7",
    "generic_support_shapes_r02.json": "ef68f96ef5d128b5ef964d26fc1076e57f8d2d2350c2ebcc0f8191babf3e5b5d",
    "aisc_benchmark_manifest.json": "3a17ac2bffaf81294471804ede40c1ae6031f4013e639d80d97aa22d57f0b404",
}

def verify_catalogue_source_hashes(root: Path) -> int:
    for rel, expected in CATALOGUE_PINNED_SOURCES.items():
        actual = sha(root / "data" / rel)
        if actual != expected:
            raise ValueError(f"Pinned catalogue checksum mismatch: {rel}; restore exact checkout bytes (see .gitattributes)")
    return len(CATALOGUE_PINNED_SOURCES)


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


def package_rust_solver(package: Path, output: Path) -> dict:
    """Include the Rust module and binary as separately hashed browser assets."""
    assets = {}
    target = output / "web" / "rust-runtime"
    target.mkdir()
    for key, name in (("module", "steelsections_wasm.js"), ("wasm", "steelsections_wasm_bg.wasm")):
        source = package / name
        digest = sha(source)
        filename = f"{source.stem}-{digest}{source.suffix}"
        shutil.copy2(source, target / filename)
        assets[key] = {"url": f"./rust-runtime/{filename}", "sha256": digest}
    return assets


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--sync-worker-source-paths",action="store_true",help="Regenerate raw checkout worker inventory from canonical solver bundle inputs")
    for a in ("runtime", "wheels", "out"):
        parser.add_argument("--" + a, type=Path)
    parser.add_argument("--rust-wasm", type=Path, help="Generated steelsections_wasm browser package")
    args = parser.parse_args()
    if args.sync_worker_source_paths:
        sync_worker_source_paths(ROOT,write=True)
        return
    if any(getattr(args,a) is None for a in ("runtime","wheels","out")):parser.error("--runtime, --wheels and --out are required for a build")
    sync_worker_source_paths(ROOT)
    if not re.search(r'CACHE_VERSION = "steelsections-static-v\d+-str\d+"', (ROOT/"web/sw.js").read_text(encoding="utf-8")):
        raise ValueError("Static cache version must use the established numeric vN-strN contract")
    print(f"Verified {verify_catalogue_source_hashes(ROOT)} pinned catalogue byte identities")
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
    if args.rust_wasm is not None:
        config["rustSolver"] = package_rust_solver(args.rust_wasm, args.out)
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
