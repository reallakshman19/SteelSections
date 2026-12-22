"""F01: independently confirmed bearing must follow the whole joint, not just loaded member."""
from dataclasses import replace
import pytest
from core.workbench_joint_connections import bearing_context
from core.workbench_schema import ProjectModel, JointPort, PhysicalMember, SupportAssembly, InterfaceLoad, compute_model_hashes
from core.workbench_solver import solve_workbench_v2

EC='EUROCODE_EN1993_EN1992'


def model_for_bearing(force=130.0, confirmed=True):
    xyz=[(0.,0.,0.),(2.,0.,0.),(4.,0.,0.)]
    ports=tuple(JointPort(k,v) for k,v in zip('ABC',xyz))
    members=(PhysicalMember('M1','A','B',*xyz[0],*xyz[1],'UB 254x146x31','beam'),
             PhysicalMember('M2','B','C',*xyz[1],*xyz[2],'UB 254x146x37','beam'))
    # Equal and opposite free-end couple cancels 2m shear lever at B.
    load=InterfaceLoad('L','Pure shear at B','port','C',xyz[2],action_reference='target',actions_by_case={'D':{'FY':-force,'MZ':2*force}})
    model=ProjectModel(joint_ports=ports,members=members,supports=(SupportAssembly('SA','A',xyz[0]),),
        interface_loads=(load,),code_basis=EC,load_combinations={'ULS':{'U':{'D':1.}},'SLS':{'S':{'D':1.}}},
        metadata={'include_self_weight':False,'skip_steel_design':True})
    spec={'member_id':'M2','end':'i','port_id':'B','section':members[1].section,
        'axis_xyz':[1.,0.,0.],'rotation_deg':0.,'rotated_90':False,'code_basis':EC,'type':'bolt','plane':'x',
        'reference':'Controlled 4-bolt equal shear, explicit manual part resistance','offset_nuv_mm':[0,0,0],
        'bolts_uv_mm':[[-100,-50],[-100,50],[100,-50],[100,50]],'shear_capacity_kn':100.,'tension_capacity_kn':100.,
        'bearing_parts':[{'name':'supporting web','u_pos':35.,'u_neg':35.,'v_pos':35.,'v_neg':35.}]}
    if confirmed:spec['bearing_context']=bearing_context(model,'B')
    return replace(model,design_opts={'joint_connection_checks':[spec]})


def check(m):
    r=solve_workbench_v2(m)
    rec=r['component_design']['joint_connections']['checks'][0]
    return rec,rec['cases']['U']


def test_other_connected_member_change_withholds_stale_bearing_only():
    m=model_for_bearing();rec,c=check(m)
    assert rec['bearing_basis_status']=='CURRENT'
    assert c['bearing']['status']=='REVIEW'
    assert c['bearing']['ur_lower_bound']==pytest.approx(130./4/35.)
    assert c['status']=='REVIEW' and c['bolt_component_status']=='REVIEW'
    swapped=replace(m,members=(replace(m.members[0],section='UB 203x102x23'),m.members[1]))
    rec,r=check(swapped)
    assert rec['bearing_basis_status']=='RECONFIRM_REQUIRED'
    assert r['bearing']['status']=='NOT_EVALUATED' and r['bearing']['parts']==[]
    assert r['status']=='NOT_EVALUATED' and r['bolt_component_status']=='REVIEW'
    assert r['individual_shear_ur']==pytest.approx(c['individual_shear_ur'])
    assert r['joint_balance']['status']=='PASS'
    # A fresh explicit reconfirmation is a design-only change, not stiffness/load.
    spec={**swapped.design_opts['joint_connection_checks'][0],'bearing_context':bearing_context(swapped,'B')}
    reconfirmed=replace(swapped,design_opts={'joint_connection_checks':[spec]})
    assert check(reconfirmed)[1]['bearing']['status']=='REVIEW'
    before,after=compute_model_hashes(swapped),compute_model_hashes(reconfirmed)
    assert all(before[k]==after[k] for k in ('geometry_sha256','stiffness_sha256','load_sha256'))
    assert before['canonical_sha256']!=after['canonical_sha256']


def test_load_edit_and_json_round_trip_preserve_confirmed_context():
    m=model_for_bearing();less=model_for_bearing(120.)
    changed=replace(m,interface_loads=less.interface_loads)
    reopened=ProjectModel.from_dict(changed.to_dict())
    rec,c=check(reopened)
    assert rec['bearing_basis_status']=='CURRENT'
    assert c['bearing']['ur_lower_bound']==pytest.approx(120./4/35.)


@pytest.mark.parametrize('change',['grade','rotation','missing'])
def test_other_basis_changes_and_legacy_missing_receipt(change):
    m=model_for_bearing(confirmed=change!='missing')
    if change=='grade':m=replace(m,grade='S355')
    if change=='rotation':m=replace(m,members=(replace(m.members[0],rotation_deg=10.),m.members[1]))
    rec,c=check(m)
    assert rec['bearing_basis_status']=='RECONFIRM_REQUIRED'
    assert c['bearing']['status']=='NOT_EVALUATED'
    assert c['status']=='NOT_EVALUATED'


def test_stale_bearing_does_not_mask_known_bolt_group_failure():
    m=model_for_bearing(500.,confirmed=False);rec,c=check(m)
    assert c['bearing']['status']=='NOT_EVALUATED'
    assert c['bolt_component_status']=='FAIL' and c['status']=='FAIL'
    assert c['individual_shear_ur']==pytest.approx(1.25)


def test_catalog_revision_invalidates_manual_bearing_without_changing_bolt_mechanics(monkeypatch):
    from core import engineering_db
    m=model_for_bearing(); prior=engineering_db.catalog_sha256_bundle()
    monkeypatch.setattr(engineering_db,"catalog_sha256_bundle",lambda: {**prior,"sections_sha256":"0"*64})
    rec,c=check(m)
    assert rec["bearing_basis_status"]=="RECONFIRM_REQUIRED"
    assert c["bearing"]["status"]=="NOT_EVALUATED" and c["bolt_component_status"]=="REVIEW"
