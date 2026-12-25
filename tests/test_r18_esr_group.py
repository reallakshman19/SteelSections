"""Independent ESR-2691 table/figure arithmetic plus actual native reactions."""
import copy, json, math
from pathlib import Path
import pytest
from core.us_aci_esr_group import source_product_screen, PRODUCT, installation_geometry
from core.us_aci_base_binding import prepare_binding
from core.workbench_schema import ProjectModel
from core.solve_api import solve_json
from core.design_api import design_json
from test_us_aci_group_binding import model

G={"edge_mm":80.,"opposite_edge_mm":200.,"side_edge_mm":200.,"spacing_mm":100.,"thickness_mm":120.}
BASE={"product_id":PRODUCT,"fc_mpa":35.,"geometry":G,"cracked_state":"CRACKED","tension_kn":12.,"shear_kn":7.,"confirmed_equal_participation":True,"confirmed_condition_b":True,"source_reference":"Pinned ESR2691 Table 3/4 static source; independent synthetic demand"}
# Printed Figure 5 uses rounded kcr=7.0; Table3 explicitly rates 7.1.
# Geometry area 47,600/32,400, edge multiplier 29/30. Source table governs.
NTABLE=.65*(47600/32400)*(29/30)*7.1*math.sqrt(35)*(60**1.5)/1000
NFIG=.65*(47600/32400)*(29/30)*7.0*math.sqrt(35)*(60**1.5)/1000
VTABLE=.70*(40800/28800)*(.6*2**.2*math.sqrt(12))*math.sqrt(35)*80**1.5/1000
PRY=.70*NTABLE/.65

def test_source_fig5_and_table3_tension():
    r=source_product_screen(**BASE);n=r['limit_states']['TENSION_BREAKOUT'];assert n['available_kn']==pytest.approx(NTABLE)
    assert NFIG==pytest.approx(17.77,rel=.001) and NTABLE/NFIG==pytest.approx(7.1/7.0)
    assert r['limit_states']['STEEL_TENSION']['available_kn']==43.5
    assert r['tension_available_kn']==NTABLE or r['tension_available_kn']==pytest.approx(NTABLE)
    assert r['limit_states']['PULLOUT']['status']=='NOT_APPLICABLE_SOURCE_PRODUCT' and r['limit_states']['PULLOUT']['available_kn'] is None

def test_source_fig7_shear_and_pryout():
    r=source_product_screen(**BASE);rows=r['limit_states'];assert rows['SHEAR_BREAKOUT']['available_kn']==pytest.approx(VTABLE)
    assert VTABLE==pytest.approx(10.02,rel=.001) and rows['STEEL_SHEAR']['available_kn']==pytest.approx(42.9)
    assert rows['PRYOUT']['available_kn']==pytest.approx(PRY) and r['shear_available_kn']==pytest.approx(VTABLE)
    assert rows['PRYOUT']['steps']['nominal_tension_breakout_kn']==pytest.approx(NTABLE/.65)

def test_uncracked_splitting_factor_and_shear_crack_factor():
    r=source_product_screen(**{**BASE,'cracked_state':'UNCRACKED'});rows=r['limit_states'];psi=90/155
    expected=NTABLE*(11.3/7.1)*psi
    assert rows['TENSION_BREAKOUT']['available_kn']==pytest.approx(expected)
    assert rows['SPLITTING']['steps']['splitting_factor']==pytest.approx(psi)
    assert rows['SHEAR_BREAKOUT']['available_kn']==pytest.approx(VTABLE*1.4)
    assert rows['PRYOUT']['available_kn']==pytest.approx(.7/.65*expected)
    # At 160 mm all remote edges and sufficient slab thickness; no splitting reduction.
    far={**G,'edge_mm':160.,'opposite_edge_mm':300.,'side_edge_mm':300.,'thickness_mm':300.}
    q=source_product_screen(**{**BASE,'geometry':far,'cracked_state':'UNCRACKED'})
    assert q['limit_states']['SPLITTING']['steps']['splitting_factor']==1.
    assert q['limit_states']['TENSION_BREAKOUT']['available_kn']==pytest.approx(.65*(180*280/32400)*11.3*math.sqrt(35)*60**1.5/1000)

@pytest.mark.parametrize('nratio,vratio,expected,branch',[(.2,.9,.9,'INTERACTION_EXEMPT'),(.200001,1.,1.200001/1.2,'TRILINEAR_COMBINED'),(.7,.6,1.3/1.2,'TRILINEAR_COMBINED'),(1.01,.1,1.01,'INTERACTION_EXEMPT')])
def test_combined_independent_control(nratio,vratio,expected,branch):
    r=source_product_screen(**{**BASE,'tension_kn':nratio*NTABLE,'shear_kn':vratio*VTABLE});assert r['gov_ur']==pytest.approx(expected,abs=1e-12)
    assert r['interaction']['branch']==branch and r['status']==('FAIL' if expected>1 else 'REVIEW_INCOMPLETE') and not r['engineering_qualified']

@pytest.mark.parametrize('changes',[{'geometry':{**G,'edge_mm':60.,'spacing_mm':100.}}, {'geometry':{**G,'thickness_mm':119.}}, {'geometry':{**G,'side_edge_mm':100.}}, {'fc_mpa':55.21}, {'product_id':'OTHER'}, {'confirmed_equal_participation':False},{'confirmed_condition_b':False},{'cracked_state':'UNKNOWN'}])
def test_refusals(changes):
    with pytest.raises(ValueError):source_product_screen(**{**BASE,**changes})

def test_coupled_installation_rule_boundaries():
    assert installation_geometry(**{**G,'edge_mm':60.,'spacing_mm':120.})['minimum_required_spacing_mm']==120.
    assert installation_geometry(**{**G,'edge_mm':80.,'spacing_mm':90.})['minimum_required_spacing_mm']==90.
    assert installation_geometry(**{**G,'edge_mm':100.,'spacing_mm':60.})['minimum_required_spacing_mm']==60.


def source_model(actions=None,**changes):
    raw=model('TENSION', actions=actions if actions is not None else {'FY':12.,'FX':-7.})
    raw['project_id']='R18-ESR2691-SAME-CASE-SYNTHETIC';raw['metadata']['title']='R18 source-derived combined group; synthetic load pattern'
    inp={'kind':'ESR_GROUP','host_rect':{'xmin_m':-.08,'xmax_m':.20,'zmin_m':-.25,'zmax_m':.25,'thickness_mm':120,'surface_y_m':0},'anchor_points_xz_m':[[0,-.05],[0,.05]],'edge_direction':'-X','product_id':PRODUCT,'fc_mpa':35.,'cracked_state':'CRACKED','confirmed_equal_participation':True,'confirmed_condition_b':True,'product_reference':'Pinned ESR2691 April2025 Table 3/4 and Fig5/7; explicit synthetic group, normal-weight concrete', 'source_reference':'ACI 318M-19 Ch17 and pinned ESR; synthetic geometry, not installed or project approval','load_path_reference':'Actual fixed port A sole concentric uplift and perpendicular shear, synthetic load only','confirmed':True,'manual_action_roles':{'L':'NONSEISMIC'},'manual_nonseismic_reference':'Synthetic static load vector, nonseismic confirmed'}
    inp.update(changes)
    b=prepare_binding(ProjectModel.from_dict(raw),'S','G2-ULS',**inp)
    assert json.loads(design_json(json.dumps({'command':'us_aci_base_prepare_binding','model':raw,'support_id':'S','case_id':'G2-ULS','input':inp})))==b
    raw['design_opts']['us_aci_base_bindings']={'S':{'G2-ULS':b}}
    return raw

def run(raw):return json.loads(solve_json(json.dumps(raw)))
def case(r):return r['result']['component_design']['connections']['S']['aci_base_limit_cases']['G2-ULS']

def test_actual_concurrent_failure_individual_ratios_under_one_and_clauses():
    raw=source_model();r=run(raw);c=case(r);expected=(12/NTABLE+7/VTABLE)/1.2
    assert c['tension_kn']==pytest.approx(12) and c['shear_kn']==pytest.approx(7) and c['ur']==pytest.approx(expected) and c['ur']>1
    assert c['source_product']['status']=='FAIL' and c['source_product']['overall_anchor_status']=='NOT_EVALUATED'
    assert c['steps']['tension_ratio']<1 and c['steps']['shear_ratio']<1
    assert all(v['status']=='PASS' for v in r['result']['equilibrium_by_combo'].values())
    checks={x['check_id']:x for x in r['clause_registry']['receipts'] if x['entity_id']=='S' and x['combo_id']=='G2-ULS'}
    for k in ('US.ACI.INTERACTION','US.ACI.TENSION','US.ACI.SHEAR','US.ACI.STEEL.TENSION','US.ACI.STEEL.SHEAR','US.ACI.PRYOUT','US.ACI.PULLOUT','US.ACI.SPLITTING'):
        assert k in checks and checks[k]['input_ids'] and all(d['step_ids'] for d in checks[k]['dependencies'])
    assert checks['US.ACI.PULLOUT']['utilization'] is None and checks['US.ACI.PULLOUT']['applicability']=='SOURCE_PRODUCT_NOT_APPLICABLE'
    # Source declarations do not change FEA. Edit load or host/binding and re-evaluate only after explicit rebind.
    plain=copy.deepcopy(raw);plain['design_opts'].pop('us_aci_base_bindings');assert run(plain)['result']['reactions']==r['result']['reactions']
    raw['interface_loads'][0]['actions_by_case']['L']['FX']=-6.;assert case(run(raw))['status']=='NOT_EVALUATED'

@pytest.mark.parametrize('actions',[{'FY':12,'FX':7},{'FY':12,'FX':-7,'FZ':1},{'FY':12,'FX':-7,'MZ':1},{'FY':-12,'FX':-7}])
def test_actual_wrong_directions_or_offset_rejected(actions):
    assert case(run(source_model(actions)))['status']=='NOT_EVALUATED'

def test_exact_seismic_and_source_capacity_override_refused():
    for x in ({'manual_action_roles':{'L':'SEISMIC'}},{'tension_available_kn':999.},{'confirmed_condition_b':False}):
        with pytest.raises(ValueError):source_model(**x)

def test_actual_loadable_reference():
    raw=json.loads((Path(__file__).parents[1]/'data/examples/R18_ACI_combined_anchor.json').read_text());assert case(run(raw))['status']=='FAIL'


def test_loadable_source_catalogue_actual_execution():
    d=json.loads(design_json('{"command":"us_aci_esr_group_catalogue"}'));assert len(d['cases'])==8
    for c in d['cases']:
        r=json.loads(design_json(json.dumps({'command':'us_aci_esr_group_check','case_id':c['id']})))
        assert r['case_id']==c['id'] and r['error_pct']<.1 and r['input']==c['input']


def test_mirrored_actual_reaction_preserves_group_interaction():
    expected=case(run(source_model()))
    mirror=source_model({'FY':12.,'FX':7.},edge_direction='+X',host_rect={'xmin_m':-.20,'xmax_m':.08,'zmin_m':-.25,'zmax_m':.25,'thickness_mm':120,'surface_y_m':0})
    current=case(run(mirror));assert current['ur']==pytest.approx(expected['ur']) and current['status']=='FAIL'
    assert current['structure_on_host_kn'][0]==pytest.approx(-expected['structure_on_host_kn'][0])


def test_uncracked_source_requires_explicit_verification_and_same_force():
    a=run(source_model());b=run(source_model(cracked_state='UNCRACKED'));ca,cb=case(a),case(b)
    assert a['result']['reactions']==b['result']['reactions'] and ca['source_product']['cracked_state']=='CRACKED' and cb['source_product']['cracked_state']=='UNCRACKED'
    assert cb['source_product']['limit_states']['SPLITTING']['steps']['splitting_factor']==pytest.approx(90/155)
    assert cb['source_product']['tension_available_kn']==pytest.approx(NTABLE*11.3/7.1*90/155)
