import json,unittest
from pathlib import Path
from core.us_interaction import h1_interaction as h
REF=json.loads((Path(__file__).parents[1]/"data/us_h_benchmarks_r01.json").read_text());KIP=4.4482216152605;KIPFT=1.3558179483314
def input_for(c,m):
 v=c["expected"][m];return dict(axial_kn=v["P"]*KIP,m_major_knm=v["Mx"]*KIPFT,m_minor_knm=v["My"]*KIPFT,axial_available_kn=v["Pc"]*KIP,major_available_knm=v["Mcx"]*KIPFT,minor_available_knm=v["Mcy"]*KIPFT,axial_kind=c["axial_kind"],method=m,confirmed=True)
class H1(unittest.TestCase):
 def test_sources(self):
  for c in REF["cases"]:
   for m,v in c["expected"].items():
    with self.subTest(c=c["id"],m=m):
     inp=input_for(c,m);r=h(**inp);self.assertEqual(r["clause"],c["clause"]);self.assertLess(abs(r["ur"]/v["ur"]-1),.005);self.assertFalse(r["engineering_qualified"]);self.assertEqual(r["status"],"REVIEW")
     self.assertEqual(h(**{**inp,"m_major_knm":-inp["m_major_knm"]})["ur"],r["ur"])
     self.assertEqual(h(**{**inp,"m_major_knm":inp["major_available_knm"]*2})["status"],"FAIL")
 def test_boundary_scope(self):
  inp=input_for(REF["cases"][0],"LRFD");cap=inp["axial_available_kn"]
  self.assertEqual(h(**{**inp,"axial_kn":.2*cap})["clause"],"H1-1a")
  self.assertEqual(h(**{**inp,"axial_kn":.199999*cap})["clause"],"H1-1b")
  for patch in [{"confirmed":False},{"axial_kind":"unknown"},{"axial_available_kn":0},{"m_minor_knm":float("nan")},{"axial_kn":-1},{"method":"invalid"}]:
   with self.assertRaises(ValueError):h(**{**inp,**patch})
if __name__=="__main__":unittest.main()
