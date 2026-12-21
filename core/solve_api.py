"""Transport-independent native/worker entry point; versioned, strict JSON."""
import hashlib
import importlib.metadata
import json
from core.frame_solver import SupportInput, PipeLoad, build_and_solve
from core.analysis_settings import AnalysisSettings

def _numeric_canonical(value):
    # JS JSON.stringify collapses integral floats; hash the same semantic model
    # on CPython and WebAssembly, without treating bool as a numeric input.
    if type(value) in (int,float):
        return float(value)
    if isinstance(value,(list,tuple)):
        return [_numeric_canonical(x) for x in value]
    if isinstance(value,dict):
        return {k:_numeric_canonical(v) for k,v in value.items()}
    return value

def _to_native_scalars(value):
    if isinstance(value, dict):
        return {k: _to_native_scalars(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_native_scalars(x) for x in value]
    if type(value).__module__ == "numpy" and hasattr(value, "item"):
        return value.item()
    return value

def parse_input(raw):
    data=dict(raw)
    data["analysis"]=AnalysisSettings(**data.get("analysis",{}))
    if data.get("pipe_loads") is not None:
        data["pipe_loads"]=tuple(PipeLoad(**p) for p in data["pipe_loads"])
    return SupportInput(**data)

def solve_json(payload: str, *, sections: dict | None = None) -> str:
    obj=json.loads(payload)
    schema=obj.get("schema")
    if schema=="steel-sections/workbench-v2":
        from core.workbench_schema import ProjectModel, compute_model_hashes
        from core.template_converter import solve_workbench_v2
        model=ProjectModel.from_dict(obj["model"] if "model" in obj else obj)
        result=_to_native_scalars(solve_workbench_v2(model,sections=sections,analysis_method=obj.get("analysis_method")))
        hashes=compute_model_hashes(model)
        return json.dumps({"schema":schema,"input_sha256":hashes["canonical_sha256"],"hashes":hashes,
                           "solver":{"name":"PyNiteFEA","version":importlib.metadata.version("PyniteFEA")},
                           "result":result},allow_nan=False)
    if schema!="steel-sections/analysis-v1":
        raise ValueError("Unsupported analysis schema")
    result=_to_native_scalars(build_and_solve(parse_input(obj["input"]),sections=sections))
    canonical=json.dumps(_numeric_canonical(obj),sort_keys=True,separators=(",",":"),allow_nan=False)
    return json.dumps({"schema":obj["schema"],"input_sha256":hashlib.sha256(canonical.encode()).hexdigest(),
                       "solver":{"name":"PyNiteFEA","version":importlib.metadata.version("PyniteFEA")},
                       "result":result},allow_nan=False)
