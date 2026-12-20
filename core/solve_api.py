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
    if isinstance(value,list):
        return [_numeric_canonical(x) for x in value]
    if isinstance(value,dict):
        return {k:_numeric_canonical(v) for k,v in value.items()}
    return value

def solve_json(payload: str) -> str:
    obj=json.loads(payload)
    if obj.get("schema")!="steel-sections/analysis-v1":
        raise ValueError("Unsupported analysis schema")
    data=dict(obj["input"])
    data["analysis"]=AnalysisSettings(**data.get("analysis",{}))
    if data.get("pipe_loads") is not None:
        data["pipe_loads"]=tuple(PipeLoad(**p) for p in data["pipe_loads"])
    result=build_and_solve(SupportInput(**data))
    canonical=json.dumps(_numeric_canonical(obj),sort_keys=True,separators=(",",":"),allow_nan=False)
    return json.dumps({"schema":obj["schema"],"input_sha256":hashlib.sha256(canonical.encode()).hexdigest(),
                       "solver":{"name":"PyNiteFEA","version":importlib.metadata.version("PyniteFEA")},
                       "result":result},allow_nan=False)
