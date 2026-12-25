"""Real solver falsifier: independent signed axial statics, not product capacities."""
from dataclasses import replace
import json, math
from pathlib import Path
import pytest
from core.workbench_schema import ProjectModel
from core.us_h_binding import prepare_h_binding
from core.us_code_basis import evaluate_us_steel
from core.bs_sections import BS_SECTIONS
from core.solve_api import solve_json

FIXTURE=Path(__file__).parent/'fixtures/us-d2-h1-case-dispatch.json'
def model():
    return ProjectModel.from_dict(json.loads(FIXTURE.read_text()))

def binding(m,case):
    return prepare_h_binding(m,'M',case,axial_compression_kn=1000,
        axial_tension_kn=1000,major_available_knm=100,minor_available_knm=100,
        section_reference='TEST ONLY - no product qualification',
        capacity_reference='TEST ONLY - explicit strengths',
        chapter_c_reference='TEST ONLY - second-order transport',confirmed=True)

def with_h(m, cases):
    return replace(m,design_opts={**m.design_opts,'us_h_bindings':{'M':cases}})

def solve(m):
    r=json.loads(solve_json(m.to_json()))['result']
    assert all(v['status']=='PASS' for v in r['equilibrium_by_combo'].values())
    assert r['reactions']['A']['ULS_combos']['ULS-C']['Fx_kn']==pytest.approx(90)
    assert r['reactions']['A']['ULS_combos']['ULS-T']['Fx_kn']==pytest.approx(-160)
    return r

def test_actual_pdelta_two_cases_both_methods_and_stale_binding():
    m=model()
    d2=solve(m)
    assert d2['steel_design']['members']['M']['Gov. UR']==pytest.approx(160/135)
    c=binding(m,'ULS-C')
    h=with_h(m,{'ULS-C':c})
    actual=solve(h)
    row=actual['steel_design']['members']['M']
    assert actual['reactions']==d2['reactions']
    assert row['Status']=='FAIL' and row['Gov. Combo']=='ULS-T'
    assert row['Gov. UR']==pytest.approx(160/135)
    assert row['case_checks']['ULS-C']['H1 Interaction UR']==pytest.approx(.045)
    assert row['case_checks']['ULS-C']['D2 Tension UR'] is None
    assert row['case_checks']['ULS-T']['D2 Tension UR']==pytest.approx(160/135)
    assert row['case_checks']['ULS-T']['H1 Interaction UR'] is None
    assert row['case_checks']['ULS-T']['method_checks']['H1']['Status']=='NOT_EVALUATED'
    assert row['h1_case_checks']['ULS-C']['Status']=='REVIEW'
    assert row['combo_checks']['ULS-T']['status']=='FAIL'
    assert row['basis_conflict_cases']==[]
    assert row['engineering_qualified'] is False
    # Actual solved elastic actions, not invented envelopes, drive the dispatcher.
    for invalid in ({}, {'ULS-C':{**c,'model_basis_sha256':'invalid'}}):
        x=with_h(m,invalid)
        out=evaluate_us_steel(x,actual['members'],BS_SECTIONS,{k:{'status':'CONVERGED'} for k in ('ULS-C','ULS-T')})
        assert out['members']['M']['Status']=='FAIL'
        assert out['members']['M']['Gov. UR']==pytest.approx(160/135)
        assert out['members']['M']['case_checks']['ULS-C']['Status']=='NOT_EVALUATED'
    overlapping=solve(with_h(m,{'ULS-C':c,'ULS-T':binding(m,'ULS-T')}))
    o=overlapping['steel_design']['members']['M']
    t=o['case_checks']['ULS-T']
    assert o['Status']=='FAIL' and o['basis_conflict_cases']==['ULS-T']
    assert t['D2 Tension UR']==pytest.approx(160/135)
    assert t['H1 Interaction UR']==pytest.approx(.08)
    assert t['method_checks']['D2']['Status']=='FAIL'
    assert t['method_checks']['H1']['Status']=='REVIEW'
    assert t['metric_lower_bounds']=={'D2 Tension UR':False,'H1 Interaction UR':True}
    assert 'reconcile' in t['Review warnings']

def test_h1_failure_remains_and_equal_capacity_h1_half_ratio_not_conflict():
    m=model()
    # D2 gross yielding 993.6 kN controls; H1 tension capacity agrees.
    b={**m.design_opts['us_tension_bindings']['M'],'an_mm2':3200.}
    m=replace(m,design_opts={**m.design_opts,'us_tension_bindings':{'M':b}})
    c=prepare_h_binding(m,'M','ULS-C',axial_compression_kn=40,axial_tension_kn=993.6,
       major_available_knm=100,minor_available_knm=100,section_reference='TEST ONLY',
       capacity_reference='TEST ONLY',chapter_c_reference='TEST ONLY',confirmed=True)
    t=prepare_h_binding(m,'M','ULS-T',axial_compression_kn=40,axial_tension_kn=993.6,
       major_available_knm=100,minor_available_knm=100,section_reference='TEST ONLY',
       capacity_reference='TEST ONLY',chapter_c_reference='TEST ONLY',confirmed=True)
    r=solve(with_h(m,{'ULS-C':c,'ULS-T':t}))['steel_design']['members']['M']
    assert r['Status']=='FAIL' and r['Gov. Combo']=='ULS-C'
    assert r['Gov. UR']==pytest.approx(90/40)
    assert r['basis_conflict_cases']==[]
    assert r['case_checks']['ULS-T']['D2 Tension UR']==pytest.approx(160/993.6)
    assert r['case_checks']['ULS-T']['H1 Interaction UR']==pytest.approx(80/993.6)
