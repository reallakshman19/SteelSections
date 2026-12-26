"""Validate source placeholders separately from the model's engineering results."""
from core.us_source_intake import source_register
from core.clause_registry import _SCOPE_FAMILIES,MISSING,build_clause_registry
from core.workbench_schema import ProjectModel
from pathlib import Path
import json

def test_complete_unresolved_scope_and_distinct_custody():
    reg=source_register("US_DEVELOPMENT")
    records={r["source_id"]:r for r in reg["sources"]}
    assert len(records)==len(reg["sources"])
    assert set(reg["obligation_requirements"])==set(MISSING["US_DEVELOPMENT"])|set(x for v in _SCOPE_FAMILIES.values() for x in v)|{"CONNECTION.JOINT_MEMBER_END"}
    for req in reg["obligation_requirements"].values():
        assert req["status"]=="NOT_EVALUATED" and req["validation"]=="NOT_RUN"
        assert req["clause_locator"] and req["required_inputs"]
        assert req["source_ids"] and all(i in records for i in req["source_ids"])
        assert len(req["source_ids"])==len(set(req["source_ids"]))
    for sid in ("AISC_V16_FULL","ACI_318M_19_ERR"):
        assert records[sid]["custody"]=="MISSING_SOURCE" and records[sid]["sha256"] is None and records[sid]["remaining"]
    assert records["ASCE_7_22"]["custody"]=="OWNER_COPY_BYTES_VERIFIED" and len(records["ASCE_7_22"]["sha256"])==64
    for sid in ("AISC_360_22","AISC_360_22_ERR_2025","AISC_360_22_ERR_2026","ACI_318M_19","AISC_V16_INTERIM"):
        assert records[sid]["custody"]=="BYTES_VERIFIED" and len(records[sid]["sha256"])==64
    assert all(r["project_adoption"]=="NOT_VERIFIED" for r in records.values())
    assert all("ASCE_7_22" in reg["obligation_requirements"][k]["source_ids"] for k in ("LOAD.COMBINATIONS","LOAD.WIND","LOAD.SEISMIC"))
    assert "ACI_318M_19_ERR" in reg["obligation_requirements"]["ANCHOR.CONCRETE.BREAKOUT"]["source_ids"]
    assert all(v["validation"]=="NOT_FULLY_QUALIFIED" for v in reg["reviewed_formulae"].values())
    assert all(source_register(p)=={"sources":[],"obligation_requirements":{},"reviewed_formulae":{}} for p in ("UK_LEGACY","EUROCODE","OTHER"))

def test_manifest_contains_current_source_metadata_not_capacities():
    m=ProjectModel.from_dict(json.loads((Path(__file__).parent/"fixtures/us-d2-h1-case-dispatch.json").read_text()))
    reg=build_clause_registry(m,{"combination_factors":{"ULS":{"X":{}}}}, {}, {},"id")
    assert reg["source_intake"]==source_register("US_DEVELOPMENT")
    assert reg["coverage_complete"] is False
    assert all(x["utilization"] is None and x["status"]=="NOT_EVALUATED" for x in reg["receipts"])
    assert all(x["status"]=="NOT_EVALUATED" for x in reg["scope_obligations"])
    assert {x["check_id"] for x in reg["definitions"] if x["source_status"]=="FORMULA_REVIEWED_BOUNDED"}=={"US.D2.YIELD","US.D2.RUPTURE","US.H1","US.H1B16","US.G2.MAJOR","US.G6.MINOR","US.G5","US.E3","US.F2Y","US.F2LTB","US.F2LTB16","US.F3","US.F6","US.E4","US.WCOMP","US.WCOMP16","US.H3T","US.H3C","US.J2.WELD","US.J2.BASE","US.J3.SHEAR","US.J3.TENSION","US.J2.GROUP.WELD","US.J3.GROUP.SHEAR","US.J3.GROUP.BEARING","US.J3.GROUP.TEAROUT","US.ACI.SLEEPER.FLEXURE","US.ACI.SLEEPER.SHEAR","US.ACI.PAD.FLEXURE.X","US.ACI.PAD.FLEXURE.Z","US.ACI.PAD.SHEAR.X","US.ACI.PAD.SHEAR.Z","US.ACI.PAD.PUNCHING","US.ACI.PAD.BEARING","US.ACI.BEARING","US.ACI.INTERACTION","US.ACI.TENSION","US.ACI.SHEAR","US.ACI.STEEL.TENSION","US.ACI.STEEL.SHEAR","US.ACI.PRYOUT","US.ACI.SPLITTING"}
    assert "us_source_intake.py" in reg["evaluator_source_sha256"]
