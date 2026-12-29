"""One contract for the native extension and the worker's WASM callback."""

from collections.abc import Callable
import json


RustSolve = Callable[[str], str]


def _backend(request: dict, field: str, label: str) -> str:
    backend = request.get(field, "python")
    if backend not in ("python", "rust"):
        raise ValueError(f"{label} backend must be python or rust.")
    return backend


def solver_backend(request: dict) -> str:
    return _backend(request, "solver_backend", "Solver")


def soil_backend(request: dict) -> str:
    return _backend(request, "soil_backend", "Soil solver")


def make_native_rust_solver() -> RustSolve:
    """Create a native solver session for explicit Rust requests."""
    try:
        from ss_py import PyEngineSession
    except (ImportError, OSError) as error:
        raise ValueError("The Rust solver requires the installed SteelSections ss_py extension.") from error

    engine = PyEngineSession()
    revision = 0

    def solve(payload: str) -> str:
        nonlocal revision
        revision += 1
        receipt = json.loads(engine.validate_and_compile(payload.encode("utf-8"), revision))
        if receipt["has_blocking_error"]:
            raise ValueError(f"Rust compile held: {receipt['diagnostics']}")
        summary = json.loads(engine.solve_all(receipt["compiled_id"], 14))
        result, _, _ = engine.export_verified_json(summary["session_id"])
        return bytes(result).decode("utf-8")

    return solve


def resolve_rust_solver(request: dict, worker_solver: RustSolve | None) -> RustSolve | None:
    if solver_backend(request) == "python":
        return None
    return worker_solver if worker_solver is not None else make_native_rust_solver()


def resolve_rust_soil_solver(request: dict, worker_solver: RustSolve | None) -> RustSolve | None:
    if soil_backend(request) == "python":
        return None
    if worker_solver is not None:
        return worker_solver
    try:
        from ss_py import solve_soil_json
    except (ImportError, OSError) as error:
        raise ValueError("The Rust soil solver requires the soil-enabled SteelSections ss_py extension.") from error
    return solve_soil_json


def rust_solver_identity() -> dict:
    return {"name": "SteelSections Rust", "version": "0.1.0", "backend": "rust"}

def rust_soil_identity(component_design, coupled_studies=None):
    """Record soil operations that returned a numerical review."""
    operations = {
        item["soil_solver"]["operation"]
        for group in ("foundations", "sleepers")
        for component in component_design.get(group, {}).values()
        for item in component.get("cases", {}).values()
        if item.get("soil_solver", {}).get("backend") == "rust"
    }
    if any(study.get("backend") == "rust" and "fine" in case
           for study in (coupled_studies or {}).values()
           for case in study.get("cases", {}).values()):
        operations.add("coupled_sleeper")
    return {"backend": "rust", "operations": sorted(operations)}
