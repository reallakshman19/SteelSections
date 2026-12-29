"""Transport-independent native/worker entry point; versioned, strict JSON."""
import hashlib
import importlib.metadata
import json
from core.frame_solver import SupportInput, PipeLoad, build_and_solve
from core.analysis_settings import AnalysisSettings
from core.rust_backend import (
    RustSolve, resolve_rust_soil_solver, resolve_rust_solver, rust_solver_identity, rust_soil_identity, soil_backend,
)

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

def _workbench_screening_report(result):
    """Project the already solved result into safe Workbench review fields.

    Do not alter the numerical solver, governing case selection, physical
    actions, capacities, equilibrium, stability, or internal design status.
    The existing finite denominator guard is not an engineering ratio.
    Only already-FAIL rows with an exhausted resistance floor are relabelled
    in the exported review copy. Source shear check text is retained verbatim.
    """
    import math
    import re
    steel = result.get("steel_design")
    if not isinstance(steel, dict):
        return result
    members = steel.get("members", {})
    projected = dict(members)
    hard = 0
    comparable = []
    for mid, check in members.items():
        zero = [axis for axis, key in (("major","Mcx (kNm)"),("minor","Mcy (kNm)"))
                if isinstance(check.get(key),(float,int)) and check[key] <= 1e-9]
        if check.get("Status") != "FAIL" or not zero:
            ur=check.get("Gov. UR")
            if type(ur) in (float,int) and math.isfinite(ur):comparable.append(ur)
            continue
        hard += 1
        # These are existing solved concurrent demand values. The resistance
        # is reported by the original check text (rounded to 0.1 kN there),
        # not recomputed or substituted by this reporting layer.
        case = check.get("Gov. Combo")
        forces = result.get("members",{}).get(mid,{}).get("combo_forces",{}).get(case,{})
        steps = list(check.get("calc_steps",[]))
        shear = next((line for line in steps if "Shear: Vy=" in line and "Vz=" in line),"")
        match = re.search(r"Vy=([-+0-9.eE]+)/([-+0-9.eE]+) kN, Vz=([-+0-9.eE]+)/([-+0-9.eE]+)",shear)
        resistance = {"y":float(match.group(2)),"z":float(match.group(4))} if match else {"y":None,"z":None}
        exact_demands = {k:abs(forces.get(key,0.0)) if key in forces else None for k,key in (("y","Vy_kn"),("z","Vz_kn"))}
        bending = {k:abs(forces.get(key,0.0)) if key in forces else check.get(display) for k,key,display in (("major","Mx_knm","Mx (kN·m)"),("minor","My_knm","My (kN·m)"))}
        reason = "Reported high-shear screening has no residual bending resistance; denominator floor is not a meaningful combined utilization ratio."
        row = dict(check)
        row["resistance_limit"] = {"kind":"NO_RESIDUAL_BENDING_CAPACITY","reason":reason,"axes":zero,
                                   "demand_knm":bending,"shear_demand_kn":exact_demands,"shear_resistance_kn":resistance,
                                   "shear_resistance_basis":"Original solver check display, rounded to 0.1 kN; no recomputation.",
                                   "reported_shear_check":shear}
        for k in ("Gov. UR","Local UR","Buckling UR","Amplified interaction UR"):
            if k in row:row[k]=None
        if "Gov. UR is lower bound" in row:row["Gov. UR is lower bound"]=False
        if "major" in zero:
            row["Mcx (kNm)"]=0.0
            if "Mb (kNm)" in row:row["Mb (kNm)"]=0.0
        if "minor" in zero:row["Mcy (kNm)"]=0.0
        if "Amplified interaction status" in row:row["Amplified interaction status"]="NOT_EVALUATED_NO_RESIDUAL_CAPACITY"
        row["Review warnings"]=reason+" "+row.get("Review warnings","")
        row["calc_steps"]=[x for x in steps if "Interaction (" not in x and "amplified interaction ur=" not in x.lower() and "Gov UR=" not in x]
        row["calc_steps"].append(reason)
        projected[mid]=row
    if not hard:return result
    # Exported summary only; the original solved object is left unchanged.
    return {**result,"steel_design":{**steel,"members":projected,"max_ur":None,
        "hard_resistance_failure_count":hard,"max_comparable_ur":max(comparable) if comparable else None}}


def _case_demand_integrity(result):
    """Presentation/export guard: raw diagnostic values are not assessed demand.
    Preserve actual frame, source checks, overload flags and balanced named ULS.
    No change to physical or algebraic solver, no tolerance changes.
    """
    steel=result.get("steel_design",{})
    failed={name:eq for name,eq in result.get("equilibrium_by_combo",{}).items() if eq.get("status")!="PASS" and name in result.get("combination_factors",{}).get("ULS",{})}
    if not failed:return result
    note="Physical equilibrium FAILED or was not verified for one or more exact named ULS. Numeric resistance/demand screen is diagnostic only; no assessed utilization."
    def integrity(eq):return "PHYSICAL_EQUILIBRIUM_FAIL" if eq.get("status")=="FAIL" else "PHYSICAL_EQUILIBRIUM_NOT_EVALUATED"
    def case_note(eq):return ("Physical equilibrium FAILED" if eq.get("status")=="FAIL" else "Physical equilibrium NOT EVALUATED")+" for this exact named ULS. Numeric resistance/demand screen is diagnostic only; no assessed utilization."
    members={}
    def hold(row,eq):
        case_note="Physical equilibrium FAILED for this exact named ULS. Numeric resistance/demand screen is diagnostic only; no assessed utilization." if eq.get("status")=="FAIL" else "Physical equilibrium NOT EVALUATED for this exact named ULS. Numeric resistance/demand screen is diagnostic only; no assessed utilization."
        value=row.get("Gov. UR")
        if type(value) not in (int,float) or not math.isfinite(value):return row
        raw_status=row.get("Status")
        return {**row,"Status":"FAIL" if raw_status=="FAIL" or value>1 else "NOT_EVALUATED","Gov. UR":None,
                "Diagnostic Gov. UR":value,"diagnostic_original_status":raw_status,"demand_integrity_status":integrity(eq),
                "demand_integrity":eq,"Review warnings":case_note+(" "+row["Review warnings"] if row.get("Review warnings") else "")}
    import math
    for mid,r in steel.get("members",{}).items():
        row={**r};cases=r.get("case_checks",{})
        if isinstance(cases,dict):
            row["case_checks"]={k:hold(v,failed[k]) if k in failed else v for k,v in cases.items()}
        # Raw nested evaluator receipts remain available for trace construction;
        # annotate their named case explicitly rather than erase the only raw.
        for key in ("h1_case_checks","g2_case_checks","additional_member_case_checks","combo_checks"):
            rec=r.get(key)
            if isinstance(rec,dict):row[key]={k:{**v,"demand_integrity_status":integrity(failed[k]),"demand_integrity":failed[k],"diagnostic_only":True} if k in failed and isinstance(v,dict) else v for k,v in rec.items()}
        if r.get("Gov. Combo") in failed:row=hold(row,failed[r["Gov. Combo"]])
        else:row["Review warnings"]=(row.get("Review warnings","")+" Some named ULS have failed or unverified physical equilibrium; aggregate cannot establish full governing coverage.").strip()
        members[mid]=row
    assessed=[r["Gov. UR"] for r in members.values() if type(r.get("Gov. UR")) in (float,int)]
    return {**result,"steel_design":{**steel,"members":members,"max_ur":max(assessed,default=None),"demand_integrity_failed_cases":[k for k,v in failed.items() if v.get("status")=="FAIL"],"demand_integrity_unverified_cases":[k for k,v in failed.items() if v.get("status")!="FAIL"],"demand_integrity_note":note}}

def _workbench_result(obj, sections=None, *, rust_solve: RustSolve | None = None,
                      soil_solve: RustSolve | None = None):
    from core.workbench_schema import ProjectModel, compute_model_hashes
    from core.template_converter import solve_workbench_v2
    model_data = obj["model"] if "model" in obj else {k: v for k, v in obj.items() if k not in {"solver_backend", "soil_backend"}}
    model = ProjectModel.from_dict(model_data)
    trace={}
    rust = resolve_rust_solver(obj, rust_solve)
    soil = resolve_rust_soil_solver(obj, soil_solve)
    solved = solve_workbench_v2(model, sections=sections, analysis_method=obj.get("analysis_method"),
                                clause_trace_sink=trace, diagram_member_ids=obj.get("diagram_member_ids"),
                                **({"rust_solve": rust} if rust is not None else {}),
                                **({"soil_solve": soil} if soil is not None else {}))
    result = _case_demand_integrity(_workbench_screening_report(solved))
    if soil is not None:
        result["soil_solver"] = rust_soil_identity(result.get("component_design", {}),
                                                 result.get("coupled_sleeper_studies"))
    if model.metadata.get("environmental_wind_receipts"):
        # Reporting boundary only; do not alter displacements, forces, capacities
        # or internal solver verdicts. Project input is not code qualification.
        original = result.get("analysis_status","NOT_REPORTED")
        result = {**result, "environmental_assessment": {"status":"PROJECT_INPUT_WIND_SCREENING_ONLY", "basis":"Reviewed side-only centreline pressure, composite Gauss point-action representation; end-face and aerodynamic torsion excluded; local diagrams discrete; no code or dynamic qualification.", "original_screening_status":original, "cases":[r["case_name"] for r in model.metadata["environmental_wind_receipts"]]}, **({"analysis_status":"REVIEW"} if original=="PASS" else {})}
    if model.metadata.get("environmental_seismic_receipts"):
        prior = result.get("environmental_assessment")
        original = prior["original_screening_status"] if prior else result.get("analysis_status","NOT_REPORTED")
        seismic = {"status":"PROJECT_INPUT_STATIC_SEISMIC_SCREENING_ONLY", "basis":"Reviewed physical mass register and signed equivalent-static acceleration; mass-centre eccentric moments transported once; no response spectrum, modal or code qualification.", "original_screening_status":original, "cases":[r["case_name"] for r in model.metadata["environmental_seismic_receipts"]]}
        if prior:
            seismic = {"status":"PROJECT_INPUT_WIND_AND_STATIC_SEISMIC_SCREENING_ONLY","original_screening_status":original,"wind":prior,"seismic":seismic,"cases":prior["cases"]+seismic["cases"]}
        result = {**result,"environmental_assessment":seismic,**({"analysis_status":"REVIEW"} if original=="PASS" else {})}
    if model.metadata.get("environmental_external_receipts"):
        prior=result.get("environmental_assessment")
        original=prior["original_screening_status"] if prior else result.get("analysis_status","NOT_REPORTED")
        ext={"status":"PROJECT_REVIEWED_EXTERNAL_ENVIRONMENTAL_INPUT_ONLY","basis":"Original source-neutral named absolute support actions, reviewed single datum transport and ownership pairing; upstream analysis not independently certified, no code qualification.","original_screening_status":original,"cases":[c["name"] for r in model.metadata["environmental_external_receipts"] for c in r["cases"]],"pairs":[{"external_case":p["external_case"],"direct_case":p["direct_case"]} for p in model.metadata.get("environmental_external_pairings",[])]}
        if prior:ext={**ext,"status":"PROJECT_INPUT_DIRECT_AND_EXTERNAL_ENVIRONMENTAL_SCREENING_ONLY","direct":prior,"cases":prior["cases"]+ext["cases"]}
        result={**result,"environmental_assessment":ext,**({"analysis_status":"REVIEW"} if original=="PASS" else {})}
    if model.metadata.get("environmental_combination_reviews"):
        from dataclasses import asdict
        from core.environmental_factor_review import report_factor_reviews
        result={**result,"environmental_factor_reviews":report_factor_reviews(asdict(model))}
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
    from core.clause_registry import build_clause_registry
    clauses=build_clause_registry(model,result,trace.get("legacy",{}),trace.get("d2",{}),hashes["canonical_sha256"])
    if rust is not None:
        solver = rust_solver_identity()
    elif result.get("timoshenko_scope"):
        solver = {"name": "SteelSections spatial Timoshenko", "version": 1}
    else:
        solver = {"name": "PyNiteFEA", "version": importlib.metadata.version("PyNiteFEA")}
    return {"schema":"steel-sections/workbench-v2","clause_registry":clauses,**({"published_section_bindings":published} if published else {}),**({"source_action_custody":custody} if custody else {}),"input_sha256":hashes["canonical_sha256"],"hashes":hashes,
            "solver":solver,"result":result}


def _stream_scalar(value):
    if type(value).__module__ == "numpy" and hasattr(value, "item"):
        return value.item()
    raise TypeError(f"Unsupported JSON result type: {type(value).__name__}")


def write_workbench_result(request_json, path, block_size=4*1024*1024, *, rust_solve: RustSolve | None = None,
                           soil_solve: RustSolve | None = None):
    """Workstation export: keep the full JSON in pinned Pyodide's filesystem."""
    from collections import Counter
    if not 1 <= block_size <= 4*1024*1024:
        raise ValueError("Invalid result block size")
    request = json.loads(request_json)
    obj = dict(request["workbench"])
    if request.get("analysis_method"):
        obj["metadata"] = {**(obj.get("metadata") or {}), "analysis_method":request["analysis_method"]}
    obj["diagram_member_ids"]=request.get("diagram_member_ids")
    for field in ("solver_backend", "soil_backend"):
        obj.pop(field, None)
        if field in request:
            obj[field] = request[field]
    envelope = _workbench_result(obj, rust_solve=rust_solve, soil_solve=soil_solve)
    r = envelope["result"]
    small = {k:v for k,v in envelope.items() if k not in ("result","clause_registry")}
    small["clause_registry_summary"]={"schema":envelope["clause_registry"]["schema"],"receipt_count":len(envelope["clause_registry"]["receipts"]),"coverage_complete":False,"reason":"Load full verified result for clause details."}
    small["result"] = {k:r[k] for k in (
        "analysis_status", "frame_analysis_status", "p_delta_active", "p_delta_convergence_by_combo", "phase_timings_ms", "elastic_stability",
        "equilibrium_by_combo", "engineering_status", "deflection_peak", "max_defl_mm", "defl_limit_mm", "defl_ok", "deflection_status", "absolute_translation_screen", "load_case_coverage", "material_stiffness_basis", "analysis_method", "stiffness_cache_hit", "us_code_receipt", "environmental_assessment", "environmental_factor_reviews", "timoshenko_scope", "rust_solver", "soil_solver",
    ) if k in r}
    field=r.get("member_diagram_fields")
    if field:
        # Preserve only explicitly requested bounded fields in the small
        # verified preview; full export remains complete for its declared scope.
        requested=field["coverage"]["requested_member_ids"]
        members={mid:field["members"][mid] for mid in requested if mid in field["members"]}
        small["result"]["member_diagram_fields"]={**field,"members":members,"member_lengths":{mid:field["member_lengths"][mid] for mid in members},
          "coverage":{**field["coverage"],"preview_selected_only":True,"full_export_member_count":field["coverage"]["included_member_count"],"included_member_count":len(members),"included_interval_count":sum(len(v["segments"]) for rows in members.values() for v in rows.values())}}
    steel = r.get("steel_design", {})
    small["result"]["steel_design"] = {k:v for k,v in steel.items() if k in ("code_basis","grade","max_ur","status","hard_resistance_failure_count","max_comparable_ur")}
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


def solve_json(payload: str, *, sections: dict | None = None, rust_solve: RustSolve | None = None,
               soil_solve: RustSolve | None = None) -> str:
    obj=json.loads(payload)
    schema=obj.get("schema")
    if schema=="steel-sections/workbench-v2":
        return json.dumps(_to_native_scalars(_workbench_result(obj, sections, rust_solve=rust_solve, soil_solve=soil_solve)),allow_nan=False)
    if schema!="steel-sections/analysis-v1":
        raise ValueError("Unsupported analysis schema")
    if soil_backend(obj) != "python":
        raise ValueError("Rust soil review is available in 3D Workbench.")
    obj.pop("soil_backend", None)
    from core.published_supplement import bindings,support_names,with_selected,verify_declared
    from core.bs_sections import BS_SECTIONS
    inp=parse_input(obj["input"])
    published=verify_declared(bindings(support_names(inp)),obj.get("published_section_bindings"))
    if published: sections=with_selected(sections or BS_SECTIONS,support_names(inp))
    rust = resolve_rust_solver(obj, rust_solve)
    result = _to_native_scalars(build_and_solve(inp, sections=sections, **({"rust_solve": rust} if rust is not None else {})))
    obj.pop("solver_backend", None)
    solver = (rust_solver_identity() if rust is not None else
              {"name": "PyNiteFEA", "version": importlib.metadata.version("PyniteFEA")})
    canonical=json.dumps(_numeric_canonical({**obj,**({"published_section_bindings":published} if published else {})}),sort_keys=True,separators=(",",":"),allow_nan=False)
    return json.dumps({"schema":obj["schema"],"input_sha256":hashlib.sha256(canonical.encode()).hexdigest(),
                       "solver":solver,
                       "result":result,**({"published_section_bindings":published} if published else {})},allow_nan=False)
