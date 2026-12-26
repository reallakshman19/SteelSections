"""Frozen independent reference compared via the actual native/worker API."""
import hashlib,json,pytest
from core.design_api import design_json
from core.industrial_qualification_register import catalogue,download,Compare
CASES=catalogue()['cases']
RECIPES=[(c['id'],r['id']) for c in CASES for r in c['recipes']]

def call(command,**kw):return json.loads(design_json(json.dumps(dict(command=command,**kw))))

@pytest.mark.parametrize('case,recipe',RECIPES)
def test_actual_industrial_reference(case,recipe):
 c=next(c for c in CASES if c['id']==case);r=call('industrial_qualification_run',case_id=case,recipe_id=recipe)
 assert r['comparison']=='MATCH_INDEPENDENT_REFERENCE',r['failures'][:5]
 assert r['checked_numeric_values']>0 and r['failure_count']==0 and not r['engineering_qualified']
 assert r['model_sha256']==c['model_semantic_sha256'] and r['source_normalized_lf_sha256']==c['source_git_sha256']
 if recipe=='participation-hold':assert r['result']['spectrum_qualification']=='HOLD_INSUFFICIENT_PARTICIPATION'
 elif recipe in ('cqc','srss'):
  assert r['result']['spectrum_qualification']=='REVIEW_ONLY'
  assert set(r['result']['directional_peak']) >= {'node_peak_m_rad','support_peak_kn_knm','member_end_peak_local_kn_knm'}
  assert 'unsigned' in r['result']['directional_peak']['basis']

@pytest.mark.parametrize('c',CASES,ids=[x['id'] for x in CASES])
def test_projection_source_identity(c):
 r=download(c['id']);m=json.loads(r['model_json']);assert hashlib.sha256(r['model_json'].encode()).hexdigest()==c['model_semantic_sha256'];assert not m['foundations'] and not m.get('sleepers') and 'coupled_sleeper_studies' not in m['metadata'];assert all(not s.get('foundation_id') and not s.get('sleeper_id') for s in m['supports']);assert not r['engineering_qualified'];assert c['source_git_sha256']==r['source_normalized_lf_sha256']

@pytest.mark.parametrize('actual',[{'signed':[-1,2]},{'signed':[1]},{'signed':[1,2],'extra':1},{'signed':[True,2]},{'signed':[float('nan'),2]}])
def test_independent_comparator_refuses_adverse_values(actual):
 x=Compare();x.compare('test',actual,{'signed':[1,2]});assert x.failures

def test_refuse_unknown_reference():
 with pytest.raises(ValueError):download('../unknown')
 with pytest.raises(ValueError):call('industrial_qualification_run',case_id=CASES[0]['id'],recipe_id='../unknown')
