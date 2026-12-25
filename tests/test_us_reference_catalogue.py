"""Pinned manufacturer geometry; actual 8 cantilever hand-mechanics controls."""
import copy,json,math,hashlib
from pathlib import Path
import pytest
from core.published_supplement import registry_us01,validate_us_reference,bindings,SHA256_US01
from core.workbench_schema import ProjectModel
from core.solve_api import solve_json
from core.bs_sections import BS_SECTIONS
BASE=Path(__file__).parent/'fixtures/us-source-reference-cantilever.json'
DATA=Path(__file__).parents[1]/'data/published_us_reference_r01.json'

def test_source_custody():
    assert hashlib.sha256(DATA.read_bytes()).hexdigest()==SHA256_US01
    assert len(BS_SECTIONS)==89 and len(registry_us01())==8
    d=json.loads(DATA.read_text())
    for field,value in [('Ixx',.01),('u',.85),('elastic_reference_only',False),('Zxx',.00001)]:
        bad=copy.deepcopy(d);bad['records'][0][field]=value
        with pytest.raises(ValueError):validate_us_reference(bad)
    assert len(bindings(registry_us01()))==8
    for name in registry_us01():assert bindings([name])=={name:SHA256_US01}

@pytest.mark.parametrize('name',sorted(registry_us01()))
def test_actual_source_shape_cantilever(name):
    raw=json.loads(BASE.read_text());sec=registry_us01()[name];raw['members'][0]['section']=name
    raw['metadata']['published_section_bindings']={name:SHA256_US01}
    r=json.loads(solve_json(json.dumps(raw)))['result']
    expected=30*2**3/(3*205000*1000*sec.Ixx)*1000
    actual=abs(r['node_displacements_all']['US-SERVICE']['B'][1])*1000
    assert math.isclose(actual,expected,rel_tol=.001),(actual,expected)
    assert math.isclose(r['reactions']['A']['ULS_combos']['US-ULS']['Fy_kn'],44,abs_tol=1e-7)
    assert all(v['status']=='PASS' for v in r['equilibrium_by_combo'].values())
    assert r['steel_design']['members']['M']['Status']=='NOT_EVALUATED'
    assert any('ELASTIC_REFERENCE_ONLY' in w for w in r['analysis_warnings'])
