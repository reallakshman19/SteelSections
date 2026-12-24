"""Canonical archive and unbundled preview inventory cannot silently diverge."""
from pathlib import Path
from scripts.build_pages import sync_worker_source_paths,bundle_source_paths,build_steel_bundle
import zipfile
import pytest
def test_sync_and_fail_early(tmp_path):
    (tmp_path/"core").mkdir();(tmp_path/"data/examples").mkdir(parents=True);(tmp_path/"web").mkdir()
    (tmp_path/"core/a.py").write_text("x=1")
    w=tmp_path/"web/analysis-worker.mjs";w.write_text("const sourcePaths = [];\n/* keep rest */\n")
    with pytest.raises(ValueError,match="Stale raw solver"):sync_worker_source_paths(tmp_path)
    sync_worker_source_paths(tmp_path,write=True);sync_worker_source_paths(tmp_path)
    assert "/* keep rest */" in w.read_text()
    (tmp_path/"data/examples/new.json").write_text("{}")
    with pytest.raises(ValueError,match="Stale raw solver"):sync_worker_source_paths(tmp_path)
    sync_worker_source_paths(tmp_path,write=True);sync_worker_source_paths(tmp_path)
    p=tmp_path/"b.zip";build_steel_bundle(tmp_path,p)
    with zipfile.ZipFile(p) as z:assert z.namelist()==bundle_source_paths(tmp_path)
    assert '"data/examples/new.json"' in w.read_text()
