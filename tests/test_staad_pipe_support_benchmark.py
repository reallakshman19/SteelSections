from pathlib import Path

from scripts.staad_pipe_support_benchmark import compare_ec3


def test_native_failure_blocks_a_source_strength_pass_within_the_error_limit():
    source = {"design": {"envelopes": {"3": {"type": "STRESS", "case_ids": [210]}}}}
    native = (
        b"     12 ST   HE200A (EUROPEAN SECTIONS)\r\n"
        b"         FAIL     EC-6.3.3-662    0.980    210\r\n"
        b"     12 ST   HE200A (EUROPEAN SECTIONS)\r\n"
        b"         PASS     EC-6.3.3-662    0.990    210\r\n"
    )
    screened = {"holds": [], "members": {"12": {"utilization": 0.92, "within_source_limit": True}}}
    compared = compare_ec3(source, screened, native, Path("fixture.std"))
    assert compared["native_strength_check_count"] == 1
    assert compared["native_failed_count"] == 1
    assert compared["matched_strength_check_count"] == 1
    assert compared["false_pass_member_ids"] == ["12"]
    assert not compared["critical_failures"]
