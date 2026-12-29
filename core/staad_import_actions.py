"""SI-03: source actions mapped to explicit canonical-global signed vectors.

The source beam formulation is qualified separately from actions. No ULS/SLS
role or code factor is inferred.
"""
from __future__ import annotations
from itertools import chain
import math
import numpy as np
from core.staad_import import DOF, SourceError
from core.staad_import_load_generation import oneway_floor_actions, open_wind_actions
from core.staad_import_mapping import map_geometry

MAX_EXPANDED_ACTIONS=350_000
AXIS=('X','Y','Z')


def member_temperature_action(member, mechanics, alpha, delta, gradient_y, gradient_z):
    """Convert uniform member temperatures to axial strain and local curvatures."""
    if type(alpha) not in (int, float) or not math.isfinite(alpha) or alpha <= 0:
        raise SourceError('TEMP needs a positive material ALPHA per temperature unit')
    if mechanics.get('member_kind') == 'TRUSS' and (gradient_y or gradient_z):
        raise SourceError('Thermal bending gradients require a frame member')
    properties = mechanics['properties_si']
    depth, width = properties.get('YD', 0), properties.get('ZD', 0)
    if (gradient_y and depth <= 0) or (gradient_z and width <= 0):
        raise SourceError('TEMP bending gradients require positive member YD and ZD in the affected directions')
    strains = (alpha * delta, alpha * gradient_z / width if gradient_z else 0.0,
               -alpha * gradient_y / depth if gradient_y else 0.0)
    if not all(map(math.isfinite, strains)):
        raise SourceError('Nonfinite member thermal strain')
    return {'kind': 'THERMAL', 'member': member, 'axial_strain': strains[0],
            'curvature_y_per_m': strains[1], 'curvature_z_per_m': strains[2],
            'alpha': alpha, 'delta': delta, 'gradient_y': gradient_y, 'gradient_z': gradient_z}


def _zero_ubc_application(case, definition):
    application = case.get('ubc')
    return (
        application is not None and definition is not None
        and definition['record_id'] < application['record_id']
        and definition['parameters'].get('I') == 0
    )


def _qualify_analysis_stages(ir, primaries, hold):
    stages = ir['analysis']
    changes = ir.get('changes', ())
    if not stages or any(stage['kind'] != 'LINEAR' for stage in stages):
        hold('At least one explicit linear PERFORM ANALYSIS is required')
        return
    if len(stages) == 1 and not changes:
        return
    if [change['after_analysis'] for change in changes] != [stage['record_id'] for stage in stages[:-1]]:
        hold('Each preliminary source analysis stage requires one following CHANGE')
        return
    for stage, change, next_stage in zip(stages, changes, stages[1:]):
        case_ids = stage['case_ids']
        if not case_ids or stage['combination_ids'] or not stage['record_id'] < change['record_id'] < next_stage['record_id']:
            hold('Unsupported preliminary linear analysis stage')
            return
        for case_id in case_ids:
            case = primaries[int(case_id)]
            if not _zero_ubc_application(case, ir.get('ubc_definition')) or any(
                case.get(key) for key in ('joint', 'member', 'selfweight', 'repeat_factors', 'wind', 'oneway', 'temperature')
            ):
                hold('Only explicit zero UBC cases are qualified before CHANGE')
                return
    structural_records = chain(
        *(ir[key].values() for key in ('nodes', 'members', 'properties', 'supports')),
        ir['constants'], ir['releases'], ir.get('trusses', {}).values(),
    )
    if any(row['record_id'] > stages[0]['record_id'] for row in structural_records):
        hold('Structural assignments after a source analysis stage need review')
    if any(case['record_id'] > stages[-1]['record_id'] for case in chain(primaries.values(), ir['combinations'].values())):
        hold('A source load case was declared after the final analysis stage')


def map_actions(ir,catalogue=None):
    draft=map_geometry(ir,catalogue)
    T=np.array(draft['source_to_canonical_rows'])
    mechanics=draft['mechanics']
    ports={int(p['provenance']['source_node_id']):np.array(p['xyz_m']) for p in draft['geometry']['joint_ports']}
    source_nodes = {int(node): row['xyz_source_m'] for node, row in ir['nodes'].items()}
    prim={int(i):c for i,c in ir['load_cases'].items()}
    comb={int(i):c for i,c in ir['combinations'].items()}
    holds=draft['holds']
    def hold(reason,rec=None):
        holds.append({'reason':reason,'severity':'HOLD','record_id':rec})
    def vector(axis,value,m):
        if axis.startswith('P'):raise SourceError('Projected load direction not qualified')
        if axis.startswith('G'):return T[:,AXIS.index(axis[1])]*value
        R=mechanics[str(m)]['axes_rows_canonical']
        if R is None:raise SourceError('Unqualified member axes')
        return np.array(R)[AXIS.index(axis)]*value
    _qualify_analysis_stages(ir, prim, hold)
    include_shear = ir['shear_deformation'] != 'OMIT_SHEAR_DISTORTION'
    has_trusses = any(row.get('member_kind') == 'TRUSS' for row in mechanics.values())
    if include_shear:
        for member, row in mechanics.items():
            properties = row['properties_si']
            if row.get('member_kind') != 'TRUSS' and not all(properties.get(key, 0) > 0 for key in ('AY', 'AZ')):
                hold(f'Source shear-deformation basis needs positive AY and AZ for member {member}')
    cases={}
    n_actions=0
    generation_budget = MAX_EXPANDED_ACTIONS
    for cid,c in prim.items():
        rows=[]; chain={}
        def add(row):
            nonlocal n_actions
            n_actions+=1
            if n_actions>MAX_EXPANDED_ACTIONS:raise SourceError('Expanded load action budget exceeded')
            rows.append(row)
        if 'ubc' in c and not _zero_ubc_application(c, ir.get('ubc_definition')):
            hold('Only UBC load application with explicit zero importance is qualified', c['ubc']['record_id'])
        for r in c['joint']:
            vals=[r['actions'].get(d,0.) for d in DOF]
            add({'kind':'JOINT','node':r['node'],'force_kn':(T@vals[:3]).tolist(),
                 'moment_knm':(T@vals[3:]).tolist(),'source_record_id':r['record_id']})
        for r in c['member']:
            m=r['member']; typ=r['kind']; v=r['values_si']; L=mechanics[str(m)]['length_m']
            try:
                if L<=1e-6:raise SourceError('Degenerate member load target')
                if typ in ('CON','CMOM'):
                    if typ == 'CMOM' and mechanics[str(m)].get('member_kind') == 'TRUSS':
                        raise SourceError('Concentrated member moment on a truss needs review')
                    if len(v) not in (1, 2):
                        raise SourceError('Point action needs a magnitude and optional station')
                    # STAAD uses half the member length when the station is omitted.
                    x = v[1] if len(v) == 2 else L / 2
                    if not 0<=x<=L:raise SourceError('Point action station outside member')
                    value=vector(r['axis'],v[0],m).tolist()
                    add({'kind':typ,'member':m,'station_m':x,'vector':value,'source_record_id':r['record_id']})
                else:
                    if typ=='UNI': wa=wb=v[0]; interval=v[1:]
                    else:wa,wb=v[:2];interval=v[2:]
                    a,b=interval if interval else (0.,L)
                    if not 0<=a<b<=L:raise SourceError('Distributed load interval outside member')
                    add({'kind':'LINE','member':m,'start_m':a,'end_m':b,
                         'start_kn_m':vector(r['axis'],wa,m).tolist(),
                         'end_kn_m':vector(r['axis'],wb,m).tolist(),'source_record_id':r['record_id']})
            except (ValueError,SourceError) as exc:hold(str(exc),r['record_id'])
        for r in c.get('temperature', ()):
            m = r['member']
            element = mechanics[str(m)]
            try:
                thermal = member_temperature_action(m, element, element['material_si'].get('ALPHA'),
                                                    r['delta'], r['gradient_y'], r['gradient_z'])
                add({**thermal, 'source_record_id': r['record_id']})
            except SourceError as exc:
                hold(str(exc), r['record_id'])
        for r in c.get('wind', ()):
            profile = ir['wind_profiles'].get(r['profile'], ir['wind_profiles'].get(str(r['profile'])))
            generation_budget -= len(mechanics) * (1 + len(profile.get('heights_m', ())) if profile else 1)
            if generation_budget < 0:
                hold('Wind generation budget exceeded', r['record_id'])
                continue
            try:
                generated = list(open_wind_actions(r, profile, source_nodes, ir['up_axis'], mechanics, T))
                for row in generated:
                    add(row)
            except SourceError as exc:
                hold(str(exc), r['record_id'])
        for r in c.get('oneway', ()):
            group = ir['groups'][r['group']]
            generation_budget -= len(group['ids'])
            if generation_budget < 0:
                hold('One-way floor generation budget exceeded', r['record_id'])
                continue
            try:
                for row in oneway_floor_actions(r, group, source_nodes, ir['up_axis'], mechanics, T):
                    add(row)
            except SourceError as exc:
                hold(str(exc), r['record_id'])
        for r in c['selfweight']:
            for m in r['members']:
                item=mechanics[str(m)]; rho=item['material_si'].get('DENSITY')
                area=item['properties_si'].get('AX')
                if rho is None or rho<=0 or area is None:
                    hold('SELFWEIGHT needs explicit weight density and area',r['record_id']);continue
                v=(T[:,AXIS.index(r['axis'])]*r['factor']*rho*area).tolist()
                add({'kind':'LINE','member':m,'start_m':0.,'end_m':item['length_m'],
                     'start_kn_m':v,'end_kn_m':v,'source_record_id':r['record_id'],'basis':'EXPLICIT_SOURCE_SELFWEIGHT'})
        for prev,f in c['repeat_factors'].items():
            prev=int(prev)
            if prev not in cases:
                hold('REPEAT LOAD may only reference earlier primary or repeat cases; result combination not concurrent input',c['record_id']);continue
            chain[str(prev)]=f
        # Keep REPEAT as same physical load case; flatten factors over actual source action bases.
        factors={str(cid):1.}
        for prev,f in chain.items():
            for base,g in cases[int(prev)]['action_factors'].items():
                factors[base]=factors.get(base,0.)+f*g
                if not math.isfinite(factors[base]):hold('Nonfinite accumulated repeat factor',c['record_id'])
        cases[cid]={'kind':'REPEAT_LOAD' if chain else 'PRIMARY','title':c['title'],
                    'actions':rows,'repeat_factors':chain,'action_factors':factors}
        if _zero_ubc_application(c, ir.get('ubc_definition')):
            cases[cid]['source_zero_ubc'] = {
                **c['ubc'],
                'definition_record_id': ir['ubc_definition']['record_id'],
            }
    result_combos={}
    for cid,c in comb.items():
        factors={};raw={str(k):v for k,v in c['factors'].items()}
        for prev,f in raw.items():
            prev=int(prev)
            base=cases[prev]['action_factors'] if prev in cases else result_combos.get(prev,{}).get('action_factors')
            if base is None:hold('Unresolved result combination factor');continue
            for key,g in base.items():
                factors[key]=factors.get(key,0.)+f*g
                if not math.isfinite(factors[key]):hold('Nonfinite accumulated combination factor')
        if not factors:hold('Empty result combination')
        result_combos[cid]={'kind':'RESULT_COMBINATION','title':c['title'],'source_factors':raw,'action_factors':factors}
    if not cases:hold('No explicit primary load cases')
    if len(cases)+len(result_combos)>500:hold('Source case budget exceeded')
    if (len(ports)+len(mechanics))*(len(cases)+len(result_combos))>120000:hold('Source elastic result record budget exceeded; geometry and load draft remain available')
    draft['source_cases']={str(k):v for k,v in cases.items()}
    draft['result_combinations']={str(k):v for k,v in result_combos.items()}
    draft['source_elastic_ready']=not holds
    if include_shear:
        draft['source_elastic_method'] = 'LINEAR_3D_TIMOSHENKO'
    elif has_trusses:
        draft['source_elastic_method'] = 'LINEAR_3D_EULER_BERNOULLI_WITH_TRUSS'
    elif any(row['kind'] == 'THERMAL' for case in cases.values() for row in case['actions']):
        draft['source_elastic_method'] = 'LINEAR_3D_EULER_BERNOULLI_WITH_TEMPERATURE'
    else:
        draft['source_elastic_method'] = 'LINEAR_3D_EULER_BERNOULLI_PYNITE'
    return draft

def action_resultant(draft,row,nodes=None):
    """Signed global force and moment about canonical origin, exact line integral."""
    if row['kind'] == 'THERMAL':
        return np.zeros(6)
    if nodes is None:
        nodes={p['provenance']['source_node_id']:np.array(p['xyz_m']) for p in draft['geometry']['joint_ports']}
    if row['kind']=='JOINT':
        f=np.array(row['force_kn']); return np.r_[f,np.array(row['moment_knm'])+np.cross(nodes[row['node']],f)]
    m=draft['mechanics'][str(row['member'])]; a,b=(nodes[n] for n in m['source_nodes'])
    x=(b-a)/m['length_m']
    if row['kind']=='CMOM':return np.r_[np.zeros(3),np.array(row['vector'])]
    if row['kind']=='CON':
        f=np.array(row['vector']);return np.r_[f,np.cross(a+row['station_m']*x,f)]
    l=row['end_m']-row['start_m']; wa=np.array(row['start_kn_m']);wb=np.array(row['end_kn_m'])
    f=l*(wa+wb)/2
    return np.r_[f,np.cross(a+row['start_m']*x,f)+l*l*np.cross(x,wa/6+wb/3)]

