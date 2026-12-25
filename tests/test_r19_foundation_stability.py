import copy, json, math
from pathlib import Path
import pytest
from core.foundation_stability import SCHEMA,contact_result,friction_witness,transport,assess_trench_stability
from core.foundation_resistance import trench_basis_snapshot
from core.contact_polygon import solve_contact
from core.trench_shell import solve_trench_shell
from test_r15d_trench_shell import G,soil
from test_r15d_coupled_sleeper import run

ROOT=Path(__file__).parents[1]

def points(ns=(50,50)):
    return [dict(id=str(i),x_m=x,z_m=0,area_m2=a,normal_kn=n) for i,(x,a,n) in enumerate(zip((-1,1) if len(ns)==2 else (-1,0,1),(1,1) if len(ns)==2 else (.5,1,.5),ns))]

def test_rigid_rectangle_biaxial_closed_form_existing_method():
    # Independent clipped affine q=24 max(0,1+x+z) on square [-1,1]^2.
    # Integrals of positive affine = 100 kN; first moments 29 kNm each.
    for sx,sz in ((1,1),(-1,1),(1,-1),(-1,-1)):
        r=solve_contact(100,29*sz,29*sx,2,2)
        assert (r.q_min,r.q_max,r.area_pct)==pytest.approx((0,72,87.5),abs=1e-6)
        assert r.pressure_coefficients==pytest.approx((24,24*sx,24*sz),abs=1e-6)
    r=solve_contact(100,10,10,2,2);assert (r.q_min,r.q_max,r.area_pct)==pytest.approx((10,40,100))
    assert solve_contact(100,0,100,2,2).status=="NO_EQUILIBRIUM"


def test_actual_vector_datum_transport_and_pressure_moment():
    assert transport([8,0,6],[0,5,0],[3,2,4],[1,0,1])==([8.,0.,6.],[12.,17.,-16.])
    c=contact_result(points((75,25)),(1,.5,(1,0)))
    assert c['normal_kn']==100 and c['pressure_centroid_xz_m']==[-.5,0]
    assert c['reaction_moment_about_centroid_xyz_knm']==[0,0,-50]
    assert c['centroid_to_footprint_edge_m']==[.5,.5]
    assert c['contact_fraction']==1
    c=contact_result(points((100,0)),(1,.5,(1,0)))
    assert c['contact_fraction']==.5 and c['centroid_to_footprint_edge_m']==[0,.5]


def test_independent_two_point_pure_and_combined_friction():
    c=contact_result(points(),(1,.5,(1,0)))
    p=friction_witness(c,[12,16],0,.4);assert p['witness']['max_trial_ur']==pytest.approx(.5)
    p=friction_witness(c,[0,0],20,.4);assert p['witness']['max_trial_ur']==pytest.approx(.5)
    p=friction_witness(c,[0,20],10,.4);assert p['witness']['max_trial_ur']==pytest.approx(.75)
    assert p['witness']['points'][0]['trial_reaction_xz_kn']==pytest.approx([0,15]) and p['witness']['points'][1]['trial_reaction_xz_kn']==pytest.approx([0,5])
    assert p['witness']['residual_xyz']==pytest.approx([0,0,0],abs=1e-12)
    assert p['status']=="REVIEW_STATIC_ADMISSIBLE_ONLY"
    # Individually translation 30<40 and yaw20<40, but left node must
    # carry z=(30+20)/2=25>20. Dual rigid virtual twist gives 50>40.
    p=friction_witness(c,[0,30],20,.4)
    assert p['translation_upper_ratio']==.75 and p['yaw_upper_ratio']==.5
    assert p['status']=="FAIL_NECESSARY_FRICTION_BOUND"
    assert "COMBINED_VIRTUAL_WORK_UPPER_BOUND" in p['exceeded_necessary_bounds']
    assert p['governing_sampled_virtual_work_bound']['ratio']==pytest.approx(1.25)
    assert friction_witness(c,[30,30],0,.4)['status']=="FAIL_NECESSARY_FRICTION_BOUND"
    assert friction_witness(c,[0,0],41,.4)['status']=="FAIL_NECESSARY_FRICTION_BOUND"


def test_conservative_trial_cannot_be_a_false_fail():
    c=contact_result(points((20,60,20)),(1,.5,(1,0)))
    # Explicit independent feasible allocation. A pressure-weighted allocation
    # for SAME wrench exceeds a disk: diagnostic must hold, never infer failure.
    ts=[[0.,0.],[-6.,15.],[-1.5,7.7]]
    assert all(math.hypot(*t)<=.4*p['normal_kn'] for t,p in zip(ts,c['points']))
    fx,fz=sum(t[0] for t in ts),sum(t[1] for t in ts);my=-sum(t[1]*p['x_m'] for t,p in zip(ts,c['points']))
    p=friction_witness(c,[fx,fz],my,.4)
    assert p['status']=="NOT_EVALUATED" and not p['witness']['admissible']
    assert p['witness']['max_trial_ur']>1 and not p['exceeded_necessary_bounds']


def test_invalid_or_tensile_contact_is_refused():
    with pytest.raises(ValueError,match="tensile"):contact_result(points((101,-1)),(1,.5,(1,0)))
    with pytest.raises(ValueError,match="area"):contact_result(points(),(1,1,(1,0)))
    with pytest.raises(ValueError,match="outside"):contact_result([*points()[:-1],{**points()[-1],"x_m":2}],(1,.5,(1,0)))


def declaration(case,level,kind):
    return dict(schema=SCHEMA,confirmed=True,case_name=case,level=level,source="Synthetic explicit friction and model-contact basis only",action_reference="Synthetic exact concurrent ground-plane action",vertical_basis_confirmed=True,horizontal_path_confirmed=True,mu=.4,factor=1.5 if level=="SLS" else .7,resistance_level="ALLOWABLE_SERVICE" if level=="SLS" else "FACTORED_STRENGTH",action_basis="EXTERNAL_WRENCH_NO_FRAME_REALLOCATION" if kind=="sleeper" else "SHELL_HORIZONTAL_ANCHOR_REPLACEMENT_ONLY",minimum_contact_fraction=.1,contact_limit_reference="Synthetic explicit tributary area criterion; not project geotech")


def coupled_fixture():
    m=json.loads((ROOT/'data/examples/R16_coupled_resistance.json').read_text());m['project_id']='R19-SYNTHETIC-STABILITY-PORTAL';m['metadata'].pop('foundation_resistance_reviews',None)
    current=run(m);basis=current['coupled_sleeper_studies']['SL']['resistance_study_basis_sha256']
    cases={}
    for n,lev,h,torque in [('S','SLS',.2,.02),('U','ULS',10.,0.)]:
        cases[n]={**declaration(n,lev,'sleeper'),"ground_y_m":-.35,"external_wrench":{"xyz_m":[1.,-.35,0.],"force_kn":[h,0.,0.],"moment_knm":[0.,torque,0.]}}
    m['metadata']['foundation_stability_reviews']={'SL':dict(schema=SCHEMA,confirmed=True,study_basis_sha256=basis,cases=cases)}
    return m,current


def test_native_actual_sleeper_contact_and_wrench_and_stale():
    m,before=coupled_fixture();after=run(m);o=after['coupled_sleeper_studies']['SL'];r=o['foundation_stability'];assert r['status']=="FAIL_BOUNDED_SCREEN",r
    assert o['cases']==before['coupled_sleeper_studies']['SL']['cases']
    assert after['analysis_status']=='FAIL' and before['analysis_status']!='FAIL'
    for case,N in [('S',3.),('U',4.05)]:
        c=r['cases'][case];assert c['base_centroid_xyz_m']==[1.,-.35,0.]
        for mesh in ('coarse','fine'):
            real=c['meshes'][mesh];assert real['contact']['normal_kn']==pytest.approx(N,abs=1e-6)
            assert max(abs(v) for v in real['contact']['vertical_balance_residual_kn_knm'])<1e-6
            assert real['contact']['lifted_or_touchdown_count']>0
            assert real['contact']['overturning_scope'].startswith('LONGITUDINAL')
            assert c['engineering_qualified'] is False
    assert r['cases']['S']['meshes']['fine']['friction']['status']=="REVIEW_STATIC_ADMISSIBLE_ONLY",r['cases']['S']
    assert r['cases']['U']['meshes']['fine']['friction']['status']=="FAIL_NECESSARY_FRICTION_BOUND"
    assert r['cases']['U']['meshes']['fine']['friction']['translation_upper_kn']==pytest.approx(.4*.7*4.05,abs=1e-7)
    # Force at an elevated datum produces omitted overturning moment; never
    # reuse old vertical normals with that unmodelled moment. Case mix refused.
    for edit in ('datum','case','path','level'):
        bad=copy.deepcopy(m);d=bad['metadata']['foundation_stability_reviews']['SL']['cases']['S']
        if edit=='datum':d['external_wrench']['xyz_m'][1]=0
        if edit=='case':d['case_name']='U'
        if edit=='path':d['action_basis']='FRAME_REACTION_REALLOCATION'
        if edit=='level':d['resistance_level']='FACTORED_STRENGTH'
        z=run(bad)['coupled_sleeper_studies']['SL']['foundation_stability']['cases']['S'];assert z['status']=="NOT_EVALUATED",z
    m['interface_loads'][1]['actions_by_case']['D']['FY']=6.
    assert run(m)['coupled_sleeper_studies']['SL']['foundation_stability']['status']=="NOT_EVALUATED"


def test_actual_trench_uplift_overturning_mirror_and_refinement():
    for side,sign in [('left',1),('right',-1)]:
        for n in (4,6):
            g={**G,'left_bottom_kpa':30 if sign==1 else 0,'right_bottom_kpa':30 if sign==-1 else 0,'load_level':'SERVICE'}
            sh=soil(base_down_kpa=35.,mesh_height=n,mesh_transverse=n)
            d={**declaration(g['case_name'],'SLS','trench'),'basis_snapshot':trench_basis_snapshot(g,sh)}
            baseline=solve_trench_shell(g,sh);result=solve_trench_shell(g,{**sh,'foundation_stability':d});r=result['foundation_stability'];assert r['status']=="FAIL_BOUNDED_SCREEN",r
            assert baseline['soil_contact']==result['soil_contact']
            c=r['meshes']['current']['contact'];assert r['base_centroid_xyz_m']==pytest.approx([0,0,1]);assert r['external_force_kn']==pytest.approx([60*sign,-119,0],abs=1e-7)
            # actual applied overturning about centroid: -60*(.15+2/3)=-49 kNm about Z.
            assert r['external_moment_about_base_centroid_knm']==pytest.approx([0,0,-49*sign],abs=1e-7)
            assert c['reaction_moment_about_centroid_xyz_knm'][2]==pytest.approx(49*sign,abs=1e-6)
            assert c['pressure_centroid_xz_m'][0]==pytest.approx(49*sign/119,abs=1e-6)
            assert c['lifted_or_touchdown_count']>0 and c['centroid_to_footprint_edge_m'][0]==pytest.approx(.85-49/119,abs=1e-6)
            assert r['meshes']['current']['friction']['translation_upper_kn']==pytest.approx(.4*119/1.5,abs=1e-6)
            assert r['meshes']['current']['friction']['status']=="FAIL_NECESSARY_FRICTION_BOUND"
            stale=copy.deepcopy(result);stale['inputs']['shell']['base_down_kpa']=36
            assert assess_trench_stability(stale,d)['status']=="NOT_EVALUATED"
            spoof=copy.deepcopy(result);spoof['load_basis']['applied_moment_about_origin_knm'][2]+=3
            assert assess_trench_stability(spoof,d)['status']=="NOT_EVALUATED"


def test_current_rigid_pad_component_exact_pressure_stability_geometry():
    from core.workbench_schema import FoundationSpec,SupportAssembly
    from core.foundation_detail import foundation_weights
    from core.workbench_foundation import foundation_screen
    f=FoundationSpec("P","isolated_pad",("S",),center_xz_m=(3.,2.),B_m=2,L_m=2,h_m=.4,pedestal_m=.4,pedestal_h_m=.2,overburden_m=0.,q_allow_kpa=100.,mu_soil=.4)
    s=SupportAssembly("S","A",(3.,0.,2.),foundation_id="P")
    w=foundation_weights(4,.4,.16,.2,0.,18.,None,None)
    R=100-w["pad_kn"]-w["pedestal_kn"]-w["soil_kn"]
    a=dict(Fx_kn=0.,Fy_kn=R,Fz_kn=0.,Mx_knm=-29.,My_knm=0.,Mz_knm=29.)
    out=foundation_screen(f,[s],{"A":{"SLS_combos":{"S":a}}},{},{"S":{"D":1.}},"EUROCODE_EN1993_EN1992")
    c=out["cases"]["S"];r=c["rigid_contact_stability_geometry"]
    assert r["status"]=="REVIEW_RIGID_CONTACT_GEOMETRY_ONLY",r
    assert c["soil_contact"]["q_max"]==pytest.approx(72,abs=1e-6)
    assert r["normal_kn"]==pytest.approx(100,abs=1e-6) and r["contact_fraction"]==pytest.approx(.875,abs=1e-6)
    assert r["pressure_centroid_world_xz_m"]==pytest.approx([3.29,2.29],abs=1e-6)
    assert r["centroid_to_footprint_edge_m"]==pytest.approx([.71,.71],abs=1e-6)
    assert max(abs(x) for x in r["pressure_force_first_moment_residual"])<1e-6 and not r["engineering_qualified"]


def test_case_contact_fraction_explicit_failure_and_source_refusal():
    m,_=coupled_fixture();rec=m["metadata"]["foundation_stability_reviews"]["SL"]["cases"]["S"]
    rec["minimum_contact_fraction"]=.9
    a=run(m)["coupled_sleeper_studies"]["SL"]["foundation_stability"]["cases"]["S"]
    assert a["status"]=="FAIL_BOUNDED_SCREEN" and a["common_failed_limit_families"]==["contact_criterion"]
    assert all(c["friction"]["status"]=="REVIEW_STATIC_ADMISSIBLE_ONLY" and c["contact_criterion"]["status"]=="FAIL_CONTACT_FRACTION" for c in a["meshes"].values())
    rec["contact_limit_reference"]=""
    assert run(m)["coupled_sleeper_studies"]["SL"]["foundation_stability"]["cases"]["S"]["status"]=="NOT_EVALUATED"
    rec["minimum_contact_fraction"]=None
    assert run(m)["coupled_sleeper_studies"]["SL"]["foundation_stability"]["cases"]["S"]["status"]=="REVIEW_INCOMPLETE"


def test_discrete_yaw_failure_never_claims_physical_width_failure():
    m,_=coupled_fixture();d=m["metadata"]["foundation_stability_reviews"]["SL"]["cases"]
    del d["U"]
    d["S"]["external_wrench"]["moment_knm"][1]=10.
    r=run(m);o=r["coupled_sleeper_studies"]["SL"]["foundation_stability"]
    assert o["status"]=="REVIEW_DISCRETE_WRENCH_INFEASIBLE" and r["analysis_status"]!="FAIL"
    for mesh in o["cases"]["S"]["meshes"].values():
        f=mesh["friction"];assert f["status"]=="FAIL_NECESSARY_FRICTION_BOUND" and f["failure_scope"]=="DISCRETE_FIXED_NORMALS_AND_POINT_LEVER_ARMS_ONLY"
        assert not f["physical_yaw_or_combined_capacity_qualified"] and "NET_TRANSLATIONAL_UPPER_BOUND" not in f["exceeded_necessary_bounds"]
