"""Boundary and actual same-engine reassembly checks for STAAD export candidate."""
import copy,hashlib,json,subprocess
from pathlib import Path
import pytest
import numpy as np
from core.staad_export import export_staad
from core.solve_api import solve_json
from core.design_api import design_json
from staad_reference_parser import parse_std,compare_parsed
ROOT=Path(__file__).resolve().parents[1]

def t1():return json.loads((ROOT/"data/examples/T1_2Tier_Rack_BS5950.json").read_text())
def test_exact_t1_export_and_independent_reassembly():
    m=t1();before=copy.deepcopy(m);a=export_staad(m);assert a==export_staad(m) and m==before
    assert a["mapping"]["std_sha256"]==hashlib.sha256(a["std_text"].encode("ascii")).hexdigest()
    assert a["mapping"]["status"]=="LINEAR_FRAME_INPUT_CANDIDATE"
    assert a["mapping"]["external_validation"]=="STAAD_PRO_NOT_RUN"
    assert json.loads(design_json(json.dumps({"command":"workbench_staad_export","workbench":m})))==a
    result=json.loads(solve_json(json.dumps(m)))
    receipt=compare_parsed(a,result)
    assert receipt["scalar_comparisons"]["member_end_actions"]>1500

def test_standalone_external_and_wind_seismic_full_signed_actions():
    m=json.loads(subprocess.check_output(["node",str(ROOT/"tests/fixtures/external-environmental-ws04.mjs")],cwd=ROOT,text=True))["model"]
    a=export_staad(m);p=parse_std(a["std_text"])
    assert any(k=="CMOM" for c in p["primary"].values() for _,k,*_ in c["member"])
    assert {"FX","FY","FZ","MX","MY","MZ"} <= {k for r in a["mapping"]["source_actions"] for k,v in r["transported_global"].items() if v!=0}
    result=json.loads(solve_json(json.dumps(m)));receipt=compare_parsed(a,result)
    assert receipt["scalar_comparisons"]["reactions"]==24
    bad=copy.deepcopy(m);bad["metadata"]["environmental_external_receipts"][0]["original_source"]["sha256"]="0"*64
    with pytest.raises(ValueError,match="HOLD"):export_staad(bad)

def test_configurable_snapshots_and_geometry_only_no_source_mutation():
    m=t1();m["metadata"]["analysis_method"]="p_delta"
    s=m["supports"][0];s["restraint_6dof"][0]=False;s["spring_stiffness_6dof"]={"DX":1234};s["spring_directions"]={"DX":"+"}
    before=copy.deepcopy(m);a=export_staad(m,{"scope":"frame","source_method":"linear_snapshot","unilateral":"bilateral_snapshot","print_results":False})
    assert m==before and a["mapping"]["status"]=="CONFIGURED_LINEAR_SNAPSHOT_NOT_EQUIVALENCE"
    assert not a["mapping"]["reconciliation"]["comparison_eligible"]
    assert any("LINEAR_SNAPSHOT" in x for x in a["mapping"]["configuration_differences"])
    assert any("BILATERAL_SPRING" in x for x in a["mapping"]["configuration_differences"])
    assert "KFX 1234" in a["std_text"] and "PRINT MEMBER FORCES" not in a["std_text"]
    g=export_staad(m,{"scope":"geometry"})
    assert not parse_std(g["std_text"])["analysis"] and "KFX 1234" not in g["std_text"]
    assert not g["mapping"]["primary_cases"] and not g["mapping"]["combinations"]
    assert g["mapping"]["status"]=="GEOMETRY_ONLY_NOT_ANALYSIS_INPUT"
    assert g["mapping"]["supports"][0]["omitted_directional_springs"]==["DX"]
    with pytest.raises(ValueError,match="Linear snapshot"):export_staad(m)  # explicitly chosen strict native mode, not UI default

def test_geometry_draft_and_explicit_engineering_precision_scope():
    m=t1();m["supports"]=[];m["foundations"]=[]
    a=export_staad(m,{"scope":"geometry","precision":"engineering"})
    assert len(parse_std(a["std_text"])["nodes"])>0 and not parse_std(a["std_text"])["supports"]
    assert a["mapping"]["omitted"]["all_loads_and_combinations"] and not a["mapping"]["reconciliation"]["comparison_eligible"]
    assert "UNRESOLVED_BOUNDARY_SUPPORTS" in " ".join(a["mapping"]["warnings"])

def test_no_silent_code_inference_or_command_injection():
    m=t1();m["project_id"]="unsafe; FINISH\n LOAD 1234";m["load_combinations"]={"ULS":{"USER; FINISH\n":{"D":1}},"SLS":{"SERVICE":{"D":1}}}
    a=export_staad(m);assert "unsafe" not in a["std_text"] and "USER;" not in a["std_text"] and a["std_text"].splitlines().count("FINISH")==1
    assert a["mapping"]["source_project_id"]==m["project_id"] and a["mapping"]["combinations"][0]["source_name"]=="USER; FINISH\n"

def test_oblique_rotated_member_bilateral_spring_hydro_gravity_and_marker():
    m=t1();m["project_id"]="OBLIQUE-HYDRO";m["metadata"]={"include_self_weight":True};m["array_defs"]=[];m["array_instances"]=[];m["foundations"]=[];m["sleepers"]=[]
    a=[0.,0.,0.];b=[2.,3.,-1.];point=[v*.37 for v in b]
    m["joint_ports"]=[{"id":n,"xyz_m":x,"connection_kind":"rigid","releases_6dof":[False]*6,"eccentric_offset_xyz_m":[0,0,0]} for n,x in [("N0",a),("N1",b),("MARKER",b)]]
    m["members"]=[{"id":"M","ni_port":"N0","nj_port":"N1","xi_m":a[0],"yi_m":a[1],"zi_m":a[2],"xj_m":b[0],"yj_m":b[1],"zj_m":b[2],
                   "section":"UB 254x146x31","role":"beam","rotation_deg":37.5,"rotated_90":True,"pinned":False,"releases_i":[False]*6,"releases_j":[False]*6,"is_cantilever":True}]
    m["supports"]=[{"id":"S0","port_id":"N0","xyz_m":a,"orientation":"floor_post","restraint_6dof":[True]*6},
                   {"id":"S1","port_id":"N1","xyz_m":b,"orientation":"floor_post","restraint_6dof":[False]*6,"spring_stiffness_6dof":{"DX":1000.0},"spring_directions":{}}]
    m["interface_loads"]=[{"id":"L1","label":"Synthetic eccentric","target_type":"member","target_id":"M","xyz_m":point,"station_ratio":.37,"interface_kind":"anchor","action_reference":"interface","eccentricity_xyz_m":[.1,-.2,.3],"actions_by_case":{"D":{"FX":3,"FY":-2,"FZ":1,"MX":.2,"MY":-.4,"MZ":.6},"H":{"FY":-5}}}]
    m["load_combinations"]={"ULS":{"U_D":{"D":1.2},"U_H":{"H":1.1}},"SLS":{"S_D":{"D":1},"S_H":{"H":1}}}
    out=export_staad(m);p=parse_std(out["std_text"]);assert len(p["nodes"])==2 and out["mapping"]["omitted"]["inactive_ports"]==["MARKER"]
    assert p["supports"][2][1]=={"DX":1000.}
    assert p["beta"][1]==37.5
    assert len(out["mapping"]["self_weight"])==2 and all(x["type"]=="member_uniform" for x in out["mapping"]["self_weight"])
    source=out["mapping"]["source_actions"][0];np.testing.assert_allclose([source["transported_global"][k] for k in ("MX","MY","MZ")],
             np.array([.2,-.4,.6])+np.cross([.1,-.2,.3],[3,-2,1]),atol=1e-12)
    r=json.loads(solve_json(json.dumps(m)));assert compare_parsed(out,r)["scalar_comparisons"]["member_end_actions"]==48


def test_rotational_spring_per_degree_conversion_and_order_all_axes():
    from test_workbench_shear_frame import model
    import math
    m=json.loads(json.dumps(model(L=2,P=10,spring=100)))
    s=m["supports"][1];s["spring_stiffness_6dof"]={"DX":200.,"DY":100.,"RX":53.,"RY":127.,"RZ":200.}
    s["restraint_6dof"]=[False,False,True,False,False,False]
    # Leave FZ unconstrained but no spring, plus mixed spring orders.
    s["restraint_6dof"][2]=False
    before=copy.deepcopy(m);a=export_staad(m);p=parse_std(a["std_text"])
    expected={"DX":200.,"DY":100.,"RX":53*math.pi/180,"RY":127*math.pi/180,"RZ":200*math.pi/180}
    assert p["supports"][2][1]==pytest.approx(expected,rel=1e-14)
    assert a["mapping"]["supports"][1]["emitted_springs"]==pytest.approx(expected)
    assert a["mapping"]["supports"][1]["spring_units"]["RX"]["staad_unit"]=="kNm/degree"
    assert "2 FIXED BUT FZ KFX" in a["std_text"]
    assert m==before
    result=json.loads(solve_json(json.dumps(m)))
    assert compare_parsed(a,result)["scalar_comparisons"]["displacements"]>0

def test_rotational_directional_geometry_and_snapshot_conversion():
    from test_workbench_shear_frame import model
    m=json.loads(json.dumps(model(spring=1)))
    s=m["supports"][1];s["spring_stiffness_6dof"]={"DY":100.,"RZ":200.};s["spring_directions"]={"RZ":"+"}
    g=export_staad(m,{"scope":"geometry"})
    assert "KMZ" not in g["std_text"]
    assert g["mapping"]["supports"][1]["omitted_directional_springs"]==["RZ"]
    r=export_staad(m,{"unilateral":"bilateral_snapshot"})
    assert parse_std(r["std_text"])["supports"][2][1]["RZ"]==pytest.approx(200*np.pi/180)
    assert r["mapping"]["status"]=="CONFIGURED_LINEAR_SNAPSHOT_NOT_EQUIVALENCE"
