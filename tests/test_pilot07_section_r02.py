"""R02 source identity, hand mechanics, and unqualified proxy checks."""
import hashlib,json,math,unittest,subprocess
from dataclasses import replace
from copy import deepcopy
from core.bs_sections import BS_SECTIONS
from core.published_supplement import FILE,registry,registry_r02,bindings,with_selected,validate_registry_r02,SHA256_R01,SHA256_R02
from core.frame_solver import SupportInput
from core.template_converter import support_input_to_workbench_v2
from core.solve_api import solve_json
from core.workbench_schema import compute_model_hashes, ProjectModel

class TestR02(unittest.TestCase):
 def test_source_binding_and_no_default_changes(self):
  self.assertEqual(len(BS_SECTIONS),89);self.assertEqual(len(registry()),6);self.assertEqual(len(registry_r02()),3)
  self.assertEqual(hashlib.sha256(FILE.read_bytes()).hexdigest(),SHA256_R01)
  data=json.loads(FILE.with_name('published_supplement_r02.json').read_text());self.assertEqual(hashlib.sha256(FILE.with_name('published_supplement_r02.json').read_bytes()).hexdigest(),SHA256_R02)
  scale=dict(D_mm=1e-3,B_mm=1e-3,t_mm=1e-3,T_mm=1e-3,A_cm2=1e-4,Ixx_cm4=1e-8,Iyy_cm4=1e-8,Zxx_cm3=1e-6,Zyy_cm3=1e-6,Sxx_cm3=1e-6,Syy_cm3=1e-6,J_cm4=1e-8,mass_kg_m=1)
  for r in data['records']:
   for k,v in r['source_unit_values'].items():
    dest='mass_kg_m' if k=='mass_kg_m' else k.split('_')[0]
    if v is None:self.assertIsNone(r[dest])
    else:self.assertTrue(math.isclose(r[dest],v*scale[k],rel_tol=1e-13))
  for field,value in [('J',0),('elastic_reference_only',False),('u',.85),('product_standard','unknown')]:
   d=deepcopy(data);d['records'][1][field]=value
   with self.assertRaises(ValueError):validate_registry_r02(d)
  keys=[next(iter(registry())),*registry_r02()];self.assertEqual(bindings(keys),{keys[0]:SHA256_R01,**{k:SHA256_R02 for k in keys[1:]}})
  self.assertEqual(len(with_selected(BS_SECTIONS,keys)),93)
 def test_browser_version_falsifiers(self):
  r=subprocess.run(['node','tests/pilot07_published_r02.mjs'],capture_output=True,text=True);self.assertEqual(r.returncode,0,r.stdout+r.stderr)
 def test_cantilever_hand_results_and_capacity_boundary(self):
  # Independent public tabular properties in source units, no source model import.
  for name,ix,kg in [('SUP-R02 | EA 80x80x10 | AM/SCI',139,11.9),('SUP-R02 | HEA 160 | AM (elastic reference)',1672,30.4),('SUP-R02 | UPN 100 | AM (elastic reference)',206,10.6)]:
   section=registry_r02()[name];self.assertAlmostEqual(section.Ixx,ix*1e-8,places=14);self.assertEqual(section.mass_kg_m,kg)
   for code in ('BS5950_BS8110_LEGACY','EUROCODE_EN1993_EN1992'):
    inp=SupportInput('Cantilever',.5,.5,'UC 152x152x30',name,1,0,0,load_offset_ratio=1,include_self_weight=False)
    m=support_input_to_workbench_v2(inp,{'grade':'S275','code_basis':code,'weld_leg_mm':4})
    self.assertEqual(m.metadata['published_section_bindings'],{name:SHA256_R02});self.assertEqual(compute_model_hashes(m),compute_model_hashes(ProjectModel.from_dict(json.loads(m.to_json()))))
    r=json.loads(solve_json(m.to_json()))['result'];expected=1*.5**3/(3*205000*1000*ix*1e-8)*1000
    self.assertTrue(math.isclose(r['max_defl_mm'],expected,rel_tol=.01),(name,r['max_defl_mm'],expected));self.assertTrue(all(x['status']=='PASS' for x in r['equilibrium_by_combo'].values()))
    if 'elastic reference' in name:
     self.assertEqual(r['steel_design']['status'],'NOT_EVALUATED');self.assertIsNone(r['steel_design']['max_ur']);self.assertTrue(any('ELASTIC_REFERENCE_ONLY' in w for w in r['analysis_warnings']))
    else:self.assertIsNotNone(r['steel_design']['max_ur'])
    wrong=replace(m,metadata={**m.metadata,'published_section_bindings':{name:SHA256_R01}})
    with self.assertRaises(ValueError):compute_model_hashes(wrong)
if __name__=='__main__': unittest.main()
