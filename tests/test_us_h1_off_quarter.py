"""Independent equilibrium fixture; actual native solve, no capacity qualification."""
import json,math
from pathlib import Path
from core.workbench_schema import ProjectModel
from core.us_h_binding import prepare_h_binding
from core.solve_api import solve_json

def test_off_quarter_load_seat_h1_known_failure():
    raw=json.loads((Path(__file__).parent/'fixtures/us-h1-off-quarter-control.json').read_text())
    model=ProjectModel.from_dict(raw)
    b=prepare_h_binding(model,'M','US-ULS',axial_compression_kn=1000,axial_tension_kn=1000,
                        major_available_knm=135,minor_available_knm=100,section_reference='TEST ONLY',
                        capacity_reference='TEST ONLY',chapter_c_reference='TEST ONLY',confirmed=True)
    raw['design_opts']['us_h_bindings']={'M':{'US-ULS':b}}
    r=json.loads(solve_json(json.dumps(raw)))['result']
    c=r['members']['M']['combo_forces']['US-ULS']
    quarter=c['signed_station_actions'];cuts=c['h1_concurrent_sample_actions']
    assert [s['x_m'] for s in quarter]==[0,2,4,6,8]
    assert math.isclose(max(abs(s['section']['M_major_knm']) for s in quarter),120,abs_tol=1e-5)
    seat=[s for s in cuts if math.isclose(s['x_m'],3,abs_tol=1e-9)]
    assert {s['sample_side'] for s in seat}=={'left','right'}
    assert all(math.isclose(abs(s['section']['M_major_knm']),150,abs_tol=1e-5) for s in seat)
    assert math.isclose(abs(seat[0]['section']['Vy_kn']-seat[1]['section']['Vy_kn']),80,abs_tol=1e-5)
    for node,v in [('A',50),('B',30)]:
        assert math.isclose(r['reactions'][node]['ULS_combos']['US-ULS']['Fy_kn'],v,abs_tol=1e-5)
    h=r['steel_design']['members']['M']
    assert h['Status']=='FAIL' and h['Gov. UR is lower bound'] and not h['engineering_qualified']
    assert math.isclose(h['Gov. UR'],150/135,abs_tol=1e-6)
    assert math.isclose(h['case_checks']['US-ULS']['Gov. station_m'],3,abs_tol=1e-9)
