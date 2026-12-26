import copy,json,math
from pathlib import Path
import pytest
from core.us_asce_directional import SCHEMA,generate_project_directional,assess_applied_directional
from core.us_asce_seismic import assess_applied_seismic
from core.workbench_schema import ProjectModel
from core.us_code_basis import us_basis_gaps
from core.us_aci_group_binding import nonseismic_case_provenance
from core.solve_api import solve_json
from core.design_api import design_json
ROOT=Path(__file__).parents[1]

def fixture():
    m=json.loads((ROOT/'data/examples/R23_ASCE_orthogonal_rack.json').read_text());return m,m['metadata']['r23_directional_draft']

def applied(m,g):
    m=copy.deepcopy(m);m['load_combinations']['ULS']=g['combinations'];m['design_opts']['us_asce_seismic_receipt']={k:g[k] for k in ('schema','input','source_basis_sha256','input_sha256','factors_sha256')};return m

def signed_reaction_total(model,result,name,group='ULS'):
    F=[0.]*3;M=[0.]*3
    for s in model['supports']:
        a=result['reactions'][s['port_id']][group+'_combos'][name];f=[a[k] for k in ('Fx_kn','Fy_kn','Fz_kn')];m=[a[k] for k in ('Mx_knm','My_knm','Mz_knm')];x,y,z=s['xyz_m']
        for j,t in enumerate(f):F[j]+=t
        M[0]+=m[0]+y*f[2]-z*f[1];M[1]+=m[1]+z*f[0]-x*f[2];M[2]+=m[2]+x*f[1]-y*f[0]
    return F+M

def test_independent_four_direction_actual_source_wrenches_and_mta():
    m,i=fixture();r=generate_project_directional(m,i)
    assert r['schema']==SCHEMA and r['ordinary_apply_eligible'] and not r['engineering_qualified']
    assert r==json.loads(design_json(json.dumps({'command':'us_asce_directional_generate','model':m,'input':i})))
    assert r['directional_wrenches']['X+']['TOP']['force']==[10,0,0]
    assert r['directional_wrenches']['X+']['TOP']['moment_about_level_origin']==[0,-30,0]
    assert r['directional_wrenches']['Z-']['TOP']['force']==[0,0,-8]
    assert r['directional_wrenches']['Z-']['TOP']['moment_about_level_origin']==[0,16,0]
    for x in r['accidental_witnesses']:
        assert x['amplification']['Ax']==pytest.approx((1.5/(1.2*1.0))**2)
        expected=(4.6875 if x['direction'][0]=='X' else 2.5)*(1 if x['variant']=='PLUS_MY' else -1)
        assert x['required_My_knm']==pytest.approx(expected)
        assert x['actual_wrench']['force']==pytest.approx([0,0,0])
        assert x['actual_wrench']['moment_about_level_origin']==pytest.approx([0,expected,0])
    assert len(r['accidental_witnesses'])==8
    assert len([x for x in r['rows'] if x['stage']=='ORDINARY_SEISMIC'])==96
    assert r['service_review']['combinations']==m['load_combinations']['SLS'] and len(r['service_review']['strength_only_cases'])==12


def expected_orth(o):
    sixth=o['clause'].endswith('-6');D=1.36 if sixth else .74;F=1.2 if sixth else .9;L=1 if sixth and 'L:1' in o['variable_choices'] else 0
    major,minor=o['primary_direction'],o['secondary_direction'];a=o['accidental_direction'];tag=o['accidental_variant'];sgn=1 if tag=='PLUS_MY' else -1
    scale=1.3 if a==major else .39
    FX=FZ=0.;My=0.;horizontal_factors={}
    for d,k in ((major,1.3),(minor,.39)):
        v=1 if d[1]=='+' else -1;horizontal_factors['Q'+d]=k
        if d[0]=='X':FX+=10*v*k;My+=-3*10*v*k
        else:FZ+=8*v*k;My+=-2*8*v*k
    My+=(4.6875 if a[0]=='X' else 2.5)*sgn*scale
    torsion_id='MTA-'+a+('+' if sgn==1 else '-');vf={'D':D,'F':F,**({'L':1.} if L else {}),**horizontal_factors,torsion_id:scale}
    N=10*D+5*F+20*L
    # Independent fixed base balance of actual external forces and moments
    # about origin: at y=3, D/F/L at x=-2,z=-3; inherent yaw from X at
    # z=-3, Z at x=2, and source Mta pure signed moment only.
    want=[-FX,N,-FZ,3*N-3*FZ,-My,-2*N+3*FX]
    return vf,want


def test_native_signed_96_orthogonal_and_gravity_wind_service_reaction_controls(tmp_path):
    m,i=fixture();g=generate_project_directional(m,i);a=applied(m,g);p=ProjectModel.from_dict(a)
    assert not us_basis_gaps(p) and assess_applied_seismic(p)['directional_status']=='EXACT_SOURCE_BOUND_ORTHOGONAL_FACTOR_REPLAY'
    out=json.loads(solve_json(json.dumps(a)));r=out['result'];receipt=out['clause_registry']['asce_seismic_factor_receipt']
    assert receipt['directional_status']=='EXACT_SOURCE_BOUND_ORTHOGONAL_FACTOR_REPLAY'
    assert all(v['status']=='PASS' for v in r['equilibrium_by_combo'].values())
    errors=[];directions=set();orth=0;basic=0;service=0
    for row in g['rows']:
        if row['stage']=='ORDINARY_SEISMIC':
            o=row['origins'][0];vf,want=expected_orth(o);assert row['factors']==pytest.approx(vf);directions.add((o['primary_direction'],o['secondary_direction'],o['accidental_direction'],o['accidental_variant']));orth+=1
            assert not any(k.startswith('W') for k in row['factors'])
        else:
            fs=row['factors'];N=10*fs.get('D',0)+5*fs.get('F',0)+20*fs.get('L',0);fx=3*(fs.get('W+',0)-fs.get('W-',0));want=[-fx,N,0,3*N,3*fx,-2*N+3*fx];basic+=1
        actual=signed_reaction_total(a,r,row['case_id']);errors.extend(abs(x-y) for x,y in zip(actual,want));assert actual==pytest.approx(want,abs=1e-5)
    for name,f in a['load_combinations']['SLS'].items():
        N=10*f.get('D',0)+5*f.get('F',0)+20*f.get('L',0);fx=3*(f.get('W+',0)-f.get('W-',0));w=[-fx,N,0,3*N,3*fx,-2*N+3*fx];actual=signed_reaction_total(a,r,name,'SLS');assert actual==pytest.approx(w,abs=1e-5);errors.extend(abs(x-y) for x,y in zip(actual,w));service+=1
    assert orth==96 and len(directions)==32 and basic==13 and service==3
    first=next(x['case_id'] for x in g['rows'] if x['stage']=='ORDINARY_SEISMIC')
    with pytest.raises(ValueError,match='seismic'):nonseismic_case_provenance(p,first)
    first_basic=next(x['case_id'] for x in g['rows'] if x['stage']=='BASIC_NON_SEISMIC')
    assert nonseismic_case_provenance(p,first_basic)['origin']=='EXACT_ORDINARY_SEISMIC_FACTOR_REPLAY'
    (tmp_path/'native.json').write_text(json.dumps({'orthogonal_controls':orth,'basic_controls':basic,'service_controls':service,'signed_numeric_values':len(errors),'max_abs_delta':max(errors)},indent=2))


@pytest.mark.parametrize('mutation',['missing_primary','wrong_mta','wrong_sign','unreviewed_source','service_mixed','service_zero','unknown_special','generated_load','wrong_ax','wrong_applicability','hidden_vertical_self_equilibrated','unreviewed_torsion_path'])
def test_adverse_source_and_action_mismatch_refused(mutation):
    m,i=fixture()
    if mutation=='missing_primary':del i['direction_patterns']['Z-']
    elif mutation=='wrong_mta':next(l for l in m['interface_loads'] if l['id']=='MTA-X++-A')['actions_by_case']['MTA-X++']['FX']*=2
    elif mutation=='wrong_sign':next(l for l in m['interface_loads'] if l['id']=='QX+')['actions_by_case']['QX+']['FX']=-10
    elif mutation=='unreviewed_source':i['case_sources']['W+']['basis']='SERVICE_ONLY'
    elif mutation=='service_mixed':m['load_combinations']['SLS']['PROJECT-GRAVITY']['QX+']=1
    elif mutation=='service_zero':del m['load_combinations']['SLS']['PROJECT-GRAVITY']['L'];m['load_combinations']['SLS']['PROJECT-SERVICE-WPLUS']['L']=0;m['load_combinations']['SLS']['PROJECT-SERVICE-WMINUS']['L']=0
    elif mutation=='unknown_special':i['special_absent'].remove('T')
    elif mutation=='generated_load':m['metadata']['environmental_seismic_receipts']=[{}]
    elif mutation=='wrong_ax':i['levels'][0]['amplification']['X']['mode']='EXPLICIT_AX1_NOT_REQUIRED'
    elif mutation=='wrong_applicability':i['accidental_mode']='NOT_REQUIRED_REVIEWED'
    elif mutation=='unreviewed_torsion_path':del i['levels'][0]['accidental_application']['X']
    elif mutation=='hidden_vertical_self_equilibrated':
        w=next(l for l in m['interface_loads'] if l['id']=='MTA-X++-A')
        for j,sign in enumerate((1,-1)):
            a=copy.deepcopy(w);a['id']='HIDDEN-'+str(j);a['actions_by_case']={'MTA-X++':{'FY':5*sign}};m['interface_loads'].append(a)

    with pytest.raises(ValueError):generate_project_directional(m,i)


def test_overstrength_preview_only_and_stale_geometry_load_and_service_bindings():
    m,i=fixture();g=generate_project_directional(m,i);a=applied(m,g)
    for ch in ('wind_action','geometry','service','factors','input'):
        b=copy.deepcopy(a)
        if ch=='wind_action':next(x for x in b['interface_loads'] if x['id']=='W+')['actions_by_case']['W+']['FX']=4
        elif ch=='geometry':b['joint_ports'][0]['xyz_m'][0]-=.01
        elif ch=='service':b['load_combinations']['SLS']['PROJECT-GRAVITY']['D']=.95
        elif ch=='factors':next(iter(b['load_combinations']['ULS'].values()))['D']=1.9
        elif ch=='input':b['design_opts']['us_asce_seismic_receipt']['input']['project_reference']='Changed source'
        p=ProjectModel.from_dict(b);q=assess_applied_seismic(p);assert q['status']=='STALE_ASCE_SEISMIC_FACTOR_REFERENCE' and any('US_R23_DIRECTIONAL_STALE' in x for x in us_basis_gaps(p))
    em={**i,'horizontal_basis':'RAW_QE_OVERSTRENGTH','rho':None,'omega0':2.5,'capacity_limited_required':False,'horizontal_reference':'Synthetic source-reviewed overstrength component preview only'}
    z=generate_project_directional(m,em);assert not z['ordinary_apply_eligible'];assert any(k.startswith('ASCE22-ORTH-EM-') for k in z['combinations']);assert assess_applied_seismic(ProjectModel.from_dict(applied(m,z)))['status']=='STALE_ASCE_SEISMIC_FACTOR_REFERENCE'
    with pytest.raises(ValueError,match='Capacity-limited'):generate_project_directional(m,{**em,'horizontal_basis':'CAPACITY_LIMITED_ECL','omega0':None,'capacity_limited_required':True})


def test_reviewed_no_accidental_design_branch_and_source_required():
    m,i=fixture();ids={c for v in i['accidental_patterns'].values() for p in v.values() for c in p};m['interface_loads']=[l for l in m['interface_loads'] if not set(l['actions_by_case'])&ids];i.update(accidental_patterns={},accidental_mode='NOT_REQUIRED_REVIEWED',type1_irregularity=False,type1_tir=None)
    for c in ids:del i['case_sources'][c];del i['service_policy'][c]
    r=generate_project_directional(m,i);assert not r['accidental_witnesses'] and len([x for x in r['rows'] if x['stage']=='ORDINARY_SEISMIC'])==24
    assert all(x['origins'][0]['accidental_direction'] is None for x in r['rows'] if x['stage']=='ORDINARY_SEISMIC')
    i['accidental_reference']=''
    with pytest.raises(ValueError):generate_project_directional(m,i)


def test_source_reviewed_pure_single_port_torque_alternative():
    m,i=fixture();cases={c:(d,tag) for d,v in i['accidental_patterns'].items() for tag,pat in v.items() for c in pat};kept=[];found=set()
    for row in m['interface_loads']:
        c=next(iter(row['actions_by_case']))
        if c not in cases:kept.append(row);continue
        if c in found:continue
        found.add(c);d,tag=cases[c];row=copy.deepcopy(row);row['actions_by_case']={c:{'MY':(4.6875 if d.startswith('X') else 2.5)*(1 if tag=='PLUS_MY' else -1)}};kept.append(row)
    m['interface_loads']=kept;i['levels'][0]['accidental_application']={'X':'EXPLICIT_NODAL_TORQUE','Z':'EXPLICIT_NODAL_TORQUE'}
    g=generate_project_directional(m,i);assert len(g['accidental_witnesses'])==8 and all(v['application_path']=='EXPLICIT_NODAL_TORQUE' for v in g['accidental_witnesses'])
    assert all(v['actual_wrench']['moment_about_level_origin'][1]==pytest.approx(v['required_My_knm']) for v in g['accidental_witnesses'])
