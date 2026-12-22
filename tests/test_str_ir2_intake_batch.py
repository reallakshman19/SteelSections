"""Bounded Stage-2 falsifiers for catalogue bytes and input contracts."""
import csv
from dataclasses import asdict, replace
from pathlib import Path
import hashlib
import json
import subprocess
import pytest

from core.bs_sections import BS_SECTIONS, load_sections_from_csv
from core.published_supplement import SHA256_R01
from core.workbench_schema import ProjectModel, validate_draft
from core.workbench_validation import validate_contract
from core.batch_transport import projects_from_csv
from scripts.screen_section_reference import assess

ROOT=Path(__file__).resolve().parents[1]


def test_published_catalogue_checkout_and_digest(tmp_path):
    source=ROOT/"data/published_supplement_r01.json"
    raw=source.read_bytes()
    assert hashlib.sha256(raw).hexdigest()==SHA256_R01
    assert hashlib.sha256(raw.replace(b"\n",b"\r\n")).hexdigest()!=SHA256_R01
    if not (ROOT/".git").exists():
        pytest.skip("Git checkout byte replay requires repository metadata")
    dest=tmp_path/"checkout"
    dest.mkdir()
    # Real git checkout transform under the Windows autocrlf setting; no
    # changes to tracked production files or global Git configuration.
    subprocess.run(["git","-c","core.autocrlf=true","checkout-index",
                    "--prefix",dest.as_posix()+"/","data/published_supplement_r01.json"],
                   cwd=ROOT,check=True)
    assert (dest/"data/published_supplement_r01.json").read_bytes()==raw


@pytest.mark.parametrize("field,value,expected",[("J","","PFC.J"),("Ixx","bad","PFC.Ixx"),("mass_kg_m","nan","PFC.mass_kg_m")])
def test_catalogue_rejection_names_actual_field(tmp_path,field,value,expected):
    cat=ROOT/"data/bs_sections_catalog.csv"
    with cat.open(newline="",encoding="utf-8") as f:
        reader=csv.DictReader(f);row=next(r for r in reader if r["name"]=="PFC 125x65x15")
        names=reader.fieldnames
    row[field]=value
    p=tmp_path/"bad.csv"
    with p.open("w",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=names);w.writeheader();w.writerow(row)
    with pytest.raises(ValueError,match=expected):
        load_sections_from_csv(p)
    assert len(BS_SECTIONS)==89


def test_angle_screen_lists_missing_principal_properties():
    row={"reference_state":"REFERENCE_ONLY","name":"EA 50x50x5","section_type":"EA","principal_properties":{"Ixx":1}}
    result=assess(row)
    assert result["format_result"]=="REJECTED"
    assert "principal_properties.Iyy" in result["missing_required"]
    assert "principal_properties.source_locator" in result["missing_required"]
    assert "principal_properties.Ixx" not in result["missing_required"]


def test_direct_contract_rejects_missing_port_and_degenerate_member():
    model=ProjectModel.from_dict(json.loads((ROOT/"data/examples/T1_2Tier_Rack_BS5950.json").read_text()))
    assert not validate_contract(model)
    first=model.members[0]
    for invalid,match in [(replace(first,nj_port="MISSING_PORT"),"undeclared JointPort"),
                          (replace(first,nj_port=first.ni_port,xj_m=first.xi_m,yj_m=first.yi_m,zj_m=first.zi_m),"Zero-length")]:
        broken=replace(model,members=(invalid,*model.members[1:]))
        assert any(match in e for e in validate_contract(broken))
        with pytest.raises(ValueError,match=match):validate_draft(broken)


def _template():
    from core.frame_solver import SupportInput
    inp=SupportInput("Goalpost",2.5,1.8,"UC 152x152x30","UB 203x133x25",30,5,3)
    return {"input":asdict(inp),"design":{"grade":"S275","weld_leg_mm":8,"baseplate":{},
            "footing":{"mode":"Combined Strip","B_m":1.6,"L_m":0.6,"h_m":0.45,"q_allow_kpa":150}}}


CSV_HEADER="support_tag,support_type,height_m,width_m,post_section,beam_section,fy_vertical_kn,footing_mode,L_pad_m,combined_overhang_m\n"
def _row(tag,overhang):return f"{tag},Goalpost,2.5,1.8,UC 152x152x30,UB 203x133x25,30,Combined Strip,1.8,{overhang}"


def test_combined_csv_requires_explicit_overhang_but_frame_still_calculates():
    from core.design_api import design_json
    data=CSV_HEADER+_row("Missing","")+"\n"+_row("Explicit","0.6")+"\n"+_row("Invalid","0")
    projects=projects_from_csv(data,_template())
    assert projects[0]["design"]["footing"]["combined_overhang_m"] is None
    assert projects[1]["design"]["footing"]["combined_overhang_m"]==0.6
    assert projects[1]["design"]["footing"]["L_m"]==1.8
    assert "finite and positive" in projects[2]["parse_error"]
    a=json.loads(design_json(json.dumps(projects[0])))
    b=json.loads(design_json(json.dumps(projects[1])))
    explicit_legacy=_template();explicit_legacy.update(command="design",report=False)
    explicit_legacy["input"]=projects[1]["input"]
    c=json.loads(design_json(json.dumps(explicit_legacy)))
    assert a["footing"]["Status"]=="NOT_EVALUATED"
    assert "footing" in a["incomplete_checks"]
    assert a["analysis"]["input_sha256"]==b["analysis"]["input_sha256"]
    assert b["footing"]["q_max (kPa)"]==c["footing"]["q_max (kPa)"]
    rows=json.loads(design_json(json.dumps({"command":"batch","projects":[projects[0],projects[2]]})))
    assert "explicit combined_overhang_m" in rows[0]["message"]
    assert rows[0]["steel_ur"] is not None and rows[1]["status"]=="ERROR"


def test_native_batch_explicit_overhang_and_missing_footing():
    import pandas as pd
    from core.batch_designer import parse_batch_row_to_input, run_batch_design
    src=pd.read_csv(ROOT/"data/sample_batch_supports.csv")
    explicit=src.loc[src["support_tag"]=="PS-103"].iloc[0]
    _,opts=parse_batch_row_to_input(explicit)
    assert opts["combined_overhang_m"]==0.6
    missing=explicit.copy();missing["combined_overhang_m"]=None;missing["L_pad_m"]=1.8
    out=run_batch_design(pd.DataFrame([missing,explicit]))
    assert str(out.iloc[0]["Footing Status"]).startswith("NOT_EVALUATED")
    assert out.iloc[0]["Max Steel UR"]==out.iloc[1]["Max Steel UR"]
    assert out.iloc[1]["Footing Status"] in {"FAIL","REVIEW","PASS"}


def test_autosizer_refuses_confirmed_failed_member_even_if_target_above_one(monkeypatch):
    import core.auto_sizer as sizing
    sec=BS_SECTIONS["UC 152x152x30"]
    monkeypatch.setattr(sizing,"evaluate_member_combos_bs5950",lambda *a,**k:{"Gov. UR":1.01,"Status":"FAIL"})
    assert sizing.auto_size_member_from_forces({}, {sec.name:sec},target_ur=2) is None
