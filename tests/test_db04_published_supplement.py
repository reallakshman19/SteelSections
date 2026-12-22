"""Published source registry tests: no legacy replace, selected-only solve and hash."""
from dataclasses import asdict,replace
from pathlib import Path
from copy import deepcopy
import hashlib,json,math,subprocess,unittest
from core.bs_sections import BS_SECTIONS
from core.published_supplement import FILE,registry,validate_registry,bindings,with_selected,SHA256_R01
from core.engineering_db import catalog_sha256_bundle,validate_custom_section
from core.frame_topology import SupportInput
from core.solve_api import solve_json
from core.template_converter import support_input_to_workbench_v2
from core.workbench_schema import ProjectModel,compute_model_hashes,validate_solve_ready
ROOT=Path(__file__).resolve().parents[1]
BASE="5cdeb1a857595e6b04668a2a555412851ecb677189fe37111a7ddf340b2b7e18"
class TestPublishedSupplement(unittest.TestCase):
    def test_no_legacy_changes_and_complete_distinct_batch(self):
        self.assertEqual(len(BS_SECTIONS),89)
        self.assertEqual(catalog_sha256_bundle()["sections_sha256"],BASE)
        self.assertEqual(len(registry()),6)
        doc=json.loads(FILE.read_text())
        self.assertEqual(hashlib.sha256(FILE.read_bytes()).hexdigest(),SHA256_R01)
        self.assertTrue(all(k not in BS_SECTIONS for k in registry()))
        self.assertEqual(len(with_selected(BS_SECTIONS,[])),89)
        for name,sec in registry().items():
            self.assertEqual(len(with_selected(BS_SECTIONS,[name])),90)
            self.assertIsNone(sec.u);self.assertIsNone(sec.x)
            if sec.section_type=="EA":self.assertIsNone(sec.Sxx);self.assertIsNone(sec.Syy)
            else:self.assertGreater(sec.Sxx,0)
    def test_strict_batch_falsifiers(self):
        doc=json.loads(FILE.read_text())
        for bad in ["cold-formed","unknown","","hot-finished / cold"]:
            c=deepcopy(doc);c["records"][0]["forming_process"]=bad
            with self.assertRaises(ValueError):validate_registry(c)
        c=deepcopy(doc);c["records"][0]["product_standard"]="EN 10219"
        with self.assertRaises(ValueError):validate_registry(c)
        c=deepcopy(doc);c["records"].append(c["records"][0])
        with self.assertRaises(ValueError):validate_registry(c)
        c=deepcopy(doc);c["records"][0]["J"]=None
        with self.assertRaises(ValueError):validate_registry(c)
        with self.assertRaises(ValueError):bindings(["SUP-R99 | RHS | unknown"])
        with self.assertRaises(ValueError):validate_custom_section(doc["records"][0])
    def test_actual_numerical_cantilevers(self):
        for name,s in registry().items():
            inp=SupportInput("Cantilever",.5,.5,"UC 152x152x30",name,1,0,0,load_offset_ratio=1,include_self_weight=False)
            obj={"schema":"steel-sections/analysis-v1","input":asdict(inp),"published_section_bindings":bindings([name])}
            answer=json.loads(solve_json(json.dumps(obj)))
            self.assertEqual(answer["published_section_bindings"],{name:SHA256_R01})
            r=answer["result"]
            expected=1*.5**3/(3*205000.0*1000*s.Ixx)*1000
            self.assertTrue(math.isclose(r["max_defl_mm"],expected,rel_tol=.01), (name,r["max_defl_mm"],expected))
            rr=r["reactions"]["N_WALL"]["SLS_combos"][r["sls_combo"]]
            self.assertTrue(math.isclose(rr["Fy_kn"],1,abs_tol=1e-7))
            weighted={**obj,"input":asdict(replace(inp,include_self_weight=True))}
            wr=json.loads(solve_json(json.dumps(weighted)))["result"]
            q=s.mass_kg_m*9.81/1000
            expected_weighted=expected+q*.5**4/(8*205000.0*1000*s.Ixx)*1000
            self.assertTrue(math.isclose(wr["max_defl_mm"],expected_weighted,rel_tol=.01),(name,wr["max_defl_mm"],expected_weighted))
            wrr=wr["reactions"]["N_WALL"]["SLS_combos"][wr["sls_combo"]]
            self.assertTrue(math.isclose(wrr["Fy_kn"],1+q*.5,abs_tol=1e-7))
            bad=deepcopy(obj);bad["published_section_bindings"]={name:"wrong"}
            with self.assertRaises(ValueError):solve_json(json.dumps(bad))
    def test_workbench_bound_conversion(self):
        name=next(iter(registry()))
        inp=SupportInput("Cantilever",.5,.5,"UC 152x152x30",name,1,0,0,load_offset_ratio=1,include_self_weight=False)
        pm=support_input_to_workbench_v2(inp,{"grade":"S355","code_basis":"EUROCODE_EN1993_EN1992","weld_leg_mm":4})
        self.assertEqual(pm.metadata["published_section_bindings"],{name:SHA256_R01})
        self.assertIn(name,validate_solve_ready(pm)["sections"])
        same=ProjectModel.from_dict(json.loads(pm.to_json()))
        self.assertEqual(compute_model_hashes(pm),compute_model_hashes(same))
        actual=json.loads(solve_json(pm.to_json())); self.assertEqual(actual["published_section_bindings"],{name:SHA256_R01})
        bad=replace(pm,metadata={**pm.metadata,"published_section_bindings":{name:"wrong"}})
        with self.assertRaises(ValueError):validate_solve_ready(bad)
        with self.assertRaises(ValueError):compute_model_hashes(bad)
    def test_browser_whole_batch(self):
        p=subprocess.run(["node","--test","tests/db04_published_supplement.mjs"],cwd=ROOT,capture_output=True,text=True)
        self.assertEqual(p.returncode,0,p.stdout+p.stderr)
if __name__=="__main__":unittest.main()
