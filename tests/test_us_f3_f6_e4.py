import json,unittest
from pathlib import Path
from core.us_flexure_torsion import f3_continuously_braced_noncompact as F3,f6_compact_minor as F6,e4_nonslender_tee as E4
REF=json.loads((Path(__file__).parents[1]/"data/us_f3_f6_e4_benchmarks_r01.json").read_text())
KIP=4.4482216152605;KIPFT=1.3558179483314;KSI=6.894757293168;IN=25.4
def inputs(c,m):
 d=c["expected"][m]["demand"];common={"fy_mpa":c["Fy"]*KSI,"method":m,"confirmed":True}
 if c["kind"]=="F3":return F3,{**common,"e_mpa":c["E"]*KSI,"sx_mm3":c["S"]*IN**3,"zx_mm3":c["Z"]*IN**3,"flange_ratio":c["lambda"],"demand_knm":d*KIPFT}
 if c["kind"]=="F6":return F6,{**common,"sy_mm3":c["S"]*IN**3,"zy_mm3":c["Z"]*IN**3,"demand_knm":d*KIPFT}
 return E4,{**common,"e_mpa":c["E"]*KSI,"g_mpa":c["G"]*KSI,"ag_mm2":c["Ag"]*IN**2,"ix_mm4":c["Ix"]*IN**4,"iy_mm4":c["Iy"]*IN**4,"rx_mm":c["rx"]*IN,"ry_mm":c["ry"]*IN,"j_mm4":c["J"]*IN**4,"cw_mm6":c["Cw"]*IN**6,"y0_mm":c["y0"]*IN,"lx_mm":c["Lx_ft"]*304.8,"ly_mm":c["Ly_ft"]*304.8,"lz_mm":c["Lz_ft"]*304.8,"flange_ratio":c["flange_ratio"],"stem_ratio":c["stem_ratio"],"demand_kn":d*KIP}
class Test(unittest.TestCase):
 def test_source(self):
  for c in REF["cases"]:
   for m,e in c["expected"].items():
    with self.subTest(c=c["id"],m=m):
     f,inp=inputs(c,m);r=f(**inp);unit="kn" if c["kind"]=="E4" else "knm";scale=KIP if unit=="kn" else KIPFT
     self.assertLess(abs(r["available_"+unit]/(e["available"]*scale)-1),.01);self.assertFalse(r["engineering_qualified"])
     self.assertEqual(f(**{**inp,"demand_"+unit:r["available_"+unit]*1.1})["status"],"FAIL")
     if c["kind"]=="E4":
      for k,v in c["expected_modes_ksi"].items():
       value=r["torsional_uncoupled_mpa"] if k=="torsional_uncoupled" else r["elastic_modes_mpa"][k]
       self.assertLess(abs(value/(v*KSI)-1),.01)
      self.assertEqual(r["governing_mode"],"FLEXURAL_X")
 def test_scope(self):
  f,i=inputs(REF["cases"][0],"LRFD")
  for bad in [{"confirmed":False},{"flange_ratio":3},{"flange_ratio":100}]:
   with self.assertRaises(ValueError):f(**{**i,**bad})
  f,i=inputs(REF["cases"][1],"LRFD")
  r=f(**{**i,"zy_mm3":i["zy_mm3"]*3});self.assertAlmostEqual(r["nominal_knm"],r["elastic_cap_knm"])
  f,i=inputs(REF["cases"][-1],"LRFD")
  for bad in [{"confirmed":False},{"stem_ratio":100},{"flange_ratio":100},{"rx_mm":i["rx_mm"]*2}]:
   with self.assertRaises(ValueError):f(**{**i,**bad})
  torsion=f(**{**i,"j_mm4":i["j_mm4"]*.001,"cw_mm6":0})
  self.assertEqual(torsion["governing_mode"],"FLEXURAL_TORSIONAL_YZ")
if __name__=="__main__":unittest.main()
