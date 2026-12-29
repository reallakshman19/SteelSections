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

def test_job_information_preserves_inches_and_opaque_records():
    header = 'START JOB INFORMATION\nJOB COMMENT Existing 10" pipe; survey -\nUNIT INCH KIP\nEND JOB INFORMATION'
    text = CANT.replace('STAAD SPACE', 'STAAD SPACE\n' + header)
    source = parse_staad(text)
    assert source['parse_status'] == 'PARSED'
    assert source['nodes'][20]['xyz_source_m'] == [2.0, 0.0, 0.0]
    assert any(
        row['text'] == 'JOB COMMENT Existing 10" pipe; survey -' and row['disposition'] == 'retained'
        for row in source['records']
    )


def test_named_isotropic_material_uses_definition_units_and_assignment():
    material = '''UNIT MM KN
DEFINE MATERIAL START
ISOTROPIC PIPE_STEEL
E 200
POISSON .3
DENSITY 7.7e-8
ALPHA .000012
DAMP .03
TYPE STEEL
STRENGTH FY .275 FU .410 RY 1.5 RT 1.2
END DEFINE MATERIAL
UNIT METER KN'''
    deck = CANT.replace('UNIT METER KN', material).replace(
        'E 200000000 ALL\nPOISSON 0.3 ALL\nDENSITY 77 ALL', 'MATERIAL pipe_steel ALL'
    )
    source = parse_staad(deck)
    assert source['parse_status'] == 'PARSED'
    assert source['materials']['PIPE_STEEL']['strength_si']['FY'] == pytest.approx(275000)
    draft = map_actions(source)
    assert draft['source_elastic_ready']
    member = draft['mechanics']['7']
    assert member['material_si']['E'] == pytest.approx(200e6)
    assert member['material_si']['G'] == pytest.approx(200e6 / 2.6)
    assert member['material_si']['DENSITY'] == pytest.approx(77)
    assert member['source_material']['definition_record_id'] == source['materials']['PIPE_STEEL']['record_id']
    actual = solve_source(source)['results']['2']['applied_kn_knm']
    expected = solve_source(parse_staad(CANT))['results']['2']['applied_kn_knm']
    assert actual == pytest.approx(expected)
    conflict = parse_staad(deck.replace('MATERIAL pipe_steel ALL', 'MATERIAL pipe_steel ALL\nE 1 ALL'))
    assert any('Conflicting named material' in hold['reason'] for hold in map_actions(conflict)['holds'])


@pytest.mark.parametrize('kind', ['CON', 'CMOM'])
@pytest.mark.parametrize('suffix,station', [('', 1.0), (' 0', 0.0)])
def test_point_action_preserves_zero_and_defaults_to_midspan(kind, suffix, station):
    deck = CANT.replace('20 FZ -5', f'20 FZ -5\nMEMBER LOAD\n7 {kind} GZ -2{suffix}')
    source = parse_staad(deck)
    draft = map_actions(source)
    assert draft['source_elastic_ready']
    assert draft['source_cases']['1']['actions'][-1]['station_m'] == pytest.approx(station)
    if not suffix:
        explicit = parse_staad(deck.replace(f'{kind} GZ -2', f'{kind} GZ -2 1'))
        actual = solve_source(source)['results']['1']['applied_kn_knm']
        expected = solve_source(explicit)['results']['1']['applied_kn_knm']
        assert actual == pytest.approx(expected)


def test_parametric_pipe_uses_explicit_diameters_in_active_units():
    deck = CANT.replace(
        '7 PRIS AX 0.01 IX 0.00001 IY 0.00002 IZ 0.00003',
        'UNIT MM KN\n7 TABLE ST PIPE OD 80 ID 74\nUNIT METER KN',
    )
    source = parse_staad(deck)
    assert source['parse_status'] == 'PARSED'
    mechanics = map_actions(source)['mechanics']['7']
    area = math.pi * (.08**2 - .074**2) / 4
    inertia = math.pi * (.08**4 - .074**4) / 64
    properties = mechanics['properties_si']
    assert properties['AX'] == pytest.approx(area)
    assert properties['IY'] == properties['IZ'] == pytest.approx(inertia)
    assert properties['IX'] == pytest.approx(2 * inertia)
    assert solve_source(source)['results']['2']['applied_kn_knm'][1] == pytest.approx(-77 * area * 2)
    invalid = parse_staad(deck.replace('ID 74', 'ID 81'))
    assert any('Parametric pipe requires' in issue['reason'] for issue in invalid['issues'])


def test_default_staad_beam_shear_solves_point_and_selfweight_displacement():
    deck = CANT.replace('SET SHEAR\n', '').replace('IZ 0.00003', 'IZ 0.00003 AY .004 AZ .005')
    result = solve_source(parse_staad(deck))
    assert result['method'] == 'LINEAR_3D_TIMOSHENKO'
    E, G, I, A_shear, L, weight = 2e8, 2e8 / 2.6, 2e-5, .005, 2, .01 * 77
    point = result['results']['1']['nodes']['20']['displacements_m_rad'][1]
    uniform = result['results']['2']['nodes']['20']['displacements_m_rad'][1]
    assert point == pytest.approx(-5 * (L**3 / (3*E*I) + L / (G*A_shear)))
    assert uniform == pytest.approx(-weight * (L**4 / (8*E*I) + L**2 / (2*G*A_shear)))
    assert max(abs(x) for x in result['results']['2']['residual_kn_knm']) < 1e-7


def test_source_truss_carries_axial_force_and_lumps_transverse_member_load():
    deck = CANT.replace('SUPPORTS\n10 FIXED', 'MEMBER TRUSS\n7\nSUPPORTS\n10 FIXED\n20 FIXED BUT FX')
    deck = deck.replace('20 FZ -5', '20 FX 4\nMEMBER LOAD\n7 UNI GZ -2')
    result = solve_source(parse_staad(deck))
    assert result['method'] == 'LINEAR_3D_EULER_BERNOULLI_WITH_TRUSS'
    load_case = result['results']['1']
    assert load_case['nodes']['20']['displacements_m_rad'][0] == pytest.approx(4 * 2 / (2e8 * .01))
    assert load_case['nodes']['10']['reactions_kn_knm'][1] == pytest.approx(2)
    assert load_case['nodes']['20']['reactions_kn_knm'][1] == pytest.approx(2)
    assert load_case['nodes']['10']['reactions_kn_knm'][3:] == pytest.approx([0, 0, 0])
    assert load_case['nodes']['20']['reactions_kn_knm'][3:] == pytest.approx([0, 0, 0])


def test_explicit_zero_ubc_stage_and_change_preserve_load_combinations():
    early_stage = 'DEFINE UBC LOAD\nZONE .15 I 0\nSELFWEIGHT 1\nLOAD 99 TITLE seismic\nUBC LOAD X 1\nPERFORM ANALYSIS\nCHANGE\n'
    deck = CANT.replace('LOAD 1 TITLE tip', early_stage + 'LOAD 1 TITLE tip')
    deck = deck.replace('LOAD COMB 4 TITLE results\n1 2 2 3', 'LOAD COMB 4 TITLE results\n1 2 2 3 99 1')
    source = parse_staad(deck)
    draft = map_actions(source)
    assert draft['source_elastic_ready']
    assert source['analysis'][0]['case_ids'] == [99]
    assert draft['source_cases']['99']['source_zero_ubc']['axis'] == 'X'
    solved = solve_source(source)['results']
    assert solved['99']['applied_kn_knm'] == [0] * 6
    assert solved['4']['applied_kn_knm'] == pytest.approx(solved['3']['applied_kn_knm'])
    for invalid in (deck.replace('I 0', 'I 1'), deck.replace('CHANGE\n', '')):
        assert not map_actions(parse_staad(invalid))['source_elastic_ready']


def test_design_parameters_and_envelope_retain_source_case_selection():
    checks = '''DEFINE ENVELOPE
4 ENVELOPE 5 TYPE STRESS
END DEFINE ENVELOPE
LOAD LIST ENV 5
PARAMETER 1
CODE EN 1993-1-1:2005
UNIT MM KN
LZ 1500 MEMB 7
KZ 2 ALL
RATIO .95 ALL
CHECK CODE ALL
FINISH
'''
    source = parse_staad(CANT.replace('FINISH\n', checks))
    design = source['design']
    assert design['envelopes'][5]['case_ids'] == [4]
    parameters = design['parameter_sets'][0]
    assert parameters['code'] == 'EN 1993-1-1:2005'
    assert parameters['parameters'][0]['value_si'] == pytest.approx(1.5)
    assert parameters['checks'][0]['load_list']['envelope_ids'] == [5]
    assert map_actions(source)['source_elastic_ready']
    assert solve_source(source)['design_status'] == 'NOT_EVALUATED'


def test_strength_screen_uses_source_stress_envelope_and_native_design_defaults():
    from core.staad_import_design import screen_source_ec3

    source = parse_staad(CANT.replace(
        'MEMBER PROPERTY\n7 PRIS AX 0.01 IX 0.00001 IY 0.00002 IZ 0.00003',
        'MEMBER PROPERTY EUROPEAN\n7 TABLE ST HE200A',
    ).replace('FINISH\n', '''DEFINE ENVELOPE
4 ENVELOPE 7 TYPE STRESS
END DEFINE ENVELOPE
LOAD LIST ENV 7
PARAMETER 1
CODE EN 1993-1-1:2005
TORSION 3 ALL
RATIO .95 ALL
CHECK CODE ALL
FINISH
'''))
    screen = screen_source_ec3(source, solve_source(source))
    assert screen['status'] == 'REVIEW_ONLY'
    assert not screen['holds']
    governing = screen['members']['7']
    assert governing['design_grade'] == 'S235'
    assert governing['case_id'] == '4'
    assert governing['torsion_parameter'] == 3
    assert governing['limit'] == .95
    assert governing['utilization'] > 0


def test_open_wind_uses_uniform_projected_load_per_source_height_band():
    deck = CANT.replace('SET Z UP\n', '').replace('20 2 0 0', '20 0 10 0').replace('IZ 0.00003', 'IZ 0.00003 YD .5 ZD .5')
    profile = 'DEFINE WIND LOAD\nTYPE 1\nINT 1.5 2 HEIG 5 10\n'
    deck = deck.replace('LOAD 1 TITLE tip', profile + 'LOAD 1 TITLE wind')
    deck = deck.replace('JOINT LOAD\n20 FZ -5', 'WIND LOAD X 1 TYPE 1 OPEN')
    source = parse_staad(deck)
    draft = map_actions(source)
    assert draft['source_elastic_ready']
    a, b = draft['source_cases']['1']['actions']
    assert (a['start_m'], a['end_m'], b['start_m'], b['end_m']) == pytest.approx((0, 5, 5, 10))
    assert a['start_kn_m'] == pytest.approx([.75, 0, 0])
    assert b['start_kn_m'] == pytest.approx([1, 0, 0])
    assert solve_source(source)['results']['1']['applied_kn_knm'] == pytest.approx([8.75, 0, 0, 0, 0, -46.875])


def test_oneway_floor_loads_the_two_toward_sides_of_a_rectangular_bay():
    deck = '''STAAD SPACE
UNIT METER KN
SET SHEAR
JOINT COORDINATES
1 0 0 0; 2 2 0 0; 3 2 0 4; 4 0 0 4
MEMBER INCIDENCES
1 1 2; 2 2 3; 3 3 4; 4 4 1
START GROUP DEFINITION
FLOOR
_PLATFORM 1 TO 4
END GROUP DEFINITION
MEMBER PROPERTY
1 TO 4 PRIS AX .01 IX .00001 IY .00002 IZ .00003
CONSTANTS
E 200000000 ALL
POISSON .3 ALL
SUPPORTS
1 TO 4 FIXED
LOAD 1 TITLE floor
ONEWAY LOAD
_PLATFORM ONE -3 GY TOWARDS 1
PERFORM ANALYSIS
FINISH
'''
    draft = map_actions(parse_staad(deck))
    assert draft['source_elastic_ready']
    actions = draft['source_cases']['1']['actions']
    assert {row['member'] for row in actions} == {1, 3}
    assert all(row['start_kn_m'] == pytest.approx([0, -6, 0]) for row in actions)
    assert all(row['end_m'] == pytest.approx(2) for row in actions)


@pytest.mark.parametrize('change,reason',[
    (lambda s:s.replace('SET SHEAR\n',''),'shear-deformation'),
    (lambda s:s.replace('DENSITY 77 ALL\n',''),'SELFWEIGHT'),
    (lambda s:s.replace('20 FZ -5','20 FZ -5\nMEMBER LOAD\n7 CON PZ -2 1'),'Projected'),
    (lambda s:s.replace('20 FZ -5','20 FZ -5\nMEMBER LOAD\n7 CON GZ -2 3'),'outside member'),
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

