"""Independent bounded contact witness validation; never hide wrong new receipt."""
import copy
import pytest
from matched_audit_receipts import validate_rigid_pad_witnesses

MODEL={'foundations':[{'id':'F','B_m':2.,'L_m':2.,'center_xz_m':[3.,4.]}]}
CASE={'soil_contact':{'status':'EQUILIBRIUM','vertices':[[-1,0],[0,-1],[1,-1],[1,1],[-1,1]],'pressure_coefficients':[24,24,24],'area_pct':87.5},'net_compression_kn':100.,'moment_at_underside_knm':[-29.,1.,29.], 'rigid_contact_stability_geometry':{'status':'REVIEW_RIGID_CONTACT_GEOMETRY_ONLY','engineering_qualified':False,'reason':'Exact geometry only','normal_kn':100.,'pressure_centroid_relative_xz_m':[.29,.29],'pressure_centroid_world_xz_m':[3.29,4.29],'centroid_to_footprint_edge_m':[.71,.71],'pressure_first_moment_xz_knm':[29.,29.],'pressure_force_first_moment_residual':[0.,0.,0.],'contact_area_m2':3.5,'contact_fraction':.875,'reported_underside_moment_xyz_knm':[-29.,1.,29.]}}
def wrap(c):return {'component_design':{'foundations':{'F':{'cases':{'ULS':c}}}}}

def test_exact_clipped_polygon_and_strict_one_field_removal():
 c=copy.deepcopy(CASE);r=wrap(c);assert validate_rigid_pad_witnesses(r,MODEL)=={'rigid_contact_geometry_cases':1,'rigid_contact_geometry_held_cases':0};assert c=={k:v for k,v in CASE.items() if k!='rigid_contact_stability_geometry'};assert 'rigid_contact_stability_geometry' in CASE

@pytest.mark.parametrize('field,bad',[('normal_kn',101),('pressure_first_moment_xz_knm',[29,-29]),('contact_area_m2',3.6),('contact_fraction',.9),('pressure_centroid_world_xz_m',[.29,.29]),('reported_underside_moment_xyz_knm',[29,1,29]),('status','PASS'),('engineering_qualified',True),('pressure_force_first_moment_residual',[0,1,0])])
def test_tampered_witness_not_removed(field,bad):
 c=copy.deepcopy(CASE);c['rigid_contact_stability_geometry'][field]=bad
 with pytest.raises(AssertionError):validate_rigid_pad_witnesses(wrap(c),MODEL)
 assert 'rigid_contact_stability_geometry' in c

def test_absent_or_wrong_case_is_not_silently_removed():
 c=copy.deepcopy(CASE);del c['rigid_contact_stability_geometry']
 with pytest.raises(AssertionError):validate_rigid_pad_witnesses(wrap(c),MODEL)
 c=copy.deepcopy(CASE);c['moment_at_underside_knm'][0]=29
 with pytest.raises(AssertionError):validate_rigid_pad_witnesses(wrap(c),MODEL)

def test_non_equilibrated_contact_only_explicit_hold():
 c={'soil_contact':{'status':'NO_EQUILIBRIUM'},'rigid_contact_stability_geometry':{'status':'NOT_EVALUATED','engineering_qualified':False,'reason':'No contact'}}
 assert validate_rigid_pad_witnesses(wrap(c),MODEL)['rigid_contact_geometry_held_cases']==1
