"""Corrupt source and mixed CSV inputs must not masquerade as calculations."""
import csv
import io
from pathlib import Path
import json
import pytest
from core.bs_sections import load_sections_from_csv,BS_SECTIONS
from core.batch_transport import projects_from_csv
from core.design_api import design_json
from dataclasses import asdict
from test_ps_ir_c01 import BASE

CAT=Path(__file__).resolve().parents[1]/"data/bs_sections_catalog.csv"
@pytest.mark.parametrize("key,value",[("Ixx","1e-12"),("rxx","5"),("mass_kg_m","23000"),
    ("source",""),("source_line",""),("A","0"),("Iyy","nan"),("section_type","INVALID")])
def test_catalogue_corruption(tmp_path,key,value):
    r=csv.DictReader(io.StringIO(CAT.read_text()))
    rows=list(r);rows[0][key]=value
    p=tmp_path/"bad.csv"
    with p.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=r.fieldnames);w.writeheader();w.writerows(rows)
    with pytest.raises(ValueError):load_sections_from_csv(p)

def project():
    return {"tag":"IR holdout","input":asdict(BASE),"design":{"grade":"S275","weld_leg_mm":8,
            "baseplate":{},"footing":{"mode":"Isolated Pads","B_m":1.8,"L_m":1.8,"h_m":.45,"q_allow_kpa":150}}}

HEADER="support_tag,support_type,height_m,width_m,beam_section,fy_vertical_kn,include_self_weight,fy_vertical_N,q_allow_kpa\n"
VALID="A,Goalpost,.2,3,SHS 60x60x5,15,No,,150"
@pytest.mark.parametrize("row",[
    "B,,.2,3,SHS 60x60x5,15,No,,150",
    "B,Goalpost,,3,SHS 60x60x5,15,No,,150",
    "B,Goalpost,.2,,SHS 60x60x5,15,No,,150",
    "B,Goalpost,.2,3,,15,No,,150",
    "B,Goalpost,.2,3,SHS 60x60x5,,No,,150",
    "B,Goalpost,.2,3,SHS 60x60x5,15,maybe,,150",
    "B,Goalpost,.2,3,SHS 60x60x5,15,No,15000,150",
    "B,Goalpost,.2,3,SHS 60x60x5,nan,No,,150",
    "B,Goalpost,.2,3,SHS 60x60x5,15,No,,nan",
    "B,Wrong,.2,3,SHS 60x60x5,15,No,,150",
    "B,Goalpost,.2,3,SHS 60x60x5,15,No,,150,extra",
    "B,Goalpost,oops,3,SHS 60x60x5,15,No,,150"])
def test_mixed_rows_neighbor_preserved(row):
    out=projects_from_csv(HEADER+VALID+"\n"+row+"\n"+VALID.replace("A,","C,",1),project())
    assert len(out)==3 and "parse_error" in out[1]
    assert out[0]["input"]["fy_vertical_kn"]==out[2]["input"]["fy_vertical_kn"]==15.
    assert out[0]["input"]["include_self_weight"] is False

def test_design_fingerprint_and_incomplete():
    p=project();p["report"]=True
    a=json.loads(design_json(json.dumps(p)))
    p["design"]["baseplate"]["plate_B_mm"]=-1
    b=json.loads(design_json(json.dumps(p)))
    assert a["analysis"]["input_sha256"]==b["analysis"]["input_sha256"]
    assert a["design_sha256"]!=b["design_sha256"] and not b["checks_complete"]
    assert "baseplate" in b["incomplete_checks"] and b["design_sha256"] in b["report_html"]
    assert len(a["catalogue_sha256"])==64 and len(BS_SECTIONS)==89
