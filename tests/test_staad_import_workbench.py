import hashlib,json,time
import pytest
from core.design_api import design_json
from core.workbench_schema import ProjectModel,validate_draft,validate_solve_ready
from core.staad_import import parse_staad
from core.staad_import_actions import map_actions
from core.staad_import_workbench import stage_workbench
from test_staad_import_solver import CANT

BASIS={'code_basis':'BS5950_BS8110_LEGACY','grade':'S275'}
@pytest.mark.parametrize('cid',[f'B5-{i:02}' for i in range(1,6)])
def test_api_benchmark_and_preview(cid):
    b=json.loads(design_json(json.dumps({'command':'workbench_staad_import_benchmark','case_id':cid})))
    assert hashlib.sha256(b['std_text'].encode()).hexdigest()==b['std_sha256']
    p=json.loads(design_json(json.dumps({'command':'workbench_staad_import_preview','source_text':b['std_text'],'basis':BASIS})))
    assert p['draft_error'] is None
    assert p['source']['source_sha256']==b['std_sha256']
    assert p['mapped']['source_elastic_ready']
    m=ProjectModel.from_dict(p['draft'])
    assert m.metadata['staad_import_draft'] and m.metadata['include_self_weight'] is False
    assert not m.load_combinations
    assert any('UNRESOLVED_STAAD_IMPORT' in v for v in validate_draft(m))
    with pytest.raises(ValueError,match='STAAD imported draft'):validate_solve_ready(m)

def test_source_solve_digest_guard():
    with pytest.raises(ValueError,match='Source digest changed'):
        design_json(json.dumps({'command':'workbench_staad_import_solve','source_text':CANT,'source_sha256':'wrong'}))

def test_repeated_and_result_cases_do_not_become_uls_or_sls():
    m=stage_workbench(parse_staad(CANT),BASIS)
    assert m['metadata']['staad_source_cases']['3']['kind']=='REPEAT_LOAD'
    assert m['metadata']['staad_result_combinations']['4']['kind']=='RESULT_COMBINATION'
    assert m['load_combinations']=={} and not m['metadata']['include_self_weight']
    assert len(m['interface_loads'])==1 and len(m['member_line_loads'])==1

def transport_fixture(n=5000,cases=30,dense=False):
    rows=['STAAD SPACE transport only','UNIT METER KN','SET SHEAR','JOINT COORDINATES']
    rows += [f'{i+1} {i} 0 0' for i in range(n+1)]
    rows += ['MEMBER INCIDENCES']+[f'{i} {i} {i+1}' for i in range(1,n+1)]
    rows += ['MEMBER PROPERTY','ALL PRIS AX 0.01 IX 0.00001 IY 0.00002 IZ 0.00003',
             'CONSTANTS','E 200000000 ALL','POISSON 0.3 ALL','SUPPORTS','1 FIXED']
    for i in range(1,cases+1):
        rows += [f'LOAD {i} TITLE transport case {i}','MEMBER LOAD',f'{"ALL" if dense else str(i)} UNI GY {-i}']
    return '\n'.join(rows+['PERFORM ANALYSIS','FINISH',''])

def test_5000member_30case_transport():
    text=transport_fixture();p=parse_staad(text);m=stage_workbench(p,BASIS)
    assert len(m['members'])==5000 and len(m['joint_ports'])==5001
    assert len(m['member_line_loads'])==30
    assert len(m['metadata']['staad_source_cases'])==30
    assert all(row['id']==f'STAAD-M{i}' for i,row in enumerate(m['members'],1))
    assert m['metadata']['staad_import_draft']
    assert all('members' not in rec for row in m['metadata']['staad_source_mechanics'].values() for rec in row['constants'].values())

