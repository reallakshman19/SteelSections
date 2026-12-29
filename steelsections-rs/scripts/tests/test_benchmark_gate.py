import runpy
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
benchmark_suite = runpy.run_path(str(SCRIPTS / "benchmark_staad_suite.py"))
check_acceptance = benchmark_suite["check_acceptance"]
score_results = benchmark_suite["score_results"]


class BenchmarkGateTest(unittest.TestCase):
    def test_missing_workloads_fail(self):
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run(
                [sys.executable, str(SCRIPTS / "rust_parity_gate.py"), "--workloads-dir", tmp],
                capture_output=True, text=True,
            )
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("No JSON workloads", proc.stderr)

    def test_requires_result_coverage_critical_limits_and_zero_false_passes(self):
        displacement = {"1": {"10": [0.001, 0, 0, 0, 0, 0]}}
        reaction = {"1": {"20": [10, 0, 0, 0, 0, 0]}}
        strength = {"100": {"ratio": 1.1}, "101": {"ratio": 0.5}}
        solved = {"1": {"disp": displacement["1"], "react": reaction["1"]}}
        checks = {"100": {"util": 1.1, "status": "Fail"}, "101": {"util": 0.5, "status": "Pass"}}

        def evaluate(cases, members):
            return check_acceptance({
                "has_native": True,
                "native_qualified": True,
                "steelsections_rs": {
                    "input": {"compile_blocked": False},
                    "roundtrip": {"passed": True},
                    "results": score_results(
                        ["1"], displacement, reaction, ["10"], ["20"],
                        cases, members, strength, {"100"},
                    ),
                },
            })

        self.assertTrue(evaluate(solved, checks)["passed"])
        self.assertIn("native result coverage", evaluate({}, checks)["unmet"])
        self.assertIn("EC3 coverage", evaluate(solved, {})["unmet"])
        checks["100"] = {"util": 0.97, "status": "Pass"}
        outcome = evaluate(solved, checks)
        self.assertIn("critical EC3 utilization", outcome["unmet"])
        self.assertIn("zero false passes", outcome["unmet"])
