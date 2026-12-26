import json, math
import numpy as np
import pytest
from core.staad_import import parse_staad
from core.staad_import_mapping import map_geometry, source_axes, property_candidates, transform
from core.bs_sections import BS_SECTIONS
from test_staad_import import SOURCE

def test_source_axis_and_support_mapping_json_roundtrip():
    p=json.loads(json.dumps(parse_staad(SOURCE)))
    result=map_geometry(p)
    assert result['geometry']['joint_ports'][2]['xyz_m']==[2,1,0]
    s=result['geometry']['supports'][1]
    assert s['restraint_6dof']==[True,True,False,True,False,True]
    assert s['spring_stiffness_6dof']['RY']==pytest.approx(2*180/math.pi)
    assert result['geometry']['members'][1]['releases_j']==[False,False,False,False,False,True]
    assert result['mechanics']['7']['material_si']['G']==pytest.approx(2e8/2.6)
    assert result['source_elastic_geometry_ready'] and not result['solve_ready']
    assert result['design_status']=='NOT_EVALUATED'

@pytest.mark.parametrize('up',['Y','Z'])
@pytest.mark.parametrize('b',[[1,3,2],[0,1,0],[0,-1,0],[0,0,2],[0,0,-2],[-2,0,0]])
@pytest.mark.parametrize('beta',[0,37,-90])
def test_axes_right_handed_and_incidence(up,b,beta):
    R=source_axes([0,0,0],b,up,beta); T=transform(up)
    assert np.allclose(R@R.T,np.eye(3),atol=1e-12)
    assert np.linalg.det(R)==pytest.approx(1)
    assert np.allclose(R[0],np.array(b)/np.linalg.norm(b))
    assert np.linalg.det(T)==pytest.approx(1)

def test_z_up_horizontal_and_vertical_convention():
    assert np.allclose(source_axes([0,0,0],[1,0,0],'Z'),np.eye(3))
    assert np.allclose(source_axes([0,0,0],[0,0,1],'Z'),[[0,0,1],[0,1,0],[-1,0,0]])

def test_ref_projection_and_incompatible_orientation_hold():
    assert np.allclose(source_axes([0,0,0],[1,0,0],'Y',ref=[.5,0,2])[1],[0,0,1])
    assert np.allclose(source_axes([0,0,0],[1,0,0],'Z',ref=[.5,-2,0])[2],[0,-1,0])
    with pytest.raises(ValueError):source_axes([0,0,0],[1,0,0],'Y',ref=[2,0,0])
    with pytest.raises(ValueError):source_axes([0,0,0],[1,0,0],'Y',beta=90,ref=[0,1,0])

def test_pris_matching_is_suggestion_not_selection():
    n,s=next(iter(BS_SECTIONS.items()))
    p={'AX':s.A,'IX':s.J,'IY':s.Iyy,'IZ':s.Ixx}
    c=property_candidates(p,{n:s})
    assert any(x['section']==n and not x['rotated_90'] for x in c)
    assert not property_candidates({**p,'AX':2*s.A},{n:s})
    assert not property_candidates({'AX':s.A},{n:s})

def test_missing_properties_and_duplicate_assignment_fail_closed():
    bad=SOURCE.replace('POISSON 0.3 ALL','POISSON 0.3 ALL\nPOISSON 0.25 ALL').replace('IZ 3000000','')
    result=map_geometry(parse_staad(bad))
    assert not result['source_elastic_geometry_ready']
    assert any('Repeated constant' in x['reason'] for x in result['holds'])
    assert any('Unresolved source section' in x['reason'] for x in result['holds'])



def test_table_designation_not_misrepresented_as_source_stiffness():
    n,s=next(iter(BS_SECTIONS.items()))
    text=SOURCE.replace('_STEEL PRIS AX 1000 IX 1000000 IY 2000000 IZ 3000000','_STEEL TABLE ST '+n)
    result=map_geometry(parse_staad(text),{n:s})
    assert not result['source_elastic_geometry_ready']
    assert result['mechanics']['7']['properties_si']=={}
    assert result['geometry']['members'][0]['provenance']['section_candidates'][0]['match']=='DESIGNATION_ONLY_REQUIRES_SOURCE_TABLE_EDITION'
