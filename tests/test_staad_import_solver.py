import json, math
import numpy as np
import pytest
from core.staad_import import parse_staad
from core.staad_import_actions import map_actions
from core.staad_import_solver import solve_source
from core.bentley_benchmark_register import model_download
from core.staad_export import export_staad
from staad_reference_parser import parse_std, solve_parsed

@pytest.mark.parametrize('case_id',[f'B5-{i:02}' for i in range(1,6)])
def test_source_solver_independent_reassembly(case_id):
    model=json.loads(model_download(case_id)['model_json']);opts={'precision':'engineering'}
    if case_id=='B5-01':opts['source_method']='linear_snapshot'
    source=export_staad(model,opts)['std_text'];p=parse_std(source);expected=solve_parsed(p)
    got=solve_source(parse_staad(source))
    for cid in p['combinations']:
        c=str(cid);r=got['results'][c]
        for n,v in r['nodes'].items():
            old=expected.nodes[n]
            np.testing.assert_allclose(v['displacements_m_rad'],[getattr(old,d)[c] for d in ('DX','DY','DZ','RX','RY','RZ')],rtol=1e-8,atol=1e-10)
            np.testing.assert_allclose(v['reactions_kn_knm'],[getattr(old,'Rxn'+d)[c] for d in ('FX','FY','FZ','MX','MY','MZ')],rtol=1e-8,atol=1e-7)
        for m,v in r['member_local_end_actions'].items():
            old=next(iter(expected.members[m].sub_members.values())).f(c).ravel()
            np.testing.assert_allclose(v,old,rtol=1e-8,atol=1e-7)
        assert max(abs(x) for x in r['residual_kn_knm'])<1e-5

CANT='''STAAD SPACE
UNIT METER KN
SET Z UP
SET SHEAR
JOINT COORDINATES
10 0 0 0; 20 2 0 0
MEMBER INCIDENCES
7 10 20
MEMBER PROPERTY
7 PRIS AX 0.01 IX 0.00001 IY 0.00002 IZ 0.00003
CONSTANTS
E 200000000 ALL
POISSON 0.3 ALL
DENSITY 77 ALL
SUPPORTS
10 FIXED
LOAD 1 TITLE tip
JOINT LOAD
20 FZ -5
LOAD 2 TITLE selfweight
SELFWEIGHT Z -1
LOAD 3 TITLE repeat
REPEAT LOAD
1 2 2 3
LOAD COMB 4 TITLE results
1 2 2 3
PERFORM ANALYSIS
FINISH
'''

def test_z_up_tip_repeat_weight_hand_calc():
    got=solve_source(parse_staad(CANT))['results']; E=2e8; I=2e-5; L=2; w=.01*77
    # source Z-up load canonical -Y; local z upright and bending about local y.
    assert got['1']['nodes']['20']['displacements_m_rad'][1]==pytest.approx(-5*L**3/(3*E*I),abs=1e-12)
    assert got['2']['nodes']['20']['displacements_m_rad'][1]==pytest.approx(-w*L**4/(8*E*I),abs=1e-12)
    assert got['3']['kind']=='REPEAT_LOAD' and got['4']['kind']=='RESULT_COMBINATION'
    assert got['3']['nodes']['20']['displacements_m_rad']==pytest.approx(got['4']['nodes']['20']['displacements_m_rad'])
    assert got['3']['applied_kn_knm']==pytest.approx([0,-10-3*w*L,0,0,0,-10*L-3*w*L**2/2])

@pytest.mark.parametrize('change,reason',[
    (lambda s:s.replace('SET SHEAR\n',''),'shear-deformation'),
    (lambda s:s.replace('DENSITY 77 ALL\n',''),'SELFWEIGHT'),
    (lambda s:s.replace('20 FZ -5','20 FZ -5\nMEMBER LOAD\n7 CON PZ -2 1'),'Projected'),
    (lambda s:s.replace('20 FZ -5','20 FZ -5\nMEMBER LOAD\n7 CON GZ -2 3'),'outside member'),
    (lambda s:s.replace('20 FZ -5','20 FZ -5\nMEMBER LOAD\n7 CON GZ -2'),'station must be explicit'),
])
def test_source_solver_holds(change,reason):
    p=parse_staad(change(CANT));d=map_actions(p)
    assert not d['source_elastic_ready']
    assert any(reason in x['reason'] for x in d['holds'])
    with pytest.raises(ValueError):solve_source(p)

def test_signed_trapezoid_zero_net_force_nonzero_moment():
    s=CANT.replace('20 FZ -5','20 FZ 0\nMEMBER LOAD\n7 TRAP GZ -3 3 0 2')
    r=solve_source(parse_staad(s))['results']['1']
    assert r['applied_kn_knm']==pytest.approx([0,0,0,0,0,2])
    assert max(abs(x) for x in r['residual_kn_knm'])<1e-7

