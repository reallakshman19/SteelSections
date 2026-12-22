"""Independent signed free-body and fail-closed sleeper falsifiers."""
from dataclasses import replace
from pathlib import Path
import json
import pytest
from core.analysis_settings import AnalysisSettings
from core.bs_sections import BS_SECTIONS
from core.contact_polygon import solve_contact
from core.workbench_foundation import _integrate_strip_axis, _evaluate_general_foundation_rc
from core.workbench_schema import InterfaceLoad, SleeperSpec, FoundationSpec, SupportAssembly, ProjectModel
from core.workbench_sleeper import sleeper_screen
from core.workbench_solver import solve_workbench_v2

BS="BS5950_BS8110_LEGACY"
EC="EUROCODE_EN1993_EN1992"


@pytest.mark.parametrize("axis",[0,1])
@pytest.mark.parametrize("sign",[-1,1])
@pytest.mark.parametrize("n",[-40,100])
def test_strip_cut_faces_and_closure_match_independent_linear_traction(axis,sign,n):
    # Construct a known full-contact traction from the chosen signed external
    # forces. Uniform dead 20 kPa on 4 m x 2 m, loaded pedestal at center.
    # Pressure line resultant q(t)=P/4 + (m / integral(t^2)) t.
    B,L=(4.,2.) if axis==0 else (2.,4.)
    ped,d=.4,.4
    m=sign*15.
    P=n+160.
    contact=solve_contact(P,m if axis==1 else 0.,m if axis==0 else 0.,B,L)
    assert contact.status=="EQUILIBRIUM"
    p0=P/4.; k=m/(4.**3/12)
    assert p0>2*abs(k)
    # Separate free-body formula: net distributed load has linear intensity;
    # at exposed pedestal faces and stationary shear points integrate
    # its centroid, then add the pedal couple only on the right segment.
    def free_body(t):
        length=t+2.
        up=(p0-2*k-40.+k*length/2.)*length
        # rectangle located length/2 from cut, triangle length/3.
        moment=(p0-2*k-40.)*length**2/2.+k*length**3/6.
        if t>0:
            return up-n,moment-n*t+m
        return up,moment
    cuts=[-2.,-.2,.2,2.]
    # These fixtures' exact shear roots are either at the free boundaries
    # or interior, depending on the signed pedestal force and couple.
    import numpy as np
    for lo,hi,point in [(-2.,-.2,0.),(.2,2.,n)]:
        for u in np.roots([k/2.,p0-2*k-40.,-point]):
            if abs(u.imag)<1e-10 and lo<u.real-2<hi:
                cuts.append(float(u.real)-2.)
    expected=[free_body(c)[1]/2. for c in cuts]
    pos,neg,v,res_f,res_m=_integrate_strip_axis(contact,B,L,axis,[(0.,n,m)],20.,ped,d)
    assert pos==pytest.approx(max(0.,*expected),abs=1e-8)
    assert neg==pytest.approx(max(0.,*(-x for x in expected)),abs=1e-8)
    assert v==pytest.approx(max(abs(free_body(t)[0]) for t in (-2.,-.6,.6,2.))/2.,abs=1e-8)
    assert res_f==pytest.approx(0.,abs=1e-8)
    assert res_m==pytest.approx(0.,abs=1e-8)
    # Same pressure paired with opposite couple must not claim closure.
    bad=_integrate_strip_axis(contact,B,L,axis,[(0.,n,-m)],20.,ped,d)
    assert bad[-2]==pytest.approx(0.,abs=1e-8)
    assert bad[-1]==pytest.approx(-2.*m,abs=1e-8)


@pytest.mark.parametrize("scale",[-1.,1.])
def test_foundation_uses_signed_port_moments_and_horizontal_levers(scale):
    f=FoundationSpec("F","n_column_combined",("S1","S2"), B_m=6.,L_m=3.,h_m=.5,pedestal_h_m=.4,pedestal_m=.4,uls_dead_factor=1.,uls_water_factor=1.)
    s1=SupportAssembly("S1","A",(-1.,0.,0.))
    s2=SupportAssembly("S2","B",(1.,0.,0.))
    v={"Fx_kn":13.*scale,"Fy_kn":100.,"Fz_kn":9.*scale,
       "Mx_knm":3.*scale,"My_knm":0.,"Mz_knm":5.*scale}
    w={k:(100. if k=="Fy_kn" else 0.) for k in v}
    q=_evaluate_general_foundation_rc(f,[s1,s2],{"A":{"ULS_combos":{"U":v}},"B":{"ULS_combos":{"U":w}}},
       {"U":{"D":1.}},{"pad_kn":32.,"pedestal_kn":4.,"soil_kn":0.,"water_uplift_kn":0.},BS)
    eq=q["strip_equilibrium_by_combo"]["U"]
    assert eq["status"]=="PASS"
    assert max(abs(v) for v in eq["moment_residual_knm"].values())<1e-8
    assert max(abs(v) for v in eq["force_residual_kn"].values())<1e-8


@pytest.mark.parametrize("kind",["pedestal_steel","pedestal_rc"])
@pytest.mark.parametrize("code",[BS,EC])
@pytest.mark.parametrize("action",["FZ","MY"])
def test_unspecified_or_unrestrained_transverse_path_is_reference_only(kind,code,action):
    s=SleeperSpec("S",kind,(0.,0.,0.),(4.,0.,0.),section="UB 254x146x37",pedestal_stations_m=(0.,4.),
        concrete_E_mpa=25000.,unit_weight_kn_m3=24.)
    load=InterfaceLoad("L","Vertical and transverse","sleeper","S",(2.,0.,0.),interface_kind="anchor",station_ratio=.5,
        action_reference="target",actions_by_case={"D":{"FY":-30.,action:12.}})
    def run(sl,ld=load):
        return sleeper_screen(sl,[ld],{"U":{"D":1.}},{"S":{"D":1.}},BS_SECTIONS,AnalysisSettings(),
                 include_self_weight=False,code_basis=code)
    for pr in (None,{"axial":"none","torsion":"none","transverse":"none"}):
        result=run(replace(s,pedestal_restraints=pr)); case=result["cases"]["U"]
        assert case["status"]=="NOT_EVALUATED" and case["restraint_equilibrium"]["status"]=="NOT_EVALUATED"
        assert case["lateral_moment_knm"] is None and case["lateral_reactions_kn"] is None and case["lateral_shear_kn"] is None
        assert case["unrestrained_lateral_reference"]["max_abs_moment_knm"]==pytest.approx(12. if action=="FZ" else 6.)
        assert case["left_reaction_kn"]==pytest.approx(15.)
        if kind=="pedestal_steel":
            assert result["steel_design"] is None and "steel_screen" not in case
        else:
            side=case["rc_check"]["faces"]["side_positive"]
            assert side["demand_knm"] is None and side["status"]=="NOT_EVALUATED"
            assert case["rc_check"]["shear_directions"]["lateral"]["status"]=="NOT_EVALUATED"
    good=run(replace(s,pedestal_restraints={"axial":"none","torsion":"none","transverse":"both"}))["cases"]["U"]
    assert good["restraint_equilibrium"]["status"]=="PASS"
    assert good["lateral_moment_knm"]==pytest.approx(12. if action=="FZ" else 6.)
    if kind=="pedestal_steel":
        assert good["steel_screen"]["input_envelope"]["My_knm"]==pytest.approx(good["lateral_moment_knm"])
        vertical=run(s,replace(load,actions_by_case={"D":{"FY":-30.}}))["cases"]["U"]
        assert vertical["steel_screen"]["input_envelope"]["My_knm"]==0.


@pytest.mark.parametrize("case",["D","UNUSED"])
def test_direct_sleeper_rejects_unknown_raw_action_key(case):
    s=SleeperSpec("S","pedestal_steel",(0.,0.,0.),(4.,0.,0.),section="UB 254x146x37",pedestal_stations_m=(0.,4.))
    ld=InterfaceLoad("BAD","Unknown action","sleeper","S",(2.,0.,0.),station_ratio=.5,action_reference="target",
       actions_by_case={"D":{"FY":-30.},case:{"FY":-30.,"FZZ":100.}})
    q=sleeper_screen(s,[ld],{"U":{"D":1.}},{"S":{"D":1.}},BS_SECTIONS,AnalysisSettings())
    assert q["status"]=="NOT_EVALUATED" and "FZZ" in q["reason"] and "BAD" in q["reason"]
    assert "steel_design" not in q and "cases" not in q


@pytest.mark.parametrize("label",["T1","T2","T3"])
def test_packaged_solver_paths(label):
    path,=Path("data/examples").glob(label+"_*.json")
    model=ProjectModel.from_dict(json.loads(path.read_text()))
    r=solve_workbench_v2(model)
    c=r["component_design"]
    assert all(q["status"]=="PASS" for q in r["equilibrium_by_combo"].values())
    if label=="T2":
        combo=c["sleepers"]["SL_PED_STL"]["cases"]
        missing=[q for q in combo.values() if "unrestrained_lateral_reference" in q]
        assert missing and all(q["lateral_moment_knm"] is None and "steel_screen" not in q for q in missing)
    else:
        strips=[f["structural_design"] for f in c["foundations"].values() if "strip_force_residual_kn" in f["structural_design"]]
        assert strips and all(q["strip_moment_residual_knm"]<1e-7 for q in strips)
        assert all(x["status"]=="PASS" for q in strips for x in q["strip_equilibrium_by_combo"].values())
