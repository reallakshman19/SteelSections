"""Actual native H1 interpolation falsifier and conservative rational enclosure."""
from pathlib import Path
import json,math,copy
import pytest
from core.solve_api import solve_json
from core.workbench_schema import ProjectModel
from core.us_h_binding import prepare_h_binding
from core.us_interaction import h1_interaction
BASE=Path(__file__).parent/"fixtures"
def load(name):return json.loads((BASE/name).read_text())
def solve(raw):return json.loads(solve_json(json.dumps(raw)))

def test_analytic_inter_quarter_failure_and_conservative_native_bound():
    raw=load("us-h1-interior-maximum.json");r=solve(raw);case=r["result"]["members"]["M"]["combo_forces"]["LTB-ULS"];row=r["result"]["steel_design"]["members"]["M"]["case_checks"]["LTB-ULS"]
    b=raw["design_opts"]["us_h_bindings"]["M"]["LTB-ULS"];cap=b["major_available_knm"]
    # Independent statics: uniform w, pinned beam and end moment +.2wL²
    # -> critical x=.7L, Mmax=.245wL², five-quarter max=.24375wL².
    L=raw["members"][0]["xj_m"];w=raw["custom_sections"][0]["mass_kg_m"]*raw["analysis"]["gravity_m_s2"]*raw["load_combinations"]["ULS"]["LTB-ULS"]["D"]/1000
    exact=.245*w*L*L/cap
    old=max(abs(x["section"]["M_major_knm"])/cap for x in case["h1_concurrent_sample_actions"])
    assert old==pytest.approx(.24375/.2444) and old<1<exact
    q=row["continuous_enclosure"]
    assert q["lower_bound_ur"]<=exact<=q["upper_bound_ur"] and q["lower_bound_ur"]>1
    assert q["absolute_gap"]<.006 and row["Status"]=="FAIL" and row["Gov. station_m"]/L==pytest.approx(.7,abs=.002)
    receipt=next(x for x in r["clause_registry"]["receipts"] if x["check_id"]=="US.H1")
    assert receipt["status"]=="FAIL" and receipt["utilization"]==row["Gov. UR"]
    assert all(v["status"]=="PASS" for v in r["result"]["equilibrium_by_combo"].values())

@pytest.mark.parametrize("rotated",[False,True])
def test_native_rational_nonzero_axial_biaxial_dense_independent(monkeypatch,rotated):
    import core.us_h1_bounds as enclosure
    original=enclosure.recover_h1_enclosure
    witnesses=[]
    def independent(member,combo,rot,b):
        c=original(member,combo,rot,b)
        dense=[]
        for j in range(2001):
            x=member.L()*j/2000;n=float(member.axial(x,combo));mz=float(member.moment("Mz",x,combo));my=float(member.moment("My",x,combo));ma,mi=(my,-mz) if rot else (mz,my)
            q=h1_interaction(axial_kn=abs(n),m_major_knm=ma,m_minor_knm=mi,axial_available_kn=b["axial_compression_kn"] if n>=0 else b["axial_tension_kn"],major_available_knm=b["major_available_knm"],minor_available_knm=b["minor_available_knm"],axial_kind="compression" if n>=0 else "tension",method="LRFD",confirmed=True)
            dense.append(q["ur"])
        assert max(dense)<=c["upper_bound_ur"]+1e-10
        assert c["lower_bound_ur"]>=max(dense)-.005
        witnesses.append((max(dense),c["lower_bound_ur"],c["upper_bound_ur"]))
        return c
    monkeypatch.setattr(enclosure,"recover_h1_enclosure",independent)
    raw=load("us-member-f3-control.json");raw["metadata"]["analysis_method"]="p_delta";raw["members"][0]["rotated_90"]=rotated
    raw["interface_loads"][0]["actions_by_case"]={"L":{"FX":-80,"MY":15,"MZ":25,"FY":-8,"FZ":10}}
    mid=copy.deepcopy(raw["interface_loads"][0]);mid.update(id="MID",target_type="member",target_id="M",xyz_m=[.8,0,0],station_ratio=.4,actions_by_case={"L":{"FX":60,"FZ":-5}})
    raw["interface_loads"].append(mid)
    b=prepare_h_binding(ProjectModel.from_dict(raw),"M","G2-ULS",axial_compression_kn=200,axial_tension_kn=100,major_available_knm=70,minor_available_knm=50,section_reference="TEST source geometry",capacity_reference="TEST only positive capacities",chapter_c_reference="TEST PDelta transport only",confirmed=True)
    raw["design_opts"]["us_h_bindings"]={"M":{"G2-ULS":b}}
    r=solve(raw);assert witnesses
    a=r["result"]["steel_design"]["members"]["M"]["case_checks"]["G2-ULS"]["continuous_enclosure"]
    assert a["status"] in ("ENCLOSED","ENCLOSED_WIDE") and a["native_intervals"]>=2
    assert a["upper_bound_ur"]>=a["lower_bound_ur"]
    assert r["clause_registry"]["coverage_complete"] is False
