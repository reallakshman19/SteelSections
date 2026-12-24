import json,unittest
from pathlib import Path
from core.us_member_eg import e3_flexural_compression as E,g21_g6_yielding_shear as G
REF=json.loads((Path(__file__).parents[1]/"data/us_eg_benchmarks_r01.json").read_text())
KIP=4.4482216152605;KSI=6.894757293168;IN=25.4
def input_for(c,m):
 d=dict(fy_mpa=c["Fy"]*KSI,e_mpa=c["E"]*KSI,demand_kn=c["expected"][m]["demand"]*KIP,method=m,confirmed=True)
 if c["kind"]=="E3":return E,{**d,"ag_mm2":c["Ag"]*IN**2,"rx_mm":c["rx"]*IN,"ry_mm":c["ry"]*IN,"lx_eff_mm":c["Lx_ft"]*304.8,"ly_eff_mm":c["Ly_ft"]*304.8,"flange_ratio":c["flange_ratio"],"web_ratio":c["web_ratio"]}
 return G,{**d,"depth_or_flange_width_mm":c["d"]*IN,"thickness_mm":c["t"]*IN,"mode":c["mode"]}
class TestEG(unittest.TestCase):
 def test_sources(self):
  for c in REF["cases"]:
   for m,v in c["expected"].items():
    with self.subTest(c=c["id"],m=m):
     fun,inp=input_for(c,m);r=fun(**inp);self.assertLess(abs(r["available_kn"]/(v["available"]*KIP)-1),.01)
     self.assertFalse(r["engineering_qualified"]);self.assertEqual(r["status"],"REVIEW")
     if c["kind"]=="E3":self.assertEqual(r["governing_axis"],c["axis"])
     self.assertEqual(fun(**{**inp,"demand_kn":r["available_kn"]*1.01})["status"],"FAIL")
 def test_scope_guards(self):
  fun,inp=input_for(REF["cases"][0],"LRFD")
  for patch in [{"confirmed":False},{"flange_ratio":100},{"web_ratio":100},{"lx_eff_mm":0}]:
   with self.assertRaises(ValueError):fun(**{**inp,**patch})
  r=fun(**{**inp,"ly_eff_mm":inp["ly_eff_mm"]*2});self.assertEqual(r["axes"]["y"]["regime"],"ELASTIC_FLEXURAL")
  for c in REF["cases"][2:]:
   g,p=input_for(c,"LRFD")
   with self.assertRaises(ValueError):g(**{**p,"confirmed":False})
   if c["mode"]!="W_MAJOR_G2_1A":
    with self.assertRaises(ValueError):g(**{**p,"thickness_mm":.01})
if __name__=="__main__":unittest.main()
