"""Immutable benchmark bytes survive Windows checkout; corruption is rejected."""
from pathlib import Path
from shutil import copytree
import pytest
from scripts.build_pages import verify_benchmark_source_hashes, verify_catalogue_source_hashes, CATALOGUE_PINNED_SOURCES

ROOT=Path(__file__).resolve().parents[1]
def test_exact_public_benchmarks():
    assert verify_benchmark_source_hashes(ROOT)==9

def test_crlf_checkout_corruption_is_not_silently_accepted(tmp_path):
    copytree(ROOT/"data",tmp_path/"data")
    p=tmp_path/"data/benchmarks/B5-02-public-model.json"
    original=p.read_bytes()
    assert b"\r\n" not in original and b"\n" in original
    p.write_bytes(original.replace(b"\n",b"\r\n"))
    with pytest.raises(ValueError,match="Pinned benchmark checksum mismatch"):
        verify_benchmark_source_hashes(tmp_path)


def test_exact_pinned_catalogue_sources():
    assert verify_catalogue_source_hashes(ROOT) == 10

@pytest.mark.parametrize("name", ["published_us_reference_r01.json", "generic_support_shapes_r02.json", "aisc_benchmark_manifest.json"])
def test_catalogue_crlf_corruption_refused(tmp_path, name):
    (tmp_path / "data").mkdir()
    for f in CATALOGUE_PINNED_SOURCES:
        (tmp_path / "data" / f).write_bytes((ROOT / "data" / f).read_bytes())
    p = tmp_path / "data" / name
    b = p.read_bytes()
    assert b"\r\n" not in b and b"\n" in b
    p.write_bytes(b.replace(b"\n", b"\r\n"))
    with pytest.raises(ValueError, match="Pinned catalogue checksum mismatch: " + name):
        verify_catalogue_source_hashes(tmp_path)
