"""Independent static inertia witnesses, no dynamic/standard qualification."""
import copy,json,subprocess,math
from pathlib import Path
import pytest
from core.bs_sections import BS_SECTIONS
from core.environmental_seismic_contract import environmental_seismic_errors
ROOT=Path(__file__).resolve().parents[1]
@pytest.fixture(scope="module")
def seismic_cases():
    return json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/seismic_ws03_fixtures.mjs")],cwd=ROOT,text=True))

def test_mass_and_signed_inertia_independent_contract(seismic_cases):
    mass=BS_SECTIONS["CHS 168.3x6.3"].mass_kg_m*3
    Fx=mass*.2*9.81/1000
    for i,c in enumerate(seismic_cases):
        assert not environmental_seismic_errors(c["model"])
        r=c["plan"]
        if i<3:
            s=-1 if i==2 else 1
            assert r["mass_register"]["total_mass_kg"]==pytest.approx(mass)
            assert r["total_force_kN"]==pytest.approx([s*Fx,0,0])
            assert r["total_moment_origin_kNm"]==pytest.approx([0,0,-s*Fx*1.5])
        elif i==3:
            assert r["mass_register"]["total_mass_kg"]==pytest.approx(200)
            assert r["total_force_kN"]==pytest.approx([.3924,0,0])
            assert r["total_moment_origin_kNm"]==pytest.approx([0,.0981,-.5886])
        elif i==4:
            assert r["total_force_kN"]==pytest.approx([0,Fx,0])
            assert r["total_moment_origin_kNm"]==pytest.approx([0,0,0])
        else:
            assert r["total_force_kN"]==pytest.approx([0,0,mass*2/1000])
            assert r["total_moment_origin_kNm"]==pytest.approx([mass*2/1000*1.5,0,0])

def test_native_independent_mass_and_action_tamper_refusals(seismic_cases):
    base=seismic_cases[0]["model"]
    for edit in [
        lambda m:m["analysis"].update(gravity_m_s2=12),
        lambda m:m["metadata"]["environmental_load_basis"]["seismic"].update(value=.3),
        lambda m:m["members"][0].update(yj_m=4),
        lambda m:m["metadata"].pop("environmental_seismic_receipts"),
        lambda m:m["interface_loads"].append(copy.deepcopy(m["interface_loads"][0])),
        lambda m:m["interface_loads"][0]["actions_by_case"]["ENVS_Q"].update(FX=0),
        lambda m:m["metadata"]["environmental_seismic_receipts"][0]["mass_register"]["sources"][0]["section"].update(mass_kg_m=100),
        lambda m:m["metadata"]["environmental_seismic_receipts"][0]["mass_register"].update(total_mass_kg=100),
        lambda m:m["load_combinations"]["ULS"]["U_Q"].update(ENVW_W=1),
        lambda m:m["load_combinations"]["ULS"]["U_Q"].update(PCD_Test=1),
        lambda m:m["load_combinations"]["SLS"].clear(),
    ]:
        m=copy.deepcopy(base);edit(m);assert environmental_seismic_errors(m)
    point=copy.deepcopy(seismic_cases[3]["model"]);r=point["metadata"]["environmental_seismic_receipts"][0]
    r["mass_register"]["sources"][0]["offset_xyz_m"][2]=.5
    assert environmental_seismic_errors(point)

def test_real_solver_equilibrium_and_closed_form_inertia(seismic_cases):
    from core.solve_api import solve_json
    sec=BS_SECTIONS["CHS 168.3x6.3"];E=205e6;L=3;f=sec.mass_kg_m*L*.2*9.81/1000
    for i,c in enumerate(seismic_cases):
        m=c["model"];out=json.loads(solve_json(json.dumps(m)))["result"];reaction=out["reactions"]["N0"]["SLS_combos"]["S_Q"];tip=out["node_displacements_all"]["S_Q"][c["tip"]]
        assert out["environmental_assessment"]["status"]=="PROJECT_INPUT_STATIC_SEISMIC_SCREENING_ONLY"
        assert out["analysis_status"] in ("REVIEW","FAIL","NOT_EVALUATED")
        assert all(r["status"]=="PASS" for r in out["equilibrium_by_combo"].values())
        if i<3:
            s=-1 if i==2 else 1
            assert reaction["Fx_kn"]==pytest.approx(-s*f,rel=1e-8)
            assert reaction["Mz_knm"]==pytest.approx(s*f*L/2,rel=1e-8)
            assert tip[0]==pytest.approx(s*f*L**3/(8*E*sec.Ixx),rel=1e-7)
        elif i==3:
            F=.3924;a=1.5;torque=F*.25;G=E/(2*(1+m["analysis"]["poisson_ratio"]))
            assert reaction["Fx_kn"]==pytest.approx(-F,rel=1e-8)
            assert reaction["Mz_knm"]==pytest.approx(F*a,rel=1e-8)
            assert reaction["My_knm"]==pytest.approx(-torque,rel=1e-8)
            assert tip[0]==pytest.approx(F*a*a*(3*L-a)/(6*E*sec.Ixx),rel=1e-7)
            assert tip[4]==pytest.approx(torque*a/(G*sec.J),rel=1e-7)
        elif i==4:
            assert reaction["Fy_kn"]==pytest.approx(-f,rel=1e-8)
            assert tip[1]==pytest.approx(f*L/(2*E*sec.A),rel=1e-7)
        else:
            F=sec.mass_kg_m*L*2/1000
            assert reaction["Fz_kn"]==pytest.approx(-F,rel=1e-8)
            assert reaction["Mx_knm"]==pytest.approx(-F*L/2,rel=1e-8)
            assert tip[2]==pytest.approx(F*L**3/(8*E*sec.Iyy),rel=1e-7)

def test_direct_raw_and_typed_solver_custody(seismic_cases):
    from core.workbench_schema import ProjectModel
    from core.workbench_solver import solve_workbench_v2
    from core.solve_api import solve_json
    m=copy.deepcopy(seismic_cases[0]["model"]);m["interface_loads"][0]["actions_by_case"]["ENVS_Q"]["FX"]=999
    with pytest.raises(ValueError,match="Environmental seismic HOLD"):ProjectModel.from_dict(m)
    m=copy.deepcopy(seismic_cases[0]["model"]);m["load_combinations"]=None
    with pytest.raises(ValueError,match="Environmental seismic HOLD"):solve_workbench_v2(ProjectModel.from_dict(m))
    with pytest.raises(ValueError,match="Environmental seismic HOLD"):solve_json(json.dumps({"schema":"steel-sections/workbench-v2","model":seismic_cases[0]["model"],"analysis_method":"p_delta"}))

def test_distinct_wind_and_seismic_report_and_combination_refusal():
    from core.solve_api import solve_json
    script="""import {seismicFixture} from './tests/fixtures/seismic_ws03_fixtures.mjs';
import {CATALOG} from './tests/fixtures/wind_ws02_fixtures.mjs';
import {recordEnvironmentalBasis} from './web/environmental-code-profile.mjs';
import {planProjectWind,applyProjectWind} from './web/environmental-wind.mjs';
import {planProjectSeismic,applyProjectSeismic} from './web/environmental-seismic.mjs';
const s=seismicFixture(),b=s.base.metadata.environmental_load_basis;
const base=recordEnvironmentalBasis(s.base,{...b,wind:{mode:'APPROVED_INPUT',value:1.25,unit:'kPa',load_level:'CHARACTERISTIC',source_ref:'Synthetic wind'}},{confirmed:true});
const wind=applyProjectWind(base,planProjectWind(base,{batchId:'W',memberIds:['M0'],sectionRows:CATALOG,azimuthDeg:0,forceCoefficient:1.2,exposureMultiplier:1,shieldingMultiplier:1,panelCount:4,sideOnlyConfirmed:true,reviewNote:'Reviewed side wind'}),{confirmed:true});
const both=applyProjectSeismic(wind,planProjectSeismic(wind,{batchId:'Q',register:s.register,direction:'+X',axisSource:'Synthetic +X',panelCount:4,reviewNote:'Static witness',confirmedStatic:true}),{confirmed:true});
both.load_combinations={ULS:{UW:{ENVW_W:1},UQ:{ENVS_Q:1}},SLS:{SW:{ENVW_W:1},SQ:{ENVS_Q:1}}};console.log(JSON.stringify(both));"""
    model=json.loads(subprocess.check_output(["node","--input-type=module","-e",script],cwd=ROOT,text=True))
    r=json.loads(solve_json(json.dumps(model)))["result"]
    assert r["environmental_assessment"]["status"]=="PROJECT_INPUT_WIND_AND_STATIC_SEISMIC_SCREENING_ONLY"
    assert set(r["environmental_assessment"]["cases"])=={"ENVS_Q","ENVW_W"}
    assert all(x["status"]=="PASS" for x in r["equilibrium_by_combo"].values())
    model["load_combinations"]["ULS"]["UQ"]["ENVW_W"]=1
    with pytest.raises(ValueError,match="Environmental seismic HOLD"):solve_json(json.dumps(model))
