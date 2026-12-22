"""Explicit nonapplicable section fields: preserve previous solver behavior."""
from dataclasses import asdict,replace
from pathlib import Path
from tempfile import TemporaryDirectory
import csv
import subprocess
import unittest
from core.bs_sections import BS_SECTIONS, load_sections_from_csv
from core.engineering_db import validate_custom_section
from core.bs5950_check import check_member_bs5950
from core.eurocode_check import check_member_ec3
from scripts.screen_section_reference import assess

ROOT=Path(__file__).resolve().parents[1]
FIELDS=["name","section_type","mass_kg_m","D","B","t","T","A","Ixx","Iyy","Zxx","Zyy","Sxx","Syy","rxx","ryy","J","u","x","source","source_line","root_radius_m","root_radius_source","forming_process"]
FORCES={"L_m":2.3,"Le_x_m":2.3,"Le_y_m":2.3,"L_ltb_m":1.4,"Mx_knm":2.5,"My_knm":0.7,"Vy_kn":3.0,"Vz_kn":1.4,"F_comp_kn":6.0,"F_tens_kn":0.0,"T_knm":0.15}
def first(family):
    return next(s for s in BS_SECTIONS.values() if s.section_type==family)
def csv_row(row):
    with TemporaryDirectory() as tmp:
        p=Path(tmp)/"one.csv"
        with p.open("w",newline="") as f:
            w=csv.DictWriter(f,fieldnames=FIELDS)
            w.writeheader(); w.writerow(row)
        return next(iter(load_sections_from_csv(p).values()))
class TestNullableFields(unittest.TestCase):
    def test_baseline_89(self):
        with (ROOT/"data/bs_sections_catalog.csv").open(newline="") as f:rows=list(csv.DictReader(f))
        self.assertEqual(len(rows),89)
        for r in rows:
            sec=asdict(BS_SECTIONS[r["name"]])
            for field in FIELDS[2:19]:
                self.assertEqual(sec[field],float(r[field]),(r["name"],field))
    def test_nonapplicable_exact_results(self):
        count=0
        for s in BS_SECTIONS.values():
            if s.section_type not in {"CHS","SHS","RHS","EA"}:continue
            r=asdict(s);r.update(u=None,x=None)
            if s.section_type=="EA":r.update(Sxx=None,Syy=None)
            sec=csv_row(r)
            self.assertIsNone(sec.u);self.assertIsNone(sec.x)
            if s.section_type=="EA":self.assertIsNone(sec.Sxx)
            for force in (FORCES,{**FORCES,"F_tens_kn":6.0,"F_comp_kn":0.0,"Mx_knm":-2.5,"T_knm":0.0}):
                self.assertEqual(check_member_bs5950(sec,force),check_member_bs5950(s,force))
                self.assertEqual(check_member_ec3(sec,force),check_member_ec3(s,force))
                count+=2
        self.assertEqual(count,204)
    def test_required_and_process_guards(self):
        for family,field in (("UB","u"),("UC","x"),("PFC","J"),("CHS","J"),("RHS","Sxx"),("EA","J")):
            r=asdict(first(family));r[field]=None
            with self.assertRaises(ValueError):csv_row(r)
        r=asdict(first("CHS"));r["forming_process"]="cold-formed";r["u"]=None;r["x"]=None
        with self.assertRaisesRegex(ValueError,"Cold-formed"):csv_row(r)
        with self.assertRaisesRegex(ValueError,"Cold-formed"):validate_custom_section(r)
        r=asdict(first("CHS"));r["u"]=0
        with self.assertRaises(ValueError):csv_row(r)
    def test_custom_explicit_null(self):
        r=asdict(first("EA"));r.update(u=None,x=None,Sxx=None,Syy=None)
        a=validate_custom_section(r)
        self.assertIsNone(a.Sxx);self.assertIsNone(a.u)
        self.assertEqual(check_member_bs5950(a,FORCES),check_member_bs5950(validate_custom_section(asdict(first("EA"))),FORCES))
    def test_staged_screen_preserves_process_and_geometry(self):
        r={**asdict(first("CHS")),"reference_state":"REFERENCE_ONLY","forming_process":"hot-finished","u":None,"x":None,"root_radius_m":0.007,"root_radius_source":"reference corner only"}
        before=dict(r);res=assess(r)
        self.assertEqual(res["format_result"],"COMPATIBLE")
        self.assertIsNone(res["normalized_candidate"]["root_radius_m"])
        self.assertEqual(res["geometry_reference"]["root_radius_m"],.007)
        self.assertEqual(r,before)
        self.assertEqual(assess({**r,"forming_process":"cold-formed"})["format_result"],"REJECTED")
        self.assertEqual(assess({**r,"J":None})["format_result"],"REJECTED")
    def test_browser_parser_parity(self):
        r=subprocess.run(["node","--test","tests/db01_nullable_fields.mjs","tests/str_ux_catalog.mjs"],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(r.returncode,0,r.stdout+r.stderr)
if __name__=="__main__":unittest.main()
