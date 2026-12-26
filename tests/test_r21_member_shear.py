import json,math
from pathlib import Path
import pytest
from core.us_member_eg import g21_g6_yielding_shear
from core.us_shear_extended import isolated_shear
from core.us_g2_binding import prepare_g2_binding
from core.us_member_binding import prepare_member_binding,actual_geometry,FIELDS
from core.workbench_schema import ProjectModel
from core.engineering_db import validate_custom_section
from core.solve_api import solve_json
from test_us_h3_round import h3_model
KIP=4.4482216152605;KSI=6.894757293168361;IN=.0254

def channel_model(fy=-150*KIP,other=None):
    raw=json.loads((Path(__file__).parent/'fixtures/us-g2-major-control.json').read_text())
    # C15x33.9 d/tw publisher G.2B; remaining elastic transport from owner-provided CMCcomb CSV authenticated 4748bc7f... (not official shape certification).
    d={'name':'R21 C15x33.9 SOURCE TRANSPORT','section_type':'PFC','mass_kg_m':33.9*.45359237/.3048,'D':15*IN,'B':3.4*IN,'t':.4*IN,'T':.65*IN,'A':10*IN**2,'Ixx':315*IN**4,'Iyy':8.07*IN**4,'Zxx':42*IN**3,'Zyy':3.09*IN**3,'Sxx':50.8*IN**3,'Syy':6.19*IN**3,'rxx':5.61*IN,'ryy':.901*IN,'J':1.01*IN**4,'u':.85,'x':15,'source_line':'AISC v16 First-semester G.2B d/tw, CMCcomb v16 source transport only SHA 4748bc7fa63fddcd9d2460515e49ed0a91a9ae7c18dfb025cf8cf98870f1d3d2'}
    raw['custom_sections']=[d];raw['members'][0]['section']=d['name'];raw['interface_loads'][0]['actions_by_case']={'L':{'FY':fy,**(other or {})}};raw['project_id']='R21-G2C'
    return raw

def channel_bind(raw,mode='CHANNEL_MAJOR_CV1'):
    s=raw['custom_sections'][0];b=prepare_g2_binding(ProjectModel.from_dict(raw),'M','G2-ULS',mode=mode,fy_mpa=50*KSI,e_mpa=29000*KSI,depth_mm=s['D']*1000,web_mm=s['t']*1000,clear_web_ratio=None,clear_web_reference=None,section_reference='Publisher G.2B d/tw; source transport CMCcomb, explicit shear-centre load path',material_reference='G.2B ASTM A992 50 ksi',confirmed=True)
    raw['design_opts']['us_g2_bindings']={'M':{'G2-ULS':b}};return b

def run(raw):return json.loads(solve_json(json.dumps(raw)))
def g2(r):return r['result']['steel_design']['members']['M']['g2_case_checks']['G2-ULS']
def g5(r):return r['result']['steel_design']['members']['M']['additional_member_case_checks']['G2-ULS']['G5']
def bind_g5(raw):
    sec=validate_custom_section(raw['custom_sections'][0],allow_us_hss=True);geo=actual_geometry(sec)
    b=prepare_member_binding(ProjectModel.from_dict(raw),'M','G2-ULS',kind='G5',fy_mpa=50*KSI,e_mpa=29000*KSI,geometry={k:geo[k] for k in FIELDS['G5']},section_reference='CMCcomb source geometry A500 explicitly declared',material_reference='Source A500 Grade C fy=50 ksi, isolated formula diagnostic',confirmed=True)
    raw['design_opts']['us_member_bindings']={'M':{'G2-ULS':{'G5':b}}};return b

def test_published_channel_actual_and_stale():
    raw=channel_model();channel_bind(raw);r=run(raw);c=g2(r)
    assert c['Status']=='REVIEW' and c['check']['available_kn']==pytest.approx(162*KIP) and c['check']['demand_kn']==pytest.approx(150*KIP)
    assert sorted(abs(v) for v in c['signed_major_shear_kn'].values())==pytest.approx([150*KIP,150*KIP])
    assert all(x['status']=='PASS' for x in r['result']['equilibrium_by_combo'].values())
    row=next(x for x in r['clause_registry']['receipts'] if x['check_id']=='US.G2.MAJOR');assert row['utilization']==pytest.approx(150/162)
    raw['interface_loads'][0]['actions_by_case']['L']['FY']=-170*KIP;assert g2(run(raw))['Status']=='NOT_EVALUATED';channel_bind(raw);assert g2(run(raw))['Status']=='FAIL'

@pytest.mark.parametrize('other',[{'MX':2.},{'FZ':5.}])
def test_channel_scope_refusal(other):
    raw=channel_model(other=other);channel_bind(raw);assert g2(run(raw))['Status']=='NOT_EVALUATED'

def test_channel_slender_exact_formula_and_refusal():
    v=dict(fy_mpa=345,e_mpa=200000,depth_or_flange_width_mm=600,thickness_mm=5,mode='CHANNEL_MAJOR_G2_1B',demand_kn=100,method='LRFD',confirmed=True)
    with pytest.raises(ValueError):g21_g6_yielding_shear(**v)
    c=g21_g6_yielding_shear(**v,clear_web_ratio=100,clear_web_reference='Independent exact clear web')
    expect=.9*.6*345*600*5*(1.1*math.sqrt(5.34*200000/345)/100)/1000
    assert c['available_kn']==pytest.approx(expect) and c['cv']<1

@pytest.mark.parametrize('axis,sgn',[('FY',-1),('FZ',1)])
def test_g5_actual_and_signed(axis,sgn):
    raw=h3_model('HSS6.625X0.280',20,0);cap=.9*.6*50*KSI*(5.2*25.4**2)/2/1000;raw['interface_loads'][0]['actions_by_case']={'L':{axis:sgn*.8*cap}};bind_g5(raw);r=run(raw);g=g5(r);assert g['Status']=='REVIEW',g
    assert g['Gov. UR']==pytest.approx(.8,abs=1e-8) and g['check']['regime']=='YIELDING_PROVEN_BY_G5_2B'
    assert all(v['status']=='PASS' for v in r['result']['equilibrium_by_combo'].values())
    receipt=next(x for x in r['clause_registry']['receipts'] if x['check_id']=='US.G5');assert receipt['utilization']==pytest.approx(.8) and all(x['step_ids'] for x in receipt['dependencies'])
    raw['interface_loads'][0]['actions_by_case']['L'][axis]=sgn*1.01*cap;assert g5(run(raw))['Status']=='NOT_EVALUATED';bind_g5(raw);assert g5(run(raw))['Status']=='FAIL'

def test_g5_refusals():
    raw=h3_model('HSS6.625X0.280',20,0);raw['interface_loads'][0]['actions_by_case']={'L':{'FY':10.,'FZ':5.}};bind_g5(raw);assert g5(run(raw))['Status']=='NOT_EVALUATED'
    # thin round HSS where length-independent term cannot prove yielding
    with pytest.raises(ValueError):isolated_shear(kind='G5',fy_mpa=500,e_mpa=200000,depth_mm=600,thickness_mm=3,area_mm2=math.pi*3*597,demand_kn=10,method='LRFD',confirmed=True)

def test_r21_source_catalogue_and_loadable_controls():
    from core.design_api import design_json
    doc=json.loads(design_json('{"command":"us_r21_shear_catalogue"}'));assert len(doc['cases'])==10
    for c in doc['cases']:
        for m in ('LRFD','ASD'):
            r=json.loads(design_json(json.dumps({'command':'us_r21_shear_check','case_id':c['id'],'method':m})))
            assert r['current']['demand_kn']==pytest.approx(r['reference']['expected_demand_kn']) and r['current']['engineering_qualified'] is False
            assert r['error_pct']<.21 if c['source_class']=='PUBLISHED_WORKED_EXAMPLE' else r['error_pct']<1e-10
    r=run(json.loads((Path(__file__).parents[1]/'data/examples/R21_channel_shear.json').read_text()));assert g2(r)['check']['demand_kn']==pytest.approx(150*KIP)
    r=run(json.loads((Path(__file__).parents[1]/'data/examples/R21_round_hss_shear.json').read_text()));assert g5(r)['Status']=='FAIL'
