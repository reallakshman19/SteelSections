"""One contract for the native extension and the worker's WASM callback."""

from collections.abc import Callable
import json


RustSolve = Callable[[str], str]


def solver_backend(request: dict) -> str:
    backend = request.get("solver_backend", "python")
    if backend not in ("python", "rust"):
        raise ValueError("Solver backend must be python or rust.")
    return backend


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


def rust_solver_identity() -> dict:
    return {"name": "SteelSections Rust", "version": "0.1.0", "backend": "rust"}
