import pytest,math
from Pynite import FEModel3D
from core.member_diagram_fields import recover_member_diagram_fields,poly_value
from core.member_line_load import LineIntensity

def frame():
    fe=FEModel3D();fe.add_node("A",0,0,0);fe.add_node("B",4,0,0)
    fe.add_material("S",210e6,80e6,.3,77);fe.add_section("R",.01,1e-4,1e-4,1e-5)
    fe.add_member("M","A","B","S","R");fe.def_support("A",True,True,True,True,True,True)
    fe.add_load_combo("U",{"D":1});return fe

def test_point_load_cubic_displacement_and_exact_jump():
    fe=frame();fe.add_member_pt_load("M","Fy",-8,1.5,"D");fe.analyze_linear()
    out=recover_member_diagram_fields(fe.members["M"],"U");assert out["status"]=="CONTINUOUS_LINEAR",out
    left,right=out["segments"];assert left["x1_m"]==right["x0_m"]==1.5
    assert abs(poly_value(left["f"][1],1)-poly_value(right["f"][1],0))==pytest.approx(8.)
    assert poly_value(left["f"][4],1)==pytest.approx(poly_value(right["f"][4],0),abs=1e-9)
    assert len(left["d"][1])==4
    # Independent slope/deflection of cantilever under eccentric point load.
    EI=210e6*1e-4
    for t in (.13,.53,.91):
        x=1.5*t;assert poly_value(left["d"][1],t)==pytest.approx(-8*x*x*(3*1.5-x)/(6*EI)*1000,abs=1e-10)

@pytest.mark.parametrize("wa,wb,degree",[(-4.,-4.,4),(-2.,-6.,5),(-4.,4.,5)])
def test_full_native_distributed_polynomials_against_integrals(wa,wb,degree):
    fe=frame();LineIntensity(0,1,(0,wa,0),(0,wb,0),"global").apply_to_pynite(fe,"M","D");fe.analyze_linear()
    out=recover_member_diagram_fields(fe.members["M"],"U");assert out["status"]=="CONTINUOUS_LINEAR",out
    seg=out["segments"][0];assert len(seg["d"][1])==degree+1
    for t in (.13,.47,.83):
        x=4*t;w=wa+(wb-wa)*t;l=4-x
        # Remaining-area and moment about cut; signed convention preserved separately.
        F=l*(w+wb)/2;M=l*l*(w+2*wb)/6
        assert abs(poly_value(seg["f"][1],t))==pytest.approx(abs(F),abs=1e-9)
        assert abs(poly_value(seg["f"][4],t))==pytest.approx(abs(M),abs=1e-9)
    assert poly_value(seg["d"][1],1)==pytest.approx(fe.nodes["B"].DY["U"]*1000,abs=1e-9)
    rotated=recover_member_diagram_fields(fe.members["M"],"U",True)["segments"][0]
    assert rotated["f"][5]==[-v for v in seg["f"][4]]

def test_unqualified_second_order_refuses_linear_field():
    fe=frame();fe.add_member_pt_load("M","Fy",-8,1.5,"D");fe.analyze_linear();fe.solution="P-Delta"
    r=recover_member_diagram_fields(fe.members["M"],"U");assert r["status"]=="NOT_EVALUATED" and not r["segments"]

def test_actual_workbench_named_fields_match_original_signed_cuts_and_end_translation():
    import json
    from pathlib import Path
    from core.solve_api import solve_json
    m=json.loads((Path(__file__).parent/"fixtures/audit-a1-mixed-span.json").read_text())
    r=json.loads(solve_json(json.dumps(m)))["result"]
    d=r["member_diagram_fields"]
    assert set(d["members"])==set(r["members"])
    for mid,combos in d["members"].items():
        assert set(combos)==set(r["combination_factors"]["ULS"])|set(r["combination_factors"]["SLS"])
        for name,field in combos.items():
            assert field["status"]=="CONTINUOUS_LINEAR",field
            if name not in r["combination_factors"]["ULS"]:continue
            for cut in r["members"][mid]["combo_forces"][name]["signed_station_actions"]:
                x=cut["x_m"];ss=field["segments"];seg=next((s for s in ss if s["x0_m"]<=x<s["x1_m"]),ss[-1])
                t=(x-seg["x0_m"])/(seg["x1_m"]-seg["x0_m"])
                for key,c in zip(d["components"],seg["f"]):assert poly_value(c,t)==pytest.approx(cut["section"][key],abs=1e-8)

def test_loadable_example_three_independent_end_deflections_and_signed_shear_jump():
    import json
    from pathlib import Path
    from core.solve_api import solve_json
    r=json.loads(solve_json((Path(__file__).parents[1]/"data/examples/AUDIT_A5_native_member_diagrams.json").read_text()))["result"]
    m=r["member_diagram_fields"]["members"]["M"];EI=205e6*4.73e-6;L=2.;a=.75
    expected={"POINT":-8*a*a*(3*L-a)/(6*EI)*1000,"UDL":-4*L**4/(8*EI)*1000,"TRAP":(-2*L**4/8-22*L**5/120)/EI*1000}
    for case,target in expected.items():
        f=m["SLS_"+case];assert f["status"]=="CONTINUOUS_LINEAR"
        assert poly_value(f["segments"][-1]["d"][1],1)==pytest.approx(target,abs=1e-9)
        assert r["equilibrium_by_combo"]["ULS_"+case]["status"]==r["equilibrium_by_combo"]["SLS_"+case]["status"]=="PASS"
    p=m["ULS_POINT"]["segments"];assert p[0]["x1_m"]==p[1]["x0_m"]==.75
    assert poly_value(p[0]["f"][1],1)==pytest.approx(8.) and poly_value(p[1]["f"][1],0)==pytest.approx(0.)
    assert poly_value(p[0]["f"][4],1)==pytest.approx(poly_value(p[1]["f"][4],0),abs=1e-9)

def test_large_model_recovery_budget_does_not_limit_actual_solver_or_guess_fields():
    from core.member_diagram_fields import plan_diagram_recovery
    ids=[f"M{i}" for i in range(5000)]
    chosen,coverage=plan_diagram_recovery(ids,30,None)
    assert chosen==set() and coverage["policy"]=="SELECTED_ONLY_LARGE_MODEL"
    chosen,coverage=plan_diagram_recovery(ids,30,["M4000"])
    assert chosen=={"M4000"} and coverage["model_members"]==5000
    with pytest.raises(ValueError):plan_diagram_recovery(ids,30,["MISSING"])
    small,coverage=plan_diagram_recovery(ids[:1666],4,None);assert len(small)==1666 and coverage["policy"]=="ALL_WITHIN_BUDGET"

def test_explicit_selected_member_budget_preserves_full_actual_mechanics(monkeypatch):
    import json,copy
    from pathlib import Path
    import core.member_diagram_fields as f
    from core.solve_api import solve_json
    m=json.loads((Path(__file__).parent/"fixtures/audit-a1-mixed-span.json").read_text())
    full=json.loads(solve_json(json.dumps(m)))
    monkeypatch.setattr(f,"MAX_AUTO_MEMBER_CASES",1)
    bounded=json.loads(solve_json(json.dumps({**m,"diagram_member_ids":["ARM"]})))
    assert full["input_sha256"]==bounded["input_sha256"]
    fr,br=copy.deepcopy(full["result"]),copy.deepcopy(bounded["result"])
    a,b=fr.pop("member_diagram_fields"),br.pop("member_diagram_fields")
    assert set(b["members"])=={"ARM"} and b["members"]["ARM"]==a["members"]["ARM"]
    assert b["coverage"]["policy"]=="SELECTED_ONLY_LARGE_MODEL"
    for r in (fr,br):r.pop("phase_timings_ms",None);r.pop("stiffness_cache_hit",None)
    for k in ("members","member_local_end_actions","node_displacements_all","reactions","component_design","steel_design","equilibrium_by_combo"):assert fr[k]==br[k]
