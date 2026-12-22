"""Fetch exact previously validated browser runtime and wheel bytes."""
import argparse
import hashlib
import json
import time
from pathlib import Path
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]


def fetch(url: str) -> bytes:
    for attempt in range(3):
        try:
            with urlopen(url, timeout=120) as response:
                return response.read()
        except OSError:
            if attempt == 2:
                raise
            time.sleep(2 ** attempt)


def save_verified(url: str, path: Path, expected: str) -> None:
    data = fetch(url)
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError(f"SHA-256 mismatch: {path.name}")
    path.write_bytes(data)
    print(f"Verified {path.name}", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runtime", required=True, type=Path)
    parser.add_argument("--wheels", required=True, type=Path)
    args = parser.parse_args()
    manifest = json.loads((ROOT / "web/runtime-manifest.json").read_text())
    runtime_lock = json.loads((ROOT / "web/pages-runtime-lock.json").read_text())
    if runtime_lock["pyodide-lock.json"] != manifest["lock_sha256"]:
        raise ValueError("Runtime locks disagree")
    for path in (args.runtime, args.wheels):
        path.mkdir(parents=True, exist_ok=True)
        if any(path.iterdir()):
            raise ValueError(f"Asset directory must be empty: {path}")
    cdn = f"https://cdn.jsdelivr.net/pyodide/v{manifest['pyodide_version']}/full/"
    for name, digest in runtime_lock.items():
        save_verified(cdn + name, args.runtime / name, digest)
    for row in manifest["wheel_packages"]:
        filename, digest = row["filename"], row["sha256"]
        project, version = filename.split("-")[:2]
        metadata = json.loads(fetch(f"https://pypi.org/pypi/{project}/{version}/json"))
        candidates = [item for item in metadata["urls"]
                      if item["filename"] == filename and item["digests"]["sha256"] == digest]
        if len(candidates) != 1:
            raise ValueError(f"Exact wheel not available: {filename}")
        save_verified(candidates[0]["url"], args.wheels / filename, digest)


if __name__ == "__main__":
    main()
