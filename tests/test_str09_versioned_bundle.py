"""Build contract: deterministic byte binding and explicit source-preview mode."""
import hashlib
import json
from pathlib import Path
import sys
import shutil
import zipfile

import pytest

from scripts import build_pages


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


@pytest.fixture
def stack(tmp_path, monkeypatch):
    source = tmp_path / "repo"
    runtime = tmp_path / "runtime"
    wheels = tmp_path / "wheels"
    for folder in (source / "core", source / "web", source / "data", runtime, wheels):
        folder.mkdir(parents=True)
    (source / "core/solver.py").write_text("SENTINEL = 1\n")
    (source / "data/cases.json").write_text("[]\n")
    # The production build requires its pinned benchmark manifests and exact source bytes.
    # Reuse the published fixtures, not an invented/re-pinned digest or a bypass.
    data = Path(__file__).resolve().parents[1] / "data"
    for name in build_pages.CATALOGUE_PINNED_SOURCES:
        shutil.copyfile(data / name, source / "data" / name)
    assert build_pages.verify_catalogue_source_hashes(source) == len(build_pages.CATALOGUE_PINNED_SOURCES)
    for name in ("bentley_benchmarks_r01.json", "industrial_benchmarks_r01.json"):
        manifest = json.loads((data / name).read_bytes())
        shutil.copyfile(data / name, source / "data" / name)
        for case in manifest["cases"]:
            for key in ("public_model", "source", "model_path"):
                if key not in case:
                    continue
                rel = Path(case[key])
                target = source / "data" / rel
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(data / rel, target)
    assert build_pages.verify_benchmark_source_hashes(source) == 9
    # Raw preview inventory is now a required build input; generate it from the same fixture bytes.
    (source / "web/analysis-worker.mjs").write_text("const sourcePaths = [];\n")
    build_pages.sync_worker_source_paths(source,write=True)
    # The static build now requires the production versioned shell contract.
    (source / "web/sw.js").write_text('const CACHE_VERSION = "steelsections-static-v1-str1";\n')
    config = {"bundleURL": None, "sourceBaseURL": "../", "wheelURLs": ["../wheels/test.whl"]}
    (source / "web/runtime-config.json").write_text(json.dumps(config))
    (runtime / "pyodide-lock.json").write_text("{}")
    wheel = wheels / "test.whl"
    wheel.write_bytes(b"fixture")
    manifest_path = source / "web/runtime-manifest.json"
    manifest = {"bundle_filename": "steel-bundle.zip", "lock_sha256": digest(runtime / "pyodide-lock.json"),
                "wheel_packages": [{"filename": wheel.name, "sha256": digest(wheel)}]}
    manifest_path.write_text(json.dumps(manifest))
    monkeypatch.setattr(build_pages, "ROOT", source)

    def build(name):
        path = tmp_path / name
        monkeypatch.setattr(sys, "argv", ["build_pages", "--runtime", str(runtime), "--wheels", str(wheels), "--out", str(path)])
        build_pages.main()
        return path

    return source, build, manifest_path, manifest


def validate_output(root):
    cfg = json.loads((root / "web/runtime-config.json").read_text())
    bundle = (root / "web" / cfg["bundleURL"]).resolve()
    assert bundle.parent == root.resolve()
    assert bundle.name == f"steel-bundle-{digest(bundle)}.zip"
    assert list(root.glob("*.zip")) == [bundle]
    assert not (root / "steel-bundle.zip").exists()
    assert not (root / ".solver-building").exists()
    manifest = json.loads((root / "build-manifest.json").read_text())
    assert manifest[bundle.name] == digest(bundle)
    assert manifest["web/runtime-config.json"] == digest(root / "web/runtime-config.json")
    return bundle, cfg, manifest


def test_versioned_bundle_tracks_actual_bytes_and_build_is_repeatable(stack):
    source, build, _, _ = stack
    a, config, ma = validate_output(build("a"))
    b, _, mb = validate_output(build("b"))
    assert (a.name, a.read_bytes(), ma) == (b.name, b.read_bytes(), mb)
    assert config["wheelURLs"] == ["../wheels/test.whl"]
    assert json.loads((source / "web/runtime-config.json").read_text())["bundleURL"] is None
    (source / "core/solver.py").write_bytes(b"SENTINEL = 2\n")
    c, _, _ = validate_output(build("c"))
    assert c.name != a.name
    with zipfile.ZipFile(c) as z:
        assert z.read("core/solver.py") == b"SENTINEL = 2\n"


def test_invalid_bundle_path_rejected(stack):
    _, build, path, manifest = stack
    manifest["bundle_filename"] = "../untrusted.zip"
    path.write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="Invalid static solver bundle basename"):
        build("invalid")


def test_source_preview_explicitly_selects_unbundled_files():
    root = Path(__file__).resolve().parents[1]
    config = json.loads((root / "web/runtime-config.json").read_text())
    assert "bundleURL" in config and config["bundleURL"] is None

def test_invalid_cache_version_rejected_before_pack(stack):
    source, build, _, _ = stack
    (source/"web/sw.js").write_text('const CACHE_VERSION = "steelsections-static-v112-r15d-coupled";\n')
    with pytest.raises(ValueError,match="Static cache version must use"):
        build("invalid-cache")
