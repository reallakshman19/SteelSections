"""Compare integrated Rust and Python application solves on the local Pipe Support corpus.

Run with the locked native dependencies and the ss_py extension installed in the
same Python environment. Timings use warm repeats through the public JSON API.
"""
from __future__ import annotations

import argparse
from dataclasses import asdict
import hashlib
from importlib.metadata import version
import json
import math
from pathlib import Path
import platform
from statistics import median
from time import perf_counter

from core.design_api import design_json
from core.staad_import import SourceError
from core.staad_european_sections import european_authoring_catalogue
from scripts.staad_pipe_support_benchmark import (
    DISPLACEMENT_ZERO,
    REACTION_ZERO,
    RELATIVE_LIMIT,
    project_authored_assembly,
    qualify_native,
    rebuild_authored_assembly,
    score_native_solution,
    steam_single_support_spot,
)

ENGINES = ("python", "rust")
EXPECTED_NATIVE = {
    "ps_habur steam mf_rev02",
    "sl_habur rms_rev01",
    "ps_habur rms_rev02_input rev03",
    "ps_habur cooler support_rev03",
}


def app_request(request, backend="python"):
    if backend == "rust":
        request = {**request, "solver_backend": "rust"}
    return json.loads(design_json(json.dumps(request, allow_nan=False)))


def paired_runs(run, repeats):
    warmup_ms = {}
    durations = {backend: [] for backend in ENGINES}
    output = {}
    for repeat in range(repeats + 1):
        for backend in ENGINES if repeat % 2 == 0 else reversed(ENGINES):
            start = perf_counter()
            output[backend] = run(backend)
            elapsed = (perf_counter() - start) * 1000
            if repeat == 0:
                warmup_ms[backend] = elapsed
            else:
                durations[backend].append(elapsed)
    measured = {backend: median(samples) for backend, samples in durations.items()}
    return output, {
        "warmup_ms": warmup_ms, "sample_ms": durations, "median_ms": measured,
        "python_over_rust": measured["python"] / measured["rust"],
    }


def compare_values(python, rust, *, absolute, relative=1e-6):
    checked = 0
    differences = 0
    worst = None

    def visit(path, reference, actual):
        nonlocal checked, differences, worst
        if isinstance(reference, dict):
            if not isinstance(actual, dict) or actual.keys() != reference.keys():
                raise ValueError(f"Different engine result keys at {path}")
            for key, value in reference.items():
                visit(f"{path}/{key}", value, actual[key])
        elif isinstance(reference, (list, tuple)):
            if not isinstance(actual, (list, tuple)) or len(reference) != len(actual):
                raise ValueError(f"Different engine result dimensions at {path}")
            for index, (expected, observed) in enumerate(zip(reference, actual, strict=True)):
                visit(f"{path}/{index}", expected, observed)
        elif type(reference) in (float, int):
            if type(actual) not in (float, int) or not math.isfinite(reference) or not math.isfinite(actual):
                raise ValueError(f"Invalid numeric result at {path}")
            checked += 1
            error = abs(reference - actual)
            differences += error > max(absolute, abs(reference) * relative)
            if worst is None or error > worst["absolute_error"]:
                worst = {"result": path, "python": reference, "rust": actual, "absolute_error": error}
        elif reference != actual:
            differences += 1

    visit("", python, rust)
    return {"checked": checked, "differences": differences, "worst": worst,
            "passed": checked > 0 and differences == 0}


def compare_frame_results(python, rust):
    def concurrent_reactions(result):
        return {node: {**row["ULS_combos"], **row["SLS_combos"]} for node, row in result["reactions"].items()}

    return {
        "displacements": compare_values(python["node_displacements_all"], rust["node_displacements_all"],
                                        absolute=DISPLACEMENT_ZERO),
        "reactions": compare_values(concurrent_reactions(python), concurrent_reactions(rust),
                                    absolute=REACTION_ZERO),
        "member_end_actions": compare_values(python["member_local_end_actions"], rust["member_local_end_actions"],
                                             absolute=REACTION_ZERO),
    }


def compare_design(python, rust):
    def governing(rows):
        return {member: {"status": row["Status"], "utilization": row["Gov. UR"]} for member, row in rows.items()}

    return compare_values(governing(python), governing(rust), absolute=1e-6)


def verify_engine_selections(solvers):
    for backend, solver in solvers.items():
        if ("rust" in solver["name"].casefold()) != (backend == "rust"):
            raise ValueError(f"{backend} request returned unexpected solver receipt {solver!r}")



def steam_spot(path, source, mapped, anl, repeats):
    section = next(row for row in european_authoring_catalogue()["sections"] if row["name"].endswith(" HE340B"))

    def solve(backend):
        replies = []

        def solve_template_frame(template, sections):
            # Exercise the actual Single Support application with the qualified
            # source section's published authoring record.
            legacy = sections[template.post_section]
            for key in ("A", "Ixx", "Iyy", "J", "mass_kg_m"):
                if not math.isclose(getattr(legacy, key), section[key], rel_tol=1e-12):
                    raise ValueError(f"Steam MF authoring section disagrees with source on {key}")
            inp = {**asdict(template), "post_section": section["name"], "beam_section": section["name"]}
            result = app_request({
                "command": "design", "input": inp, "custom_sections": [section],
                "design": {"code_basis": "EUROCODE_EN1993_EN1992", "grade": "S275", "weld_leg_mm": 6},
            }, backend)
            replies.append(result)
            return result["analysis"]["result"]

        return steam_single_support_spot(source, mapped, anl, solve_template_frame=solve_template_frame), replies

    outputs, timings = paired_runs(solve, repeats)
    scores = {backend: answers[0] for backend, answers in outputs.items()}
    comparisons = {}
    for index, case in enumerate(("strength_210", "service_110")):
        python, rust = (outputs[backend][1][index] for backend in ENGINES)
        verify_engine_selections({backend: outputs[backend][1][index]["analysis"]["solver"] for backend in ENGINES})
        comparisons[case] = compare_frame_results(python["analysis"]["result"], rust["analysis"]["result"])
        comparisons[case]["design"] = compare_design(
            {row["Member"]: row for row in python["steel"]}, {row["Member"]: row for row in rust["steel"]},
        )

    native_errors = {}
    for backend, report in scores.items():
        actual = report["single_support"]
        native_errors[backend] = {
            key: abs(actual[key] / report["native"][key] - 1)
            for key in ("compression_kn", "major_knm", "minor_knm")
        }
        native_errors[backend]["utilization"] = abs(
            actual["S275_legacy_utilization"] / report["native"]["utilization"] - 1,
        )
        native_errors[backend]["peak_translation"] = abs(
            report["service"]["single_support_peak_translation_mm"] / report["service"]["native_member_deflection_mm"] - 1,
        )
    accepted = (
        all(metric["passed"] for case in comparisons.values() for metric in case.values())
        and all(error <= RELATIVE_LIMIT for model in native_errors.values() for error in model.values())
    )
    return {"model": path.name, "spot": scores, "native_absolute_relative_errors": native_errors,
            "pair_comparison": comparisons, "two_solve_timing": timings, "passed": accepted}


def benchmark_deck(path, repeats):
    source_bytes = path.read_bytes()
    source_text = source_bytes.decode("utf-8")
    preview = app_request({
        "command": "workbench_staad_import_preview", "source_text": source_text,
        "basis": {"code_basis": "EUROCODE_EN1993_EN1992", "grade": "S275"},
    })
    source, mapped = preview["source"], preview["mapped"]
    result = {"model": path.name, "source_sha256": hashlib.sha256(source_bytes).hexdigest(),
              "import_holds": mapped["holds"], "source_elastic_ready": mapped["source_elastic_ready"]}
    siblings = {p.suffix.lower(): p for p in path.parent.iterdir() if p.stem == path.stem and p.is_file()}
    if path.stem.casefold() not in EXPECTED_NATIVE:
        status = {"status": "INPUT_ONLY"}
        if mapped["source_elastic_ready"]:
            try:
                rebuild_authored_assembly(source, source_text)
            except SourceError as error:
                status["editable_assembly_hold"] = str(error)
        return {**result, "native": status, "passed": mapped["source_elastic_ready"]}

    companions = {ext: (siblings[ext], siblings[ext].read_bytes()) for ext in (".anl", ".dsp", ".rea")}
    native, displacements, reactions = qualify_native(source, companions)
    result["native"] = {
        **native, "file_sha256": {ext: hashlib.sha256(data).hexdigest() for ext, (_, data) in companions.items()},
    }
    if not mapped["source_elastic_ready"]:
        return {**result, "passed": False}
    model = rebuild_authored_assembly(source, source_text)
    request = {"command": "workbench_solve", "workbench": model}
    replies, timing = paired_runs(lambda backend: app_request(request, backend), repeats)
    solvers = {backend: item["solver"] for backend, item in replies.items()}
    verify_engine_selections(solvers)
    python, rust = (replies[backend]["result"] for backend in ENGINES)
    comparison = compare_frame_results(python, rust)
    comparison["design"] = compare_design(python["steel_design"]["members"], rust["steel_design"]["members"])

    qualified = {}
    for backend in ENGINES:
        assembly = project_authored_assembly(source, model, replies[backend])
        qualified[backend] = score_native_solution(
            path, source, native, displacements, reactions, companions[".anl"][1], assembly, authored=True,
        )
    result.update({
        "solvers": solvers, "timing": timing, "pair_comparison": comparison, "native_comparisons": qualified,
        "passed": all(metric["passed"] for metric in comparison.values()) and all(
            score["benchmark_acceptance"]["passed"] for score in qualified.values()
        ),
    })
    if path.stem.casefold() == "ps_habur steam mf_rev02":
        result["single_support"] = steam_spot(path, source, mapped, companions[".anl"][1], repeats)
        result["passed"] &= result["single_support"]["passed"]
    return result



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing the extracted Pipe Support benchmark")
    parser.add_argument("--repeats", type=int, default=3, help="Measured repeats per backend after one warmup")
    parser.add_argument("--out", type=Path, required=True, help="Local JSON report path")
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("at least one repeat is required")
    decks = sorted(path for path in args.directory.rglob("*") if path.is_file() and path.suffix.lower() == ".std")
    native_stems = [path.stem.casefold() for path in decks if path.stem.casefold() in EXPECTED_NATIVE]
    if set(native_stems) != EXPECTED_NATIVE or len(native_stems) != len(EXPECTED_NATIVE):
        parser.error("exactly one of each of the four qualified STAAD decks is required")
    models = []
    for path in decks:
        try:
            result = benchmark_deck(path, args.repeats)
        except (KeyError, RuntimeError, SourceError, ValueError, OSError) as error:
            result = {"model": path.name, "passed": False, "error": str(error)}
        print(f"{'PASS' if result['passed'] else 'FAIL'} {path.name}", flush=True)
        models.append(result)
    report = {
        "platform": platform.platform(), "python": platform.python_version(),
        "dependencies": {name: version(name) for name in ("PyniteFEA", "numpy", "scipy")},
        "workbench_timing_scope": "Warm public workbench_solve, including validation, design and JSON, after shared rebuild",
        "single_support_timing_scope": "Warm pair of public design solves for the concurrent Steam MF spot cases",
        "models": models, "passed": all(model["passed"] for model in models),
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
