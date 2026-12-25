"""Independent source arithmetic and actual shell input/receipt comparisons."""
import copy,math,json
import pytest
from core.trench_shell import solve_trench_shell
from core.trench_rc_combined import prepare_section
from core.trench_rc_detailing import (assess_trench_detailing,detailing_basis_snapshot,BASIS,_layers,_geometry_cover,development_screen,service_spacing_screen)
from test_r15d_trench_shell import G,soil

PM={"design_basis":"ACI_318M_19_TC_DIRECTIONAL_PM","material_basis":"NORMAL_WEIGHT_GRADE420_DEFORMED","fc_mpa":35.,"fy_mpa":420.,"Es_mpa":200000.,"reference":"Synthetic actual ASTM nominal Grade 420 layers, not project basis",
    "reinforcement":{"x":{"positive":{"dia_mm":19.1,"spacing_mm":300.,"centroid_depth_mm":50.},"negative":{"dia_mm":15.9,"spacing_mm":300.,"centroid_depth_mm":60.}},"y":{"positive":{"dia_mm":15.9,"spacing_mm":300.,"centroid_depth_mm":80.},"negative":{"dia_mm":12.7,"spacing_mm":300.,"centroid_depth_mm":90.}}}}
GEOMETRY={**G,"right_bottom_kpa":0.,"case_name":"R20 independent synthetic"}
SHELL={**soil(base_down_kpa=35.,mesh_height=6,mesh_transverse=6),"rc_combined":PM,"rc_design":None}

def declar(g,s,service=False):
    return {"basis":BASIS,"confirmed_ordinary_scope":True,"confirmed_astm_nominal_layers":True,"reference":"Synthetic ordinary wall/base applicability and source; no actual design claim", "basis_snapshot":detailing_basis_snapshot(g,s),"aggregate_mm":20.,"base_type":"ONE_WAY_STRUCTURAL_X" if service else "TWO_WAY_SOLID_STRUCTURAL","base_tension_faces":{"x":["positive","negative"],"y":["positive","negative"]},"confirmed_shallow_foundation_depth":not service,
      "exposures":{"left":{"positive":"WEATHER_OR_GROUND_CONTACT","negative":"NOT_WEATHER_OR_GROUND"},"right":{"positive":"NOT_WEATHER_OR_GROUND","negative":"WEATHER_OR_GROUND_CONTACT"},"base":{"positive":"WEATHER_OR_GROUND_CONTACT","negative":"CAST_AGAINST_PERMANENT_GROUND"}},
      "wall_inplane":{z:{"confirmed_full_wall_envelope":True,"max_abs_Vu_kn":5.,"least_Pu_compression_kn":1.,"reference":"Independent test wall load envelope not inferred from native shell"} for z in ("left","right")},
      "development":{"region":"base","axis":"x","face":"positive","confirmed_straight_continuous_tension_path":True,"reference":"Independent synthetic continuous straight tension path","available_minus_mm":350.,"available_plus_mm":1000.,"side_clear_cover_mm":60.,"fresh_concrete_below_mm":250.,"coating":"UNCOATED_OR_ZINC"},
      "service":{"axis":"x","face":"positive","case_name":g['case_name'],"confirmed_one_way_service_tension_face":True,"fs_mpa":280.,"reference":"Independent synthetic service stress"} if service else None}

def run(g,s,d):return solve_trench_shell(g,{**s,"rc_detailing":d})
def has_failure(v):return v['status']=='FAIL_BOUNDED_DETAILING_SCREEN'

def same_native(a,b):
    for k in ('nodes','elements','signed_reactions','soil_contact','equilibrium','supports','section_samples'):
        assert a[k]==b[k],k

@pytest.fixture(scope='module')
def actual():
    g=copy.deepcopy(GEOMETRY);s=copy.deepcopy(SHELL);d=declar(g,s);r=run(g,s,d);return g,s,d,r

def test_cover_three_source_conditions_and_nominal_classes(actual):
    _,_,_,r=actual;out=r['rc_detailing'];b=out['regions']['base'];L=out['regions']['left']
    # 19.1 actual diameter, 50 mm centroid => 40.45 cover vs 50 weather category.
    x=b['cover']['x']['positive'];assert x['actual']==pytest.approx(40.45) and x['limit']==50 and has_failure(x)
    # Formed internal face and cast-against-ground use distinct source values.
    x=L['cover']['x']['negative'];assert x['actual']==pytest.approx(52.05) and x['limit']==20 and not has_failure(x)
    x=b['cover']['x']['negative'];assert x['actual']==pytest.approx(52.05) and x['limit']==75 and has_failure(x)
    y=b['cover']['y']['positive'];assert y['actual']==pytest.approx(72.05) and y['limit']==40 and not has_failure(y)
    assert out['source']['source_sha256']=='306b8fafbbe791c6906720115bf8592ca57daf551ffe5c38db8a84ea59a2ad2e'

def test_wall_minimum_actual_nominal_classes_and_low_shear_independent(actual):
    _,_,_,r=actual;w=r['rc_detailing']['regions']['left'];source=w['independent_inplane_envelope']
    # H=L=2, t=250 -> Acv=500,000 mm2; alpha=.25, phi=.75.
    assert source['threshold_kn']==pytest.approx(.04*.75*.25*math.sqrt(35)*500000/1000)
    assert source['branch']=='LOW_SHEAR_TABLE'
    x=w['minimum_steel']['x'];assert x['actual']==pytest.approx((287+199)*1000/300) and x['limit']==625
    y=w['minimum_steel']['y'];assert y['actual']==pytest.approx((199+127)*1000/300) and y['limit']==300
    assert w['maximum_spacing']['y']['positive']['limit']==450

def test_two_way_minimum_by_face_not_total_and_bottom_depth(actual):
    _,_,_,r=actual;b=r['rc_detailing']['regions']['base'];x=b['minimum_steel']['y']['negative']
    assert x['actual']==pytest.approx(127*1000/300) and x['limit']==540 and has_failure(x)
    # Opposite face provides plenty, but cannot hide a deficient declared tensile face.
    assert b['minimum_steel']['y']['positive']['actual']==pytest.approx(199*1000/300)
    assert b['maximum_spacing']['x']['positive']['limit']==450
    assert b['bottom_foundation_depth']['y']['actual']==210 and b['bottom_foundation_depth']['y']['limit']==150

def test_clear_spacing_horizontal_source_and_conservative_no_wall_substitution(actual):
    _,_,_,r=actual;b=r['rc_detailing']['regions']['base'];q=b['minimum_clear_spacing']['x']['positive']
    assert q['actual']==pytest.approx(280.9) and q['limit']==pytest.approx(80/3)
    assert r['rc_detailing']['regions']['right']['minimum_clear_spacing']['x']['positive']['status']=='NOT_EVALUATED'

def test_straight_development_general_reference_and_epoxy_capping(actual):
    g,s,d,r=actual;q=r['rc_detailing']['development']
    # Independent minimum cb=50 mm -> cb/db>2.5 capped. Grade 420, small bar, Ktr=0.
    expected=420*.8*19.1/(1.1*math.sqrt(35)*2.5)
    assert q['limit']==pytest.approx(expected) and q['actual']==350 and has_failure(q)
    group=prepare_section(.3,s['rc_combined']);bar=_layers(group)['x']['positive']
    dd={**d['development'],"coating":"EPOXY_OR_DUAL","fresh_concrete_below_mm":301}
    epoxy=development_screen(g,group,'base','x','positive',bar,dd)
    assert epoxy['steps']['psi_t']==1.3 and epoxy['steps']['psi_e']==1.5 and epoxy['steps']['psi_t_e_capped']==1.7
    assert epoxy['limit']==pytest.approx(expected*1.7)
    # Small bar well confined and concrete fc=55: 300 mm minimum controls.
    pm=copy.deepcopy(PM);pm['fc_mpa']=55.;group=prepare_section(.3,pm);bar=_layers(group)['y']['negative']
    small=development_screen(g,group,'base','y','negative',bar,{**d['development'],"available_minus_mm":350.,"available_plus_mm":900.})
    assert small['limit']==300

def test_actual_edit_rebind_geometry_and_development_retains_native(actual):
    g,s,d,r=actual;s2=copy.deepcopy(s);layers=s2['rc_combined']['reinforcement'];layers['x']['positive']['centroid_depth_mm']=60.;layers['x']['negative']['centroid_depth_mm']=84.;layers['y']['negative']['centroid_depth_mm']=105.;layers['y']['negative']['spacing_mm']=200.
    stale=run(g,s2,d);assert stale['rc_detailing']['status']=='NOT_EVALUATED' and 'stale' in stale['rc_detailing']['reason']
    # Explicit rebind (only selected source detail changed). Actual FE remains same geometry/stiffness/action.
    d2=copy.deepcopy(d);d2['basis_snapshot']=detailing_basis_snapshot(g,s2);d2['development']['available_minus_mm']=650.
    rr=run(g,s2,d2);same_native(stale,rr);b=rr['rc_detailing']['regions']['base']
    assert rr['rc_detailing']['status']=='REVIEW_INCOMPLETE_DETAILING_ONLY'
    assert not has_failure(b['cover']['x']['positive']) and not has_failure(b['cover']['x']['negative'])
    assert not has_failure(b['minimum_steel']['y']['negative']) and not has_failure(rr['rc_detailing']['development'])
    # Changing detailing only cannot change native mechanical response.
    assert rr['response']==stale['response']
    assert rr['rc_detailing']['source_input_sha256']==rr['input_sha256']!=r['input_sha256']

def test_actual_service_one_way_edit_and_orthogonal_temperature():
    g={**GEOMETRY,"load_level":"SERVICE","case_name":"R20 service actual"};s=copy.deepcopy(SHELL);d=declar(g,s,True);r=run(g,s,d)
    b=r['rc_detailing']['regions']['base'];q=r['rc_detailing']['service_spacing']
    assert q['limit']==pytest.approx(380-2.5*40.45) and q['actual']==300 and has_failure(q)
    assert b['minimum_steel']['y']['limit']==540 and b['minimum_steel']['y']['actual']==pytest.approx((199+127)*1000/300)
    assert b['maximum_spacing']['y']['positive']['limit']==450
    s2=copy.deepcopy(s);s2['rc_combined']['reinforcement']['x']['positive']['spacing_mm']=200.
    stale=run(g,s2,d);assert stale['rc_detailing']['status']=='NOT_EVALUATED'
    d2=copy.deepcopy(d);d2['basis_snapshot']=detailing_basis_snapshot(g,s2);rr=run(g,s2,d2);same_native(stale,rr)
    assert rr['rc_detailing']['service_spacing']['actual']==200 and not has_failure(rr['rc_detailing']['service_spacing'])

def test_actual_high_wall_shear_and_missing_exposure_no_guessed_capacity(actual):
    g,s,d,r=actual;d2=copy.deepcopy(d);d2['wall_inplane']['left']['max_abs_Vu_kn']=100.;d2['wall_inplane']['right']['least_Pu_compression_kn']=-1.;d2['exposures']['base']['negative']='UNKNOWN'
    rr=run(g,s,d2);same_native(r,rr);w=rr['rc_detailing']['regions']
    assert w['left']['independent_inplane_envelope']['branch']=='HIGH_SHEAR_HELD'
    assert all(q['status']=='NOT_EVALUATED' for q in w['left']['minimum_steel'].values())
    assert w['right']['independent_inplane_envelope']['status']=='NOT_EVALUATED'
    assert w['base']['cover']['x']['negative']['status']=='NOT_EVALUATED'

@pytest.mark.parametrize('change',[{'confirmed_ordinary_scope':False},{'confirmed_astm_nominal_layers':False},{'reference':''},{'aggregate_mm':None}])
def test_source_refusal_does_not_change_fe(actual,change):
    g,s,d,r=actual;rr=run(g,s,{**d,**change});same_native(r,rr);assert rr['rc_detailing']['status']=='NOT_EVALUATED'

def test_non_astm_alias_and_no_development_over_extent_held(actual):
    g,s,d,r=actual;s2=copy.deepcopy(s);s2['rc_combined']['reinforcement']['x']['positive']['dia_mm']=20.;d2=declar(g,s2)
    rr=run(g,s2,d2);assert rr['rc_detailing']['status']=='NOT_EVALUATED' and 'nominal' in rr['rc_detailing']['reason']
    d3=copy.deepcopy(d);d3['development']['available_plus_mm']=1800.;rr=run(g,s,d3);assert rr['rc_detailing']['development']['status']=='NOT_EVALUATED'
    assert 'physical region length' in rr['rc_detailing']['development']['reason']

def test_service_no_unfactored_or_wrong_member_scope(actual):
    g,s,d,r=actual;d2=copy.deepcopy(d);d2['service']={'axis':'x','face':'positive','case_name':g['case_name'],'confirmed_one_way_service_tension_face':True,'fs_mpa':280.,'reference':'TEST'}
    rr=run(g,s,d2);assert rr['rc_detailing']['service_spacing']['status']=='NOT_EVALUATED' and 'SERVICE' in rr['rc_detailing']['service_spacing']['reason']
