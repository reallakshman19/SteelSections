"""Common design transport for CPython and the static browser worker."""
import json
import hashlib
from pathlib import Path
import importlib.metadata
from dataclasses import asdict
from core.frame_solver import build_and_solve, SupportInput
from core.solve_api import parse_input, solve_json, _numeric_canonical
from core.bs_sections import BS_SECTIONS
from core.bs5950_check import evaluate_member_combos_bs5950
from core.bs5950_welds import evaluate_joint_welds
from core.bs5950_baseplate import evaluate_baseplate_combos_bs5950
from core.bs8110_footing import evaluate_pad_footing_combos_bs8110, design_combined_goalpost_footing_bs8110
from core.auto_sizer import auto_size_support, estimate_support_steel_weight_kg
from core.report_generator import generate_html_report
from core.member_orientation import attached_plate_rotation

def design_json(payload):
    obj=json.loads(payload)
    command=obj.get("command","design")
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
                rows.append({"tag":p.get("tag",""),"status":out["status"],"steel_ur":max(r["Gov. UR"] for r in out["steel"]),
                             "weld_ur":out["weld"]["Weld UR"],"baseplate_ur":out["baseplate"].get("Gov. UR"),
                             "deflection_mm":out["analysis"]["result"]["max_defl_mm"]})
            except Exception as ex:
                rows.append({"tag":p.get("tag",""),"status":"ERROR","message":str(ex)})
        return json.dumps(rows,allow_nan=False)
    inp=parse_input(obj["input"])
    opts=obj["design"]
    grade=opts["grade"];weld_leg=opts["weld_leg_mm"]
    if command=="optimize":
        return json.dumps(auto_size_support(inp,grade=grade,weld_leg_mm=weld_leg,**obj["optimize"]),allow_nan=False)
    if command!="design": raise ValueError("Unknown design command")
    answer=json.loads(solve_json(json.dumps({"schema":"steel-sections/analysis-v1","input":obj["input"]})))
    res=answer["result"]
    steel=[{"Member":name,**evaluate_member_combos_bs5950(BS_SECTIONS[m["section"]],m,grade)}
           for name,m in res["members"].items()]
    weld=evaluate_joint_welds(res["members"],BS_SECTIONS,weld_leg,"E35" if grade=="S275" else "E42")
    sec=BS_SECTIONS[inp.beam_section if inp.support_type=="Cantilever" else inp.post_section]
    failures=[]
    try:
        node,base=evaluate_baseplate_combos_bs5950(res["reactions"],sec,plate_grade=grade,
            weld_leg_mm=weld_leg,anchor_orientation=res["anchor_orientation"],rotate_post_90=inp.rotate_post_90,section_rotation_deg=attached_plate_rotation(inp),**opts["baseplate"])
    except (ValueError,KeyError,TypeError,ZeroDivisionError) as ex:
        base={"Status":"ERROR","message":str(ex)};node=None;failures.append(str(ex))
    footing=None
    if inp.support_type in {"T-Post","Goalpost","L-Type"}:
        f=dict(opts["footing"])
        try:
            mode=f.pop("mode")
            if inp.support_type=="Goalpost" and mode=="Combined Strip":
                footing=design_combined_goalpost_footing_bs8110(res["reactions"]["N_B1"],res["reactions"]["N_B2"],
                    leg_spacing_m=inp.width_m,B_width_m=f.pop("B_m"),overhang_m=f.pop("L_m"),**f)
            else:
                footing=evaluate_pad_footing_combos_bs8110(res["reactions"],**f)
        except (ValueError,KeyError,TypeError,ZeroDivisionError) as ex:
            footing={"Status":"ERROR","message":str(ex)};failures.append(str(ex))
    statuses=[r["Status"] for r in steel]+[weld["Status"],base["Status"]]+([footing["Status"]] if footing else [])
    status="FAIL" if "FAIL" in statuses or not res["defl_ok"] or res["elastic_stability"]["status"]=="FAIL" or res["coupled_member_ltb"]["status"]=="FAIL" else "REVIEW"
    incomplete=[label for label,val in [("baseplate",base),("footing",footing)] if val and val.get("Status")=="ERROR"]
    catalogue_hash=hashlib.sha256((Path(__file__).resolve().parent.parent/"data/bs_sections_catalog.csv").read_bytes()).hexdigest()
    canonical=json.dumps(_numeric_canonical({"input":asdict(inp),"design":opts,"catalogue_sha256":catalogue_hash}),sort_keys=True,separators=(",",":"),allow_nan=False)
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
    report=generate_html_report({"Support Tag":obj.get("tag",""),"Engineering status":status,
          "Analysis input hash":answer["input_sha256"],"Design SHA256":design_hash,"Catalogue SHA256":catalogue_hash,"Runtime":runtime,"Incomplete checks":incomplete,"Deflection peak":res["deflection_peak"],"FEA":answer["solver"],"Design inputs":opts},
          steel,rxns,weld,base,footing,res["geom_members"],res["diagrams"]) if obj.get("report",False) else None
    return json.dumps({"status":status,"checks_complete":not incomplete,"incomplete_checks":incomplete,"design_sha256":design_hash,"catalogue_sha256":catalogue_hash,"runtime":runtime,"analysis":answer,"steel":steel,"weld":weld,
        "baseplate":base,"base_node":node,"footing":footing,"weight_kg":estimate_support_steel_weight_kg(inp),
        "warnings":failures+res["warnings"],"legacy_reference":legacy,"report_html":report},allow_nan=False)
