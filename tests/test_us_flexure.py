"""Three edition-locked public AISC F2 source witnesses and boundary controls."""
import json,math,unittest
from pathlib import Path
from core.us_flexure import compact_i_major_flexure as f
REF=json.loads((Path(__file__).parents[1]/"data/us_flexure_benchmarks_r01.json").read_text())
KIPFT=1.3558179483314
def input_for(c,m):
 s=REF["section"];a,b,d=c["quarter_ratios"];i=25.4;ksi=6.894757293168
 return dict(fy_mpa=s["Fy_ksi"]*ksi,e_mpa=s["E_ksi"]*ksi,ry_mm=s["ry_in"]*i,sx_mm3=s["Sx_in3"]*i**3,zx_mm3=s["Zx_in3"]*i**3,j_mm4=s["J_in4"]*i**4,rts_mm=s["rts_in"]*i,ho_mm=s["ho_in"]*i,lb_mm=c["lb_ft"]*304.8,ma_ratio=a,mb_ratio=b,mc_ratio=d,demand_knm=c["expected"][m]["demand_kipft"]*KIPFT,method=m,compact_doubly_symmetric_verified=True)
class TestFlexure(unittest.TestCase):
 def test_public_reference(self):
  for c in REF["cases"]:
   for m,e in c["expected"].items():
    with self.subTest(case=c["id"],method=m):
     x=f(**input_for(c,m));self.assertEqual(x["regime"],c["regime"]);self.assertLess(abs(x["available_knm"]/(e["available_kipft"]*KIPFT)-1),.01)
     self.assertLess(abs(x["cb"]/c["cb"]-1),.01);self.assertLess(abs(x["nominal_knm"]/(c["nominal_kipft"]*KIPFT)-1),.01)
     self.assertFalse(x["engineering_qualified"]);self.assertEqual(x["status"],"REVIEW")
 def test_basis_and_boundaries(self):
  inp=input_for(REF["cases"][0],"LRFD")
  for k,v in [("compact_doubly_symmetric_verified",False),("lb_mm",-1),("ma_ratio",1.01),("j_mm4",0),("demand_knm",-1),("method","")]:
   with self.subTest(k=k),self.assertRaises(ValueError):f(**{**inp,k:v})
  a=f(**inp)
  for value in [a["lp_mm"],a["lr_mm"]]:
   one=f(**{**inp,"lb_mm":value*(1-1e-7)});two=f(**{**inp,"lb_mm":value*(1+1e-7)})
   self.assertTrue(math.isclose(one["nominal_knm"],two["nominal_knm"],rel_tol=.006))
  self.assertEqual(f(**{**inp,"demand_knm":a["available_knm"]*1.01})["status"],"FAIL")
  self.assertLess(f(**{**inp,"lb_mm":a["lr_mm"]*2})["available_knm"],a["available_knm"])
  self.assertLessEqual(f(**{**inp,"lb_mm":a["lp_mm"]*1.1,"ma_ratio":0,"mb_ratio":0,"mc_ratio":0})["nominal_knm"],a["mp_knm"])
if __name__=="__main__":unittest.main()
