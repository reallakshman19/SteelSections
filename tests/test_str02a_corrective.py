"""Independent analytical falsifiers; no PyNite dependency for this subset."""
import json
import math
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
import numpy as np
from scipy.sparse import eye, csr_matrix
from core.bs_sections import BS_SECTIONS
from core.spatial_axes import member_axes
from core.frame_stability import _mesh, _largest_factor, elastic_stability
from core.frame_topology import SupportInput, SUPPORT_TYPES, PipeLoad
from core.template_converter import support_input_to_workbench_v2
from core.workbench_schema import (ProjectModel, JointPort, PhysicalMember, SupportAssembly, InterfaceLoad,
    FoundationSpec, SleeperSpec, validate_solve_ready, validate_draft, compute_model_hashes)
from core.workbench_actions import actions_at_target, member_station_m, equilibrium_receipt
from core.workbench_foundation import foundation_resultant, foundation_screen, assess_support_components
from core.workbench_sleeper import simple_span_demands, winkler_demands
from core.design_api import design_json
from scripts.baseline_bench import generate_synthetic_rack
from scripts.build_pages import build_steel_bundle

SEC="UB 203x133x25"
E=205e6
G=E/2.6
COMB={"ULS":{"U":{"D":1.}},"SLS":{"S":{"D":1.}}}
def beam():
    return ProjectModel(joint_ports=(JointPort("A",(0.,0.,0.)),JointPort("B",(3.,0.,0.))),
        members=(PhysicalMember("M","A","B",0.,0.,0.,3.,0.,0.,SEC,"beam"),),
        supports=(SupportAssembly("SA","A",(0.,0.,0.)),),
        interface_loads=(InterfaceLoad("L","load","member","M",(0.,0.,0.),station_ratio=0.,actions_by_case={"D":{"FY":-20.}}),),
        load_combinations=COMB,metadata={"include_self_weight":False})
def topology(direction, fixed=(True,)*6):
    return {"nodes":{"A":(0.,0.,0.),"B":tuple(3*v for v in direction)},
      "members":{"M":{"ni":"A","nj":"B","section":SEC,"physical_span_m":3.}},
      "support_nodes":["A"],"support_restraints":{"A":{"fixed":fixed,"springs":{},"directions":{}}}}
class Corrective(unittest.TestCase):
    def test_C1_spatial_axes_and_Euler(self):
        for d in [(1,0,0),(-1,0,0),(0,1,0),(0,-1,0),(0,0,1),(0,0,-1),(1,2,3),(1e-14,1,0)]:
            for rotation in [0,37,90]:
                r=member_axes((0,0,0),d,rotation)
                np.testing.assert_allclose(r@r.T,np.eye(3),atol=1e-13)
                self.assertAlmostEqual(np.linalg.det(r),1.,places=12)
        s=BS_SECTIONS[SEC]
        expected=math.pi**2*E*min(s.Ixx,s.Iyy)/(4*3**2*100)
        for d in [(1,0,0),(0,1,0),(0,0,1)]:
            value,_=_mesh(topology(d),BS_SECTIONS,E,G,{"M":(100,100)},4)
            self.assertLess(abs(value/expected-1),.001)
            print("Euler axis",d,"expected",expected,"observed",value)
        value,_=_mesh(topology((0,0,1)),BS_SECTIONS,E,G,{"M":(100,100)},64)
        self.assertLess(abs(value/expected-1),.0001)
        print("Euler sparse observed",value)
    def test_C2_restraints_and_error_propagation(self):
        t=topology((0,0,1),fixed=(True,True,True,False,False,False))
        with self.assertRaises(ValueError):_mesh(t,BS_SECTIONS,E,G,{"M":(100,100)},4)
        m={"M":{"combo_forces":{"U":{"signed_station_actions":[{"local":{"N_compression_kn":100.}}]*2}}}}
        self.assertEqual(elastic_stability(t,BS_SECTIONS,E,G,m,["U"])["status"],"ERROR")
        self.assertIsNone(_largest_factor(eye(301),csr_matrix((301,301))))
        self.assertAlmostEqual(_largest_factor(eye(301),eye(301)*.1),10.,places=7)
    def test_C3_endpoint_and_eccentric_actions(self):
        l=beam().interface_loads[0]
        self.assertEqual(member_station_m(l,3.),0.)
        self.assertEqual(member_station_m(replace(l,station_ratio=1.),3.),3.)
        a=replace(l,eccentricity_xyz_m=(1.,0.,2.),action_reference="interface")
        self.assertEqual(actions_at_target(a,"D")["MX"],40.)
        self.assertEqual(actions_at_target(a,"D")["MZ"],-20.)
        self.assertEqual(actions_at_target(replace(a,action_reference="target"),"D")["MZ"],0.)
        r={"Fx_kn":0.,"Fy_kn":20.,"Fz_kn":0.,"Mx_knm":-40.,"My_knm":0.,"Mz_knm":20.}
        self.assertEqual(equilibrium_receipt(replace(beam(),interface_loads=(a,)),{"A":{"ULS_combos":{"U":r},"SLS_combos":{"S":r}}},{"U":{"D":1}},BS_SECTIONS)["U"]["status"],"PASS")
    def test_C4_malformed_models(self):
        b=beam();m=b.members[0];l=b.interface_loads[0];s=b.supports[0]
        invalid=[
            replace(b,units="N-mm"),replace(b,members=(m,m)),replace(b,supports=(s,s)),
            replace(b,interface_loads=(replace(l,station_ratio=-.1),)),
            replace(b,interface_loads=(replace(l,station_ratio=None),)),
            replace(b,interface_loads=(replace(l,actions_by_case={"D":{"fy":2.}}),)),
            replace(b,interface_loads=(replace(l,xyz_m=(1.,0.,0.)),)),
            replace(b,interface_loads=(replace(l,target_type="bad"),)),
            replace(b,interface_loads=(replace(l,eccentricity_xyz_m=(0.,1.,0.)),)),
            replace(b,supports=(replace(s,spring_stiffness_6dof={"DY":-3.}),)),
            replace(b,load_combinations={"ULS":{"X":{"D":1.}},"SLS":{"X":{"D":1.}}}),
            replace(b,interface_loads=(replace(l,actions_by_case={"D":{"FY":float("nan")}}),)),
            replace(b,joint_ports=(replace(b.joint_ports[0],stiffness_6dof={"RY":100}),b.joint_ports[1])),
        ]
        for i,x in enumerate(invalid):
            with self.subTest(i=i),self.assertRaises(ValueError):validate_solve_ready(x)
        self.assertTrue(validate_draft(invalid[0]))
        self.assertEqual(ProjectModel.from_dict(json.loads(b.to_json())).to_dict(),b.to_dict())
        print("malformed contracts rejected:",len(invalid))
    def test_C5_foundation_sleeper(self):
        f=FoundationSpec("F","n_column_combined",("SA","SB"),center_xz_m=(1.,0.),B_m=3.,L_m=2.)
        a=SupportAssembly("SA","A",(0.,0.,0.),foundation_id="F")
        b=SupportAssembly("SB","B",(2.,0.,0.),foundation_id="F")
        def r(y):return {"Fx_kn":0.,"Fy_kn":y,"Fz_kn":0.,"Mx_knm":0.,"My_knm":0.,"Mz_knm":0.}
        F,M=foundation_resultant(f,[a,b],{"A":r(50),"B":r(100)})
        np.testing.assert_allclose(F,[0,150,0]);np.testing.assert_allclose(M,[0,0,50])
        rr={k:{"ULS_combos":{"U":r(v)},"SLS_combos":{"S":r(v)}} for k,v in [("A",50),("B",100)]}
        screen=foundation_screen(replace(f,q_allow_kpa=200.,mu_soil=.4),[a,b],rr,COMB["ULS"],COMB["SLS"],"BS5950_BS8110_LEGACY")
        self.assertEqual(screen["cases"]["S"]["soil_contact"]["status"],"EQUILIBRIUM")
        self.assertEqual(foundation_screen(replace(f,B_m=1.5),[a,b],rr,COMB["ULS"],COMB["SLS"],"BS5950_BS8110_LEGACY")["status"],"FAIL")
        s=simple_span_demands(3.,[(1.5,20.)],0.)
        self.assertEqual((s["left_reaction_kn"],s["right_reaction_kn"],s["max_abs_moment_knm"],s["max_abs_shear_kn"]),(10.,10.,15.,10.))
        c=winkler_demands(3.,4000.,.4,25000.,[(1.5,20.)],2.,32)
        d=winkler_demands(3.,4000.,.4,25000.,[(1.5,20.)],2.,64)
        self.assertLess(d["force_residual_kn"],1e-6);self.assertLess(d["moment_residual_knm"],1e-6)
        self.assertLess(abs(c["max_pressure_kpa"]/d["max_pressure_kpa"]-1),.01)
        print("Winkler 32/64 pressure:",c["max_pressure_kpa"],d["max_pressure_kpa"],"residuals",d["force_residual_kn"],d["moment_residual_knm"])
        sleeper=SleeperSpec("SL","ground_winkler_rc",(0,0,0),(3,0,0),soil_k_kn_m3=25000.,concrete_E_mpa=25000.,unit_weight_kn_m3=24.)
        load=InterfaceLoad("L","Pipe","sleeper","SL",(1.5,0,0),station_ratio=.5,actions_by_case={"D":{"FY":-20.}})
        pm=ProjectModel(sleepers=(sleeper,),interface_loads=(load,),load_combinations=COMB,metadata={"include_self_weight":False})
        response=json.loads(design_json(json.dumps({"command":"workbench_component_screen","workbench":pm.to_dict()})))
        self.assertIn("max_pressure_kpa",response["component_design"]["sleepers"]["SL"]["cases"]["S"])
    def test_G1_hashes_and_template_conversion(self):
        b=beam();h=compute_model_hashes(b)
        changed=replace(b,interface_loads=(replace(b.interface_loads[0],actions_by_case={"D":{"FY":-50.}}),))
        h2=compute_model_hashes(changed)
        self.assertEqual(h["geometry_sha256"],h2["geometry_sha256"])
        self.assertEqual(h["stiffness_sha256"],h2["stiffness_sha256"])
        self.assertNotEqual(h["load_sha256"],h2["load_sha256"])
        self.assertNotEqual(h["geometry_sha256"],compute_model_hashes(replace(b,members=(replace(b.members[0],rotation_deg=30.),)))["geometry_sha256"])
        for typ in SUPPORT_TYPES:
            inp=SupportInput(typ,2.5,1.8,"UC 152x152x30",SEC,35.,10.5,8.,use_knee_brace=(typ!="Cantilever"),pipe_loads=(PipeLoad("P1",.3,18.,5.4,3.,eccentricity_y_m=.15,eccentricity_z_m=.08),PipeLoad("P2",.8,17.,5.1,5.)))
            pm=support_input_to_workbench_v2(inp)
            validate_solve_ready(pm)
            self.assertEqual(compute_model_hashes(pm),compute_model_hashes(ProjectModel.from_dict(json.loads(pm.to_json()))))
    def test_G2_synthetic_schema_and_bundle(self):
        pm=generate_synthetic_rack(250)
        self.assertEqual(len(pm.members),246)
        validate_solve_ready(pm)
        import zipfile
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"bundle.zip";build_steel_bundle(Path(__file__).resolve().parents[1],p)
            with zipfile.ZipFile(p) as z:
                self.assertIsNone(z.testzip())
                self.assertTrue({"core/workbench_solver.py","core/spatial_axes.py","core/workbench_sleeper.py"}<=set(z.namelist()))
if __name__=="__main__":unittest.main(verbosity=2)
