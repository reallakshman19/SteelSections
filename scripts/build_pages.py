"""Assemble a local static Pages artifact using exact supplied runtime/wheel assets.
No deployment or network calls. Usage: python scripts/build_pages.py --runtime PATH --wheels PATH --out PATH
"""
import argparse, hashlib, json, shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    parser=argparse.ArgumentParser()
    for a in ("runtime","wheels","out"): parser.add_argument("--"+a,type=Path,required=True)
    args=parser.parse_args()
    manifest=json.loads((ROOT/"web/runtime-manifest.json").read_text())
    if sha(args.runtime/"pyodide-lock.json")!=manifest["lock_sha256"]:
        raise ValueError("Pyodide lock hash mismatch")
    for row in manifest["wheel_packages"]:
        if sha(args.wheels/row["filename"])!=row["sha256"]: raise ValueError("Wheel hash mismatch")
    if args.out.exists() and any(args.out.iterdir()): raise ValueError("Output directory must be empty")
    args.out.mkdir(parents=True,exist_ok=True)
    for name in ("web","core","data"):
        shutil.copytree(ROOT/name,args.out/name,ignore=shutil.ignore_patterns("__pycache__","*.pyc"))
    # Only runtime files, not browser executables or development caches.
    shutil.copytree(args.runtime,args.out/"runtime",ignore=shutil.ignore_patterns("*.map","*.d.ts","README.md","console*.html"))
    (args.out/"wheels").mkdir()
    for row in manifest["wheel_packages"]:
        shutil.copy2(args.wheels/row["filename"],args.out/"wheels"/row["filename"])
    (args.out/"index.html").write_text('<!doctype html><meta charset="utf-8"><meta http-equiv="refresh" content="0; url=web/index.html"><a href="web/index.html">Open SteelSections</a>')
    (args.out/".nojekyll").touch()
    rows={p.relative_to(args.out).as_posix():sha(p) for p in sorted(args.out.rglob("*")) if p.is_file()}
    (args.out/"build-manifest.json").write_text(json.dumps(rows,indent=2))
    print(f"Static files: {len(rows)}; no deployment")
if __name__=="__main__": main()
