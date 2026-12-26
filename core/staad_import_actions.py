"""SI-03: source actions mapped to explicit canonical-global signed vectors.

Only a source-declared first-order, shear-omitting frame is admitted to the
separate elastic solver. No ULS/SLS role or code factor is inferred.
"""
from __future__ import annotations
import math
import numpy as np
from core.staad_import import DOF, SourceError
from core.staad_import_mapping import map_geometry

MAX_EXPANDED_ACTIONS=350_000
AXIS=('X','Y','Z')
def map_actions(ir,catalogue=None):
    draft=map_geometry(ir,catalogue)
    T=np.array(draft['source_to_canonical_rows'])
    mechanics=draft['mechanics']
    ports={int(p['provenance']['source_node_id']):np.array(p['xyz_m']) for p in draft['geometry']['joint_ports']}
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
    if len(ir['analysis'])!=1 or ir['analysis'][0]['kind']!='LINEAR':
        hold('Exactly one explicit linear PERFORM ANALYSIS is required')
    if ir['shear_deformation']!='OMIT_SHEAR_DISTORTION':
        hold('Source shear-deformation basis not equivalent to Euler-Bernoulli; explicit SET SHEAR required for this solver')
    cases={}
    n_actions=0
    for cid,c in prim.items():
        rows=[]; chain={}
        def add(row):
            nonlocal n_actions
            n_actions+=1
            if n_actions>MAX_EXPANDED_ACTIONS:raise SourceError('Expanded load action budget exceeded')
            rows.append(row)
        for r in c['joint']:
            vals=[r['actions'].get(d,0.) for d in DOF]
            add({'kind':'JOINT','node':r['node'],'force_kn':(T@vals[:3]).tolist(),
                 'moment_knm':(T@vals[3:]).tolist(),'source_record_id':r['record_id']})
        for r in c['member']:
            m=r['member']; typ=r['kind']; v=r['values_si']; L=mechanics[str(m)]['length_m']
            try:
                if L<=1e-6:raise SourceError('Degenerate member load target')
                if typ in ('CON','CMOM'):
                    if len(v)!=2:raise SourceError('Point action station must be explicit')
                    x=v[1]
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
    draft['source_elastic_method']='LINEAR_3D_EULER_BERNOULLI_PYNITE'
    return draft

def action_resultant(draft,row,nodes=None):
    """Signed global force and moment about canonical origin, exact line integral."""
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

