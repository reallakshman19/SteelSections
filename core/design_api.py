"""Common design transport for CPython and the static browser worker."""
import json
import hashlib
from pathlib import Path
import importlib.metadata
from dataclasses import asdict
from core.frame_solver import build_and_solve, SupportInput
from core.solve_api import parse_input, solve_json, _numeric_canonical, _to_native_scalars
from core.bs_sections import BS_SECTIONS
from core.rust_backend import RustSolve, resolve_rust_soil_solver, rust_soil_identity, soil_backend, solver_backend
from core.published_supplement import with_selected, support_names, workbench_names, bindings, is_reserved, verify_declared
from core.bs5950_check import evaluate_member_combos_bs5950
from core.bs5950_welds import evaluate_joint_welds
from core.bs5950_baseplate import evaluate_baseplate_combos_bs5950
from core.ec3_baseplate import EC_BASE, evaluate_ec3_baseplate_combos
from core.bs8110_footing import evaluate_pad_footing_combos_bs8110, design_combined_goalpost_footing_bs8110
from core.auto_sizer import auto_size_support, estimate_support_steel_weight_kg
from core.report_generator import generate_html_report
from core.member_orientation import attached_plate_rotation
from core.engineering_db import catalog_sha256_bundle, validate_custom_section, MATERIALS_CATALOG


VALID_CODE_BASES = {"BS5950_BS8110_LEGACY", "EUROCODE_EN1993_EN1992", "AISC360_ACI318_GULF"}


def _resolve_sections(obj: dict) -> tuple[dict, list[str]]:
    custom = obj.get("custom_sections")
    if not custom:
        return BS_SECTIONS, []
    sec_db = dict(BS_SECTIONS)
    names, european = [], []
    from core.staad_european_sections import is_european_reference
    for item in custom:
        sec = validate_custom_section(item)
        from core.aisc_benchmark_sections import is_aisc_reference
        if is_aisc_reference(sec.name):
            raise ValueError("AISC benchmark W-profiles are Workbench elastic-reference only; Single Support design is not qualified.")
        sec_db[sec.name] = sec
        (european if is_european_reference(sec.name) else names).append(sec.name)
    warnings = [f"Contains USER_SUPPLIED_UNVERIFIED custom section(s): {', '.join(names)}"] if names else []
    if european:
        warnings.append(f"European source section geometry: {', '.join(european)}. Material grade is set by the project.")
    return sec_db, warnings

def design_json(payload, *, rust_solve: RustSolve | None = None, soil_solve: RustSolve | None = None):
    obj=json.loads(payload)
    command=obj.get("command","design")
    backend = solver_backend(obj)
    soil_choice = soil_backend(obj)
    if soil_choice == "rust" and command not in {"workbench_solve", "workbench_component_screen"}:
        raise ValueError("Rust soil review is available in 3D Workbench.")
    if backend == "rust" and command not in {"design", "workbench_solve"}:
        raise ValueError("Select Rust only for Single Support design or a Workbench frame solve.")
    if command == "author_pipe_section":
        from core.staad_european_sections import author_pipe_section
        section = author_pipe_section(obj["name"], obj["outside_diameter_m"], obj["inside_diameter_m"])
        validate_custom_section(section)
        return json.dumps(section, allow_nan=False)
    if command=="trench_rc_review_witness":
        from core.trench_rc_review_witness import review_witness_benchmark
        return json.dumps(review_witness_benchmark(),allow_nan=False)
    if command=="trench_shell_solve":
        from core.trench_shell import solve_trench_shell
        return json.dumps(solve_trench_shell(obj.get("geometry"),obj.get("shell")),allow_nan=False)
    if command=="industrial_qualification_catalogue":
        from core.industrial_qualification_register import catalogue
        return json.dumps(catalogue(),allow_nan=False)
    if command=="industrial_qualification_model":
        from core.industrial_qualification_register import download
        return json.dumps(download(obj.get("case_id")),allow_nan=False)
    if command=="industrial_qualification_run":
        from core.industrial_qualification_register import run
        return json.dumps(_to_native_scalars(run(obj.get("case_id"),obj.get("recipe_id"))),allow_nan=False)
    if command=="industrial_benchmark_catalogue":
        from core.industrial_benchmark_register import catalogue
        return json.dumps(catalogue(),allow_nan=False)
    if command=="industrial_benchmark_model":
        from core.industrial_benchmark_register import model_download
        return json.dumps(model_download(obj.get("case_id")),allow_nan=False)
    if command=="bentley_benchmark_catalogue":
        from core.bentley_benchmark_register import catalogue
        return json.dumps(catalogue(),allow_nan=False)
    if command=="bentley_benchmark_model":
        from core.bentley_benchmark_register import model_download
        return json.dumps(model_download(obj.get("case_id")),allow_nan=False)
    if command=="us_tension_catalogue":
        return (Path(__file__).resolve().parents[1]/"data/us_tension_benchmarks_r01.json").read_text()
    if command=="us_tension_check":
        from core.us_code_basis import tension_strength
        return json.dumps(tension_strength(**obj["input"]),allow_nan=False)
    if command=="us_flexure_catalogue":
        return (Path(__file__).resolve().parents[1]/"data/us_flexure_benchmarks_r01.json").read_text()
    if command=="us_flexure_check":
        from core.us_flexure import compact_i_major_flexure
        return json.dumps(compact_i_major_flexure(**obj["input"]),allow_nan=False)
    if command in ("us_r21_shear_catalogue","us_r21_shear_check"):
        data=json.loads((Path(__file__).resolve().parents[1]/"data/us_r21_shear_benchmarks.json").read_text())
        if command=="us_r21_shear_catalogue":return json.dumps(data,allow_nan=False)
        from core.us_shear_extended import isolated_shear
        from core.us_member_eg import g21_g6_yielding_shear
        case=next((c for c in data["cases"] if c["id"]==obj.get("case_id")),None)
        if case is None or obj.get("method") not in ("LRFD","ASD"):raise ValueError("Select exact immutable R21 control and method")
        ref=case["methods"][obj["method"]];inp=ref["input"]
        check=(g21_g6_yielding_shear if case["kind"]=="G2" else isolated_shear)(**inp)
        return json.dumps({"case_id":case["id"],"source_class":case["source_class"],"description":case["description"],"published_source_sha256":data["published_source_sha256"] if case["source_class"]=="PUBLISHED_WORKED_EXAMPLE" else None,"normative_sha256":data["normative_sha256"],"input":inp,"reference":ref,"current":check,"error_pct":100*abs(check["available_kn"]/ref["expected_available_kn"]-1)},allow_nan=False)
    if command=="us_eg_catalogue":
        return (Path(__file__).resolve().parents[1]/"data/us_eg_benchmarks_r01.json").read_text()
    if command=="us_eg_check":
        from core.us_member_eg import e3_flexural_compression, g21_g6_yielding_shear
        fn={"E3":e3_flexural_compression,"G":g21_g6_yielding_shear}.get(obj.get("kind"))
        if fn is None:raise ValueError("Unsupported E/G check scope")
        return json.dumps(fn(**obj["input"]),allow_nan=False)
    if command=="us_asce_seismic_witness":
        from core.us_asce_seismic import generate_seismic_strength
        doc=json.loads((Path(__file__).resolve().parents[1]/"data/us_asce_seismic_witness_r01.json").read_text())
        case=doc["case"];r=generate_seismic_strength(**case["input"])
        actual=[v["factors"] for v in r["rows"] if v["stage"]=="ORDINARY_SEISMIC"]
        controls=[{"expected":v,"exact_match":v in actual} for v in case["expected_rows"]]
        return json.dumps({"source":doc["source"],"source_url":doc["source_url"],"source_custody":doc["source_custody"],"scope":doc["scope"],"case_id":case["id"],"current":r,"coefficient_controls":controls,"vertical_match":abs(r["vertical_D_multiplier"]-case["expected_vertical_D_multiplier"])<1e-12,"horizontal_match":r["horizontal_multiplier"]==case["expected_horizontal_multiplier"],"engineering_qualified":False},allow_nan=False)
    if command=="us_asce_seismic_generate":
        from core.us_asce_seismic import generate_seismic_strength
        return json.dumps(generate_seismic_strength(**obj["input"]),allow_nan=False)
    if command=="us_asce_directional_generate":
        from core.us_asce_directional import generate_project_directional
        return json.dumps(generate_project_directional(obj["model"],obj["input"]),allow_nan=False)
    if command=="us_asce_basic_generate":
        from core.us_asce_combinations import generate_basic_strength
        return json.dumps(generate_basic_strength(**obj["input"]),allow_nan=False)
    if command=="us_asce_wind_catalogue":
        return (Path(__file__).resolve().parents[1]/"data/us_asce_wind_benchmarks_r01.json").read_text()
    if command=="us_asce_wind_check":
        from core.us_asce_wind import wind_pressure
        return json.dumps(wind_pressure(**obj["input"]),allow_nan=False)
    if command=="us_aci_esr_group_catalogue":
        return (Path(__file__).resolve().parents[1]/"data/us_aci_esr_group_benchmarks_r01.json").read_text()
    if command=="us_aci_esr_group_check":
        from core.us_aci_esr_group import source_product_screen
        doc=json.loads((Path(__file__).resolve().parents[1]/"data/us_aci_esr_group_benchmarks_r01.json").read_text())
        c=next((c for c in doc["cases"] if c["id"]==obj.get("case_id")),None)
        if c is None:raise ValueError("Select an exact source benchmark")
        result=source_product_screen(**c["input"]);actual=result
        for key in c["expected"]["path"]:actual=actual[key]
        expected=c["expected"]["value"]
        return json.dumps({"schema":"steel-sections/aci-esr-group-reference-receipt/1","case_id":c["id"],"source_note":c["source_note"],"case_type":c["case_type"],"reference":doc["source_url"],"source_pdf_sha256":doc["source_pdf_sha256"],"expected":expected,"actual":actual,"error_pct":abs(actual/expected-1)*100,"input":c["input"],"result":result},allow_nan=False)
    if command=="us_aci_product_catalogue":
        return (Path(__file__).resolve().parents[1]/"data/us_aci_product_limits_benchmarks_r01.json").read_text()
    if command=="us_aci_product_check":
        from core.us_aci_product_limits import product_limits
        return json.dumps(product_limits(**obj["input"]),allow_nan=False)
    if command=="us_aci_sleeper_prepare_binding":
        from core.us_aci_sleeper_binding import prepare_binding
        from core.workbench_schema import ProjectModel
        return json.dumps(prepare_binding(ProjectModel.from_dict(obj["model"]),obj["sleeper_id"],obj["case_id"],**obj["input"]),allow_nan=False)
    if command=="us_aci_foundation_prepare_binding":
        from core.us_aci_foundation_binding import prepare_binding
        from core.workbench_schema import ProjectModel
        return json.dumps(prepare_binding(ProjectModel.from_dict(obj["model"]),obj["foundation_id"],obj["uls_case"],obj["sls_case"],**obj["input"]),allow_nan=False)
    if command=="us_aci_base_prepare_binding":
        from core.us_aci_base_binding import prepare_binding
        from core.workbench_schema import ProjectModel
        return json.dumps(prepare_binding(ProjectModel.from_dict(obj["model"]),obj["support_id"],obj["case_id"],**obj["input"]),allow_nan=False)
    if command=="us_aci_group_prepare_binding":
        from core.us_aci_group_binding import prepare_group_binding
        from core.workbench_schema import ProjectModel
        model=ProjectModel.from_dict(obj["model"])
        return json.dumps(prepare_group_binding(model,obj["support_id"],obj["case_id"],**obj["input"]),allow_nan=False)
    if command=="us_aci_breakout_catalogue":
        return (Path(__file__).resolve().parents[1]/"data/us_aci_breakout_benchmarks_r01.json").read_text()
    if command=="us_aci_breakout_check":
        from core.us_aci_breakout import two_anchor_static_breakout
        return json.dumps(two_anchor_static_breakout(**obj["input"]),allow_nan=False)
    if command=="us_joint_limits_catalogue":
        return (Path(__file__).resolve().parents[1]/"data/us_joint_limits_benchmarks_r01.json").read_text()
    if command=="us_joint_limits_source":
        from core.us_joint_limits import source_control
        return json.dumps(source_control(obj["case_id"],obj["method"]),allow_nan=False)
    if command=="us_h_catalogue":
        return (Path(__file__).resolve().parents[1]/"data/us_h_benchmarks_r01.json").read_text()
    if command=="us_h_check":
        from core.us_interaction import h1_interaction
        return json.dumps(h1_interaction(**obj["input"]),allow_nan=False)
    if command=="us_member_prepare_binding":
        from core.us_member_binding import prepare_member_binding
        from core.workbench_schema import ProjectModel
        model=ProjectModel.from_dict(obj["model"])
        if any(k in obj["input"] for k in ("sections","basis")):raise ValueError("Internal source-binding fields are not public inputs")
        return json.dumps(prepare_member_binding(model,obj["member_id"],obj["case_id"],**obj["input"]),allow_nan=False)
    if command=="us_g2_prepare_binding":
        from core.us_g2_binding import prepare_g2_binding
        from core.workbench_schema import ProjectModel
        model=ProjectModel.from_dict(obj["model"])
        if any(k in obj["input"] for k in ("sections","basis")):raise ValueError("Internal source-binding fields are not public inputs")
        return json.dumps(prepare_g2_binding(model,obj["member_id"],obj["case_id"],**obj["input"]),allow_nan=False)
    if command=="us_h_prepare_binding":
        from core.us_h_binding import prepare_h_binding
        from core.workbench_schema import ProjectModel,validate_solve_ready
        model=ProjectModel.from_dict(obj["model"]);validate_solve_ready(model)
        return json.dumps(prepare_h_binding(model,obj["member_id"],obj["case_id"],**obj["input"]),allow_nan=False)
    if command=="us_f3_f6_e4_catalogue":
        return (Path(__file__).resolve().parents[1]/"data/us_f3_f6_e4_benchmarks_r01.json").read_text()
    if command=="us_f3_f6_e4_check":
        from core.us_flexure_torsion import f3_continuously_braced_noncompact, f6_compact_minor, e4_nonslender_tee
        fn={"F3":f3_continuously_braced_noncompact,"F6":f6_compact_minor,"E4":e4_nonslender_tee}.get(obj.get("kind"))
        if fn is None:raise ValueError("Unsupported F3/F6/E4 check")
        return json.dumps(fn(**obj["input"]),allow_nan=False)
    if command=="legacy_reference":
        from core.empirical_reference import from_dict,evaluate_legacy_reference
        return json.dumps(evaluate_legacy_reference(from_dict(obj["legacy_input"])),allow_nan=False)
    if command=="catalog":
        return json.dumps([asdict(s) for s in BS_SECTIONS.values()],allow_nan=False)
    if command=="batch":
        rows=[]
        if "csv" in obj:
            from core.batch_transport import projects_from_csv
            projects=projects_from_csv(obj["csv"],obj["template"])
        else:
            projects=obj["projects"]
        for p in projects:
            try:
                if p.get("parse_error"): raise ValueError(p["parse_error"])
                out=json.loads(design_json(json.dumps(p)))
                footing_note=(out.get("footing") or {}).get("reason","")
                stability_note=out["analysis"]["result"]["elastic_stability"].get("message","")
                rows.append({"tag":p.get("tag",""),"status":out["status"],"steel_ur":max(r["Gov. UR"] for r in out["steel"]),
                             "weld_ur":out["weld"]["Weld UR"],"baseplate_ur":out["baseplate"].get("Gov. UR"),
                             "deflection_mm":out["analysis"]["result"]["max_defl_mm"],
                             "stability_status":out["analysis"]["result"]["elastic_stability"]["status"],
                             "message":"; ".join(x for x in (stability_note,footing_note) if x)})
            except Exception as ex:
                rows.append({"tag":p.get("tag",""),"status":"ERROR","message":str(ex)})
        return json.dumps(rows,allow_nan=False)
    if command == "convert_to_workbench_v2":
        from core.template_converter import support_input_to_workbench_v2
        inp_conv = parse_input(obj["input"])
        verify_declared(bindings(support_names(inp_conv)),obj.get("published_section_bindings"))
        pm = support_input_to_workbench_v2(
            inp_conv,
            obj.get("design"),
            tag=str(obj.get("tag", "PS-101")),
            custom_sections=obj.get("custom_sections"),
        )
        return pm.to_json()
    if command == "workbench_component_screen":
        from core.workbench_schema import ProjectModel, validate_draft
        from core.workbench_validation import validate_contract
        from core.workbench_foundation import assess_support_components
        from core.analysis_settings import load_combinations
        from core.workbench_schema import compute_model_hashes
        pm=ProjectModel.from_dict(obj["workbench"])
        from core.us_code_basis import US_CODE, us_basis_gaps
        if pm.code_basis==US_CODE and us_basis_gaps(pm):raise ValueError("; ".join(us_basis_gaps(pm)))
        if pm.code_basis not in {"BS5950_BS8110_LEGACY","EUROCODE_EN1993_EN1992",US_CODE}:
            raise ValueError(f"Unsupported component design code basis: {pm.code_basis}")
        if pm.members:
            raise ValueError("Use workbench_solve for models with steel members")
        invalid=validate_contract(pm)
        if invalid: raise ValueError("; ".join(invalid))
        gaps=validate_draft(pm)
        cfg=pm.analysis
        cfg.validate()
        active={c for l in pm.interface_loads for c in l.actions_by_case}
        ul,sl=(pm.load_combinations["ULS"],pm.load_combinations["SLS"]) if pm.load_combinations else load_combinations(cfg,"H" in active,"E" in active)
        sections=dict(BS_SECTIONS)
        sections.update({c.name:c for c in map(validate_custom_section,pm.custom_sections)})
        verify_declared(bindings(workbench_names(pm)),pm.metadata.get("published_section_bindings"))
        sections=with_selected(sections,workbench_names(pm))
        soil = resolve_rust_soil_solver(obj, soil_solve)
        result = assess_support_components(pm, {}, ul, sl, sections,
                                           **({"soil_solve": soil} if soil is not None else {}))
        receipt = {"schema": pm.schema, "hashes": compute_model_hashes(pm), "model_gaps": gaps,
                   "component_design": result}
        if soil is not None:
            receipt["soil_solver"] = rust_soil_identity(result)
        return json.dumps(_to_native_scalars(receipt), allow_nan=False)
    if command == "workbench_spatial_stability_preflight":
        from core.workbench_corot_joints_3d import PIN_METHOD,solve_corotational_joints_3d
        opt={**(obj.get("options") or {}),"method":PIN_METHOD}
        return json.dumps(_to_native_scalars(solve_corotational_joints_3d(obj["workbench"],opt,preflight_only=True)),allow_nan=False)
    if command == "workbench_shear_frame":
        from core.workbench_shear_frame import solve_shear_frame
        from core.workbench_shear_3d import METHODS,solve_spatial_shear
        opt=obj.get("options") or {}
        from core.workbench_corot_3d import METHODS as COROT_3D,solve_corotational_3d
        from core.workbench_corot_joints_3d import METHOD as COROT_JOINTS,PIN_METHOD,solve_corotational_joints_3d
        from core.workbench_modal_3d import METHOD as MODAL_3D,solve_modal_3d
        solver=(solve_corotational_joints_3d if opt.get("method") in (COROT_JOINTS,PIN_METHOD) else
                solve_corotational_3d if opt.get("method") in COROT_3D else
                solve_modal_3d if opt.get("method")==MODAL_3D else
                solve_spatial_shear if opt.get("method") in METHODS else solve_shear_frame)
        return json.dumps(_to_native_scalars(solver(obj["workbench"],opt)),allow_nan=False)
    if command == "workbench_staad_import_benchmark":
        from core.bentley_benchmark_register import model_download
        from core.staad_export import export_staad
        case_id=obj["case_id"]
        if case_id not in {"B5-01","B5-02","B5-03","B5-04","B5-05"}:
            raise ValueError("Unknown STAAD import benchmark")
        opts={"precision":"engineering"}
        if case_id=="B5-01":opts["source_method"]="linear_snapshot"
        reply=export_staad(json.loads(model_download(case_id)["model_json"]),opts)
        return json.dumps({"schema":"steel-sections/staad-import-benchmark/v1","std_text":reply["std_text"],
            "std_sha256":reply["mapping"]["std_sha256"],"basis":"PUBLIC_MODEL_LINEAR_EXPORT_NOT_NATIVE_STAAD_RESULT"},allow_nan=False)
    if command == "workbench_staad_import_preview":
        from core.staad_import import parse_staad
        from core.staad_import_actions import map_actions
        from core.staad_import_workbench import stage_workbench
        source = parse_staad(obj["source_text"])
        mapped = map_actions(source, BS_SECTIONS)
        model = None
        draft_error = None
        try:
            model = stage_workbench(source, obj.get("basis"), mapped=mapped)
        except ValueError as exc:
            draft_error = str(exc)
        return json.dumps(_to_native_scalars({"schema":"steel-sections/staad-import-preview/v1",
            "source":source,"mapped":mapped,"draft":model,"draft_error":draft_error}),allow_nan=False)
    if command == "workbench_staad_import_solve":
        from core.staad_import import parse_staad
        from core.staad_import_solver import solve_source
        source = parse_staad(obj["source_text"])
        if obj.get("source_sha256") != source["source_sha256"]:
            raise ValueError("Source digest changed; preview first")
        result = solve_source(source)
        if obj.get("review_ec3") is True:
            from core.staad_import_design import screen_source_ec3
            result["ec3_design_review"] = screen_source_ec3(source, result)
        return json.dumps(_to_native_scalars(result),allow_nan=False)
    if command == "workbench_staad_rebuild":
        from core.staad_import import parse_staad, SourceError
        from core.workbench_staad_rebuild import rebuild_workbench
        source = parse_staad(obj["source_text"])
        if obj["source_sha256"] != source["source_sha256"]:
            raise SourceError("STAAD source changed after preview")
        return json.dumps(rebuild_workbench(source), allow_nan=False)
    if command == "workbench_banded_wind_preview":
        from core.workbench_banded_wind import plan_banded_wind
        return json.dumps(plan_banded_wind(obj["workbench"], obj["profile"]),allow_nan=False)
    if command == "workbench_oneway_floor_preview":
        from core.staad_import_load_generation import workbench_oneway_floor
        return json.dumps(workbench_oneway_floor(obj["workbench"], obj["floor"]),allow_nan=False)
    if command == "workbench_staad_export":
        from core.staad_export import export_staad
        return json.dumps(_to_native_scalars(export_staad(obj["workbench"], obj.get("options"))),allow_nan=False)
    if command == "workbench_solve":
        wb = dict(obj["workbench"])
        wb.pop("solver_backend", None)
        wb.pop("soil_backend", None)
        if backend == "rust":
            wb["solver_backend"] = backend
        if soil_choice == "rust":
            wb["soil_backend"] = soil_choice
        if obj.get("analysis_method"):
            wb_meta = dict(wb.get("metadata") or {})
            wb_meta["analysis_method"] = obj["analysis_method"]
            wb["metadata"] = wb_meta
        wb["diagram_member_ids"]=obj.get("diagram_member_ids")
        return solve_json(json.dumps(wb), rust_solve=rust_solve, soil_solve=soil_solve)  # canonical model owns custom sections
    if command == "workbench_build_array":
        from core.workbench_schema import ArrayDef, ProjectModel
        from core.workbench_arrays import instantiate_section_array
        pm = ProjectModel.from_dict(obj["workbench"])
        adef = ArrayDef.from_dict(obj["array_def"])
        updated = instantiate_section_array(
            pm,
            adef,
            obj["stations_m"],
            connect_ties=bool(obj.get("connect_ties", True)),
            tie_section=obj.get("tie_section"),
            pinned_ties=bool(obj.get("pinned_ties", True)),
        )
        return updated.to_json()
    inp=parse_input(obj["input"])
    opts=obj["design"]
    code_basis=opts.get("code_basis","BS5950_BS8110_LEGACY")
    if code_basis not in VALID_CODE_BASES:
        raise ValueError(f"Unsupported code_basis: {code_basis}")
    if code_basis=="AISC360_ACI318_GULF":
        raise ValueError("Code basis AISC360_ACI318_GULF is scheduled for follow-up PR (NOT_YET_QUALIFIED); select BS5950_BS8110_LEGACY or EUROCODE_EN1993_EN1992.")
    sec_db, custom_warnings = _resolve_sections(obj)
    from core.staad_european_sections import is_european_reference
    if code_basis != "EUROCODE_EN1993_EN1992" and any(is_european_reference(n) for n in support_names(inp)):
        raise ValueError("Select Eurocode design for European source sections. BS5950 buckling properties are unavailable.")
    from core.published_supplement import is_elastic_reference
    if any(is_elastic_reference(n) for n in support_names(inp)):
        raise ValueError("HEA/UPN elastic-reference sections are available for centreline analysis in 3D Workbench; legacy template design is not qualified.")
    published=verify_declared(bindings(support_names(inp)),obj.get("published_section_bindings"))
    if published:
        sec_db=with_selected(sec_db,support_names(inp))
        custom_warnings.append("Published supplementary geometry; project material grade and design coverage remain explicit.")
    grade=opts["grade"];weld_leg=opts["weld_leg_mm"]
    if command=="optimize":
        # The existing section search evaluates BS 5950 member and weld
        # resistance only; never present its recommendation as Eurocode.
        if code_basis != "BS5950_BS8110_LEGACY":
            return json.dumps({"found":False,"status":"NOT_EVALUATED","code_basis":code_basis,
                               "message":"Automatic section sizing is currently BS 5950 only. Manual Eurocode member screening remains available; no BS recommendation was calculated."},allow_nan=False)
        if "candidate_sections" in obj["optimize"]:raise ValueError("Candidate pool is not a caller input")
        result=auto_size_support(inp,grade=grade,weld_leg_mm=weld_leg,sections=sec_db,**({"candidate_sections":{k:v for k,v in sec_db.items() if not is_reserved(k)}} if published else {}),**obj["optimize"])
        return json.dumps({**result,"code_basis":code_basis,**({"published_supplement_not_in_search_pool":True} if published else {})},allow_nan=False)
    if command!="design": raise ValueError("Unknown design command")
    analysis_request = {"schema": "steel-sections/analysis-v1", "input": obj["input"]}
    if backend == "rust":
        analysis_request["solver_backend"] = backend
    answer = json.loads(solve_json(json.dumps(analysis_request), sections=sec_db, rust_solve=rust_solve))
    res=answer["result"]

    if code_basis=="EUROCODE_EN1993_EN1992":
        from core.eurocode_check import evaluate_member_combos_ec3, evaluate_joint_welds_ec3
        steel=[{"Member":name,**evaluate_member_combos_ec3(sec_db[m["section"]],m,grade)}
               for name,m in res["members"].items()]
        weld=evaluate_joint_welds_ec3(res["members"],sec_db,weld_leg,grade)
    else:
        steel=[{"Member":name,**evaluate_member_combos_bs5950(sec_db[m["section"]],m,grade)}
               for name,m in res["members"].items()]
        weld=evaluate_joint_welds(res["members"],sec_db,weld_leg,"E35" if grade=="S275" else "E42")

    sec=sec_db[inp.beam_section if inp.support_type=="Cantilever" else inp.post_section]
    failures=[]
    footing=None
    footing_applicable=inp.support_type in {"T-Post","Goalpost","L-Type"}
    if code_basis == EC_BASE:
        node,base=evaluate_ec3_baseplate_combos(
            res["reactions"],sec,opts.get("baseplate") or {},
            orientation=res["anchor_orientation"],rotated_90=inp.rotate_post_90,
            rotation_deg=attached_plate_rotation(inp),
        )
        if footing_applicable:
            footing={"Status":"NOT_EVALUATED","code_basis":EC_BASE,
                     "reason":"Legacy template has no EN 1992-1-1 footing resistance path. Use explicit Workbench EC2 foundation data; no BS 8110 fallback."}
    else:
        try:
            node,base=evaluate_baseplate_combos_bs5950(res["reactions"],sec,plate_grade=grade,
                weld_leg_mm=weld_leg,anchor_orientation=res["anchor_orientation"],rotate_post_90=inp.rotate_post_90,
                section_rotation_deg=attached_plate_rotation(inp),code_basis=code_basis,**opts["baseplate"])
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as ex:
            base={"Status":"ERROR","message":str(ex)};node=None;failures.append(str(ex))
        if footing_applicable:
            try:
                f=dict(opts["footing"])
                mode=f.pop("mode")
                if inp.support_type=="Goalpost" and mode=="Combined Strip":
                    # CSV rows explicitly carry a missing value when overhang
                    # is absent. Interactive legacy L_m remains the labelled
                    # overhang field for this mode; never infer from pad length.
                    legacy_overhang=f.pop("L_m",None)
                    overhang=f.pop("combined_overhang_m",legacy_overhang)
                    if overhang is None:
                        footing={"Status":"NOT_EVALUATED","reason":"Combined strip requires explicit combined_overhang_m; pad length is not an overhang."}
                    else:
                        footing=design_combined_goalpost_footing_bs8110(res["reactions"]["N_B1"],res["reactions"]["N_B2"],
                            leg_spacing_m=inp.width_m,B_width_m=f.pop("B_m"),overhang_m=overhang,**f)
                else:
                    footing=evaluate_pad_footing_combos_bs8110(res["reactions"],**f)
            except (ValueError,KeyError,TypeError,ZeroDivisionError) as ex:
                footing={"Status":"ERROR","message":str(ex)};failures.append(str(ex))
    statuses=[r["Status"] for r in steel]+[weld["Status"],base["Status"]]+([footing["Status"]] if footing else [])
    incomplete=[label for label,val in [("baseplate",base),("footing",footing)] if val and val.get("Status") in {"ERROR","NOT_EVALUATED"}]
    if not res["elastic_stability"]["coverage_complete"]:
        incomplete.append("elastic stability")
    if res.get("defl_ok") is None:incomplete.append("displacement field")
    fail=("FAIL" in statuses or res["defl_ok"] is False or res["elastic_stability"]["status"]=="FAIL"
          or res["coupled_member_ltb"]["status"]=="FAIL")
    status="FAIL" if fail else "ERROR" if "ERROR" in statuses else "NOT_EVALUATED" if incomplete else "REVIEW"
    cat_bundle=catalog_sha256_bundle(code_basis=code_basis, grade=grade)
    catalogue_hash=cat_bundle["sections_sha256"]
    joint_styles=opts.get("joint_styles")
    if joint_styles is not None:
        if not isinstance(joint_styles,dict) or not set(joint_styles)<={"N_TOP","N_T1","N_T2","N_B1","N_B2","left","right"} or any(v not in {"welded_moment","bolted_endplate"} for v in joint_styles.values()):
            raise ValueError("joint_styles must map joint nodes/sides to welded_moment or bolted_endplate")
    canon_dict={"input":asdict(inp),"design":opts,"catalogue_sha256":catalogue_hash,"materials_sha256":cat_bundle["materials_sha256"],"code_basis":code_basis,"custom_sections":obj.get("custom_sections")}
    if published: canon_dict["published_section_bindings"]=published
    if joint_styles:
        canon_dict["joint_styles"]=joint_styles
    canonical=json.dumps(_numeric_canonical(canon_dict),sort_keys=True,separators=(",",":"),allow_nan=False)
    design_hash=hashlib.sha256(canonical.encode()).hexdigest()
    # Keep semantic design identity separate from platform-specific runtime provenance.
    runtime={k:importlib.metadata.version(k) for k in ("PyniteFEA","numpy","scipy")}
    rxns=[{"Node":name,"Combo":combo,**r} for name,pack in res["reactions"].items() for combo,r in pack["ULS_combos"].items()]
    legacy=None
    if opts.get("legacy_reference") is not None:
        from core.empirical_reference import from_dict,evaluate_legacy_reference
        try:
            legacy=evaluate_legacy_reference(from_dict(opts["legacy_reference"]))
        except (TypeError,ValueError,KeyError) as ex:
            legacy={"error":str(ex),"basis":"invalid historical reference (design remains separate)"}

    # Enrich SVG scene with member UR, connection weld/bolt details, and code basis.
    ur_by_member = {r["Member"]: r["Gov. UR"] for r in steel}
    bp_opts = opts.get("baseplate", {})
    ft_opts = opts.get("footing", {})
    scene = res.get("svg_scene")
    bolted_ep_warnings = []
    if scene:
        scene["code_basis"] = code_basis
        scene["footing_mode"] = ft_opts.get("mode", "Isolated Pads")
        scene["grade"] = grade
        scene["weld_leg_mm"] = float(weld_leg)
        for m in scene["members"]:
            m["gov_ur"] = ur_by_member.get(m["name"])
        for j in scene["joints"]:
            side_key = "left" if abs(j["x"]) < 1e-9 else "right"
            style = (joint_styles or {}).get(j["node"]) or (joint_styles or {}).get(side_key)
            if j["connection_kind"] == "welded_moment":
                if style == "bolted_endplate":
                    j["connection_kind"] = "bolted_endplate"
                    j["spec"] = f"Bolted M-EP ({grade})"
                    if not bolted_ep_warnings:
                        bolted_ep_warnings.append("Bolted moment end-plate style selected: PyNite treats joint as rigid; verify end-plate bending & bolt prying per SCI P398 / EN 1993-1-8.")
                else:
                    j["spec"] = f"{int(weld_leg)}mm CFW"
        for sp in scene["supports"]:
            sp.update({
                "plate_B_mm": bp_opts.get("plate_B_mm", 350.0),
                "plate_L_mm": bp_opts.get("plate_L_mm", 350.0),
                "plate_t_mm": bp_opts.get("plate_t_mm", 25.0),
                "bolt_dia": bp_opts.get("bolt_dia", "M20"),
                "bolt_grade": bp_opts.get("bolt_grade", "8.8"),
                "n_bolts": bp_opts.get("n_bolts", 4),
                "edge_dist_mm": bp_opts.get("edge_dist_mm", 45.0),
                "pedestal_edge_mm": bp_opts.get("pedestal_edge_mm", 95.0),
                "embed_depth_mm": bp_opts.get("embed_depth_mm", 300.0),
                "fcu_mpa": bp_opts.get("fcu_mpa", 35.0),
                "washer_d_mm": bp_opts.get("washer_d_mm"),
                "use_shear_lug": bool(bp_opts.get("use_shear_lug", False)),
                "lug_width_mm": bp_opts.get("lug_width_mm", 150.0),
                "lug_depth_mm": bp_opts.get("lug_depth_mm", 100.0),
                "lug_thick_mm": bp_opts.get("lug_thick_mm", 20.0),
                "weld_leg_mm": float(weld_leg),
                "weld_spec": weld.get("Weld Spec", f"{int(weld_leg)} mm CFW"),
            })

    ec_note = (["Eurocode steel/weld screening is separate. EC baseplate compression is optional and bounded; EN 1992-4 anchorage and legacy EC footing resistance are not evaluated. No BS fallback."]
               if code_basis == EC_BASE else [])
    report=generate_html_report({"Support Tag":obj.get("tag",""),"Code Basis":MATERIALS_CATALOG["bases"][code_basis]["label"],"Engineering status":status,
          "Analysis input hash":answer["input_sha256"],"Design SHA256":design_hash,"Catalogue SHA256":catalogue_hash,"Runtime":runtime,"Incomplete checks":incomplete,**({"Published section bindings":published} if published else {}),"Deflection peak":res["deflection_peak"],"FEA":answer["solver"],"Design inputs":opts},
          steel,rxns,weld,base,footing,res["geom_members"],res["diagrams"],svg_scene=scene) if obj.get("report",False) else None
    return json.dumps(_to_native_scalars({"status":status,"code_basis":code_basis,**({"published_section_bindings":published} if published else {}),"checks_complete":not incomplete,"incomplete_checks":incomplete,"design_sha256":design_hash,"catalogue_sha256":catalogue_hash,"materials_sha256":cat_bundle["materials_sha256"],"anchors_sha256":cat_bundle["anchors_sha256"],"runtime":runtime,"analysis":answer,"steel":steel,"weld":weld,
        "baseplate":base,"base_node":node,"footing":footing,"weight_kg":estimate_support_steel_weight_kg(inp,sections=sec_db),
        "warnings":custom_warnings+bolted_ep_warnings+ec_note+failures+res["warnings"],"legacy_reference":legacy,"report_html":report}),allow_nan=False)
