"""Independent series-spring/cut oracle and signed six-component sleeper cases."""
import math
from dataclasses import replace
import numpy as np
import pytest
from core.workbench_sleeper import axial_torsion_demands,sleeper_screen
from core.workbench_schema import SleeperSpec,InterfaceLoad,ProjectModel,compute_model_hashes
from core.workbench_validation import validate_contract
from core.bs_sections import BS_SECTIONS
from core.analysis_settings import AnalysisSettings

@pytest.mark.parametrize("mode",["left","right","both"])
@pytest.mark.parametrize("scale",[1.,-1.,3.])
def test_independent_series_stiffness(mode,scale):
    xs=np.array([0.,.2,1.6,2.7,4.]); f=np.array([3.,40.,-22.,13.,-9.])*scale
    K=np.zeros((5,5))
    for i,h in enumerate(np.diff(xs)):
        K[i:i+2,i:i+2]+=725/h*np.array([[1,-1],[-1,1]])
    fixed=[0] if mode=="left" else [4] if mode=="right" else [0,4]
    free=[i for i in range(5) if i not in fixed]
    u=np.zeros(5);u[free]=np.linalg.solve(K[np.ix_(free,free)],f[free]);R=K@u-f
    r=axial_torsion_demands(4,list(zip(xs,f)),mode)
    assert r["reactions"]==pytest.approx([R[0],R[-1]],abs=1e-10)
    assert [c["value"] for c in r["cut_values"]]==pytest.approx(725*np.diff(u)/np.diff(xs),abs=1e-10)
    assert r["force_or_torque_residual"]==pytest.approx(0,abs=1e-10)
    if mode=="both":assert r["integrated_cut"]==pytest.approx(0,abs=1e-10)

@pytest.mark.parametrize("angle",[0,math.pi/2,math.pi/4])
@pytest.mark.parametrize("sign",[1.,-1.])
@pytest.mark.parametrize("code",["BS5950_BS8110_LEGACY","EUROCODE_EN1993_EN1992"])
def test_combined_signed_paths(angle,sign,code):
    a,b=math.cos(angle),math.sin(angle)
    s=SleeperSpec("S","pedestal_steel",(0,0,0),(4*a,0,4*b),section="UB 254x146x37",pedestal_stations_m=(0.,4.),
     pedestal_restraints={"axial":"both","transverse":"both","torsion":"left"})
    l=InterfaceLoad("L","combined","sleeper","S",(a,0,b),station_ratio=.25,action_reference="target",interface_kind="anchor",
     actions_by_case={"D":{"FX":sign*(40*a-12*b),"FY":-40,"FZ":sign*(40*b+12*a),"MX":sign*(8*a-4*b),"MY":sign*6,"MZ":sign*(8*b+4*a)}})
    def run(sl):
     return sleeper_screen(sl,[l],{"U":{"D":1}},{"S":{"D":1}},BS_SECTIONS,AnalysisSettings(),include_self_weight=False,code_basis=code)["cases"]["U"]
    c=run(s)
    assert c["axial_path"]["reactions"]==pytest.approx([-30*sign,-10*sign])
    assert c["torsion_path"]["reactions"]==pytest.approx([-8*sign,0])
    assert c["lateral_reactions_kn"]==pytest.approx([-10.5*sign,-1.5*sign])
    assert [c["left_reaction_kn"],c["right_reaction_kn"]]==pytest.approx([30+sign,10-sign])
    assert c["restraint_equilibrium"]["status"]=="PASS"
    assert c["steel_screen"]["input_envelope"]["T_knm"]==pytest.approx(8)
    assert c["steel_screen"]["input_envelope"]["F_comp_kn"]==pytest.approx(10 if sign==1 else 30)
    assert c["steel_screen"]["input_envelope"]["F_tens_kn"]==pytest.approx(30 if sign==1 else 10)
    assert c["status"] in {"NOT_EVALUATED","FAIL"}
    c=run(replace(s,pedestal_restraints={"axial":"none","torsion":"none","transverse":"none"}))
    assert c["restraint_equilibrium"]["status"]=="NOT_EVALUATED"
    assert c["lateral_reactions_kn"] is None and c["axial_path"]["reactions"] is None and "steel_screen" not in c

def test_failure_isolation():
    s=SleeperSpec("G","ground_winkler_rc",(0,0,0),(4,0,0),soil_k_kn_m3=25000,concrete_E_mpa=25000,unit_weight_kn_m3=24)
    l=InterfaceLoad("L","signed","sleeper","G",(2,0,0),station_ratio=.5,action_reference="target",interface_kind="anchor",actions_by_case={"D":{"FY":-40}})
    r=sleeper_screen(s,[l],{"UP":{"D":-1},"DOWN":{"D":1}},{"S":{"D":1}},BS_SECTIONS,AnalysisSettings(),include_self_weight=False)
    assert r["cases"]["UP"]["status"]=="NOT_EVALUATED"
    assert r["cases"]["DOWN"]["max_pressure_kpa"]>0

def test_schema_hash():
    s=SleeperSpec("S","pedestal_rc",(0,0,0),(4,0,0),pedestal_stations_m=(0,4))
    m=ProjectModel(sleepers=(s,))
    explicit=replace(s,pedestal_restraints={"axial":"left","transverse":"both","torsion":"none"})
    n=replace(m,sleepers=(explicit,))
    assert "pedestal_restraints" not in m.to_dict()["sleepers"][0]
    assert ProjectModel.from_dict(n.to_dict()).sleepers[0].pedestal_restraints==explicit.pedestal_restraints
    h,j=compute_model_hashes(m),compute_model_hashes(n)
    assert h["geometry_sha256"]==j["geometry_sha256"] and h["load_sha256"]==j["load_sha256"]
    assert h["stiffness_sha256"]!=j["stiffness_sha256"]
    bad=replace(n,sleepers=(replace(explicit,pedestal_restraints={"axial":"both"}),))
    assert any("invalid explicit pedestal restraints" in x for x in validate_contract(bad))
