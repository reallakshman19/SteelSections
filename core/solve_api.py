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

def _workbench_result(obj, sections=None):
    from core.workbench_schema import ProjectModel, compute_model_hashes
    from core.template_converter import solve_workbench_v2
    model = ProjectModel.from_dict(obj["model"] if "model" in obj else obj)
    result = solve_workbench_v2(model, sections=sections, analysis_method=obj.get("analysis_method"))
    hashes = compute_model_hashes(model)
    from core.published_supplement import bindings,workbench_names
    published=bindings(workbench_names(model))
    # Label source custody in the audit envelope, not physical result values.
    custody = {}
    if model.metadata.get("pipe_hypothetical_scenario"):
        scenario=model.metadata["pipe_hypothetical_scenario"]
        custody={"status":"HYPOTHETICAL_NOT_VERIFIED_SOURCE","reason":scenario["reason"],"project_id":model.project_id,"source_project":scenario.get("source_project")}
    elif model.metadata.get("pipe_reaction_imports"):
        active={l.id for l in model.interface_loads}
        records=[r for r in model.metadata["pipe_reaction_imports"] if any(x["id"] in active for x in r["loadSnapshots"])]
        custody={"status":"RECONCILED_ACTIVE_SOURCE_ACTIONS" if records else "HISTORICAL_REMOVED_SOURCE_ACTIONS",
                 "active_source_sha256":sorted({r["source"]["sha256"] for r in records}),
                 "basis":"Stored reviewed import reconciliation; not proof the upstream piping project is current."}
    return {"schema":"steel-sections/workbench-v2",**({"published_section_bindings":published} if published else {}),**({"source_action_custody":custody} if custody else {}),"input_sha256":hashes["canonical_sha256"],"hashes":hashes,
            "solver":{"name":"PyNiteFEA","version":importlib.metadata.version("PyNiteFEA")},"result":result}


def _stream_scalar(value):
    if type(value).__module__ == "numpy" and hasattr(value, "item"):
        return value.item()
    raise TypeError(f"Unsupported JSON result type: {type(value).__name__}")


def write_workbench_result(request_json, path, block_size=4*1024*1024):
    """Workstation export: keep the full JSON in pinned Pyodide's filesystem."""
    from collections import Counter
    if not 1 <= block_size <= 4*1024*1024:
        raise ValueError("Invalid result block size")
    request = json.loads(request_json)
    obj = dict(request["workbench"])
    if request.get("analysis_method"):
        obj["metadata"] = {**(obj.get("metadata") or {}), "analysis_method":request["analysis_method"]}
    envelope = _workbench_result(obj)
    r = envelope["result"]
    small = {k:v for k,v in envelope.items() if k != "result"}
    small["result"] = {k:r[k] for k in (
        "analysis_status", "frame_analysis_status", "p_delta_active", "phase_timings_ms", "elastic_stability",
        "equilibrium_by_combo", "max_defl_mm", "analysis_method", "stiffness_cache_hit",
    ) if k in r}
    steel = r.get("steel_design", {})
    small["result"]["steel_design"] = {k:v for k,v in steel.items() if k in ("code_basis","grade","max_ur","status")}
    small["result"]["steel_design"]["member_count"] = len(steel.get("members", {}))
    small["result"]["member_count"] = len(r.get("members", {}))
    small["result"]["support_reaction_count"] = len(r.get("reactions", {}))
    comp = r.get("component_design", {})
    small["result"]["component_design_status"] = comp.get("status", "NOT_EVALUATED")
    small["result"]["component_scope_declared"] = comp.get("scope_declared", False)
    small["result"]["component_counts"] = {
        group:dict(Counter(row.get("status","NOT_EVALUATED") for row in comp.get(group, {}).values()))
        for group in ("connections","foundations","sleepers")
    }
    # Keep bounded connection coverage in the streamed preview; full signed
    # per-connection results remain in the downloadable full export.
    joints=comp.get("joint_connections",{})
    small["result"]["joint_connection_summary"]={k:joints[k] for k in ("status","reason","candidate_internal_member_ends","configured","screened") if k in joints}
    # Use the native encoder for bounded result subtrees (not the whole
    # envelope). Do not construct another full model or one giant string.
    def write_value(f, value, depth=0):
        if isinstance(value, dict) and (depth < 3 or len(value) > 128):
            f.write("{")
            for i, (key, val) in enumerate(value.items()):
                if i: f.write(",")
                if not isinstance(key, str):
                    key = json.dumps(key, allow_nan=False)
                f.write(json.dumps(key, ensure_ascii=True))
                f.write(":")
                write_value(f, val, depth + 1)
            f.write("}")
        elif isinstance(value, (list,tuple)) and len(value) > 128:
            f.write("[")
            for i, val in enumerate(value):
                if i: f.write(",")
                write_value(f, val, depth + 1)
            f.write("]")
        else:
            f.write(json.dumps(value, default=_stream_scalar, allow_nan=False, ensure_ascii=True, separators=(",",":")))

    with open(path, "w", encoding="ascii", buffering=1024*1024) as f:
        write_value(f, envelope)
    digests = []
    size = 0
    whole = hashlib.sha256()
    with open(path,"rb") as f:
        while block := f.read(block_size):
            size += len(block)
            whole.update(block)
            digests.append(hashlib.sha256(block).hexdigest())
    return json.dumps(_to_native_scalars({"summary":small,"size":size,"block_size":block_size,
        "digests":digests,"sha256":whole.hexdigest()}),allow_nan=False)


def solve_json(payload: str, *, sections: dict | None = None) -> str:
    obj=json.loads(payload)
    schema=obj.get("schema")
    if schema=="steel-sections/workbench-v2":
        return json.dumps(_to_native_scalars(_workbench_result(obj,sections)),allow_nan=False)
    if schema!="steel-sections/analysis-v1":
        raise ValueError("Unsupported analysis schema")
    from core.published_supplement import bindings,support_names,with_selected,verify_declared
    from core.bs_sections import BS_SECTIONS
    inp=parse_input(obj["input"])
    published=verify_declared(bindings(support_names(inp)),obj.get("published_section_bindings"))
    if published: sections=with_selected(sections or BS_SECTIONS,support_names(inp))
    result=_to_native_scalars(build_and_solve(inp,sections=sections))
    canonical=json.dumps(_numeric_canonical({**obj,**({"published_section_bindings":published} if published else {})}),sort_keys=True,separators=(",",":"),allow_nan=False)
    return json.dumps({"schema":obj["schema"],"input_sha256":hashlib.sha256(canonical.encode()).hexdigest(),
                       "solver":{"name":"PyNiteFEA","version":importlib.metadata.version("PyniteFEA")},
                       "result":result,**({"published_section_bindings":published} if published else {})},allow_nan=False)
