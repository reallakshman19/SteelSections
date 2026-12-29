"""SI-01: source custody and independent comparator for existing public decks."""
from __future__ import annotations
import hashlib,json,math
import pytest
from core.staad_import import parse_staad, statements, SourceError, expand_ids
from core.bentley_benchmark_register import model_download
from core.staad_export import export_staad
from staad_reference_parser import parse_std

@pytest.mark.parametrize('case_id',[f'B5-{i:02}' for i in range(1,6)])
def test_existing_bentley_export_roundtrip_ir(case_id):
    model=json.loads(model_download(case_id)['model_json'])
    opts={'precision':'engineering'}
    if case_id=='B5-01':opts['source_method']='linear_snapshot'
    text=export_staad(model,opts)['std_text']; old=parse_std(text);new=parse_staad(text)
    assert new['source_sha256']==hashlib.sha256(text.encode()).hexdigest()
    assert new['parse_status']=='PARSED' and not new['issues'] and not new['solve_ready']
    assert {i:x['xyz_source_m'] for i,x in new['nodes'].items()}==old['nodes']
    assert {i:(x['i'],x['j']) for i,x in new['members'].items()}==old['members']
    assert {i:x['properties_si'] for i,x in new['properties'].items()}==old['properties']
    assert {i:x['factors'] for i,x in new['combinations'].items()}==old['combinations']
    assert set(new['load_cases'])==set(old['primary'])
    assert sum(new['coverage'].values())==len(new['records'])
    assert all(r['line_start']<=r['line_end'] for r in new['records'])
    for i,sp in old['supports'].items():
        n=new['supports'][i];assert n['fixed']==sp[0]
        for d,k in sp[1].items():
            a={'DX':'FX','DY':'FY','DZ':'FZ','RX':'MX','RY':'MY','RZ':'MZ'}[d]
            assert n['springs_kn_m_or_knm_rad'][a]==pytest.approx(k*(180/math.pi if d.startswith('R') else 1))

SOURCE='''STAAD SPACE Test's model
* comment
UNIT MM N
SET Z UP
JOINT COORDINATES
1 0 0 0; 5 2000 0 0
9 2000 0 1000
MEMBER INCIDENCES
7 1 5; 11 5 9
START GROUP DEFINITION
MEMBER
_STEEL 7 TO 11 BY 4
END GROUP DEFINITION
MEMBER PROPERTY
_STEEL PRIS AX 1000 IX 1000000 IY 2000000 IZ 3000000
UNIT METER KN
CONSTANTS
E 200000000 MEMBER 7 -
11
POISSON 0.3 ALL
BETA 90 MEMBER 11
MEMBER RELEASE
11 END MZ
SUPPORTS
1 FIXED
5 FIXED BUT FY KMZ 2
LOAD 101 LOADTYPE Dead TITLE "Dead; frame"
JOINT LOAD
9 FY -3 MX 4
MEMBER LOAD
7 UNI GZ -2 0.2 1.5
LOAD 103 TITLE Repeat
REPEAT LOAD
101 1.2
LOAD COMB 301 TITLE Results
101 1.5 103 0.7
PERFORM ANALYSIS
FINISH
'''

def test_units_lists_continuation_group_and_distinct_case_semantics():
    p=parse_staad(SOURCE)
    assert p['parse_status']=='PARSED',p['issues']
    assert p['up_axis']=='Z' and p['nodes'][5]['xyz_source_m']==[2,0,0]
    assert p['groups']['_STEEL']['ids']==[7,11]
    assert p['properties'][7]['properties_si']==pytest.approx({'AX':.001,'IX':1e-6,'IY':2e-6,'IZ':3e-6})
    c=next(x for x in p['constants'] if x['kind']=='E');assert c['members']==[7,11] and c['value_si']==2e8
    source=p['records'][c['record_id']-1];assert source['line_end']==source['line_start']+1
    assert p['supports'][5]['springs_kn_m_or_knm_rad']['MZ']==pytest.approx(2*180/math.pi)
    assert p['supports'][5]['fixed']==[True,False,True,True,True,False]
    assert p['load_cases'][101]['title'].endswith('Dead; frame')
    assert p['load_cases'][101]['joint'][0]['actions']=={'FY':-3.,'MX':4.}
    assert p['load_cases'][101]['member'][0]['values_si']==[-2.,.2,1.5]
    assert p['load_cases'][103]['repeat_factors']=={101:1.2}
    assert p['combinations'][301]['kind']=='RESULT_COMBINATION' and p['combinations'][301]['factors']=={101:1.5,103:.7}
    assert p['releases'][0]['released']==[False,False,False,False,False,True]


def test_source_strength_and_stress_envelopes_retain_their_exact_labels():
    from core.staad_import_design import _strength_cases

    p = parse_staad(SOURCE.replace("FINISH", """DEFINE ENVELOPE
101 ENVELOPE 1 TYPE STRESS
301 ENVELOPE 2 TYPE STRENGTH
103 ENVELOPE 3 TYPE SERVICEABILITY
END DEFINE ENVELOPE
LOAD LIST ENVELOPE 1 2 3
FINISH"""))
    assert not p["issues"], p["issues"]
    design = p["design"]
    assert [row["type"] for row in design["envelopes"].values()] == ["STRESS", "STRENGTH", "SERVICEABILITY"]
    assert _strength_cases(design["load_lists"][0], design["envelopes"]) == ["101", "301"]

@pytest.mark.parametrize('bad,reason',[
    (SOURCE.replace('UNIT MM N\n',''),'UNIT'),
    (SOURCE.replace('5 2000 0 0','1 2000 0 0'),'Repeated assignment'),
    (SOURCE.replace('7 1 5','7 1 99'),'undefined member endpoints'),
    (SOURCE.replace('7 TO 11 BY 4','7 TO 11 BY 3'),'undefined entity'),
    (SOURCE.replace('1 FIXED\n','1 FIXED\n1 PINNED\n'),'Repeated assignment'),
    (SOURCE.replace('LOAD 103 TITLE Repeat','LOAD 101 TITLE Repeat'),'Duplicate load-case'),
    (SOURCE.replace('PERFORM ANALYSIS','PDELTA 10 ANALYSIS'),'Unsupported command'),
    (SOURCE.replace('FINISH\n',''),'Missing FINISH'),
    (SOURCE.replace('JOINT LOAD','FLOOR LOAD'),'Unsupported command'),
    (SOURCE.replace('AX 1000','AX NAN'),'finite number'),
    (SOURCE.replace('AX 1000','AX 1E300'),'excessive numeric'),
])
def test_invalid_or_unsupported_input_retained(bad,reason):
    p=parse_staad(bad);assert p['parse_status']=='REVIEW' and not p['solve_ready']
    assert any(reason.lower() in x['reason'].lower() for x in p['issues']),p['issues']
    assert all(x['disposition'] in ('mapped','retained','comment','requires_mapping','invalid','unsupported') for x in p['records'])

@pytest.mark.parametrize('ids',[['3','TO','2'],['1','TO','999999'],['1','1'],['1','TO'],['0']])
def test_invalid_selector(ids):
    with pytest.raises(SourceError):expand_ids(ids)

def test_unsupported_commands_are_not_numeric_geometry():
    p=parse_staad('STAAD SPACE\nUNIT METER KN\nJOINT COORDINATES\n1 0 0 0; 2 1 0 0\nMEMBER INCIDENCES\n1 1 2\nELEMENT INCIDENCES SHELL\n7 1 2 3 4\nFINISH\n')
    assert list(p['members'])==[1] and p['parse_status']=='REVIEW'
    assert p['records'][-2]['disposition']=='unsupported'

def test_lexical_failures_are_atomic():
    for s in ('STAAD SPACE\nUNIT METER KN -','STAAD SPACE\n\x00','STAAD SPACE\nLOAD 1 TITLE "unterminated'):
        with pytest.raises(SourceError):list(statements(s))

def test_cumulative_selection_budget_stops_expansion(monkeypatch):
    import core.staad_import as si
    monkeypatch.setattr(si,'MAX_TOTAL_SELECTIONS',3)
    p=si.parse_staad(SOURCE)
    assert p['parse_status']=='REVIEW'
    assert any('Cumulative expanded entity budget' in x['reason'] for x in p['issues'])

def test_comments_count_against_logical_record_limit(monkeypatch):
    import core.staad_import as si
    monkeypatch.setattr(si,'MAX_RECORDS',2)
    with pytest.raises(SourceError,match='budget exceeded'):
        si.parse_staad('*a\n*b\n*c\n')
