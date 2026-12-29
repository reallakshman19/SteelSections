"""Opt-in source elastic solve, isolated from standard design/default settings."""
from __future__ import annotations
import math
import numpy as np
from core.staad_import_actions import map_actions, action_resultant
from core.staad_import import SourceError
from core.workbench_solver import _canonical_fe_model

D=('DX','DY','DZ','RX','RY','RZ')
F=('FX','FY','FZ','MX','MY','MZ')
REL=('Dxi','Dyi','Dzi','Rxi','Ryi','Rzi','Dxj','Dyj','Dzj','Rxj','Ryj','Rzj')

def solve_source(ir):
    draft=map_actions(ir)
    if not draft['source_elastic_ready']:
        raise SourceError('Source elastic analysis HOLD: '+'; '.join(x['reason'] for x in draft['holds'][:8]))
    if len(draft['mechanics'])>5000:raise SourceError('Source elastic solve scope exceeds 5000 members')
    if (len(draft['geometry']['joint_ports'])+len(draft['mechanics']))*(len(draft['source_cases'])+len(draft['result_combinations']))>120000:
        raise SourceError('Source result record budget exceeded; import preview remains available')
    if draft['source_elastic_method'] != 'LINEAR_3D_EULER_BERNOULLI_PYNITE':
        from core.staad_import_shear import solve_source_spatial
        return solve_source_spatial(draft)
    nodes={p['provenance']['source_node_id']:np.array(p['xyz_m']) for p in draft['geometry']['joint_ports']}
    fe=_canonical_fe_model()
    for p in draft['geometry']['joint_ports']:
        fe.add_node(str(p['provenance']['source_node_id']),*p['xyz_m'])
    for m in draft['geometry']['members']:
        k=str(m['provenance']['source_member_id']);row=draft['mechanics'][k]
        pr=row['properties_si'];mat=row['material_si'];nu=mat.get('POISSON')
        if nu is None:nu=mat['E']/(2*mat['G'])-1
        if not -1<nu<.5:raise SourceError('Invalid effective isotropic Poisson ratio')
        # Density is not used by this solver except for explicitly mapped source SELFWEIGHT.
        fe.add_material('MAT'+k,mat['E'],mat['G'],nu,mat.get('DENSITY',0.))
        fe.add_section('SEC'+k,pr['AX'],pr['IY'],pr['IZ'],pr['IX'])
        i,j=map(str,row['source_nodes'])
        fe.add_member(k,i,j,'MAT'+k,'SEC'+k,rotation=m['rotation_deg'])
        if not np.allclose(fe.members[k].T()[:3,:3],row['axes_rows_canonical'],rtol=0,atol=1e-9):
            raise SourceError('Native solver member axis differs from source for '+k)
        rr=row['release_start']+row['release_end']
        if any(rr):fe.def_releases(k,**{key:True for key,v in zip(REL,rr) if v})
    for s in draft['geometry']['supports']:
        n=str(s['source_node_id']);fe.def_support(n,*s['restraint_6dof'])
        for d,k in s['spring_stiffness_6dof'].items():fe.def_support_spring(n,d,k)
    totals={}
    for cid,case in draft['source_cases'].items():
        total=np.zeros(6)
        for r in case['actions']:
            total+=action_resultant(draft,r,nodes)
            if r['kind']=='JOINT':
                for d,v in zip(F,r['force_kn']+r['moment_knm']):
                    if v:fe.add_node_load(str(r['node']),d,v,case=cid)
            elif r['kind']=='LINE':
                for d,wa,wb in zip(F[:3],r['start_kn_m'],r['end_kn_m']):
                    if wa or wb:fe.add_member_dist_load(str(r['member']),d,wa,wb,r['start_m'],r['end_m'],case=cid)
            else:
                for d,v in zip(F[:3] if r['kind']=='CON' else F[3:],r['vector']):
                    if v:fe.add_member_pt_load(str(r['member']),d,v,r['station_m'],case=cid)
        totals[cid]=total
    cases={**draft['source_cases'],**draft['result_combinations']}
    for cid,c in cases.items():fe.add_load_combo(cid,c['action_factors'])
    fe.analyze_linear(log=False,check_stability=True,check_statics=False,sparse=True)
    results={}
    for cid,c in cases.items():
        nrows={}; mrows={}; balance=np.zeros(6)
        applied=sum((totals[k]*f for k,f in c['action_factors'].items()),np.zeros(6))
        for k,n in fe.nodes.items():
            dis=[getattr(n,d)[cid] for d in D]
            react=[getattr(n,'Rxn'+d)[cid] for d in F]
            if not np.isfinite(dis+react).all():raise SourceError('Nonfinite native nodal result')
            balance[:3]+=react[:3];balance[3:]+=np.array(react[3:])+np.cross([n.X,n.Y,n.Z],react[:3])
            nrows[k]={'displacements_m_rad':dis,'reactions_kn_knm':react}
        for k,m in fe.members.items():
            force=next(iter(m.sub_members.values())).f(cid).ravel()
            if not np.isfinite(force).all():raise SourceError('Nonfinite native member action')
            mrows[k]=force.tolist()
        residual=applied+balance
        # Scale by component-class action magnitude so force and moment units never mix.
        bound=np.r_[np.full(3,1e-6+1e-8*max(1.,np.linalg.norm(applied[:3]),np.linalg.norm(balance[:3]))),
                    np.full(3,1e-6+1e-8*max(1.,np.linalg.norm(applied[3:]),np.linalg.norm(balance[3:])))]
        if np.any(np.abs(residual)>bound):raise SourceError('Signed equilibrium failed for source case '+cid)
        results[cid]={'kind':c['kind'],'nodes':nrows,'member_local_end_actions':mrows,
                      'applied_kn_knm':applied.tolist(),'reaction_kn_knm':balance.tolist(),
                      'residual_kn_knm':residual.tolist()}
    return {'schema':'steel-sections/staad-source-elastic-result/v1','source_sha256':ir['source_sha256'],
            'method':draft['source_elastic_method'],'results':results,
            'design_status':'NOT_EVALUATED','external_validation':'STAAD_PRO_NOT_RUN'}

