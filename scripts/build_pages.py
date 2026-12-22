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


def build_steel_bundle(root: Path, out_zip: Path) -> int:
    """Create a deterministic zip archive of core/ and data/ for Pyodide unpackArchive."""
    count = 0
    with zipfile.ZipFile(out_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for folder in ("core", "data"):
            base = root / folder
            for path in sorted(base.rglob("*")):
                if not path.is_file():
                    continue
                if "__pycache__" in path.parts or path.suffix == ".pyc":
                    continue
                rel = path.relative_to(root).as_posix()
                info = zipfile.ZipInfo(rel, date_time=_DETERMINISTIC_ZIP_TIME)
                info.compress_type = zipfile.ZIP_DEFLATED
                info.external_attr = 0o644 << 16
                zf.writestr(info, path.read_bytes())
                count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser()
    for a in ("runtime", "wheels", "out"):
        parser.add_argument("--" + a, type=Path, required=True)
    args = parser.parse_args()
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
        '<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=web/index.html"><a href="web/index.html">Open SteelSections</a>',
        encoding="utf-8",
    )
    (args.out / ".nojekyll").touch()
    rows = {p.relative_to(args.out).as_posix(): sha(p) for p in sorted(args.out.rglob("*")) if p.is_file()}
    (args.out / "build-manifest.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    print(f"Static files: {len(rows)}; bundled modules/data: {bundled_count}; no deployment")


if __name__ == "__main__":
    main()
