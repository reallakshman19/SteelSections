"""Immutable benchmark bytes survive Windows checkout; corruption is rejected."""
from pathlib import Path
from shutil import copytree
import pytest
from scripts.build_pages import verify_benchmark_source_hashes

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
