"""Synthetic structural guards. Actual source ZIP replay is separate/private."""
import hashlib
import importlib.util
import json
from pathlib import Path
import zipfile
import unittest
import tempfile
ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("stage_reference",ROOT/"scripts/stage_reference_catalogue.py")
mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)

def fixture_archive(path, *, corrupt=False, missing_source=False):
    m={k+".csv":b"label\nexample\n" for k in mod.CSV_FILES}
    m["sections.csv"]=b"name,source,Ixx\nCHS 10x2.0,S,\n"
    m["section_extensions.csv"]=b"name,manufacturer,product_standard,forming_process,axis_convention,source_id\nCHS 10x2.0,,EN,hot,principal,S\n"
    m["sources.csv"]=b"source_id,access_status\nS,NOT_ACCESSIBLE\n" if not missing_source else b"source_id,access_status\nOTHER,NOT_ACCESSIBLE\n"
    for k,v in {"materials_catalog_candidate":{"bases":{}},"anchors_eta_catalog_candidate":{"generic_metric_bolts":[],"product_eta_tables":{}},"benchmarks":{"closed_form_and_manufacturer_cases":[],"pending_published_worked_examples":[]},"support_typologies":{"typologies":[]}}.items():
        m[k+".json"]=json.dumps(v).encode()
    manifest="".join(f"{hashlib.sha256(b).hexdigest()}  {n}\n" for n,b in m.items())
    with zipfile.ZipFile(path,"w") as z:
        for n,b in m.items(): z.writestr(n,b+(b"bad" if corrupt and n=="sections.csv" else b""))
        z.writestr("SHA256SUMS.txt",manifest)
    return path

def check_staging_preserves_missing_and_nominal_identity(tmp_path):
    a=fixture_archive(tmp_path/"e.zip")
    b=tmp_path/"baseline.csv";b.write_text("name,Ixx\nCHS 10x2,7\n")
    baseline=b.read_bytes()
    d=mod.stage(a,b);row=d["datasets"]["sections"][0]
    assert row["Ixx"] is None and row["manufacturer"] is None
    assert row["nominal_match"]=="existing nominal" and row["reference_state"]=="REFERENCE_ONLY"
    assert row["baseline_comparison"][0]["Ixx"]=="7"
    assert b.read_bytes()==baseline
    assert d["disposition"]=="REFERENCE_ONLY"

def check_reject_corrupt_or_unbound(tmp_path,kw):
    a=fixture_archive(tmp_path/"e.zip",**{kw:True})
    b=tmp_path/"baseline.csv";b.write_text("name,Ixx\nCHS 10x2,7\n")
    try: mod.stage(a,b)
    except ValueError: pass
    else: raise AssertionError("Invalid archive accepted")

def check_viewer_is_separate_from_solver_and_cached_shell():
    html=(ROOT/"web/reference-catalogue.html").read_text()
    app=(ROOT/"web/index.html").read_text()
    assert 'id="embedded-reference" type="application/json">null<' in html
    assert "reference-catalogue.html" in app and 'target="_blank" rel="noopener"' in app
    assert "./reference-catalogue.html" in (ROOT/"web/sw.js").read_text()
    assert "fetch(" not in html and "indexedDB" not in html and "localStorage" not in html
    assert "REFERENCE ONLY" in html

class TestReferenceOverlay(unittest.TestCase):
    def test_missing_identity(self):
        with tempfile.TemporaryDirectory() as p: check_staging_preserves_missing_and_nominal_identity(Path(p))
    def test_corrupt(self):
        with tempfile.TemporaryDirectory() as p: check_reject_corrupt_or_unbound(Path(p),"corrupt")
    def test_missing_source(self):
        with tempfile.TemporaryDirectory() as p: check_reject_corrupt_or_unbound(Path(p),"missing_source")
    def test_isolation(self): check_viewer_is_separate_from_solver_and_cached_shell()
if __name__=="__main__": unittest.main()
